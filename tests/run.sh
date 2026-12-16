#!/usr/bin/env bash
# Every offline test. Fixtures live in a temp dir, and HOME, CLAUDE_CONFIG_DIR and FP_AUDIT_STATE
# point into it for every test, so no test can change the real profile even if it forgets to.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SG="$REPO/skills/sprawl-gate/scripts"
DR="$REPO/skills/debrief-repeat/scripts"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export HOME="$T/home" CLAUDE_CONFIG_DIR="$T/home/.claude" FP_AUDIT_STATE="$T/state"
unset FP_AUDIT_ACCOUNT_HOME FP_AUDIT_TEMP_ROOTS  # install.sh test stand-ins; only a test may set them
mkdir -p "$CLAUDE_CONFIG_DIR"
pass=0; fail=0
ok()  { echo "PASS $1"; echo "$1" >> "$T/passed"; pass=$((pass+1)); }
bad() { echo "FAIL $1"; fail=$((fail+1)); }

mk() { mkdir -p "$(dirname "$1")"; printf '%s\n' "$2" > "$1"; }
mk "$T/ws/a/skills/ui-review/SKILL.md" $'---\nname: ui-review\ndescription: Review UI code for design system compliance, accessibility and best practices\n---\nSee [x](references/missing.md)'
mk "$T/ws/b/skills/ui-review/SKILL.md" $'---\nname: ui-review\ndescription: Review UI code for design system compliance and accessibility issues\n---\nbody'
mk "$T/ws/c/skills/ui-lint/SKILL.md" $'---\nname: ui-lint\ndescription: Review UI code for design system compliance, accessibility and best practices\n---\nbody'
mk "$T/ws/c/skills/deploy/SKILL.md" $'---\nname: deploy\ndescription: Ship builds to production servers with rollback\n---\nbody'
python3 -c "print('\n'.join(['- rule']*200))" > "$T/ws/CLAUDE.md"
ln -s "$T/nowhere" "$T/ws/dangling"

J="$(python3 -I "$SG/inventory.py" "$T/ws" --json --query "deploy production rollback")"
check() { python3 -I -c "import json,sys; r=json.loads(sys.argv[1]); sys.exit(0 if ($1) else 1)" "$J"; }
check "any(d['name']=='ui-review' and d['status']=='diverged' for d in r['duplicate_names'])" && ok "inventory: diverged duplicate name" || bad "inventory: diverged duplicate name"
check "any({p['a_name'],p['b_name']}=={'ui-review','ui-lint'} for p in r['overlapping_descriptions'])" && ok "inventory: overlapping descriptions" || bad "inventory: overlapping descriptions"
check "not any('deploy' in (p['a_name'],p['b_name']) for p in r['overlapping_descriptions'])" && ok "inventory: no false overlap" || bad "inventory: no false overlap"
check "any(o['path'].endswith('CLAUDE.md') for o in r['over_budget'])" && ok "inventory: line budget" || bad "inventory: line budget"
check "any(b['kind']=='symlink' for b in r['broken']) and any(b['kind']=='link' for b in r['broken'])" && ok "inventory: broken symlink + link" || bad "inventory: broken symlink + link"
check "r['query_hits'] and r['query_hits'][0]['name']=='deploy'" && ok "inventory: sprawl-gate query" || bad "inventory: sprawl-gate query"

