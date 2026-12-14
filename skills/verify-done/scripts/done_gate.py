#!/usr/bin/env python3
"""Done gate: make two verify-done rules machine-checked instead of prose.

  D1 mark    `done_gate.py mark [--root DIR]` prints one line,
             "DONE-GATE-MARK: sha256=<hex> root=<dir>", a fingerprint of the worktree content:
             every tracked or untracked, not ignored path and its bytes (files over BIG bytes by
             size and mtime). HEAD is left out, so a commit after the check is not a change.
             Run it right after the last check, as its own command.
  D2 stale   As a Stop hook: if the current turn ran `mark` and the worktree no longer has that
             fingerprint, files changed after the check, so the "done" rests on stale evidence.
  D3 block   As a Stop hook: if the current turn loaded verify-done, its last reply must end with
             an audit block that passes contract_check.py.

The hook trusts only tool output, never the model's prose: a mark counts only when it appears in
the result of a Bash call whose whole command is `python3 <path>/done_gate.py mark [--root DIR]` and that did not
error. It cannot tell whether a check ran before the mark; verify-done's procedure owns that. It blocks at most once per stop
(Claude Code sets stop_hook_active on the retry, and the hook then lets the stop through), skips a
reply that ends in a question to the user, and fails open: any error prints nothing and exits 0.
It reads the transcript Claude Code names and runs `git ls-files` in the marked folder without
optional locks; it writes nothing and sends nothing. Set FP_AUDIT_OFF=1 to disable.

Usage: done_gate.py mark [--root DIR]      (exit 0; prints "DONE-GATE-MARK: none ..." outside git)
       done_gate.py < hook-input.json      (Stop hook; prints {"decision": "block", ...} or nothing)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contract_check import check as contract_check  # noqa: E402

MARK = re.compile(r"^DONE-GATE-MARK: sha256=([0-9a-f]{64}) root=(.+)$", re.M)
SKILL = "verify-done"
MARK_CMD = re.compile(r"""^[ \t]*python3?[ \t]+(?:-I[ \t]+)?(?:"[^"`$\n]*done_gate\.py"|'[^'\n]*done_gate\.py'|[^\s;&|<>`$"']*done_gate\.py)[ \t]+mark(?:[ \t]+--root[ \t]+(?:"[^"`$\n]*"|'[^'\n]*'|[^\s;&|<>`$"']+))?[ \t]*$""")
TAIL = 16 * 1024 * 1024  # the current turn sits at the end; long sessions grow past 50 MB


BIG = 2 * 1024 * 1024
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")


def git(root: str, *args: str) -> bytes:
    return subprocess.run(["git", "-C", root, *args], capture_output=True, check=True, timeout=8, env=ENV).stdout


def fingerprint(root: str) -> tuple[str, str] | None:
    """(sha256, toplevel) of the worktree content, or None outside a git worktree."""
    try:
        top = git(root, "rev-parse", "--show-toplevel").decode().strip()
    except (subprocess.SubprocessError, OSError):
        return None
    h = hashlib.sha256()
    paths = sorted(set(p for p in git(top, "ls-files", "-co", "--exclude-standard", "-z").split(b"\0") if p))
    for rel in paths:
        full = os.path.join(top.encode(), rel)
        h.update(b"\0P\0" + rel + b"\0")
        try:
            st = os.lstat(full)
            if not os.path.isfile(full) or os.path.islink(full):
                h.update(b"L" + os.readlink(full) if os.path.islink(full) else b"<not a file>")
            elif st.st_size > BIG:
                h.update(f"<big {st.st_size} {st.st_mtime_ns}>".encode())
            else:
                with open(full, "rb") as f:
                    h.update(f.read())
        except OSError:
            h.update(b"<missing>")
    return h.hexdigest(), top


def mark(argv: list[str]) -> int:
    root = argv[argv.index("--root") + 1] if "--root" in argv[:-1] else os.getcwd()
    fp = fingerprint(root)
    if fp is None:
        print(f"DONE-GATE-MARK: none (not a git worktree: {root})")
    else:
        print(f"DONE-GATE-MARK: sha256={fp[0]} root={fp[1]}")
    return 0


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return ""


def current_turn(path: str) -> list[dict]:
    """Main-thread entries since the last real user prompt (tool results are not prompts).
    Reads only the last TAIL bytes; a turn longer than that is skipped (fail open)."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(max(0, size - TAIL))
        data = f.read().decode("utf-8", errors="replace")
    lines = data.splitlines()
    if size > TAIL:
        lines = lines[1:]  # the first line is cut mid-entry
    entries = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and not e.get("isSidechain") and isinstance(e.get("message"), dict):
            entries.append(e)
    start = None
    for i, e in enumerate(entries):
        content = e["message"].get("content")
        is_tool_result = isinstance(content, list) and any(
            isinstance(c, dict) and c.get("type") == "tool_result" for c in content)
        injected = _text(content).lstrip().startswith("<task-notification>")  # harness event, not a prompt
        if (e.get("type") == "user" and not is_tool_result and not injected
                and not e.get("isMeta") and not e.get("isCompactSummary")):
            start = i
    if start is None:
        return entries if size <= TAIL else []
    return entries[start:]


