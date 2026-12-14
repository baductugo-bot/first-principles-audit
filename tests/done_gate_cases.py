#!/usr/bin/env python3
"""Offline cases for skills/verify-done/scripts/done_gate.py: the worktree mark and the Stop hook,
fed hand-built transcripts and a throwaway git repo. Output format: tests/_cases.py."""
import atexit
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
from _cases import emit as report  # noqa: E402

GATE = REPO / "skills/verify-done/scripts/done_gate.py"
T = pathlib.Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, T, ignore_errors=True)
W = T / "work"
W.mkdir()
ENV = {k: v for k, v in os.environ.items() if k != "FP_AUDIT_OFF"}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)


def sh(*args, cwd=W):
    return subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True, check=True).stdout


def mark(root=W):
    return subprocess.run([sys.executable, "-I", str(GATE), "mark", "--root", str(root)],
                          env=ENV, capture_output=True, text=True).stdout.strip()


def hook(entries, extra=None, env=None):
    tp = T / "t.jsonl"
    tp.write_text("\n".join(json.dumps(e) for e in entries) + "\n")
    payload = {"transcript_path": str(tp), "stop_hook_active": False, **(extra or {})}
    r = subprocess.run([sys.executable, "-I", str(GATE)], input=json.dumps(payload), env={**ENV, **(env or {})},
                       capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def say(text):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def call(i, name, inp):
    return {"type": "assistant", "message": {"role": "assistant",
            "content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}


def result(i, out, err=False):
    return {"type": "user", "message": {"role": "user",
            "content": [{"type": "tool_result", "tool_use_id": i, "content": out, "is_error": err}]}}


GOOD = """Checked it.

AUDIT · verify-done · login fix
Goal: users can log in again
Verdict: GAPS
Gaps:
  - [V5] low — `grep -n TODO src/login.py` printed 1 line → remove the TODO
Assumptions: the staging data matches production — are you sure?
Next: 1) remove the TODO"""

sh("git", "init", "-q")
(W / "a.txt").write_text("one\n")
sh("git", "add", "a.txt")
sh("git", "commit", "-qm", "init")

m1 = mark()
report("mark prints a sha256 fingerprint of the worktree", m1.startswith("DONE-GATE-MARK: sha256=") and len(m1.split()[1]) == 71)
report("mark is stable when nothing changes", mark() == m1)
(W / "new.txt").write_text("x\n")
m2 = mark()
report("an untracked file changes the mark", m2 != m1)
(W / "a.txt").write_text("two\n")
report("an edit to a tracked file changes the mark", mark() != m2)
outside = T / "plain"
outside.mkdir()
report("outside git the mark says none and exits 0", mark(outside).startswith("DONE-GATE-MARK: none"))

cmd = f"python3 {GATE} mark --root {W}"
fresh = mark()
rc, out = hook([user("fix login"), call("b1", "Bash", {"command": cmd}), result("b1", fresh), say("Done, verified.")])
report("D2 silent when nothing changed after the mark", rc == 0 and out == "")
(W / "a.txt").write_text("three\n")
rc, out = hook([user("fix login"), call("b1", "Bash", {"command": cmd}), result("b1", fresh), say("Done, verified.")])
report("D2 blocks when files changed after the mark", rc == 0 and json.loads(out or "{}").get("decision") == "block" and "D2" in out)
rc, out = hook([user("fix login"), call("b1", "Bash", {"command": cmd}), result("b1", fresh), say("Done.")],
               {"stop_hook_active": True})
report("never blocks twice: stop_hook_active lets the stop through", out == "")
rc, out = hook([user("fix login"), call("b1", "Bash", {"command": "echo hi"}), result("b1", fresh), say("Done.")])
report("D2 ignores a mark printed by any other command", out == "")
rc, out = hook([user("fix login"), call("b1", "Bash", {"command": cmd}), result("b1", fresh, err=True), say("Done.")])
report("D2 ignores a mark from a call that errored", out == "")
rc, out = hook([user("fix login"), say(fresh), say("Done.")])
report("D2 ignores a mark the model typed itself", out == "")
rc, out = hook([user("fix login"), call("b1", "Bash", {"command": cmd}), result("b1", fresh), user("now something else"),
                say("Sure.")])
report("D2 looks only at the current turn", out == "")
rc, out = hook([user("fix login"), call("b1", "Bash", {"command": cmd}), result("b1", fresh), say("Should I re-run it?")])
report("a reply that ends in a question is never blocked", out == "")

load = call("s1", "Skill", {"skill": "first-principles-audit:verify-done"})
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), say("Looks done to me.")])
report("D3 blocks when verify-done ran and the reply has no audit block", "D3" in out and "C1" in out)
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), say(GOOD)])
report("D3 silent when the reply ends with a valid audit block", out == "")
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), say(GOOD.replace("Verdict: GAPS", "Verdict: MAYBE"))])
report("D3 names the contract rule that failed", "D3" in out and "C3" in out)
read = call("r1", "Read", {"file_path": "/x/skills/verify-done/SKILL.md"})
rc, out = hook([user("edit the skill"), read, result("r1", "..."), say("Edited.")])
report("D3 ignores a Read of verify-done/SKILL.md (editing it is not running it)", out == "")
rc, out = hook([user("<command-name>/verify-done</command-name>"), say("Fine.")])
report("D3 counts the /verify-done command as loading it", "D3" in out)
rc, out = hook([user("hello"), say("Hi.")])
report("silent when verify-done did not run and nothing was marked", out == "")
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), say("Looks done.")], {"last_assistant_message": GOOD})
report("prefers last_assistant_message from the hook input", out == "")
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), say("Looks done.")], env={"FP_AUDIT_OFF": "1"})
report("FP_AUDIT_OFF=1 turns the gate off", out == "")