hookrun() { printf '%s' "{\"prompt\": $(python3 -c 'import json,sys;print(json.dumps(sys.argv[1]))' "$1"), \"cwd\": \"$T/proj\"}" | python3 -I "$DR/repeat_intent.py"; }
[[ -z "$(hookrun 'Thêm nút export CSV vào trang báo cáo doanh thu tháng')" ]] && ok "hook: first prompt silent" || bad "hook: first prompt silent"
hookrun 'Thêm nút export CSV cho trang báo cáo doanh thu tháng này' | grep -q 'REPEAT-INTENT' && ok "hook: similar prompt flagged" || bad "hook: similar prompt flagged"
hookrun 'Nút export vẫn sai định dạng ngày' | grep -q 'REPEAT-MARKER' && ok "hook: repeat marker flagged" || bad "hook: repeat marker flagged"
hookrun 'làm cho đẹp hơn đi' | grep -q 'VAGUE-INTENT' && ok "hook: vague prompt flagged" || bad "hook: vague prompt flagged"
[[ -z "$(hookrun 'Viết migration thêm cột paid_at kiểu timestamptz vào bảng invoices')" ]] && ok "hook: clear new prompt silent" || bad "hook: clear new prompt silent"
hookrun 'learn from this repo to enhance our statusline: https://github.com/x/statusline-preset' | grep -q 'OPEN-READING' && ok "hook: open reading flagged" || bad "hook: open reading flagged"
hookrun 'tham khảo https://github.com/pinojs/pino rồi cải thiện logger của mình' | grep -q 'OPEN-READING' && ok "hook: open reading flagged (vi)" || bad "hook: open reading flagged (vi)"
for s in grill-plan ask-your-question share-your-thought orchestration first-principles-audit; do mk "$CLAUDE_CONFIG_DIR/skills/$s/SKILL.md" $'---\nname: '"$s"$'\n---\nbody'; done
printf '%s' '{"ask-your-thought": "ask-your-question", "first-principle-audit": "first-principles-audit", "gone": "not-installed"}' > "$CLAUDE_CONFIG_DIR/skill-aliases.json"
hookrun 'use skill grill-plan and skill first-principle-audit on this plan' | grep -q 'NAMED-SKILL: the prompt names these installed skills: .*grill-plan.*first-principles-audit (.*written .*first-principle-audit' && ok "hook: named skills listed, alias mapped" || bad "hook: named skills listed, alias mapped"
hookrun 'use ask-your-thought to clarify the goal' | grep -q 'ask-your-question (.*written .*ask-your-thought' && ok "hook: alias maps a misspelling" || bad "hook: alias maps a misspelling"
hookrun 'install grill-plan globally' | grep -q 'Decide for each from the owner' && ok "hook: a mention is listed for the agent to judge" || bad "hook: a mention is listed for the agent to judge"
[[ -z "$(hookrun 'orchestration of agents is hard; use first-principle thinking here')" ]] && ok "hook: plain words silent" || bad "hook: plain words silent"
hookrun 'use the skill orchestration to split this' | grep -q 'NAMED-SKILL: .*orchestration (' && ok "hook: one-word skill needs the word skill" || bad "hook: one-word skill needs the word skill"
[[ -z "$(hookrun 'update ~/.claude/skills/grill-plan/SKILL.md to add a check')" ]] && ok "hook: paths are not names" || bad "hook: paths are not names"
hookrun 'use grill-pln before you report' | grep -q 'NAMED-SKILL-UNKNOWN' && ok "hook: typo asks, not guessed" || bad "hook: typo asks, not guessed"
hookrun 'use grill-plans on this' | grep -q 'NAMED-SKILL-UNKNOWN' && ok "hook: plural is a near-miss, not a match" || bad "hook: plural is a near-miss, not a match"
out="$(printf '%s' '{"prompt": "use skill grill-plan", "cwd": "/x"}' | FP_AUDIT_STATE=/dev/null/nope python3 -I "$DR/repeat_intent.py")"; [[ "$out" == *'NAMED-SKILL:'* ]] && ok "hook: skill notice survives a broken state dir" || bad "hook: skill notice survives a broken state dir"
note=$'<task-notification>\n<task-id>a1</task-id>\n<status>completed</status>\n<summary>Agent "Check" finished</summary>\n<result>Run verify-done again; grill-plan still fails</result>\n</task-notification>'
hookrun "$note" >/dev/null; [[ -z "$(hookrun "${note/a1/b2}")" ]] && ok "hook: task notifications are skipped, not stored" || bad "hook: task notifications are skipped, not stored"
[[ -z "$(hookrun $'Another Claude session sent a message: <agent-message from="x">use grill-plan again</agent-message>')" ]] && ok "hook: peer session messages are skipped" || bad "hook: peer session messages are skipped"
tr="$T/transcript.jsonl"; p1='please use grill-plan again on this plan'
python3 -c 'import json,sys;print(json.dumps({"type":"user","origin":{"kind":"auto-continuation"},"isMeta":True,"message":{"role":"user","content":sys.argv[1]}}))' "$p1" > "$tr"
trrun() { printf '%s' "{\"prompt\": $(python3 -c 'import json,sys;print(json.dumps(sys.argv[1]))' "$1"), \"cwd\": \"$T/proj2\", \"transcript_path\": \"$2\"}" | python3 -I "$DR/repeat_intent.py"; }
[[ -z "$(trrun "$p1" "$tr")" ]] && ok "hook: transcript sender other than human is skipped" || bad "hook: transcript sender other than human is skipped"
python3 -c 'import json,sys;print(json.dumps({"type":"user","origin":{"kind":"human"},"message":{"role":"user","content":sys.argv[1]}}))' "$p1" > "$tr"
trrun "$p1" "$tr" | grep -q 'NAMED-SKILL' && ok "hook: transcript sender human is checked" || bad "hook: transcript sender human is checked"
trrun "$p1" "$T/missing.jsonl" | grep -q 'NAMED-SKILL' && ok "hook: missing transcript falls back to checking" || bad "hook: missing transcript falls back to checking"
{ python3 -c 'import json,sys;print(json.dumps({"type":"user","isMeta":True,"message":{"role":"user","content":sys.argv[1]}}))' "$p1"; python3 -c 'import json;print(json.dumps({"type":"user","origin":{"kind":"human"},"message":{"role":"user","content":"an older owner prompt"}}))'; } > "$tr"
trrun "$p1" "$tr" | grep -q 'NAMED-SKILL' && ok "hook: an older machine entry with the same text doesn't skip the owner" || bad "hook: an older machine entry with the same text doesn't skip the owner"
out="$(trrun "$p1" /dev/zero; echo rc=$?)"; [[ "$out" == *'NAMED-SKILL'* && "$out" == *rc=0 ]] && ok "hook: a non-file transcript path is ignored" || bad "hook: a non-file transcript path is ignored"
big="$(python3 -c "print('use grill-plan skill-thing-x '*2000)")"; s0=$(python3 -c 'import time;print(time.time())'); hookrun "$big" >/dev/null; s1=$(python3 -c 'import time;print(time.time())'); python3 -c "import sys;sys.exit(0 if $s1-$s0<1.5 else 1)" && ok "hook: worst-case prompt stays fast" || bad "hook: worst-case prompt stays fast"
[[ -z "$(hookrun 'replace our logger with https://github.com/pinojs/pino and keep the CLI flags')" ]] && ok "hook: chosen reading silent" || bad "hook: chosen reading silent"
[[ -z "$(hookrun 'improve error messages so that src/cli.js exits 2 on bad flags')" ]] && ok "hook: stated outcome silent" || bad "hook: stated outcome silent"
[[ -z "$(hookrun 'what does https://github.com/pinojs/pino do')" ]] && ok "hook: plain question silent" || bad "hook: plain question silent"
[[ -z "$(hookrun 'apply the patch in ./fixes/0001.patch')" ]] && ok "hook: apply a patch silent" || bad "hook: apply a patch silent"
[[ -z "$(hookrun 'based on the spec in docs/spec.md, write the API handlers')" ]] && ok "hook: spec-based task silent" || bad "hook: spec-based task silent"
[[ -z "$(hookrun 'use this as a reference: https://example.com/style-guide and update the button colors')" ]] && ok "hook: reference with a task silent" || bad "hook: reference with a task silent"
[[ -z "$(printf 'not json' | python3 -I "$DR/repeat_intent.py")" ]] && ok "hook: bad input never breaks" || bad "hook: bad input never breaks"
[[ -z "$(hookrun '/review lại sai rồi')" ]] && ok "hook: slash commands are skipped" || bad "hook: slash commands are skipped"
[[ -z "$(hookrun 'fix it please help better nicer this')" ]] && ok "hook: vague check stops above six words" || bad "hook: vague check stops above six words"
python3 -I -c 'import hashlib,json,sys; print(json.dumps({"t": 0, "p": sys.argv[2]}, ensure_ascii=False))' "$T/proj" 'Đổi màu nút lưu trên trang hồ sơ khách hàng sang xanh' \
  >> "$T/state/$(python3 -I -c 'import hashlib,sys; print(hashlib.sha1(sys.argv[1].encode()).hexdigest()[:12])' "$T/proj").jsonl"
