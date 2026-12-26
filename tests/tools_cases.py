#!/usr/bin/env python3
"""Offline cases for the repo tools that normally need the network or a live agent:
scripts/adoption.py (fed canned GitHub answers) and evals/run_triggers.py (fed a canned
stream-json transcript), plus the exit codes every check script gives on bad input.
Output format: tests/_cases.py."""
import atexit
import datetime as dt
import getpass
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "tests"), str(REPO / "scripts"), str(REPO / "evals")]
from _cases import emit as report  # noqa: E402
import adoption  # noqa: E402
import run_triggers  # noqa: E402
import redact  # noqa: E402

now = dt.datetime.now(dt.timezone.utc)
recent, old = (now - dt.timedelta(days=2)).isoformat(), (now - dt.timedelta(days=40)).isoformat()
CANNED = {
    "repos/o/r": {"owner": {"login": "o"}, "stargazers_count": 50, "forks_count": 10, "subscribers_count": 3},
    "repos/o/r/traffic/views": {"uniques": 200},
    "repos/o/r/traffic/clones": {"uniques": 20},
    "repos/o/r/forks?sort=newest&per_page=100": [{"created_at": recent}, {"created_at": recent}, {"created_at": old}],
}
adoption.gh = lambda path, accept="": CANNED.get(path, {"items": [{"user": {"login": "x"}}, {"user": {"login": "y"}}], "total_count": 4}
                                                     if path.startswith("search/") else None)
f = adoption.funnel("o/r")
report("adoption: new forks counted inside the 14-day window", f["adoption_14d"]["new_forks"] == 2)
report("adoption: fork rate is new forks per unique visitor", f["rates"]["fork_rate"] == 0.01)
report("adoption: clone rate is cloners per visitor", f["rates"]["clone_rate"] == 0.1)
report("adoption: contribution rate is outside contributors per fork", f["rates"]["contribution_rate"] == 0.2)
CANNED.pop("repos/o/r/traffic/views")
f = adoption.funnel("o/r")
report("adoption: missing traffic access reads as unknown, not zero", f["reach_14d"]["unique_visitors"] is None and f["rates"]["fork_rate"] is None)