r = subprocess.run([sys.executable, "-I", str(GATE)], input="not json", env=ENV, capture_output=True, text=True)
report("bad input fails open: exit 0, no output", r.returncode == 0 and r.stdout == "")
r = subprocess.run([sys.executable, "-I", str(GATE)], input=json.dumps({"transcript_path": str(T / "missing.jsonl")}),
                   env=ENV, capture_output=True, text=True)
report("a missing transcript fails open", r.returncode == 0 and r.stdout == "")

sys.path.insert(0, str(GATE.parent))
import done_gate  # noqa: E402

done_gate.TAIL = 4096
big = T / "big.jsonl"
pad = [json.dumps(user("old prompt " + "x" * 200)) for _ in range(100)]
turn_lines = [json.dumps(e) for e in (user("is it done?"), load, result("s1", "loaded"), say("Looks done."))]
big.write_text("\n".join(pad + turn_lines) + "\n")
report("a transcript longer than the tail still gates its last turn",
       "D3" in (done_gate.decide({"transcript_path": str(big), "stop_hook_active": False}) or ""))
big.write_text("\n".join([json.dumps(user("start"))] + [json.dumps(say("y" * 200)) for _ in range(100)]) + "\n")
report("a turn longer than the tail is skipped (fail open)",
       done_gate.decide({"transcript_path": str(big), "stop_hook_active": False}) is None)

sh("git", "add", "-A")
fresh = mark()
sh("git", "commit", "-qm", "work")
rc, out = hook([user("ship it"), call("b1", "Bash", {"command": cmd}), result("b1", fresh), say("Committed.")])
report("D2 silent when the only change after the mark is a commit", out == "")
(W / "a.txt").write_text("four\n")
rc, out = hook([user("x"), call("b1", "Bash", {"command": f"echo '{fresh}'; python3 {GATE} mark --root {W}"}),
                result("b1", fresh), say("Done.")])
report("D2 ignores a mark from a compound command (echo could forge it)", out == "")
spaced = T / "dir with space"
spaced.mkdir()
sh("git", "init", "-q", cwd=spaced)
qcmd = f'python3 "{GATE}" mark --root "{spaced}"'
q = subprocess.run(qcmd, shell=True, env=ENV, capture_output=True, text=True).stdout.strip()
(spaced / "f.txt").write_text("x\n")
rc, out = hook([user("x"), call("b1", "Bash", {"command": qcmd}), result("b1", q), say("Done.")])
report("D2 accepts a quoted mark command and root with spaces", "D2" in out)
side = dict(call("b1", "Bash", {"command": cmd}), isSidechain=True)
side_r = dict(result("b1", fresh), isSidechain=True)
rc, out = hook([user("x"), side, side_r, say("Done.")])
report("D2 ignores a mark taken inside a subagent", out == "")
meta = dict(user("skill body text"), isMeta=True)
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), meta, say("Looks done.")])
report("an isMeta user entry does not start a new turn", "D3" in out)
summary = dict(user("summary of the earlier part"), isCompactSummary=True)
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), summary, say("Looks done.")])
report("a compact summary does not start a new turn", "D3" in out)
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), say("Running one more check."),
                call("b2", "Bash", {"command": "ls"})])
report("D3 skips when the transcript does not end on a finished reply", out == "")
rc, out = hook([user("x"), call("b1", "Bash", {"command": f"python3\n{GATE} mark --root {W}"}), result("b1", fresh),
                say("Done.")])
report("D2 ignores a mark command split over lines", out == "")
note = user("<task-notification>agent finished</task-notification>")
rc, out = hook([user("is it done?"), load, result("s1", "loaded"), note, say("Looks done.")])
report("a task notification does not start a new turn", "D3" in out)
