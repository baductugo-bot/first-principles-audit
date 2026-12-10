#!/usr/bin/env bash
# Install first-principles-audit globally (symlinks, so `git pull` updates it).
#   ./install.sh            install the skill + fp-auditor agent
#   ./install.sh --hook     also add the repeat/vague-intent UserPromptSubmit hook (backs up settings.json)
#   ./install.sh --uninstall remove the symlinks and the hook entry
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="$REPO/skills/first-principles-audit"
AGENT_SRC="$REPO/agents/fp-auditor.md"
HOMES=("$HOME/.claude")
if [[ -n "${CLAUDE_CONFIG_DIR:-}" ]]; then mkdir -p "$CLAUDE_CONFIG_DIR"; fi
mkdir -p "$HOME/.claude"
if [[ -n "${CLAUDE_CONFIG_DIR:-}" && "$(cd "$CLAUDE_CONFIG_DIR" 2>/dev/null && pwd -P)" != "$(cd "$HOME/.claude" 2>/dev/null && pwd -P)" ]]; then
  HOMES+=("$CLAUDE_CONFIG_DIR")
fi
SETTINGS="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
HOOK_CMD="python3 \"$HOME/.claude/skills/first-principles-audit/scripts/repeat_intent.py\""

link() { # link SRC DEST: create/refresh a symlink without clobbering a real file
  local src="$1" dest="$2"
  if [[ -L "$dest" ]]; then rm "$dest"
  elif [[ -e "$dest" ]]; then
    echo "skip: $dest exists and is not a symlink (move it away first)" >&2; return 0
  fi
  ln -s "$src" "$dest" && echo "linked $dest -> $src"
}

hook() { # hook add|remove
  python3 - "$SETTINGS" "$HOOK_CMD" "$1" <<'PY'
import json, shutil, sys, time, os
path, cmd, action = sys.argv[1:4]
exists = os.path.exists(path)
if action == "remove" and not exists:
    sys.exit(0)
try:
    data = json.load(open(path)) if exists else {}
except ValueError:
    print(f"{path} is not valid JSON; hook not changed", file=sys.stderr); sys.exit(0)
groups = data.setdefault("hooks", {}).setdefault("UserPromptSubmit", [])
before = len(groups)
groups[:] = [g for g in groups if not any("repeat_intent.py" in h.get("command", "") for h in g.get("hooks", []))]
if action == "remove" and len(groups) == before:
    sys.exit(0)
if action == "add":
    groups.append({"hooks": [{"type": "command", "command": cmd, "timeout": 5}]})
if exists:
    bak = f"{path}.bak-fp-audit-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
json.dump(data, open(path, "w"), indent=2, ensure_ascii=False)
print(f"hook {action}: {path}")
PY
}

case "${1:-}" in
  --uninstall)
    for h in "${HOMES[@]}"; do
      for t in "$h/skills/first-principles-audit" "$h/agents/fp-auditor.md"; do
        if [[ -L "$t" ]]; then rm "$t"; echo "removed $t"; fi
      done
    done
    hook remove; exit 0 ;;
esac

for h in "${HOMES[@]}"; do
  mkdir -p "$h/skills" "$h/agents"
  link "$SKILL_SRC" "$h/skills/first-principles-audit"
  link "$AGENT_SRC" "$h/agents/fp-auditor.md"
done
chmod +x "$SKILL_SRC/scripts/"*.py
if [[ "${1:-}" == "--hook" ]]; then hook add; fi
echo "done. Verify: python3 \"$SKILL_SRC/scripts/inventory.py\" --query \"audit prompt intent\""