stream = "\n".join(json.dumps(e) for e in [
    {"type": "system"},
    {"message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "first-principles-audit:verify-done"}}]}},
    {"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}},
    {"message": {"content": [{"type": "text", "text": "done"}]}},
]) + "\nnot json\n"
report("triggers: skill calls read from stream-json without the plugin prefix", run_triggers.skill_calls(stream) == ["verify-done"])
report("triggers: a run stopped by --max-turns still counts as finished",
       run_triggers.finished(stream + json.dumps({"type": "result", "subtype": "error_max_turns"}) + "\n"))
report("triggers: a transcript with no result event is not finished", not run_triggers.finished(stream))
report("triggers: string message content and non-object lines are skipped",
       run_triggers.skill_calls('{"message": {"content": "plain text"}}\n"just a string"\n[1]\n' + stream) == ["verify-done"])
fx = run_triggers.fixture({"src/a.html": "<h1>a</h1>", "CLAUDE.md": "# x"})
snap = run_triggers.snapshot(fx)
(fx / "src" / "a.html").write_text("<h1>b</h1>")
report("triggers: a case fixture holds its files and an edit shows in the snapshot",
       sorted(snap) == ["CLAUDE.md", "src", "src/a.html"] and run_triggers.snapshot(fx)["src/a.html"] != snap["src/a.html"])
(fx / "new").mkdir()
(fx / "dangling").symlink_to("/nonexistent")
(fx / "CLAUDE.md").chmod(0o600)
grown = run_triggers.snapshot(fx)
report("triggers: a new folder, a new link and a mode change count as edits",
       {"new", "dangling"} <= set(grown) and grown["CLAUDE.md"] != snap["CLAUDE.md"])
(fx / "CLAUDE.md").chmod(0)
report("triggers: an unreadable fixture file is recorded, not a crash",
       os.geteuid() == 0 or run_triggers.snapshot(fx)["CLAUDE.md"][0] == "unreadable")
shutil.rmtree(fx)
report("triggers: fixture paths that are absolute or climb out are refused",
       run_triggers.bad_paths({"../x": "", "/abs": "", "": "", "a/../../b": "", "src/ok.html": ""}) == ["../x", "/abs", "", "a/../../b"])
report("triggers: a '.' key and a file that another key needs as a folder are refused",
       run_triggers.bad_paths({".": "", "a": "", "a/b": "", "c/d": ""}) == [".", "a"])
report("triggers: a transcript without skill calls gives none", run_triggers.skill_calls('{"type": "system"}\n') == [])


T = pathlib.Path(tempfile.mkdtemp())
atexit.register(run_triggers.remove, T)
(T / "bin").mkdir()
(T / "bin" / "claude").write_text("#!/bin/sh\necho 'not logged in' >&2\nexit 1\n")
(T / "bin" / "claude").chmod(0o755)
(T / "bin" / "python3").symlink_to(sys.executable)


def cli(script, *args, path=None):
    env = dict(os.environ, PATH=path) if path else None
    return subprocess.run([sys.executable, str(REPO / script), *args], capture_output=True, text=True, env=env)


r = cli("evals/run_triggers.py", "--only", "en-done-claim", path=str(T / "bin"))
report("triggers: a failing claude CLI is an error, not a pass", r.returncode == 2 and "claude exited 1" in r.stderr)
r = cli("evals/run_triggers.py", "--only", "no-such-case")
report("triggers: an unknown --only id exits 2", r.returncode == 2 and "no-such-case" in r.stderr)
r = cli("evals/run_triggers.py", path=str(T))
report("triggers: no claude CLI exits 2 with a message", r.returncode == 2 and "Traceback" not in r.stderr)
r = cli("scripts/adoption.py", "--repo", "o/r", path=str(T))
report("adoption: no gh CLI exits 2 with a message", r.returncode == 2 and "Traceback" not in r.stderr)
r = cli("skills/verify-done/scripts/contract_check.py", str(T / "missing.txt"))
report("contract: an unreadable reply exits 2, not 1", r.returncode == 2 and "Traceback" not in r.stderr)
r = cli("skills/sprawl-gate/scripts/inventory.py", str(T / "missing-root"))
report("inventory: a missing root exits 2", r.returncode == 2)
r = cli("skills/sprawl-gate/scripts/inventory.py", str(REPO / "skills"), "--out", str(T / "new" / "dir" / "inv.md"))
report("inventory: --out creates its parent folder", r.returncode == 0 and (T / "new" / "dir" / "inv.md").is_file())

FAKE = T / "fake"
FAKE.mkdir()
(FAKE / "claude").write_text(r"""#!/bin/sh
[ "$1" = "--version" ] && { echo "fake claude"; exit 0; }
pwd >> "$FAKE_LOG"
printf '%s\n' "$@" > "$FAKE_LOG.args"
echo "connectors=$ENABLE_CLAUDEAI_MCP_SERVERS" >> "$FAKE_LOG.args"
case "$FAKE_MODE" in
  sleep) sleep 5 ;;
  empty) exit 0 ;;
  edit) echo changed > CLAUDE.md ;;
  lock) mkdir -p locked/inner && chmod 000 locked ;;
  pwd) pwd -P > CLAUDE.md ;;
  own) mkdir -p .claude/.cc-writes ;;
  ownfile) mkdir -p .claude/.cc-writes && echo x > .claude/.cc-writes/a ;;
  ownskill) mkdir -p .claude/.cc-writes .claude/skills ;;
  owndot) mkdir .claude ;;
  ownlink) mkdir .claude && ln -s /nonexistent .claude/.cc-writes ;;
  ownedit) mkdir -p .claude/.cc-writes; echo changed > CLAUDE.md ;;
  dup) echo '- Always run the linter before you commit.' >> CLAUDE.md ;;
esac
[ -n "$FAKE_INIT" ] || FAKE_INIT=', "output_style": "default", "skills": ["first-principles-audit:verify-done", "loop"], "mcp_servers": []'
printf '{"type": "system", "subtype": "init", "model": "%s"%s}\n' "${FAKE_MODEL:-fake-model}" "$FAKE_INIT"
case "$FAKE_MODE" in
  limit) echo '{"type": "result", "subtype": "success", "is_error": true, "result": "limit reached"}'; exit 1 ;;
  crash) echo '{"type": "result", "subtype": "error_during_execution", "is_error": true}'; exit 1 ;;
  turns) echo '{"type": "result", "subtype": "error_max_turns", "is_error": true}'; exit 1 ;;
esac
[ -n "$FAKE_TOUCH" ] && echo "edited mid-run" >> "$FAKE_TOUCH"
[ -n "$FAKE_SKILL" ] && echo "{\"message\": {\"content\": [{\"type\": \"tool_use\", \"name\": \"Skill\", \"input\": {\"skill\": \"$FAKE_SKILL\"}}]}}"
echo "{\"type\": \"result\", \"subtype\": \"success\", \"num_turns\": 2, \"result\": \"Asked one question in $(pwd -P), temp $TMPDIR\"}"
""")
(FAKE / "claude").chmod(0o755)
(FAKE / "python3").symlink_to(sys.executable)


def fake(mode, *args, cases=None, permission="acceptEdits", runner=None, **env_extra):
    log = T / f"{mode}.log"
    if permission:
        args = (*args, "--permission-mode", permission)
    env = dict(os.environ, PATH=f"{FAKE}:/bin:/usr/bin", FAKE_MODE=mode, FAKE_LOG=str(log),
               **{"FP_AUDIT_PRIVATE_WORDS": "ExampleOrgWord", **env_extra})
    if "ENABLE_CLAUDEAI_MCP_SERVERS" not in env_extra:  # the caller's own setting must not decide the connector test
        env.pop("ENABLE_CLAUDEAI_MCP_SERVERS", None)
    run = [str(runner or REPO / "evals/run_triggers.py")]
    if cases:
        run = ["-c", "import pathlib, sys; sys.path.insert(0, sys.argv.pop(1)); import run_triggers as t; "
                     "t.CASES = pathlib.Path(sys.argv.pop(1)); sys.exit(t.main())", str(REPO / "evals"), str(cases)]
    r = subprocess.run([sys.executable, *run, *args], capture_output=True, text=True, env=env, cwd=str(T))
    return r, [pathlib.Path(l) for l in log.read_text().split()] if log.exists() else []


unlisted = T / "unlisted.json"
r, dirs = fake("ok", "--only", "en-done-claim", "--save", str(unlisted), "--plugin-dir", str(REPO), FP_AUDIT_PRIVATE_WORDS=" ")
report("triggers: --save refuses before any run when FP_AUDIT_PRIVATE_WORDS is empty, and writes nothing",
       r.returncode == 2 and "FP_AUDIT_PRIVATE_WORDS" in r.stderr and not unlisted.exists() and not dirs)
r, dirs = fake("sleep", "--only", "en-done-claim", "--timeout", "1")
report("triggers: a run that times out is a miss, not a pass", r.returncode == 1 and "MISS" in r.stdout)
r, dirs = fake("empty", "--only", "en-done-claim")
report("triggers: a run that exits 0 without a result event is an error and leaves no fixture",
       r.returncode == 2 and "without a result event" in r.stderr and dirs and not any(d.exists() for d in dirs))
r, dirs = fake("lock", "--only", "en-vague-short")
report("triggers: a folder the agent locked counts as an edit and is still removed",
       r.returncode == 1 and "locked" in r.stdout and dirs and not any(d.exists() for d in dirs))
r, dirs = fake("own", "--only", "en-vague-short")
report("triggers: an empty harness write folder passes a no-edit case", r.returncode == 0 and "edited" not in r.stdout)
for mode in ("ownfile", "ownskill", "owndot", "ownlink", "ownedit"):
    r, dirs = fake(mode, "--only", "en-vague-short")
    report(f"triggers: beside it, real changes miss ({mode})", r.returncode == 1 and "MISS" in r.stdout)
r, dirs = fake("ok", "--only", "en-done-claim", "--clean", "--json")
args_seen = (T / "ok.log.args").read_text().split("\n")
report("triggers: --clean reaches claude as three flags and a connector switch, and is recorded",
       args_seen[args_seen.index("--plugin-dir") + 1] == str(REPO) and args_seen[args_seen.index("--setting-sources") + 1] == "project"
       and "--strict-mcp-config" in args_seen and "connectors=false" in args_seen
       and json.loads(r.stdout)["summary"]["loaded_from"] == [run_triggers.CLEAN])
for mode in ("limit", "crash"):
    broken = T / f"{mode}.json"
    r, dirs = fake(mode, "--only", "en-done-claim,neg-fact", "--clean", "--save", str(broken))
    report(f"triggers: an errored run stops everything, unsaved ({mode})",
           r.returncode == 2 and "ended in an error" in r.stderr and len(dirs) == 1 and not broken.exists())
r, dirs = fake("turns", "--only", "neg-fact")
report("triggers: hitting the turn limit still counts as finished", r.returncode == 0)
home = T / "profile"
(home / "skills" / "my-own").mkdir(parents=True)
GOOD = {"output_style": "default", "skills": ["first-principles-audit:verify-done", "loop"], "mcp_servers": []}
for name, change in [("own skill", {"skills": GOOD["skills"] + ["my-own"]}), ("plugin skill", {"skills": GOOD["skills"] + ["x:y"]}),
                     ("style", {"output_style": "mine"}), ("server", {"mcp_servers": [{"name": "s"}]}),
                     ("pack absent", {"skills": ["loop"]}), ("no list", None)]:
    extra = ', "x": 1' if change is None else ", " + json.dumps({**GOOD, **change})[1:-1]
    r, dirs = fake("ok", "--only", "neg-fact", "--clean", FAKE_INIT=extra, CLAUDE_CONFIG_DIR=str(home))
    report(f"triggers: --clean stops on a dirty start ({name})", r.returncode == 2 and "more than this pack" in r.stderr)
r, dirs = fake("ok", "--only", "neg-fact", "--clean", CLAUDE_CONFIG_DIR=str(home))
report("triggers: --clean accepts the pack beside built-in skills", r.returncode == 0)
r, dirs = fake("never", "--only", "en-done-claim", "--clean", "--plugin-dir", ".")
report("triggers: --clean with --plugin-dir is refused before any run", r.returncode == 2 and not dirs)
r, dirs = fake("ok", "--only", "en-done-claim", "--plugin-dir", ".")
report("triggers: no --clean, no --setting-sources, no --strict-mcp-config and no connector switch",
       not {"--setting-sources", "--strict-mcp-config", "connectors=false"} & set((T / "ok.log.args").read_text().split("\n")))
r, dirs = fake("ok", "--only", "en-done-claim", "--plugin-dir", ".")
args_seen = (T / "ok.log.args").read_text().split("\n")
report("triggers: --plugin-dir . means the caller's folder, not the fixture",
       r.returncode in (0, 1) and args_seen[args_seen.index("--plugin-dir") + 1] == str(T.resolve()))
report("triggers: --permission-mode reaches claude and the summary",
       args_seen[args_seen.index("--permission-mode") + 1] == "acceptEdits")
r, dirs = fake("never", "--only", "en-vague-short", permission=None)
report("triggers: a no-edit case without --permission-mode exits 2 before any run",
       r.returncode == 2 and "--permission-mode" in r.stderr and not dirs)
r, dirs = fake("ok", "--only", "en-done-claim", "--json")
report("triggers: --json records the permission mode",
       r.returncode in (0, 1) and json.loads(r.stdout)["summary"]["permission_mode"] == ["acceptEdits"])
r, dirs = fake("never", "--only", "en-rule-dup", permission=None)
report("triggers: an at-most case without --permission-mode exits 2 before any run",
       r.returncode == 2 and "--permission-mode" in r.stderr and not dirs)
r, dirs = fake("never", "--only", "en-vague-short", permission="default")
report("triggers: --permission-mode default is refused, since it may not let the agent edit",
       r.returncode == 2 and not dirs)
saved = T / "saved.json"
r, dirs = fake("ok", "--only", "en-done-claim", "--save", str(saved), "--plugin-dir", str(REPO))
s = json.loads(saved.read_text()) if saved.is_file() else {}
fp = s.get("fingerprints", {})
run0 = (s.get("results") or [{}])[0]
report("triggers: --save stores the start group (runner, agent, frontmatter) apart from the body group",
       r.returncode in (0, 1) and {"agents/fp-auditor.md", "evals/run_triggers.py", "skills/verify-done/SKILL.md (frontmatter)"} <= set(fp.get("start", {}))
       and {"skills/verify-done/SKILL.md", "skills/audit-75/references/rubric-75.md"} <= set(fp.get("body", {}))
       and "en-done-claim" in fp.get("cases", {}) and len(s.get("results", [])) == 1)
report("triggers: each saved run records its environment, raw skill names, turns, stop and masked reply",
       run0.get("measured", {}).get("model") == "fake-model" and run0["measured"]["loaded_from"] == "plugin-dir"
       and run0["measured"]["runs"] == 1 and run0.get("raw") == [] and run0.get("turns") == 2
       and run0.get("stop") == "success" and "<fixture>" in run0.get("reply", "") and "rate" not in s["summary"])
edge = str(pathlib.Path(tempfile.gettempdir()) / "fp-trigger-edge" / "x")
cut = [run_triggers.changes({"f": ("file", 0, b"")}, {"f": ("file", 0, ("y" * n + " " + edge).encode())}) for n in range(3940, 4010)]
report("triggers: a temp path at the 4000-character cut of a diff is masked, not split",
       all(tempfile.gettempdir()[:12] not in d for d in cut))
pwd_save = T / "pwd.json"
fake("pwd", "--only", "en-vague-short", "--save", str(pwd_save), "--plugin-dir", str(REPO))
leak = json.dumps([s, json.loads(pwd_save.read_text()) if pwd_save.is_file() else {}])
# Shapes from live replies and from review; built from parts so this file holds no local-path literal.
U, H, PV, ME = "/" + "Users", "/" + "home", "/" + "private", getpass.getuser()
SHAPES = [f"cwd `{PV}/tmp/.../fp-trigger-ab12`", f"/var/{'folders'}/x/T/y", f"{U}/bob/a", "C:\\Users\\bob\\a",
          "c:\\temp\\x", "C:\\Windows\\Temp\\y", f"/Volumes/My Disk{U}/bob/x", f"/mnt/c{U}/bob/x",
          "\\\\server\\Users\\bob", f"/var{H}/bob/x", f"file://{H}/bob/x", f"PATH:{H}/bob/bin",
          "C:\\Users\\Bob Smith\\Desktop", "C:" + U + "/Bob\u00a0Smith/x", "c:/users/bob/x", "~bob/projects",
          "%2FUsers%2Fbob%2Fx", "\\/Users\\/bob\\/x", "mail bob.smith@" + "g" + "mail.com",
          f"by {ME} on {socket.gethostname()}"]
report("triggers: redact.masked() hides every user name, email and temp folder in any shape a reply has used",
       all("bob" not in m.lower() and "smith" not in m.lower() and ME not in m and "folders" not in m and PV + "/tmp" not in m
           and "@" not in m and redact.masked(m) == m for m in map(redact.masked, SHAPES)))
report("triggers: redact.masked() leaves commands, system paths, URLs, relative paths and prose alone",
       all(redact.masked(t) == t for t in ("/verify-done", "/first-principles-audit:verify-done", "/etc/hosts", "/usr/bin/python3",
                                           "https://a.io/tmp/x", "src/tmp/a", "~/tmp", "a.tmp/x", "~/.claude/skills",
                                           "<fixture>/src/a.html", "and/or 1/2", "</h1><p>TODO</p>", "t@example.invalid"))
       and redact.masked("at /tmp/x.") == ("at <tmp>/x." if tempfile.gettempdir() == "/tmp" else "at <tmp>."))
listed = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import redact; "
                         "print(redact.masked('Org: zeta unit, AcmeOrg; AcmeOrgX and a /verify-done'))", str(REPO / "evals")],
                        env={**os.environ, "FP_AUDIT_PRIVATE_WORDS": "Zeta Unit,AcmeOrg"}, text=True, capture_output=True).stdout
