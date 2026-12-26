#!/usr/bin/env python3
"""Edge cases for install.sh. Each case sets HOME and CLAUDE_CONFIG_DIR to a temp dir.
Output format: tests/_cases.py."""
import atexit
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
T = pathlib.Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, T, True)


def run(home, args, ccd=""):
    env = dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR=ccd)
    return subprocess.run(["bash", str(REPO / "install.sh"), *args], env=env, capture_output=True, text=True)


sys.path.insert(0, str(REPO / "tests"))
from _cases import emit as report  # noqa: E402


report("install.sh syntax (bash -n)", subprocess.run(["bash", "-n", str(REPO / "install.sh")]).returncode == 0)

# Both past mistakes: HOME moved to a temp folder while CLAUDE_CONFIG_DIR still named the real
# profile, once inherited and once built from the old $HOME on the same line.
for label, prof in (("inherited", T / "real-profile"), ("built from the old HOME", T / "real-home" / ".claude")):
    prof.mkdir(parents=True)
    r = run(T / f"tmp-home-{prof.parent.name}", [], ccd=str(prof))
    report(f"a moved HOME with CLAUDE_CONFIG_DIR outside it ({label}) exits 2 and leaves that profile alone",
           r.returncode == 2 and "CLAUDE_CONFIG_DIR" in r.stderr and not any(prof.iterdir()))
# The same mix with TMPDIR moved too, which the earlier temp-folder test missed.
prof = T / "real-profile-3"; prof.mkdir()
r = subprocess.run(["bash", str(REPO / "install.sh")], capture_output=True, text=True,
                   env=dict(os.environ, HOME=str(T / "x" / "home"), TMPDIR=str(T / "x" / "tmp"), CLAUDE_CONFIG_DIR=str(prof)))
report("a moved HOME and TMPDIR with CLAUDE_CONFIG_DIR outside HOME exits 2", r.returncode == 2 and not any(prof.iterdir()))
# A real setup: HOME is the account's home and the profile lives elsewhere (as with a profile manager).
acct, prof = T / "acct", T / "managed-profile"
fake_tmp = T / "fake-tmp"
r = subprocess.run(["bash", str(REPO / "install.sh")], capture_output=True, text=True,
                   env=dict(os.environ, HOME=str(acct), FP_AUDIT_ACCOUNT_HOME=str(acct), FP_AUDIT_TEMP_ROOTS=str(fake_tmp),
                            CLAUDE_CONFIG_DIR=str(prof)))
report("the account's own HOME with a profile outside it installs into that profile",
       r.returncode == 0 and (prof / "skills" / "verify-done").is_symlink())
# The other direction: only CLAUDE_CONFIG_DIR moved to a temp folder, HOME still the real home.
acct2 = T / "acct2"
r = subprocess.run(["bash", str(REPO / "install.sh")], capture_output=True, text=True,
                   env=dict(os.environ, HOME=str(acct2), FP_AUDIT_ACCOUNT_HOME=str(acct2), FP_AUDIT_TEMP_ROOTS=str(fake_tmp),
                            CLAUDE_CONFIG_DIR=str(fake_tmp / "prof")))
report("a temp CLAUDE_CONFIG_DIR with the real HOME exits 2 and writes nothing to that HOME",
       r.returncode == 2 and not (acct2 / ".claude").exists())

r = run(T / "h1", ["--uninstall"])
report("uninstall on empty home exits 0", r.returncode == 0)

c = T / "h2" / ".claude"; c.mkdir(parents=True); (c / "settings.json").write_text("{bad")
r = run(T / "h2", ["--hook"])
report("malformed settings: exit 0, file untouched", r.returncode == 0 and (c / "settings.json").read_text() == "{bad")

r = run(T / "h3", ["--hook"], ccd=str(T / "h3" / "profile"))
report("missing config dir is created", r.returncode == 0 and (T / "h3" / "profile" / "settings.json").exists())

