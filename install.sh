#!/usr/bin/env bash
# Install the first-principles-audit skills globally from a clone (symlinks, so `git pull` updates them).
# Without a clone, use: npx skills add baductugo-bot/first-principles-audit   (copies, no hook)
#   ./install.sh            install every skill in skills/ + the fp-auditor agent (moves a hook left at the v1.0.0 path)
#   ./install.sh --hook     also add the repeat/vague-intent UserPromptSubmit hook (backs up settings.json)
#   ./install.sh --evidence-gate also add the evidence-gate Stop hook (done_gate.py, see GATE_CMD below)
#                           (combine: ./install.sh --hook --evidence-gate)
#   ./install.sh --uninstall remove the symlinks that point into this clone and both hook entries
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# Two test mistakes would change a real profile: moving HOME but leaving CLAUDE_CONFIG_DIR on the
# real profile (or setting it from the old $HOME on the same line), and moving only
# CLAUDE_CONFIG_DIR, since this script also links into $HOME/.claude. Refuse both mixes.
# Tests stand in for the account's home and the temp roots with FP_AUDIT_ACCOUNT_HOME and
# FP_AUDIT_TEMP_ROOTS (colon-separated); tests/run.sh drops any inherited value.
real() { # resolve symlinks in the part of the path that exists
  if [[ -d "$1" ]]; then (cd "$1" && pwd -P); else printf '%s/%s' "$(real "$(dirname "$1")")" "$(basename "$1")"; fi
}
under_temp() {
  local roots r
  IFS=: read -r -a roots <<< "${FP_AUDIT_TEMP_ROOTS:-${TMPDIR:-/tmp}:/tmp:$(python3 -c 'import tempfile; print(tempfile.gettempdir())')}"
  for r in "${roots[@]}"; do
    [[ -n "$r" ]] || continue
    r="$(real "$r")"; r="${r%/}"
    [[ -n "$r" && "$1" == "$r"/* ]] && return 0
  done
  return 1
}
if [[ -n "${CLAUDE_CONFIG_DIR:-}" ]]; then
  ACCOUNT_HOME="${FP_AUDIT_ACCOUNT_HOME:-$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)')}"
  H="$(real "$HOME")"; C="$(real "$CLAUDE_CONFIG_DIR")"
  if [[ "$H" != "$(real "$ACCOUNT_HOME")" && "$C" != "$H"/* ]]; then
    echo "install.sh: HOME ($HOME) is not your account's home and CLAUDE_CONFIG_DIR ($CLAUDE_CONFIG_DIR) is" \
         "outside it, so this run would change another profile. Set CLAUDE_CONFIG_DIR inside HOME, or unset it." >&2
    exit 2
  fi
  if [[ "$H" == "$(real "$ACCOUNT_HOME")" ]] && under_temp "$C" && ! under_temp "$H"; then
    echo "install.sh: CLAUDE_CONFIG_DIR ($CLAUDE_CONFIG_DIR) is a temp folder but HOME is your real home, and this" \
         "script also links into \$HOME/.claude. Move HOME into the temp folder too." >&2
    exit 2
  fi
fi
SKILLS=()
for d in "$REPO"/skills/*/; do SKILLS+=("$(basename "$d")"); done
AGENT_SRC="$REPO/agents/fp-auditor.md"
HOMES=("$HOME/.claude")
if [[ -n "${CLAUDE_CONFIG_DIR:-}" ]]; then mkdir -p "$CLAUDE_CONFIG_DIR"; fi
mkdir -p "$HOME/.claude"
if [[ -n "${CLAUDE_CONFIG_DIR:-}" && "$(cd "$CLAUDE_CONFIG_DIR" 2>/dev/null && pwd -P)" != "$(cd "$HOME/.claude" 2>/dev/null && pwd -P)" ]]; then
  HOMES+=("$CLAUDE_CONFIG_DIR")
fi
SETTINGS="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
HOOK_CMD="python3 \"$HOME/.claude/skills/debrief-repeat/scripts/repeat_intent.py\""
# Fails open: if the gate script is moved or deleted, the hook exits 0 and never blocks a stop.
GATE_CMD="f=\"$HOME/.claude/skills/verify-done/scripts/done_gate.py\"; [ -f \"\$f\" ] && python3 \"\$f\" || true"

owned() { [[ -L "$1" && "$(readlink "$1")" == "$REPO"/* ]]; }

link() {
  local src="$1" dest="$2"
  if owned "$dest"; then rm "$dest"
  elif [[ -L "$dest" ]]; then
    echo "skip: $dest links to $(readlink "$dest"), not this clone (remove it first)" >&2; return 0
  elif [[ -e "$dest" ]]; then
    echo "skip: $dest exists and is not a symlink (move it away first)" >&2; return 0
  fi
  ln -s "$src" "$dest" && echo "linked $dest -> $src"
}

hook() { # hook ACTION [EVENT]: add, migrate or remove our entry; EVENT is UserPromptSubmit (default) or Stop
  local event="${2:-UserPromptSubmit}" cmd="$HOOK_CMD" timeout=5
  [[ "$event" == Stop ]] && { cmd="$GATE_CMD"; timeout=10; }
  python3 - "$SETTINGS" "$cmd" "$1" "$event" "$timeout" <<'PY'
import json, shutil, sys, time, os
path, cmd, action, event, timeout = sys.argv[1:6]
OURS = {"UserPromptSubmit": ("skills/debrief-repeat/scripts/repeat_intent.py",
                             "skills/first-principles-audit/scripts/repeat_intent.py"),
        "Stop": ("skills/verify-done/scripts/done_gate.py",)}[event]
OLD = OURS[-1]

def skip(why):
    print(f"{path}: {why}; hook not changed", file=sys.stderr)
    sys.exit(0)

def ours(h):
    return isinstance(h, dict) and any(o in str(h.get("command", "")) for o in OURS)

exists = os.path.exists(path)
if action != "add" and not exists:
    sys.exit(0)
try:
    data = {}
    if exists:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
except (ValueError, OSError) as e:
    skip(f"not readable JSON ({e.__class__.__name__})")
if not isinstance(data, dict):
    skip("top level is not an object")
hooks = data.get("hooks")
hooks = {} if hooks is None else hooks
if not isinstance(hooks, dict):
    skip('"hooks" is not an object')
groups = hooks.get(event)
groups = [] if groups is None else groups
if not isinstance(groups, list) or not all(isinstance(g, dict) and isinstance(g.get("hooks", []), list) for g in groups):
    skip(f'"hooks.{event}" is not a list of hook groups')
if action == "migrate" and not any(ours(h) and OLD in str(h.get("command", "")) for g in groups for h in g.get("hooks", [])):
    sys.exit(0)
kept = []
for g in groups:
    rest = [h for h in g.get("hooks", []) if not ours(h)]
    if rest or not g.get("hooks"):
        kept.append(dict(g, hooks=rest) if "hooks" in g else g)
if action in ("add", "migrate"):
    kept.append({"hooks": [{"type": "command", "command": cmd, "timeout": int(timeout)}]})
if kept == groups:
    print(f"hook {action} {event}: no change to {path}")
    sys.exit(0)
hooks[event] = kept
data["hooks"] = hooks
if exists:
    shutil.copy2(path, f"{path}.bak-fp-audit-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}")
os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")
print(f"hook {action} {event}: {path}")
PY
}

case " $* " in
  *" --uninstall "*)
    for h in "${HOMES[@]}"; do
      for t in "${SKILLS[@]/#/$h/skills/}" "$h/agents/fp-auditor.md"; do
        if owned "$t"; then rm "$t"; echo "removed $t"
        elif [[ -L "$t" ]]; then echo "skip: $t links to $(readlink "$t"), not this clone" >&2; fi
      done
    done
    hook remove; hook remove Stop; exit 0 ;;
esac

for h in "${HOMES[@]}"; do
  mkdir -p "$h/skills" "$h/agents"
  for s in "${SKILLS[@]}"; do link "$REPO/skills/$s" "$h/skills/$s"; done
  link "$AGENT_SRC" "$h/agents/fp-auditor.md"
done
chmod +x "$REPO"/skills/*/scripts/*.py
if [[ " $* " == *" --hook "* ]]; then hook add
else hook migrate
fi
if [[ " $* " == *" --evidence-gate "* ]]; then hook add Stop; fi
echo "done: ${#SKILLS[@]} skills. Verify: python3 \"$REPO/skills/sprawl-gate/scripts/inventory.py\" --query \"audit prompt intent\""