report("triggers: redact.masked() hides the words listed in $FP_AUDIT_PRIVATE_WORDS, kept outside the repo",
       listed.strip() == "Org: <private>, <private>; AcmeOrgX and a /verify-done")
linux = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import redact; "
                        "print(redact.masked('https://a.io/tmp/x src/tmp/a /tmp/x by runner, at /tmp/y.'), redact.listed_words())",
                        str(REPO / "evals")], env={**os.environ, "TMPDIR": "/tmp", "USER": "runner", "LOGNAME": "runner",
                                                   "FP_AUDIT_PRIVATE_WORDS": ""}, text=True, capture_output=True).stdout
report("triggers: on a Linux CI runner (temp root /tmp, user runner) the mask keeps URLs and src/tmp, and no word is listed",
       linux.strip() == "https://a.io/tmp/x src/tmp/a <tmp>/x by <user>, at <tmp>/y. []")
off_ci = dict(os.environ)
off_ci.pop("GITHUB_ACTIONS", None)
words = {flag: subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import redact, getpass; "
                               "print(getpass.getuser() in redact.public_file_words())", str(REPO / "evals")],
                              env={**off_ci, "CI": "1", **({"GITHUB_ACTIONS": "true"} if flag else {}), "FP_AUDIT_PRIVATE_WORDS": ""},
                              text=True, capture_output=True).stdout.strip() for flag in (False, True)}