c = T / "h4" / ".claude"; c.mkdir(parents=True)
(c / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "keep-me"}]}]}}))
run(T / "h4", ["--hook"]); run(T / "h4", ["--hook"])
s = (c / "settings.json").read_text()
report("hook twice: existing hook kept, one fp entry", s.count("keep-me") == 1 and s.count("repeat_intent") == 1)
report("hook writes a backup", any("bak-fp-audit" in f for f in os.listdir(c)))
names = sorted(d.name for d in (REPO / "skills").iterdir() if (d / "SKILL.md").is_file())
report("every skill symlinked", all((c / "skills" / n).is_symlink() for n in names) and len(names) > 1)
cmd = json.loads(s)["hooks"]["UserPromptSubmit"][-1]["hooks"][0]["command"]
hook_file = pathlib.Path(cmd.split("\"")[1])
report("hook command points at an installed script", hook_file.is_file())
run(T / "h4", ["--uninstall"])
s = (c / "settings.json").read_text()
report("uninstall: fp entry gone, existing kept, symlink gone",
       s.count("repeat_intent") == 0 and s.count("keep-me") == 1 and not any((c / "skills" / n).exists() for n in names))

c = T / "h6" / ".claude"; c.mkdir(parents=True)
(c / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
    "command": "python3 ~/.claude/skills/first-principles-audit/scripts/repeat_intent.py"}]}]}}))
r = run(T / "h6", [])
s = (c / "settings.json").read_text()
report("plain install moves a hook left at the old path", "debrief-repeat/scripts" in s and "first-principles-audit/scripts" not in s)
cmd = json.loads(s)["hooks"]["UserPromptSubmit"][-1]["hooks"][0]["command"]
h = subprocess.run(cmd, shell=True, input='{"prompt":"x"}', capture_output=True, text=True, env=dict(os.environ, HOME=str(T / "h6")))
report("migrated hook command runs and exits 0", h.returncode == 0)

c = T / "h5" / ".claude" / "skills" / "first-principles-audit"; c.mkdir(parents=True)
run(T / "h5", [])
report("real dir at target is not clobbered", c.is_dir() and not c.is_symlink() and not any(c.iterdir()))

c = T / "h7" / ".claude" / "skills"; c.mkdir(parents=True)
foreign = T / "h7" / "other" / "verify-done"; foreign.mkdir(parents=True)
(c / "verify-done").symlink_to(foreign)
run(T / "h7", [])
report("install keeps a symlink that points outside this clone", os.readlink(c / "verify-done") == str(foreign))
run(T / "h7", ["--uninstall"])
report("uninstall keeps a symlink that points outside this clone", (c / "verify-done").is_symlink())

for i, shape in enumerate(['[]', '{"hooks": null}', '{"hooks": []}', '{"hooks": {"UserPromptSubmit": {}}}',
                           '{"hooks": {"UserPromptSubmit": ["x"]}}']):
    c = T / f"s{i}" / ".claude"; c.mkdir(parents=True); (c / "settings.json").write_text(shape)
    r = run(T / f"s{i}", ["--hook"])
    ok = r.returncode == 0 and "Traceback" not in r.stderr
    ok = ok and ((c / "settings.json").read_text() == shape or shape == '{"hooks": null}')
    report(f"odd settings shape {shape}: exit 0, no traceback", ok)

c = T / "h8" / ".claude"; c.mkdir(parents=True)
(c / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
    {"type": "command", "command": "keep-sibling"},
    {"type": "command", "command": "python3 ~/.claude/skills/debrief-repeat/scripts/repeat_intent.py"}]}]}}))
run(T / "h8", ["--hook"])
baks = [f for f in os.listdir(c) if "bak-fp-audit" in f]
run(T / "h8", ["--hook"])
report("second --hook changes nothing and makes no new backup", [f for f in os.listdir(c) if "bak-fp-audit" in f] == baks)
run(T / "h8", ["--uninstall"])
s = (c / "settings.json").read_text()
report("uninstall keeps a user hook that shares a group with ours", "keep-sibling" in s and "repeat_intent" not in s)

