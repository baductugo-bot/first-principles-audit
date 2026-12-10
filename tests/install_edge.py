#!/usr/bin/env python3
"""Edge cases for install.sh, run against throwaway HOME dirs (never the real one).
Prints "ok|bad<TAB>name" per case; tests/run.sh turns that into PASS/FAIL."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
T = pathlib.Path(tempfile.mkdtemp())


def run(home, args, ccd=""):
    env = dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR=ccd)
    return subprocess.run(["bash", str(REPO / "install.sh"), *args], env=env, capture_output=True, text=True)


def report(name, cond):
    print(("ok" if cond else "bad") + "\t" + name)


report("install.sh syntax (bash -n)", subprocess.run(["bash", "-n", str(REPO / "install.sh")]).returncode == 0)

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
report("skill symlink installed", (c / "skills" / "first-principles-audit").is_symlink())
run(T / "h4", ["--uninstall"])
s = (c / "settings.json").read_text()
report("uninstall: fp entry gone, existing kept, symlink gone",
       s.count("repeat_intent") == 0 and s.count("keep-me") == 1 and not (c / "skills" / "first-principles-audit").exists())

c = T / "h5" / ".claude" / "skills" / "first-principles-audit"; c.mkdir(parents=True)
run(T / "h5", [])
report("real dir at target is not clobbered", c.is_dir() and not c.is_symlink())
sys.exit(0)