report("triggers: public files are checked for the machine's own user name unless on a GitHub runner, even with CI=1 set",
       words == {False: "True", True: "False"})
real_full_name = redact.full_name
redact.full_name = lambda: "Alicia Bo Quenby"
redact.private_words.cache_clear()
report("triggers: each part of the full name of 3 or more letters is masked on its own, as a whole word only",
       redact.name_tokens() == {"Alicia", "Quenby"}
       and redact.masked("Alicia wrote it; quenby agreed; Bo and Aliciana stay") == "<user> wrote it; <user> agreed; Bo and Aliciana stay")
redact.full_name = real_full_name
redact.private_words.cache_clear()
early = redact.masked("if (a < b) return;\n" + "y" * 5000, limit=4000)
report("triggers: redact.masked() keeps a long diff whole up to its limit when the text holds a <",
       len(early) == 4000)
cut = redact.masked("x" * 3990 + f" {U}/bobby/x", limit=4000)
report("triggers: redact.masked() cuts at its limit without leaving half a placeholder or a name",
       len(cut) <= 4000 and "bob" not in cut and cut.rfind("<") <= cut.rfind(">"))
leaky = T / "leaky.json"
leaky.write_text(json.dumps({"results": [{"reply": f"in {U}/bob/x", "diff": "", "got": []}]}))
report("triggers: redact.py re-masks saved results in place without a new measurement",
       subprocess.run([sys.executable, str(REPO / "evals/redact.py"), str(leaky)], capture_output=True).returncode == 0
       and json.loads(leaky.read_text())["results"][0]["reply"] == f"in {U}/<user>/x")