c = T / "h9" / ".claude"; c.mkdir(parents=True)
(c / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "keep-stop"}]}]}}))
run(T / "h9", ["--hook", "--evidence-gate"]); run(T / "h9", ["--evidence-gate"])
d = json.loads((c / "settings.json").read_text())
stop = [h["command"] for g in d["hooks"]["Stop"] for h in g["hooks"]]
report("--evidence-gate twice: one Stop entry, existing Stop hook kept",
       stop.count("keep-stop") == 1 and sum("done_gate.py" in s for s in stop) == 1)
report("--hook --evidence-gate adds both hooks", any("repeat_intent" in h["command"] for g in d["hooks"]["UserPromptSubmit"] for h in g["hooks"]))
gate = pathlib.Path([s for s in stop if "done_gate.py" in s][0].split("\"")[1])
h = subprocess.run([sys.executable, "-I", str(gate)], input="{}", capture_output=True, text=True)
report("done-gate hook command points at an installed script that exits 0", gate.is_file() and h.returncode == 0)
# The hook command fails open: with the gate script gone it prints nothing and exits 0, so no stop is blocked.
cmd = [s for s in stop if "done_gate.py" in s][0]
h = subprocess.run(["sh", "-c", cmd], input="{}", capture_output=True, text=True)
report("done-gate hook command exits 0 with no output on an empty hook input", h.returncode == 0 and h.stdout == "")
gone = cmd.replace(str(gate), str(T / "moved" / "done_gate.py"))
h = subprocess.run(["sh", "-c", gone], input="{}", capture_output=True, text=True)
report("done-gate hook command fails open when the gate script is missing", gone != cmd and h.returncode == 0 and h.stdout == "")
# An entry written by an older install.sh (bare python3 command) is replaced, not duplicated.
d = json.loads((c / "settings.json").read_text())
d["hooks"]["Stop"] = [g for g in d["hooks"]["Stop"] if not any("done_gate.py" in h["command"] for h in g["hooks"])]
d["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": f'python3 "{gate}"', "timeout": 10}]})
(c / "settings.json").write_text(json.dumps(d))
run(T / "h9", ["--evidence-gate"])
stop2 = [h["command"] for g in json.loads((c / "settings.json").read_text())["hooks"]["Stop"] for h in g["hooks"]]
report("--evidence-gate replaces an older bare-python3 gate entry with the fail-open one",
       sum("done_gate.py" in s for s in stop2) == 1 and any("|| true" in s for s in stop2) and "keep-stop" in stop2)
run(T / "h9", ["--uninstall"])
s = (c / "settings.json").read_text()
report("uninstall removes the done-gate entry and keeps other Stop hooks", "keep-stop" in s and "done_gate" not in s)
run(T / "h9", ["--evidence-gate"]); run(T / "h9", ["--evidence-gate", "--uninstall"])
s = (c / "settings.json").read_text()
report("--uninstall works in any position", "done_gate" not in s and not (c / "skills" / "verify-done").exists())

