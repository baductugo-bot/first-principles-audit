#!/usr/bin/env python3
"""UserPromptSubmit hook: flag repeated or vague intent so Claude runs first-principles-audit.

Reads the hook JSON from stdin ({"prompt", "cwd", "session_id", ...}).
Prints a hookSpecificOutput.additionalContext notice only when it detects:
  - repeat: the prompt is similar (token Jaccard >= FP_AUDIT_SIM, default 0.55) to one
    sent in the same cwd within FP_AUDIT_WINDOW_H hours (default 6),
    or it contains explicit repeat markers ("lại sai", "vẫn", "again", "still"...)
  - vague: a short prompt made of vague verbs ("làm cho đẹp", "fix it", "tối ưu")
Otherwise it prints nothing. It never blocks the prompt and always exits 0.

State: local JSONL per cwd under ~/.claude/state/fp-audit/ (last 30 prompts,
truncated to 400 chars). Nothing leaves the machine. Set FP_AUDIT_OFF=1 to disable.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

def _num(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


SIM = _num("FP_AUDIT_SIM", 0.55)
WINDOW = _num("FP_AUDIT_WINDOW_H", 6) * 3600
KEEP = 30
STATE = Path(os.environ.get("FP_AUDIT_STATE", Path.home() / ".claude" / "state" / "fp-audit"))

REPEAT_MARKERS = re.compile(
    r"(lại sai|vẫn sai|vẫn chưa|vẫn bị|vẫn không|lần nữa|làm lại|như (?:đã|tôi đã|mình đã) (?:nói|bảo|dặn)"
    r"|đã bảo|nhắc lại|lại bị|sao lại|\bagain\b|\bstill (?:not|broken|wrong|failing)\b|as i said|i already (?:said|told))",
    re.I,
)
VAGUE = re.compile(
    r"^(?:\s*(?:làm|sửa|fix|improve|tối ưu|optimi[sz]e|cải thiện|làm cho|clean ?up|refactor|đẹp hơn|"
    r"chuẩn hơn|tốt hơn|better|nicer|it|nó|cái này|this|đi|giúp|help|please|hãy|cho|mình|tôi|lại)\b[\s,.!?]*)+$",
    re.I,
)
TOKEN = re.compile(r"[^\W\d_][\w-]{1,}", re.U)
STOP = set("và của cho các được là có một này đó với trong để từ thì the a an to of in on for and or is it this that please hãy giúp mình tôi bạn".split())


def toks(s: str) -> set[str]:
    return {t.lower() for t in TOKEN.findall(s) if t.lower() not in STOP}


def main() -> int:
    if os.environ.get("FP_AUDIT_OFF") == "1":
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    prompt = (data.get("prompt") or "").strip()
    if not prompt or prompt.startswith("/") or len(prompt) > 4000:
        return 0
    cwd = data.get("cwd") or os.getcwd()
    now = time.time()

    STATE.mkdir(parents=True, exist_ok=True)
    f = STATE / (hashlib.sha1(cwd.encode()).hexdigest()[:12] + ".jsonl")
    history = []
    if f.exists():
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines()[-KEEP:]:
            try:
                history.append(json.loads(line))
            except Exception:
                pass

    cur = toks(prompt)
    best, best_prev = 0.0, None
    if len(cur) >= 4:
        for h in history:
            if now - h.get("t", 0) > WINDOW:
                continue
            prev = toks(h.get("p", ""))
            if not prev:
                continue
            s = len(cur & prev) / len(cur | prev)
            if s > best:
                best, best_prev = s, h.get("p", "")

    history.append({"t": now, "p": prompt[:400]})
    f.write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in history[-KEEP:]) + "\n", encoding="utf-8")

    notes = []
    if best >= SIM:
        notes.append(
            f"REPEAT-INTENT (similarity {best:.2f}) with an earlier prompt in this folder: "
            f"\"{best_prev[:160]}\". Run first-principles-audit M4: name what the earlier attempt missed "
            "and how you will verify with fresh evidence this time, before redoing the work."
        )
    elif REPEAT_MARKERS.search(prompt):
        notes.append(
            "REPEAT-MARKER: the user signals the same intent again or a fix that still fails. "
            "Run first-principles-audit M4 (and the two-strike stop if the same approach failed twice)."
        )
    if len(prompt.split()) <= 6 and VAGUE.match(prompt):
        notes.append(
            "VAGUE-INTENT: the prompt has no target or success condition. Run first-principles-audit M1: "
            "restate the goal in one sentence and ask at most one sharp question, or proceed on a stated assumption."
        )
    if notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": "[fp-audit] " + " ".join(notes)}},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