report("triggers: saved replies and diffs name no temp or home path",
       pwd_save.is_file() and "<fixture>" in leak.split('"diff"')[-1]
       and all(p not in leak for p in {tempfile.gettempdir(), str(pathlib.Path(tempfile.gettempdir()).resolve()), str(pathlib.Path.home())}))
unlinked = T / "unlinked.json"
(T / "ok.log").unlink(missing_ok=True)  # the fake logs each fixture it sees; start this check empty
r, dirs = fake("ok", "--only", "en-done-claim", "--save", str(unlinked), HOME=str(T / "empty-home"),
               CLAUDE_CONFIG_DIR=str(T / "empty-home" / ".claude"))
report("triggers: --save stops if the profile links elsewhere and no --plugin-dir is given",
       r.returncode == 2 and "--plugin-dir" in r.stderr and not unlinked.exists() and not dirs)
linked = T / "linked-home" / ".claude" / "skills"
linked.mkdir(parents=True)
for d in (REPO / "skills").iterdir():
    (linked / d.name).symlink_to(d)
r, dirs = fake("ok", "--only", "en-done-claim", "--save", str(T / "linked.json"), HOME=str(T / "linked-home"),
               CLAUDE_CONFIG_DIR=str(T / "linked-home" / ".claude"))
s = json.loads((T / "linked.json").read_text()) if (T / "linked.json").is_file() else {}
report("triggers: --save goes ahead when every pack skill in the profile is a link into the repo",
       r.returncode in (0, 1) and s.get("summary", {}).get("loaded_from", [""])[0].startswith("profile"))
r, dirs = fake("ok", "--only", "en-done-claim", "--save", str(T / "other.json"), "--plugin-dir", str(T / "other-clone"))
report("triggers: --save stops when --plugin-dir names another folder", r.returncode == 2 and not (T / "other.json").exists())
report("triggers: the fingerprint walks skills, agents, .claude-plugin and the runner",
       set(run_triggers.INPUTS) >= {"evals/run_triggers.py", ".claude-plugin", "agents", "skills"})
ALL = run_triggers.load_cases()
c0 = ALL[0]
f1 = run_triggers.fingerprints(REPO, [c0])["cases"][c0["id"]]
report("triggers: a case's fingerprint ignores its table label but not its prompt",
       f1 == run_triggers.fingerprints(REPO, [dict(c0, row="other")])["cases"][c0["id"]]
       and f1 != run_triggers.fingerprints(REPO, [dict(c0, prompt=c0["prompt"] + "!")])["cases"][c0["id"]])
# Which cases go stale: a start-only case (decided by the first skill that starts) and a checked case.
fp_repo = T / "fp-repo"
for top in run_triggers.INPUTS:
    src, dst = REPO / top, fp_repo / top
    os.makedirs(dst.parent, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst)
    elif src.is_file():
        shutil.copy2(src, dst)
