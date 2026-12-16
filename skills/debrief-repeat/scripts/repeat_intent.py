#!/usr/bin/env python3
"""UserPromptSubmit hook: flag repeated or vague intent so Claude debriefs a repeat or asks before guessing.

Reads the hook JSON from stdin ({"prompt", "cwd", "session_id", ...}).
Prints a hookSpecificOutput.additionalContext notice only when it detects:
  - repeat: the prompt is similar (token Jaccard >= FP_AUDIT_SIM) to one
    sent in the same cwd within FP_AUDIT_WINDOW_H hours (defaults: SIM and WINDOW below),
    or it contains explicit repeat markers ("lại sai", "vẫn", "again", "still"...)
  - vague: a short prompt made of vague verbs ("làm cho đẹp", "fix it", "tối ưu")
  - named skill: the prompt names an installed skill (a hyphenated name anywhere; a one-word name next
    to "skill" or after "/"). The notice lists each with its SKILL.md path and tells the agent to decide
    from the owner's own words whether it is a call (run it, by reading SKILL.md if the Skill tool
    refuses) or a mention (pasted, quoted, negated, the subject of the work), and to say so in its first
    line. A near-miss name is never guessed: the agent asks, and an alias file ({"alias": "skill-name"},
    FP_AUDIT_SKILL_ALIASES or <config>/skill-aliases.json) maps spellings the owner has confirmed.
Otherwise it prints nothing. It never blocks the prompt and always exits 0.

Only the owner's own prompts are checked. Claude Code also sends its own turns through this hook
(background-task notifications, messages from other sessions, usage-limit continuations, compaction
summaries). Those are skipped and never stored: by their opening text, and, for kinds the text list
does not know, by the sender the transcript records for the newest user entry when its text equals
the prompt (origin.kind other than "human", isMeta, isCompactSummary). An owner prompt that itself
starts with one of those openings (a pasted notification) is skipped too.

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
    r"\b(learn(?: from)?|enhance|improve|borrow|inspired by)\b"
    r"|tham khảo|học (?:từ|theo)|cải thiện|nâng cấp",
    re.I,
)
DONE = re.compile(
    r"\b(so that|until|must|done when|acceptance|expected|replace|keep|port|only|without|instead of)\b"
    r"|sao cho|phải|thay thế|giữ nguyên|chỉ |thay vì",
    re.I,
)
TOKEN = re.compile(r"[^\W\d_][\w-]{1,}", re.U)
STOP = set("và của cho các được là có một này đó với trong để từ thì the a an to of in on for and or is it this that please hãy giúp mình tôi bạn".split())


# Named skills: the hook finds installed skill names in the prompt; the agent, which reads language far
# better than a pattern, decides from the owner's own words which names are calls.
CONFIG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
ALIASES = Path(os.environ.get("FP_AUDIT_SKILL_ALIASES") or CONFIG / "skill-aliases.json")
STRIP = re.compile(r"https?://\S+|(?<![\w~.-])[\w~.-]*/[\w.*-]+/\S*")  # URLs and paths are not names
CALL_V = r"use|using|run|apply|invoke|call|start|with|dùng|xài|sử dụng|chạy|áp dụng|gọi|bằng"
MAX_NAMES = 25


def _skill_dirs() -> dict[str, Path]:
    found: dict[str, Path] = {}
    for root in (CONFIG / "skills", Path.cwd() / ".claude" / "skills"):
        try:
            for d in root.iterdir():
                if (d / "SKILL.md").exists() and re.fullmatch(r"[a-z0-9][a-z0-9-]*", d.name):
                    found.setdefault(d.name, d / "SKILL.md")
        except OSError:
            continue
    return found


def _aliases(names) -> dict[str, str]:
    try:
        raw = json.loads(ALIASES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k.lower().strip(): v for k, v in raw.items()
            if isinstance(k, str) and isinstance(v, str) and v in names} if isinstance(raw, dict) else {}


def named_skills(prompt: str) -> list[str]:
    """Return notices listing the installed skills a prompt names, and near-miss names to ask about."""
    names = _skill_dirs()
    if not names:
        return []
    aliases = _aliases(names)
    text = STRIP.sub(lambda m: " " * len(m.group(0)), prompt)
    terms = []
    for n in sorted(names, key=len, reverse=True):
        hy = re.escape(n)
        sp = r"[-_ ]".join(re.escape(x) for x in n.split("-"))
        if "-" in n:  # a hyphenated name is a name anywhere; a plain word only next to "skill" or after "/"
            terms.append((re.compile(rf"(?<![\w-]){hy}(?![\w-])", re.I), n, False))
        terms.append((re.compile(rf"\bskills?\s+/?{sp}(?![\w-])|(?<![\w-])/?{sp}\s+skills?\b"
                                 rf"|(?<![\w/-])/{hy}(?![\w-])", re.I), n, False))
    for al, n in sorted(aliases.items(), key=lambda x: -len(x[0])):
        sp = r"[-_ ]".join(re.escape(x) for x in re.split(r"[-_ ]+", al))
        terms.append((re.compile(rf"(?<![\w-]){sp}(?![\w-])", re.I), n, True))
    spans, found = [], {}
    for rx, n, is_alias in terms:
        for h in rx.finditer(text):
            if any(h.start() < e and s < h.end() for s, e in spans):
                continue
            spans.append((h.start(), h.end()))
            g = h.group(0).strip()
            written = g if is_alias or g.lower().strip("/") != n else ""
            if n not in found or (found[n] and not written):
                found[n] = written
            break
        if len(found) >= MAX_NAMES:
            break
    blanked = text.lower()
    for s, e in spans:
        blanked = blanked[:s] + " " * (e - s) + blanked[e:]
    from difflib import SequenceMatcher
    near: dict[str, list[str]] = {}
    for h in re.finditer(r"(?<![\w-])([a-z0-9]+(?:-[a-z0-9]+){1,5})(?![\w-])", blanked):
        tok = h.group(1)
        if tok in names or tok in near or len(near) >= 5:
            continue
        skill_near = re.search(r"\bskills?\b", blanked[max(0, h.start() - 30):h.end() + 8])
        called = re.search(rf"\b(?:{CALL_V})\s+(?:the\s+)?$", blanked[max(0, h.start() - 20):h.start()])
        if not (skill_near or called):
            continue
        close = sorted(((SequenceMatcher(None, tok, n).ratio(), n) for n in names
                        if abs(len(n) - len(tok)) <= 3 or tok.startswith(n)), reverse=True)
        cands = [n for r, n in close[:3] if r >= 0.7]
        bar = 0.75 if skill_near or tok.count("-") >= 2 else 0.85
        if cands and (close[0][0] >= bar or tok.startswith(close[0][1])):
            near[tok] = cands
    home = str(Path.home())
    notes = []
    if found:
        listed = ", ".join(f"{n} ({str(names[n]).replace(home, '~', 1)}"
                           + (f", written \"{w}\")" if w else ")") for n, w in found.items())
        notes.append(
            f"NAMED-SKILL: the prompt names these installed skills: {listed}. Decide for each from the owner's "
            "own words. A call (use, run, apply it, \"can you use X?\", a condition such as \"if sub-agents are "
            "needed\") means run it: the Skill tool, or Read its SKILL.md if the Skill tool refuses (user-only); "
            "never swap in your own summary of it. Not a call: a name only inside pasted or quoted text, a "
            "negated or postponed one (\"not X\", \"don't use X yet\"), or the subject of the work (install, fix, "
            "rename, compare, explain it). A question about a skill: answer it, then ask whether to run it. "
            "Your first line names the skills you are running and those you are not.")
    if near:
        listed = "; ".join(f"\"{t}\" -> {' or '.join(c)}" for t, c in near.items())
        notes.append(
            f"NAMED-SKILL-UNKNOWN: no installed skill has these names: {listed}. Don't guess between close "
            "names. Ask one question naming the candidates, recommended first, and offer to save the answer as "
            f"an alias in {str(ALIASES).replace(home, '~', 1)} so it isn't asked again.")
    return notes


# Turns Claude Code writes itself, not the owner. Checked by text first, then by the transcript's record.
MACHINE_START = (
    "<task-notification>", "<agent-message", "Another Claude session sent a message:",
    "Your claude.ai usage limit has reset.", "This session is being continued from a previous conversation",
    "<artifact-content-authored-by-others/>",  # the harness opens a compaction summary with it; nobody types it
)
TAIL_BYTES = 512 * 1024


def machine_turn(prompt: str, data: dict) -> bool:
    """True when Claude Code, not the owner, wrote this prompt (same rule as done_gate.current_turn)."""
    if prompt.lstrip().startswith(MACHINE_START):
        return True
    path = data.get("transcript_path")
    if not isinstance(path, str) or not path:
        return False
    try:
        if not os.path.isfile(path):
            return False
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - TAIL_BYTES))
            tail = fh.read(TAIL_BYTES).decode("utf-8", errors="replace").splitlines()
    except OSError:
        return False
    for raw in reversed(tail):
        try:
            rec = json.loads(raw) if '"user"' in raw else None
        except ValueError:
            rec = None
        if not isinstance(rec, dict) or rec.get("type") != "user" or not isinstance(rec.get("message"), dict):
            continue
        body = rec["message"].get("content")
        if isinstance(body, list):
            if any(isinstance(part, dict) and part.get("type") == "tool_result" for part in body):
                continue  # a tool result, not a turn
            body = "\n".join(part.get("text", "") for part in body
                             if isinstance(part, dict) and part.get("type") == "text")
        if not isinstance(body, str) or body.strip() != prompt.strip():
            return False  # the newest turn is a different one: this prompt's entry isn't written yet
        origin = rec.get("origin") if isinstance(rec.get("origin"), dict) else {}
        sender = origin.get("kind")
        return bool(rec.get("isMeta") or rec.get("isCompactSummary")) or sender not in (None, "human")
    return False  # entry not written yet or not found: check it as the owner's prompt, as before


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
    if not prompt or prompt.startswith("/"):
        return 0
    try:
        if machine_turn(prompt, data):
            return 0
    except Exception:
        pass
    try:
        skill_notes = named_skills(prompt[:20000])
    except Exception:
        skill_notes = []
    if len(prompt) > 4000:
        return _emit(skill_notes)
    try:
        return _repeat_checks(prompt, data, skill_notes)
    except Exception:
        return _emit(skill_notes)


def _repeat_checks(prompt: str, data: dict, skill_notes: list[str]) -> int:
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
    return _emit(skill_notes + notes)


def _emit(notes: list[str]) -> int:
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