def skill_loaded(turn: list[dict]) -> bool:
    for e in turn:
        content = e["message"].get("content")
        if e.get("type") == "user" and re.search(r"<command-name>/?(?:[\w-]+:)?" + SKILL + r"</command-name>", _text(content)):
            return True
        for c in content if isinstance(content, list) else []:
            if not (isinstance(c, dict) and c.get("type") == "tool_use"):
                continue
            inp = c.get("input") or {}
            if c.get("name") == "Skill" and str(inp.get("skill", "")).split(":")[-1] == SKILL:
                return True
    return False


def last_mark(turn: list[dict]) -> tuple[str, str] | None:
    calls = {}
    found = None
    for e in turn:
        content = e["message"].get("content")
        for c in content if isinstance(content, list) else []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use" and c.get("name") == "Bash":
                cmd = str((c.get("input") or {}).get("command", ""))
                if MARK_CMD.match(cmd):
                    calls[c.get("id")] = True
            elif c.get("type") == "tool_result" and calls.get(c.get("tool_use_id")) and not c.get("is_error"):
                m = None
                for m in MARK.finditer(_text(c.get("content"))):
                    pass
                if m:
                    found = (m.group(1), m.group(2).strip())
    return found


def final_reply(turn: list[dict], hook_input: dict) -> str | None:
    """The reply the stop ends on, or None when it cannot be known for sure."""
    if isinstance(hook_input.get("last_assistant_message"), str):
        return hook_input["last_assistant_message"]
    if not turn or turn[-1].get("type") != "assistant":
        return None
    content = turn[-1]["message"].get("content")
    if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_use" for c in content):
        return None
    return _text(content) or None


def decide(hook_input: dict) -> str | None:
    """The block reason, or None to let the stop through."""
    if hook_input.get("stop_hook_active") or os.environ.get("FP_AUDIT_OFF") == "1":
        return None
    path = hook_input.get("transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    turn = current_turn(path)
    reply = final_reply(turn, hook_input)
    if reply is not None and reply.rstrip().endswith("?"):
        return None
    reasons = []
    m = last_mark(turn)
    if m:
        now = fingerprint(m[1])
        if now is not None and now[0] != m[0]:
            reasons.append(f"D2: files in {m[1]} changed after the last `done_gate.py mark` in this turn, so the "
                           "check before it no longer covers the final state. Re-run the check on the current files "
                           "and mark again, or report the last change as unverified.")
    if reply is not None and skill_loaded(turn):
        start = reply.rfind("AUDIT ·")
        block = reply[start:] if start >= 0 else ""
        errs, _ = contract_check(block) if block else ([{"rule": "C1", "msg": "no 'AUDIT · <skill> · <target>' block"}], {})
        if errs:
            listed = "; ".join(f"{e['rule']} {e['msg']}" for e in errs[:5])
            reasons.append("D3: verify-done ran in this turn but the reply does not end with a valid audit block "
                           f"(references/output-contract.md): {listed}. End the reply with the block.")
    return " ".join(reasons) or None


def main() -> int:
    if sys.argv[1:2] == ["mark"]:
        return mark(sys.argv[2:])
    try:
        reason = decide(json.loads(sys.stdin.read() or "{}"))
    except Exception:  # fail open: a broken gate must never trap the session
        return 0
    if reason:
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