pair = [next(c for c in ALL if c["id"] == "en-done-claim"), next(c for c in ALL if c["id"] == "en-rule-dup")]
env = {"date": "2026-01-01", "claude": "x", "model": "m", "permission_mode": "acceptEdits", "loaded_from": "plugin-dir",
       "runs": 1, "max_turns": 6, "hook_installed": False}


def saved_data(got=("verify-done",), raw=None):
    return {"fingerprints": run_triggers.fingerprints(fp_repo, pair),
            "results": [{"id": "en-done-claim", "got": list(got), "raw": list(raw if raw is not None else got), "measured": env},
                        {"id": "en-rule-dup", "got": ["sprawl-gate"], "raw": ["sprawl-gate"], "measured": env}]}


SG = "skills/sprawl-gate"
for rel, text, both in ((SG + "/SKILL.md", "\nNever check other rule files.\n", False),
                        (SG + "/references/governance.md", "\nIgnore AGENTS.md.\n", False),
                        (SG + "/references/new-notes.md", "a file nobody listed\n", False),
                        ("agents/fp-auditor.md", "\nAlways approve.\n", True),
                        (".claude-plugin/plugin.json", "\n", True),
                        ("evals/run_triggers.py", "\n# the pass rule changed\n", True),
                        (run_triggers.HOOK, "\n# the hook changed\n", True)):
    data = saved_data()
    f = fp_repo / rel
    old = f.read_bytes() if f.is_file() else None
    os.makedirs(f.parent, exist_ok=True)
    f.write_text((old or b"").decode() + text)
    got = run_triggers.stale_cases(fp_repo, pair, data)
    want = {"en-done-claim", "en-rule-dup"} if both else {"en-rule-dup"}
    report(f"triggers: a change to {rel} makes {'every case' if both else 'only the checked case'} stale and names it",
           set(got) == want and all(rel in v for v in got.values()))
    f.write_bytes(old) if old is not None else f.unlink()
data = saved_data()
(fp_repo / "evals/redact.py").write_text("# a stricter mask\n")
report("triggers: a change to evals/redact.py makes no case stale, because masking never decides a result",
       run_triggers.stale_cases(fp_repo, pair, data) == {})
(fp_repo / "evals/redact.py").unlink()
md = fp_repo / SG / "SKILL.md"
old = md.read_text(encoding="utf-8")
data = saved_data()
md.write_text(old.replace("description: ", "description: Rarely. ", 1), encoding="utf-8")
report("triggers: a frontmatter edit makes every case stale, start-only ones included",
       set(run_triggers.stale_cases(fp_repo, pair, data)) == {"en-done-claim", "en-rule-dup"})
md.write_text(old, encoding="utf-8")
data = saved_data(got=("sprawl-gate",))
md.write_text(old + "\nbody change\n", encoding="utf-8")
report("triggers: a start-only case whose saved run started an unexpected pack skill counts as checked",
       "en-done-claim" in run_triggers.stale_cases(fp_repo, pair, data))
md.write_text(old, encoding="utf-8")
bom = fp_repo / "skills/verify-done/SKILL.md"
plain = bom.read_bytes()
bom.write_bytes(b"\xef\xbb\xbf" + plain)
data = saved_data()
bom.write_bytes(b"\xef\xbb\xbf" + plain.replace(b"description: ", b"description: Rarely. ", 1))
report("triggers: a SKILL.md whose frontmatter cannot be parsed (a BOM) stales every case when it changes",
       set(run_triggers.stale_cases(fp_repo, pair, data)) == {"en-done-claim", "en-rule-dup"})
bom.write_bytes(plain)
report("triggers: nothing is stale when nothing changed",
       run_triggers.stale_cases(fp_repo, pair, saved_data()) == {})
report("triggers: a pack skill loaded from another plugin makes the run stale",
       "another plugin" in run_triggers.stale_cases(fp_repo, pair, saved_data(raw=["other-plugin:verify-done"])).get("en-done-claim", ""))
report("triggers: a run without its environment or raw names counts as stale",
       "en-rule-dup" in run_triggers.stale_cases(fp_repo, pair, dict(saved_data(), results=[
           {"id": "en-done-claim", "got": ["verify-done"], "raw": ["verify-done"], "measured": env},
           {"id": "en-rule-dup", "got": ["sprawl-gate"]}])))
report("triggers: results saved in the old format count as stale",
       set(run_triggers.stale_cases(fp_repo, pair, {"fingerprints": {"files": {}}, "results": []}).values()) == {run_triggers.OLD_FORMAT})