[[ -z "$(hookrun 'Đổi màu nút lưu trên trang hồ sơ khách hàng sang xanh lá')" ]] && ok "hook: prompts outside the time window are not repeats" || bad "hook: prompts outside the time window are not repeats"
for f in "$T"/state/*.jsonl; do echo 1 >> "$f"; echo '{"t": "x", "p": 3}' >> "$f"; done
hookrun 'Đổi màu nút lưu trên trang hồ sơ khách hàng sang xanh dương' | grep -q 'REPEAT-INTENT' && ok "hook: bad state lines are skipped, not fatal" || bad "hook: bad state lines are skipped, not fatal"
out="$(hookrun 'làm cho đẹp hơn đi')"; python3 -c "import json,sys; d=json.loads(sys.argv[1]); assert d['hookSpecificOutput']['hookEventName']=='UserPromptSubmit'" "$out" && ok "hook: valid hook JSON" || bad "hook: valid hook JSON"

if o="$(python3 -I "$REPO/scripts/build.py" --check 2>&1)"; then ok "build: skills self-contained, generated files current"; else bad "build: skills self-contained, generated files current"; printf '%s\n' "$o" | sed 's/^/    /'; fi

cases() { # cases PREFIX FILE [ARGS]: one PASS/FAIL per emitted case; a crash or an empty run fails
  local prefix="$1" file="$2" out rc=0; shift 2
  out="$(python3 -I "$REPO/tests/$file" "$@")" || rc=$?
  [[ $rc -eq 0 && -n "$out" ]] || bad "case file tests/$file exited $rc with $(grep -c . <<< "$out") cases"
  while IFS=$'\t' read -r status name; do
    [[ -z "$name" ]] && continue
    local p="$prefix"
    [[ "$file" == registry_negative.py && "$name" != governance* ]] && p="registry neg: "
    [[ "$status" == ok ]] && ok "$p$name" || bad "$p$name"
  done <<< "$out"
}
cases "" layout_cases.py
cases "" tools_cases.py
cases "contract: " contract_cases.py
cases "install: " install_edge.py
cases "done-gate: " done_gate_cases.py

if o="$(python3 -I "$SG/registry_check.py" --root "$REPO" --registry registry.json 2>&1)"; then ok "registry: repo passes its own contract"; else bad "registry: repo passes its own contract"; printf '%s\n' "$o" | grep -v '^PASS' | sed 's/^/    /'; fi

cases "registry: " registry_negative.py "$SG/registry_check.py" "$T/reg"

python3 -I - "$REPO/registry.json" "$T/passed" <<'PY' && ok "registry: every named test case ran and passed" || bad "registry: every named test case ran and passed"
import json, sys
reg, passed = json.load(open(sys.argv[1])), open(sys.argv[2]).read().splitlines()
missing = [a["id"] for a in reg["artifacts"] if isinstance(a.get("verified_by"), dict) and "case" in a["verified_by"]
           and a["verified_by"]["auto"].startswith("tests/") and not any(a["verified_by"]["case"] in p for p in passed)]
print("\n".join(f"  not run: {m}" for m in missing), file=sys.stderr)
sys.exit(1 if missing else 0)
PY
echo "---- $pass passed, $fail failed"
[[ $fail -eq 0 ]]
