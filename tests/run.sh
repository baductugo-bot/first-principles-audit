#!/usr/bin/env bash
# Self-test for scripts. Builds throwaway fixtures in a temp dir; touches nothing else.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
S="$REPO/skills/first-principles-audit/scripts"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok()  { echo "PASS $1"; pass=$((pass+1)); }
bad() { echo "FAIL $1"; fail=$((fail+1)); }

mk() { mkdir -p "$(dirname "$1")"; printf '%s\n' "$2" > "$1"; }
mk "$T/ws/a/skills/ui-review/SKILL.md" $'---\nname: ui-review\ndescription: Review UI code for design system compliance, accessibility and best practices\n---\nSee [x](references/missing.md)'
mk "$T/ws/b/skills/ui-review/SKILL.md" $'---\nname: ui-review\ndescription: Review UI code for design system compliance and accessibility issues\n---\nbody'
mk "$T/ws/c/skills/ui-lint/SKILL.md" $'---\nname: ui-lint\ndescription: Review UI code for design system compliance, accessibility and best practices\n---\nbody'
mk "$T/ws/c/skills/deploy/SKILL.md" $'---\nname: deploy\ndescription: Ship builds to production servers with rollback\n---\nbody'
python3 -c "print('\n'.join(['- rule']*200))" > "$T/ws/CLAUDE.md"
ln -s "$T/nowhere" "$T/ws/dangling"

J="$(python3 -I "$S/inventory.py" "$T/ws" --json --query "deploy production rollback")"
check() { python3 -I -c "import json,sys; r=json.loads(sys.argv[1]); sys.exit(0 if ($1) else 1)" "$J"; }
check "any(d['name']=='ui-review' and d['status']=='diverged' for d in r['duplicate_names'])" && ok "inventory: diverged duplicate name" || bad "inventory: diverged duplicate name"
check "any({p['a_name'],p['b_name']}=={'ui-review','ui-lint'} for p in r['overlapping_descriptions'])" && ok "inventory: overlapping descriptions" || bad "inventory: overlapping descriptions"
check "not any('deploy' in (p['a_name'],p['b_name']) for p in r['overlapping_descriptions'])" && ok "inventory: no false overlap" || bad "inventory: no false overlap"
check "any(o['path'].endswith('CLAUDE.md') for o in r['over_budget'])" && ok "inventory: line budget" || bad "inventory: line budget"
check "any(b['kind']=='symlink' for b in r['broken']) and any(b['kind']=='link' for b in r['broken'])" && ok "inventory: broken symlink + link" || bad "inventory: broken symlink + link"
check "r['query_hits'] and r['query_hits'][0]['name']=='deploy'" && ok "inventory: sprawl-gate query" || bad "inventory: sprawl-gate query"

export FP_AUDIT_STATE="$T/state"
hookrun() { printf '%s' "{\"prompt\": $(python3 -c 'import json,sys;print(json.dumps(sys.argv[1]))' "$1"), \"cwd\": \"$T/proj\"}" | python3 -I "$S/repeat_intent.py"; }
[[ -z "$(hookrun 'Thêm nút export CSV vào trang báo cáo doanh thu tháng')" ]] && ok "hook: first prompt silent" || bad "hook: first prompt silent"
hookrun 'Thêm nút export CSV cho trang báo cáo doanh thu tháng này' | grep -q 'REPEAT-INTENT' && ok "hook: similar prompt flagged" || bad "hook: similar prompt flagged"
hookrun 'Nút export vẫn sai định dạng ngày' | grep -q 'REPEAT-MARKER' && ok "hook: repeat marker flagged" || bad "hook: repeat marker flagged"
hookrun 'làm cho đẹp hơn đi' | grep -q 'VAGUE-INTENT' && ok "hook: vague prompt flagged" || bad "hook: vague prompt flagged"
[[ -z "$(hookrun 'Viết migration thêm cột paid_at kiểu timestamptz vào bảng invoices')" ]] && ok "hook: clear new prompt silent" || bad "hook: clear new prompt silent"
[[ -z "$(printf 'not json' | python3 -I "$S/repeat_intent.py")" ]] && ok "hook: bad input never breaks" || bad "hook: bad input never breaks"
out="$(hookrun 'làm cho đẹp hơn đi')"; python3 -c "import json,sys; d=json.loads(sys.argv[1]); assert d['hookSpecificOutput']['hookEventName']=='UserPromptSubmit'" "$out" && ok "hook: valid hook JSON" || bad "hook: valid hook JSON"

python3 -I - "$REPO/skills/first-principles-audit/SKILL.md" <<'PY' && ok "skill: frontmatter name+description (<=1024 chars)" || bad "skill: frontmatter"
import re,sys
t=open(sys.argv[1]).read(); m=re.match(r"---\n(.*?)\n---",t,re.S); fm=m.group(1)
name=re.search(r"^name: (.+)$",fm,re.M).group(1); desc=re.search(r"^description: (.+)$",fm,re.M).group(1)
assert name=="first-principles-audit" and 0<len(desc)<=1024, len(desc)
PY

while IFS=$'\t' read -r status name; do
  [[ "$status" == ok ]] && ok "contract: $name" || bad "contract: $name"
done < <(python3 -I "$REPO/tests/contract_cases.py")

while IFS=$'\t' read -r status name; do
  [[ "$status" == ok ]] && ok "install: $name" || bad "install: $name"
done < <(python3 -I "$REPO/tests/install_edge.py")

python3 -I "$S/registry_check.py" --root "$REPO" --registry registry.json >/dev/null && ok "registry: repo passes its own contract" || bad "registry: repo passes its own contract"

while IFS=$'\t' read -r status name; do
  if [[ "$name" == governance* ]]; then [[ "$status" == ok ]] && ok "registry: $name" || bad "registry: $name"; continue; fi
  if [[ "$name" == baseline* ]]; then [[ "$status" == bad ]] && ok "registry: $name" || bad "registry: $name"; continue; fi
  [[ "$status" == ok ]] && ok "registry neg: $name" || bad "registry neg: $name"
done < <(python3 -I "$REPO/tests/registry_negative.py" "$S/registry_check.py" "$T/reg")
echo "---- $pass passed, $fail failed"
[[ $fail -eq 0 ]]