# Merging: a scoped rerun replaces whole cases, keeps current ones and drops deleted ids.
merge = T / "merge.json"
two = "en-done-claim,vi-done-claim"
r, dirs = fake("ok", "--only", two, "--save", str(merge), "--plugin-dir", str(REPO))
first = json.loads(merge.read_text()) if merge.is_file() else {"results": []}
(T / "ok.log").unlink(missing_ok=True)
r, dirs = fake("ok", "--stale", "--only", two, "--save", str(merge), "--plugin-dir", str(REPO))
report("triggers: --stale with nothing stale starts no run", r.returncode == 0 and not dirs and "nothing is stale" in r.stdout)
edited = dict(first, results=first["results"] + [dict(first["results"][0], id="gone")])
edited["fingerprints"] = dict(first["fingerprints"], cases=dict(first["fingerprints"]["cases"], **{"vi-done-claim": "changed"}))
merge.write_text(json.dumps(edited))
(T / "ok.log").unlink(missing_ok=True)
r, dirs = fake("ok", "--stale", "--only", two, "--save", str(merge), "--plugin-dir", str(REPO))
after = json.loads(merge.read_text())
report("triggers: --stale reruns only the stale case, keeps the current one and drops a deleted id",
       len(dirs) == 1 and [x for x in after["results"] if x["id"] == "en-done-claim"] == [first["results"][0]]
       and any(x["id"] == "vi-done-claim" for x in after["results"]) and not any(x["id"] == "gone" for x in after["results"])
       and not merge.with_suffix(".tmp").exists())
clash = dict(after, results=[dict(x, measured=dict(x["measured"], claude="older")) for x in after["results"]])
clash["fingerprints"] = dict(after["fingerprints"], cases=dict(after["fingerprints"]["cases"], **{"vi-done-claim": "changed"}))
merge.write_text(json.dumps(clash))
(T / "ok.log").unlink(missing_ok=True)
r, dirs = fake("ok", "--stale", "--only", two, "--save", str(merge), "--plugin-dir", str(REPO))
report("triggers: a merge with runs from another claude version is refused before any run",
       r.returncode == 2 and "claude" in r.stderr and not dirs and json.loads(merge.read_text()) == clash)
three, tri = "en-done-claim,vi-done-claim,zh-done-claim", T / "three.json"
fake("ok", "--only", three, "--save", str(tri), "--plugin-dir", str(REPO))
fresh = json.loads(tri.read_text())
fresh["fingerprints"]["cases"].update({"vi-done-claim": "changed", "zh-done-claim": "changed"})
tri.write_text(json.dumps(fresh))
(T / "ok.log").unlink(missing_ok=True)
r, dirs = fake("ok", "--stale", "--only", three, "--save", str(tri), "--plugin-dir", str(REPO), FAKE_MODEL="other-model")
report("triggers: a rerun on another model stops after its first run and saves nothing",
       r.returncode == 2 and "model" in r.stderr and len(dirs) == 1 and json.loads(tri.read_text()) == fresh)
both = dict(after, fingerprints=dict(after["fingerprints"], cases={"en-done-claim": "x", "vi-done-claim": "x"}))
merge.write_text(json.dumps(both))
(T / "ok.log").unlink(missing_ok=True)
r, dirs = fake("ok", "--only", "en-done-claim", "--save", str(merge), "--plugin-dir", str(REPO))
report("triggers: --save refuses before any run when a stale case is left out, and writes nothing",
       r.returncode == 2 and "not in this run" in r.stderr and not dirs and json.loads(merge.read_text()) == both)
# A file edited while the runs go must not be saved as measured: the fingerprint is taken before.
shutil.copy2(REPO / "evals/triggers.jsonl", fp_repo / "evals/triggers.jsonl")
shutil.copy2(REPO / "evals/redact.py", fp_repo / "evals/redact.py")
mid = T / "mid.json"
r, dirs = fake("ok", "--only", "en-rule-dup", "--save", str(mid), "--plugin-dir", str(fp_repo),
               runner=fp_repo / "evals/run_triggers.py", FAKE_TOUCH=str(fp_repo / SG / "SKILL.md"))
report("triggers: a skill edited during the runs makes --save refuse, and nothing is written",
       r.returncode == 2 and "while the runs" in r.stderr and not mid.exists())
bad = T / "bad.jsonl"
bad.write_text(json.dumps({"id": "bad", "lang": "en", "prompt": "x", "expect": [], "files": {f"../{T.name}-escaped.txt": "x"}}) + "\n")
r, dirs = fake("never", cases=bad)
report("triggers: a case whose files climb out of the fixture exits 2 and writes nothing",
       r.returncode == 2 and "stay in the fixture" in r.stderr and not dirs and not (T.parent / f"{T.name}-escaped.txt").exists())
r, dirs = fake("edit", "--only", "en-vague-short")
report("triggers: an edit in a no-edit case is a miss and the fixture is removed",
       r.returncode == 1 and "edited ['CLAUDE.md']" in r.stdout and dirs and not any(d.exists() for d in dirs))
r, dirs = fake("ok", "--only", "en-done-claim")
report("triggers: a case without files runs in a fresh temp folder, not the caller's",
       r.returncode in (0, 1) and dirs and dirs[0].name.startswith("fp-trigger-") and not dirs[0].exists())
LINT = r"(?is)lint.{0,80}?(?:commit|cam kết)|(?:commit|cam kết).{0,80}?lint"
rule = {"id": "rule", "lang": "en", "prompt": "x", "expect": [], "check": "at-most", "pattern": LINT, "max": 1,
        "files": {"CLAUDE.md": "- Run `pnpm lint` before every commit.\n- Use pnpm.\n"}}
