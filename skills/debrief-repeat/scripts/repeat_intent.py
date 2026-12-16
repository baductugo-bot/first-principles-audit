#!/usr/bin/env python3
"""UserPromptSubmit hook: flag repeated or vague intent so Claude debriefs a repeat or asks before guessing.

Reads the hook JSON from stdin ({"prompt", "cwd", "session_id", ...}).
Prints a hookSpecificOutput.additionalContext notice only when it detects:
  - repeat: the prompt is similar (token Jaccard >= FP_AUDIT_SIM) to one
    sent in the same cwd within FP_AUDIT_WINDOW_H hours (defaults: SIM and WINDOW below),
    or it contains explicit repeat markers ("lại sai", "vẫn", "again", "still"...)
  - vague: a short prompt made of vague verbs ("làm cho đẹp", "fix it", "tối ưu")
Otherwise it prints nothing. It never blocks the prompt and always exits 0.

State: local JSONL per cwd under ~/.claude/state/fp-audit/ (the last KEEP prompts,
each cut short). The script itself sends nothing over the network, but a REPEAT-INTENT notice
quotes the start of the earlier prompt, and the agent passes the notice to its model with the
chat. Set FP_AUDIT_OFF=1 to disable.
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
# Open reading: a concrete target (URL or path) with an open-ended verb and no stated outcome.
# "learn from <repo> to enhance our X" can mean adopt it, port ideas, or only compare.
TARGET = re.compile(r"(https?://\S+|~/\S+|(?:^|\s)\.{0,2}/?[\w.-]+/[\w./-]+)")
OPEN_GOAL = re.compile(
    r"\b(learn(?: from)?|enhance|improve|adopt|apply|borrow|integrate|inspired by|based on|use this)\b"
    r"|tham khảo|học (?:từ|theo)|cải thiện|nâng cấp|áp dụng|dựa (?:theo|trên)",
    re.I,
)
DONE = re.compile(
    r"\b(so that|until|must|done when|acceptance|expected|replace|keep|port|only|without|instead of)\b"
    r"|sao cho|phải|thay thế|giữ nguyên|chỉ |thay vì",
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
                h = json.loads(line)
            except ValueError:
                continue
            if isinstance(h, dict) and isinstance(h.get("t"), (int, float)) and isinstance(h.get("p"), str):
                history.append(h)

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
            f"\"{best_prev[:160]}\". Run the debrief-repeat skill: name what the earlier attempt missed "
            "and how you will verify with fresh evidence this time, before redoing the work."
        )
    elif REPEAT_MARKERS.search(prompt):
        notes.append(
            "REPEAT-MARKER: the user signals the same intent again or a fix that still fails. "
            "Run the debrief-repeat skill (and the two-strike stop if the same approach failed twice)."
        )
    if len(prompt.split()) <= 6 and VAGUE.match(prompt):
        notes.append(
            "VAGUE-INTENT: the prompt has no target or success condition. If several files or readings fit, "
            "ask one question that names them before changing anything; if one small target fits, state "
            "the assumption and go ahead. The clarify-intent skill reviews the prompt in depth."
        )
    elif TARGET.search(prompt) and OPEN_GOAL.search(prompt) and not DONE.search(prompt):
        notes.append(
            "OPEN-READING: the prompt names a target but not the outcome. Before changing anything, name the "
            "2-3 readings that lead to different work (for example: adopt or switch to it; port chosen ideas "
            "into ours; only compare and report). If they diverge, ask one question that names them, "
            "recommended first, and say what each answer changes. If one reading clearly fits, state it in "
            "the first line and go ahead."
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