# A second writer: Claude Code and other tools write settings.json too. It edits the file at the Nth time our program
# touches it, for every N. The only moment that may lose an edit is the replacement itself.
site = T / "site"; site.mkdir()
(site / "sitecustomize.py").write_text(r'''import json, os, sys
_n, _busy = [0], []
def _hook(event, args):
    if _busy or event not in ("open", "os.chmod", "tempfile.mkstemp", "shutil.copyfile"):
        return
    target = os.environ["SECOND_WRITER"]
    where = str(args[0]) if args else ""
    if event == "open" and os.path.basename(where) != "settings.json" or os.path.dirname(target) not in os.path.realpath(where):
        return
    _n[0] += 1
    if _n[0] == int(os.environ["SECOND_WRITER_AT"]):
        _busy.append(1)
        if os.environ.get("SECOND_WRITER_LINK"):  # move it to a dotfiles folder and leave a link with the same text
            os.rename(target, target + ".dots")
            os.symlink(target + ".dots", target)
        else:
            with open(target) as f:
                value = json.load(f)
            value["outside"] = _n[0]
            with open(target, "w") as f:
                json.dump(value, f)
        with open(target + ".fired", "w") as f:
            f.write(event)
        _busy.clear()
sys.addaudithook(_hook)
''')
KEEP = {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "keep-me"}]}]}, "model": "m"}
for label, args, wanted in (("--hook", ["--hook"], 1), ("--uninstall", ["--uninstall"], 0)):
    lost, fired = [], 0
    for at in range(1, 13):
        home = T / f"race{label}{at}"; c = home / ".claude"; c.mkdir(parents=True); f = c / "settings.json"
        f.write_text(json.dumps(KEEP))
        if not wanted:
            run(home, ["--hook"])
        env = dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR="", PYTHONPATH=str(site), SECOND_WRITER=os.path.realpath(f),
                   SECOND_WRITER_AT=str(at))
        r = subprocess.run(["bash", str(REPO / "install.sh"), *args], env=env, capture_output=True, text=True)
        if not (c / "settings.json.fired").exists():
            break
        fired += 1
        s = f.read_text()
        if r.returncode or json.loads(s).get("outside") != at or s.count("repeat_intent") != wanted or s.count("keep-me") != 1:
            lost.append(at)
    report(f"{label}: an edit by somebody else at any of {fired} moments survives" + (f" (lost at {lost})" if lost else ""), fired >= 3 and not lost)
lost, fired = [], 0
for at in range(1, 13):
    home = T / f"race-link{at}"; c = home / ".claude"; c.mkdir(parents=True); f = c / "settings.json"
    f.write_text(json.dumps(KEEP))
    env = dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR="", PYTHONPATH=str(site), SECOND_WRITER_LINK="1", SECOND_WRITER_AT=str(at),
               SECOND_WRITER=str(c.resolve() / "settings.json"))
    subprocess.run(["bash", str(REPO / "install.sh"), "--hook"], env=env, capture_output=True)
    if not (c / "settings.json.fired").exists():
        break
    fired += 1
    if not f.is_symlink() or "repeat_intent" not in f.read_text():
        lost.append(at)
report(f"--hook: a link made by somebody else at any of {fired} moments stays a link" + (f" (lost at {lost})" if lost else ""), fired >= 3 and not lost)
c = T / "h13" / ".claude"; c.mkdir(parents=True); (c / "settings.json").write_text(json.dumps(KEEP))
run(T / "h13", ["--hook"]); os.chmod(c / "settings.json", 0o444)
r = run(T / "h13", ["--uninstall"])
report("--uninstall on a read-only settings.json does not report success", r.returncode != 0 and "Traceback" not in r.stderr and "still in it" in r.stderr)
c = T / "h14" / ".claude"; c.mkdir(parents=True); (c / "settings.json").write_text(json.dumps(KEEP)); os.chmod(c / "settings.json", 0o444)
r = run(T / "h14", ["--hook"])
report("--hook on a read-only settings.json does not report success", r.returncode != 0 and "Traceback" not in r.stderr and "not changed" in r.stderr)
c = T / "h12" / ".claude"; c.mkdir(parents=True); (T / "h12" / "dots.json").write_text('{"model": "m"}')
(c / "settings.json").symlink_to(T / "h12" / "dots.json"); os.chmod(T / "h12" / "dots.json", 0o640)
run(T / "h12", ["--hook"])
report("--hook writes through a linked settings.json and keeps its mode", (c / "settings.json").is_symlink()
       and "repeat_intent" in (T / "h12" / "dots.json").read_text() and (T / "h12" / "dots.json").stat().st_mode & 0o777 == 0o640)
report("no temp file is left behind", not [p for p in T.glob("*/.claude/.settings-*")])
sys.exit(0)