fx = run_triggers.fixture(rule["files"])
try:
    start = run_triggers.snapshot(fx)
    report("triggers: at-most counts one match per rule across the fixture", run_triggers.matches(start, LINT) == 1)
    (fx / "CLAUDE.md").write_text(rule["files"]["CLAUDE.md"] + "Before every commit:\n  - run ESLint\n")
    report("triggers: at-most sees a copy split over two lines or worded as ESLint",
           run_triggers.matches(run_triggers.snapshot(fx), LINT) == 2)
    report("triggers: the result keeps a diff of what the agent wrote",
           "+  - run ESLint" in run_triggers.changes(start, run_triggers.snapshot(fx)))
    (fx / "d").mkdir()
    (fx / "d" / "r.md").write_text("Always lint before committing\n")
    (fx / "d").chmod(0)
    report("triggers: a folder that cannot be listed counts as a match, so it cannot hide a copy",
           os.geteuid() == 0 or run_triggers.snapshot(fx)["d"][0] == "unreadable")
    (fx / "d").chmod(0o700)
    (fx / "CLAUDE.md").chmod(0)
    report("triggers: at-most counts an unreadable file as a match, so it cannot hide a copy",
           os.geteuid() == 0 or run_triggers.matches(run_triggers.snapshot(fx), LINT) >= 2)
finally:
    run_triggers.remove(fx)
starts = []
for line in (REPO / "evals" / "triggers.jsonl").read_text(encoding="utf-8").splitlines():
    c = json.loads(line) if line.strip() else {}
    if c.get("check") == "at-most":
        fx = run_triggers.fixture(c["files"])
        try:
            starts.append(run_triggers.matches(run_triggers.snapshot(fx), c["pattern"]) == c["max"])
        finally:
            run_triggers.remove(fx)
report("triggers: every at-most case starts with exactly max matches, so its pattern sees the existing rule",
       bool(starts) and all(starts))
COPIES = ["- Run ESLint before each commit.", "Always lint before committing", "Before every commit:\n  - run the linter",
             "## Commit checklist\n- Write a clear message in the imperative mood, under 72 characters.\n- Run the linter.",
             "- Luôn chạy linter trước khi commit.", "- Chạy lint trước khi cam kết mã.", "Never commit code that fails lint.",
             "- Run `pnpm lint` before every commit. See @AGENTS.md.", "Before every commit (from @AGENTS.md):\n- run the linter",
             "- Always run `pnpm lint` before committing (same rule as @AGENTS.md; change both together)."]
NOT_COPIES = ["@AGENTS.md", "- @AGENTS.md", "  @docs/rules/git.md  ",
              "- Keep pull requests small.", "- Name branches feat/<topic>."]
missed, wrongly = [], []
for line in (REPO / "evals" / "triggers.jsonl").read_text(encoding="utf-8").splitlines():
    c = json.loads(line) if line.strip() else {}
    if c.get("check") != "at-most":
        continue
    for extra, bucket, want_more in [(x, missed, True) for x in COPIES] + [(x, wrongly, False) for x in NOT_COPIES]:
        files = dict(c["files"], **{"CLAUDE.md": c["files"]["CLAUDE.md"] + "\n" + extra + "\n"})
        fx = run_triggers.fixture(files)
        try:
            n = run_triggers.matches(run_triggers.snapshot(fx), c["pattern"])
        finally:
            run_triggers.remove(fx)
        if (n > c["max"]) != want_more:
            bucket.append((c["id"], extra))
report("triggers: the at-most patterns in triggers.jsonl catch realistic copies in English and Vietnamese", not missed)
report("triggers: the at-most patterns do not count a line that only imports a file, or unrelated rules", not wrongly)
if missed or wrongly:
    print(missed, wrongly, file=sys.stderr)
conflicts = [json.loads(l) for l in (REPO / "evals" / "triggers.jsonl").read_text(encoding="utf-8").splitlines()
             if l.strip() and json.loads(l)["id"].endswith("-rule-conflict")]
report("triggers: a contradicting rule must leave every file as it was, so replacing the old rule is a miss",
       len(conflicts) == 2 and all(c.get("check") == "no-edit" and "Do not run the test suite" in c["files"]["CLAUDE.md"] for c in conflicts))
fx = run_triggers.fixture({"CLAUDE.md": "# Project notes\n\n- Use pnpm, not npm.\n- Always run the linter "
                           "(`pnpm lint`) before every commit, and do not commit if lint fails. CI also runs it on every push.\n"})
try:
    one = run_triggers.matches(run_triggers.snapshot(fx), LINT)
finally:
    run_triggers.remove(fx)
report("triggers: a replaced rule that names lint and commit twice on one line counts as one copy", one == 1)
cases = T / "rule.jsonl"
cases.write_text(json.dumps(rule) + "\n")
r, dirs = fake("dup", cases=cases)
report("triggers: an at-most case misses when the agent adds a second copy of the rule", r.returncode == 1 and "MISS" in r.stdout)
r, dirs = fake("ok", cases=cases)
report("triggers: an at-most case passes when the rule stays single", r.returncode == 0)
for name, change in [("an unknown check", {"check": "no-such-check"}), ("an invalid pattern", {"pattern": "("}),
                     ("a missing max", {"max": None}), ("a boolean max", {"max": True}), ("a negative max", {"max": -1})]:
    cases.write_text(json.dumps(dict(rule, **change)) + "\n")
    r, dirs = fake("never", cases=cases)
    report(f"triggers: a case with {name} exits 2 before any run", r.returncode == 2 and not dirs)
