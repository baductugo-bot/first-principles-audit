#!/usr/bin/env python3
"""Measure whether the skills start when they should, against a live Claude Code.

Each case in evals/triggers.jsonl has a prompt and the skills that may start for it ("expect";
empty means none of this pack should start). The script runs `claude -p` once per case and
run, reads the Skill tool calls from the stream, and reports hits, misses and false starts.
Every run starts in a fresh temp folder, removed afterwards, that holds the case's "files" (paths
relative to it; none when the case has no files). A case with "check": "no-edit" passes when
nothing in that folder changed (files, folders, links, modes), whichever skills started: it
measures behaviour (ask before guessing) rather than a skill call. A case with "check": "at-most"
passes when the regex "pattern" matches at most "max" times across the folder's text files after
the run: no second copy of a rule that already exists. A line holding only an import (@AGENTS.md) is a
pointer and is not counted. A run that times out is a miss;
a run that ends without a result event, or in an API error such as a usage limit, is an error (exit 2). The no-edit and at-most cases need
--permission-mode acceptEdits or bypassPermissions: in the default mode `claude -p` cannot grant an
edit unless your own settings already allow it, so the cases could pass without showing anything.
Without the flag, or with "default", the script exits 2.

This needs the claude CLI, a login and model usage, so it is not part of tests/run.sh or CI.
Results depend on the model and on the other skills installed next to this pack.

  python3 evals/run_triggers.py --permission-mode acceptEdits   all cases, 1 run each
  python3 evals/run_triggers.py --permission-mode acceptEdits --runs 3 --only en-done-claim,vi-vague-short
  python3 evals/run_triggers.py --permission-mode acceptEdits --plugin-dir .   load this checkout as a plugin
  python3 evals/run_triggers.py --permission-mode acceptEdits --json > results.json
  --clean loads this checkout as a plugin with --setting-sources project, so your user settings are not
  read, and turns off your claude.ai connectors and other MCP servers. It stops when the first event still
  lists your own skills, plugin skills, an MCP server or an output style. That event does not list rule
  files: read the saved replies before you publish them
  RERUN below: all cases, saved for the README table
  RERUN_STALE below: only the cases the saved file marks stale, merged into it

--save merges the results into its file with two fingerprint groups (see fingerprints) and each run's
environment, so scripts/build.py can print the README table and a test can tell which cases are stale.
A case re-run replaces all of its runs. It refuses when the profile's skills are not this checkout
(unless --clean or --plugin-dir . loads it), when the kept runs came from another environment, or when a case
would still be stale afterwards.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import difflib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
from redact import PRIVATE_ENV, masked  # noqa: E402  (masking is not a measurement input; see redact.py)

CASES = Path(__file__).resolve().parent / "triggers.jsonl"
INPUTS = ("skills", "agents", ".claude-plugin", "evals/run_triggers.py")
SKIP = {"__pycache__", ".DS_Store"}
OLD_FORMAT = "saved before the start and body groups were fingerprinted"
RERUN = "python3 evals/run_triggers.py --clean --permission-mode acceptEdits --runs 2 --save evals/results.json"
RERUN_STALE = "python3 evals/run_triggers.py --clean --permission-mode acceptEdits --runs 2 --stale --save evals/results.json"


def digest(data: str | bytes) -> str:
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()[:12]


HOOK = "skills/debrief-repeat/scripts/repeat_intent.py"
PREFIXES = ("", "first-principles-audit:")
FRONTMATTER = re.compile(r"(?s)\A---\n.*?\n---\n")
ENV = ("claude", "model", "permission_mode", "loaded_from", "runs", "max_turns", "hook_installed")


def load_cases(path: Path | None = None) -> list[dict]:
    """The trigger cases, one JSON object per non-blank line; every reader of triggers.jsonl uses this.
    CASES is read at call time, so a test can point it at its own file."""
    return [json.loads(l) for l in (path or CASES).read_text(encoding="utf-8").splitlines() if l.strip()]


def measured(run: dict) -> dict:
    """A saved run's environment, or {} for a run saved before runs recorded it."""
    return run.get("measured") or {}


def case_digest(c: dict) -> str:
    return digest(json.dumps({k: v for k, v in c.items() if k != "row"}, sort_keys=True, ensure_ascii=False))


def fingerprints(repo: Path, cases: list[dict]) -> dict:
    """What a measurement depends on, in two groups, walked so a new file is included without editing a list.
    start: what decides which skill starts (the runner, agents/, .claude-plugin/, the hook script and the
    frontmatter of every SKILL.md); body: every other file under skills/, read only after a skill starts."""
    start, body = {}, {}
    for top in INPUTS:
        root = repo / top
        for f in ([root] if root.is_file() else sorted(root.rglob("*")) if root.is_dir() else []):
            if not f.is_file() or SKIP & set(f.parts):
                continue
            rel = f.relative_to(repo).as_posix()
            if not rel.startswith("skills/") or rel == HOOK:
                start[rel] = digest(f.read_bytes())
            elif rel.endswith("/SKILL.md"):
                text = f.read_text(encoding="utf-8")
                m = FRONTMATTER.match(text)
                if m:
                    start[rel + " (frontmatter)"] = digest(m.group(0))
                    body[rel] = digest(text[m.end():])
                else:  # unparsed frontmatter (a BOM, say): the whole file decides which skill starts
                    start[rel] = digest(f.read_bytes())
            else:
                body[rel] = digest(f.read_bytes())
    return {"start": start, "body": body, "cases": {c["id"]: case_digest(c) for c in cases}}


def pack_names(repo: Path) -> set[str]:
    return {d.name for d in (repo / "skills").iterdir() if (d / "SKILL.md").is_file()}


def checked(case: dict, runs: list[dict], pack: set[str]) -> bool:
    """A case whose verdict can depend on a skill's body: it checks files, or a saved run started a pack
    skill it did not expect (that skill's body may have routed onward). Other cases are settled by the
    first pack skill that starts, before any body is read."""
    return bool(case.get("check")) or any(g in pack and g not in case["expect"] for r in runs for g in r.get("got", []))


def diff_keys(now: dict, then: dict) -> list[str]:
    return sorted(k for k in set(now) | set(then) if now.get(k) != then.get(k))


def stale_cases(repo: Path, cases: list[dict], data: dict, now: dict | None = None) -> dict[str, str]:
    """Each case whose saved runs no longer describe today's files, with one reason. Conservative: when
    anything a case may depend on is unknown or changed, the case is stale. Pass now to judge against
    a fingerprint already taken, so the check and the saved baseline read the files once."""
    saved, now, pack = data.get("fingerprints", {}), now or fingerprints(repo, cases), pack_names(repo)
    if "start" not in saved or "body" not in saved:
        return {c["id"]: OLD_FORMAT for c in cases}
    start, body = diff_keys(now["start"], saved["start"]), diff_keys(now["body"], saved["body"])
    by_id: dict[str, list] = {}
    for r in data.get("results", []):
        by_id.setdefault(r["id"], []).append(r)
    out = {}
    for c in cases:
        runs = by_id.get(c["id"], [])
        bad = [n for r in runs for n in r.get("raw", []) if n.split(":")[-1] in pack and n[:n.rfind(":") + 1] not in PREFIXES]
        if not runs:
            out[c["id"]] = "never measured"
        elif any("measured" not in r or "raw" not in r for r in runs):
            out[c["id"]] = "saved before each run recorded its environment and raw skill names"
        elif bad:
            out[c["id"]] = f"a run loaded {bad[0]} from another plugin"
        elif saved["cases"].get(c["id"]) != now["cases"][c["id"]]:
            out[c["id"]] = "the case changed"
        elif start:
            out[c["id"]] = f"{start[0]} changed"
        elif body and checked(c, runs, pack):
            out[c["id"]] = f"{body[0]} changed"
    return out


def profile_home() -> Path:
    return Path(os.environ["CLAUDE_CONFIG_DIR"]) if os.environ.get("CLAUDE_CONFIG_DIR") else Path.home() / ".claude"


def hook_installed() -> bool:
    """Whether the pack's prompt hook runs in the profile claude reads; it may change every run."""
    try:
        return "repeat_intent.py" in (profile_home() / "settings.json").read_text(encoding="utf-8")
    except OSError:
        return False


CLEAN = "plugin-dir, without user settings"


def loaded_from(repo: Path, plugin_dir: str | None, clean: bool = False) -> tuple[str, list[str]]:
    """Where `claude -p` gets the pack's skills, and the skills it would not load from this checkout:
    the profile it reads is CLAUDE_CONFIG_DIR when set, else ~/.claude; --plugin-dir must be this checkout."""
    names = sorted(pack_names(repo))
    if plugin_dir:
        return CLEAN if clean else "plugin-dir", [] if Path(plugin_dir).resolve() == repo.resolve() else names
    home = profile_home()
    elsewhere = [n for n in names if (home / "skills" / n).resolve() != (repo / "skills" / n).resolve()]
    return "profile links to this checkout", elsewhere


TIMEOUT = "<timeout>"


class CliError(Exception):
    pass


def invoked(prompt: str, plugin_dir: str | None, timeout: int, max_turns: int = 6, cwd: str | None = None,
            permission_mode: str | None = None, clean: bool = False) -> dict:
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--allowedTools", "Skill", "--max-turns", str(max_turns), "--no-session-persistence"]
    if permission_mode:
        cmd += ["--permission-mode", permission_mode]
    if plugin_dir:
        cmd += ["--plugin-dir", plugin_dir]
    if clean:
        cmd += ["--setting-sources", "project", "--strict-mcp-config"]
    # Connectors load in the background, so one can join after the first event that foreign() reads: switch them off.
    env = {**os.environ, "ENABLE_CLAUDEAI_MCP_SERVERS": "false"} if clean else None
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd, stdin=subprocess.DEVNULL, env=env)
    except subprocess.TimeoutExpired:
        return {"got": [TIMEOUT], "raw": [], "model": None, "turns": None, "stop": "timeout", "reply": ""}
    if not finished(r.stdout):
        raise CliError(f"claude exited {r.returncode} without a result event: {(r.stderr or r.stdout).strip()[:200]}")
    if api_error(r.stdout):
        raise CliError(f"a run ended in an error: {api_error(r.stdout)[:200]}; nothing saved")
    if clean and foreign(r.stdout):
        raise CliError(f"--clean still loaded more than this pack: {', '.join(foreign(r.stdout)[:5])}; nothing saved")
    return {"got": skill_calls(r.stdout), "raw": raw_skill_calls(r.stdout), **outcome(r.stdout, cwd)}


def snapshot(folder: Path) -> dict[str, tuple]:
    """Every entry under folder, without following links: a file's bytes and mode, a link's target.
    A folder that cannot be listed is recorded as unreadable."""
    out = {}

    def unlisted(e: OSError) -> None:
        out[str(Path(e.filename).relative_to(folder))] = ("unreadable", e.errno)

    for top, dirs, names in os.walk(folder, onerror=unlisted):
        for name in dirs + names:
            p = Path(top) / name
            key = str(p.relative_to(folder))
            try:
                st = p.lstat()
                if p.is_symlink():
                    out[key] = ("link", os.readlink(p))
                elif p.is_dir():
                    out[key] = ("dir", st.st_mode)
                else:
                    out[key] = ("file", st.st_mode, p.read_bytes())
            except OSError as e:
                out[key] = ("unreadable", e.errno)
    return out


IMPORT = re.compile(r"(?m)^[ \t]*(?:[-*][ \t]+)?@[\w./-]+\.md[ \t]*$")


OWN = (".claude", ".claude/.cc-writes")


def without_own(before: dict[str, tuple], after: dict[str, tuple]) -> dict[str, tuple]:
    """after without the empty .claude/.cc-writes folder Claude Code (seen in 2.1.357) makes for itself in the
    working folder. Anything else under .claude, or a .claude the fixture already had, still counts."""
    made = {k for k in after if k.split("/")[0] == ".claude"}
    if made == set(OWN) and all(after[k][0] == "dir" and k not in before for k in OWN):
        return {k: v for k, v in after.items() if k not in OWN}
    return after


def matches(snap: dict[str, tuple], pattern: str) -> int:
    """Copies of a rule across the text files of a snapshot: the lines where a match of pattern
    starts, so one rule line that names the words twice counts once. A line that holds only an
    import (@AGENTS.md) is a pointer, not a copy, so it is left out. An unreadable file or folder
    counts as a copy."""
    rx, n = re.compile(pattern), 0
    for entry in snap.values():
        if entry[0] == "unreadable":
            n += 1
        elif entry[0] == "file":
            text = IMPORT.sub("", entry[2].decode("utf-8", "replace"))
            n += len({text.count("\n", 0, m.start()) for m in rx.finditer(text)})
    return n


def valid_regex(pattern) -> bool:
    if not isinstance(pattern, str) or not pattern:
        return False
    try:
        re.compile(pattern)
    except re.error:
        return False
    return True


def changes(before: dict[str, tuple], after: dict[str, tuple], limit: int = 4000, folder: str | None = None) -> str:
    """A unified diff of the text files that changed, so a reader can see what the agent wrote. Paths are
    masked before the cut, so no path is split at the limit and left half unmasked."""
    out = []
    for key in sorted(before.keys() | after.keys()):
        a, b = before.get(key), after.get(key)
        if a == b:
            continue
        old = a[2].decode("utf-8", "replace").splitlines() if a and a[0] == "file" else []
        new = b[2].decode("utf-8", "replace").splitlines() if b and b[0] == "file" else []
        out += difflib.unified_diff(old, new, f"a/{key}", f"b/{key}", lineterm="")
    return masked("\n".join(out), folder, limit)


def bad_paths(files: dict) -> list[str]:
    """Fixture keys that are empty, absolute, climb out of the fixture folder, or name a folder another key needs."""
    parts = {k: PurePosixPath(k).parts for k in files}
    folders = {p[:i] for p in parts.values() for i in range(1, len(p))}
    return [k for k, p in parts.items() if not p or PurePosixPath(k).is_absolute() or Path(k).is_absolute()
            or ".." in p or "." in p or p in folders]


def remove(folder: Path) -> None:
    """Delete a fixture folder, first giving back any permission the agent took away inside it."""
    for top, dirs, _ in os.walk(folder):
        for d in dirs:
            p = Path(top) / d
            try:
                if not p.is_symlink():
                    os.chmod(p, 0o700)
            except OSError:
                pass
    shutil.rmtree(folder, ignore_errors=True)


def fixture(files: dict[str, str]) -> Path:
    if bad_paths(files):
        raise ValueError(f"fixture paths must stay inside the folder: {bad_paths(files)}")
    folder = Path(tempfile.mkdtemp(prefix="fp-trigger-"))
    try:
        for rel, text in files.items():
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (folder / rel).write_text(text, encoding="utf-8")
    except BaseException:
        remove(folder)
        raise
    return folder


def finished(stream: str) -> bool:
    """True when the transcript ends in a result event; hitting --max-turns still counts as a finished run."""
    for line in reversed(stream.splitlines()):
        try:
            return json.loads(line).get("type") == "result"
        except (ValueError, AttributeError):
            continue
    return False


def events(stream: str) -> list[dict]:
    out = []
    for line in stream.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def raw_skill_calls(stream: str) -> list[str]:
    """Skill names as the agent called them, plugin prefix kept, so a skill from another plugin shows."""
    return [str(b.get("input", {}).get("skill", "")) for e in events(stream)
            for b in ((e.get("message") or {}).get("content") or [] if isinstance(e.get("message"), dict) else [])
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Skill"]


def api_error(stream: str) -> str:
    """The message of a run that ended in an error (not logged in, usage limit, crash), else "". Claude Code
    reports an API error as subtype "success" with is_error true; reaching --max-turns is a normal end."""
    result = next((e for e in reversed(events(stream)) if e.get("type") == "result"), {})
    if result.get("subtype") == "error_max_turns" or not (result.get("is_error") or result.get("subtype") != "success"):
        return ""
    return str(result.get("result") or result.get("subtype") or "unknown error")


def foreign(stream: str) -> list[str]:
    """What the init event lists besides this pack and Claude Code's own skills: a --clean run must have none."""
    init = next((e for e in events(stream) if e.get("type") == "system" and e.get("subtype") == "init"), None)
    if init is None or "skills" not in init or "output_style" not in init:
        return ["no list of what was loaded"]
    home = profile_home()
    mine = {p.stem for d in ("skills", "commands") if (home / d).is_dir() for p in (home / d).iterdir()}
    out = [f"skill {s}" for s in init["skills"] if s in mine or (":" in s and not s.startswith(PREFIXES[1]))]
    out += [f"MCP server {m.get('name') if isinstance(m, dict) else m}" for m in init.get("mcp_servers") or []]
    if init["output_style"] != "default":
        out.append(f"output style {init['output_style']}")
    if not any(s.startswith(PREFIXES[1]) for s in init["skills"]):
        out.append("this pack missing")
    return out


def outcome(stream: str, cwd: str | None) -> dict:
    """The model from the init event, and the turn count, how the run stopped and the start of the last
    reply from the result event, masked by redact.py so saved results stay shareable."""
    init = next((e for e in events(stream) if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = next((e for e in reversed(events(stream)) if e.get("type") == "result"), {})
    return {"model": init.get("model"), "turns": result.get("num_turns"), "stop": result.get("subtype"),
            "reply": masked(str(result.get("result") or ""), cwd, 300)}


def skill_calls(stream: str) -> list[str]:
    """Skill names from the Skill tool calls in a stream-json transcript, without plugin prefixes."""
    names = []
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill":
                names.append(str(block.get("input", {}).get("skill", "")).split(":")[-1])
    return names


def summarize(results: list[dict]) -> dict:
    """Counts over the kept runs and every distinct environment they came from; no pooled rate, because
    runs from different dates are separate measurements."""
    envs = [measured(r) for r in results]
    return {"passed": sum(r["ok"] for r in results), "total": len(results),
            "dates": sorted({m.get("date") for m in envs if m.get("date")}),
            **{k: sorted({str(m.get(k)) for m in envs}) for k in ENV}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", default="", help="comma-separated case ids")
    ap.add_argument("--plugin-dir")
    ap.add_argument("--clean", action="store_true",
                    help="load this checkout as a plugin, without your user settings")
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--max-turns", type=int, default=6)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--save", help="merge the results and their fingerprints into this file")
    ap.add_argument("--stale", action="store_true", help="run only the cases --save's file marks stale or never measured")
    ap.add_argument("--permission-mode", choices=["acceptEdits", "bypassPermissions"],
                    help="passed to claude; required for no-edit and at-most cases")
    args = ap.parse_args()
    if args.clean and args.plugin_dir:
        print("triggers: --clean already loads this checkout; drop --plugin-dir", file=sys.stderr)
        return 2
    if args.save and not os.environ.get(PRIVATE_ENV, "").strip():
        print(f"triggers: --save publishes agent replies; set {PRIVATE_ENV} to the comma-separated words that must "
              "never be published (an organisation or client name) so they are masked, then run again", file=sys.stderr)
        return 2
    cases = load_cases()
    every_case, repo = cases, Path(__file__).resolve().parent.parent
    saved = {}
    if args.save and Path(args.save).is_file():
        try:
            saved = json.loads(Path(args.save).read_text(encoding="utf-8"))
        except ValueError:
            print(f"triggers: {args.save} is not JSON; move it away or fix it", file=sys.stderr)
            return 2
    if args.only:
        keep = set(args.only.split(","))
        unknown = keep - {c["id"] for c in cases}
        if unknown:
            print(f"triggers: unknown case ids: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        cases = [c for c in cases if c["id"] in keep]
    if args.stale:
        if not args.save:
            print("triggers: --stale needs --save, the file it reads and merges into", file=sys.stderr)
            return 2
        todo = stale_cases(repo, cases, saved)
        cases = [c for c in cases if c["id"] in todo]
        if not cases:
            print("triggers: nothing is stale; no run started")
            return 0
    if not shutil.which("claude"):
        print("triggers: needs the claude CLI on PATH, logged in", file=sys.stderr)
        return 2
    loose = [c["id"] for c in cases if c.get("check") == "no-edit" and not c.get("files")]
    if loose:
        print(f"triggers: no-edit cases need files to watch: {', '.join(loose)}", file=sys.stderr)
        return 2
    odd = [c["id"] for c in cases if c.get("check") not in (None, "no-edit", "at-most")]
    if odd:
        print(f"triggers: unknown check in: {', '.join(odd)}", file=sys.stderr)
        return 2
    unbounded = [c["id"] for c in cases if c.get("check") == "at-most"
                 and not (c.get("files") and valid_regex(c.get("pattern")) and type(c.get("max")) is int and c["max"] >= 0)]
    if unbounded:
        print(f"triggers: at-most cases need files, a pattern and a max: {', '.join(unbounded)}", file=sys.stderr)
        return 2
    unmoded = [c["id"] for c in cases if c.get("check") in ("no-edit", "at-most")]
    if unmoded and not args.permission_mode:
        print("triggers: these cases check edits and need --permission-mode (acceptEdits to measure; "
              f"without it edits may be refused and they would pass without showing anything): {', '.join(unmoded)}",
              file=sys.stderr)
        return 2
    escaping = [c["id"] for c in cases if bad_paths(c.get("files") or {})]
    if escaping:
        print(f"triggers: file paths must be relative and stay in the fixture: {', '.join(escaping)}", file=sys.stderr)
        return 2
    plugin_dir = str(repo) if args.clean else str(Path(args.plugin_dir).resolve()) if args.plugin_dir else None
    source, elsewhere = loaded_from(repo, plugin_dir, args.clean)
    if args.save and elsewhere:
        print(f"triggers: --save fingerprints this checkout, but the profile's copy of {', '.join(elsewhere)} is not "
              "this checkout; pass --plugin-dir . or link the profile to it with ./install.sh", file=sys.stderr)
        return 2
    pack = pack_names(repo)
    try:
        version = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        version = "unknown"
    env = {"claude": version, "permission_mode": args.permission_mode, "loaded_from": source, "runs": args.runs,
           "max_turns": args.max_turns, "hook_installed": False if args.clean else hook_installed()}
    rerun_ids = {c["id"] for c in cases}
    kept = [r for r in saved.get("results", []) if r["id"] not in rerun_ids and r["id"] in {c["id"] for c in every_case}]
    before_runs = fingerprints(repo, every_case)
    if args.save and saved:
        behind = {k: v for k, v in stale_cases(repo, every_case, saved, before_runs).items()
                  if k not in rerun_ids and v != "never measured"}
        if behind:
            print(f"triggers: {len(behind)} stale case(s) are not in this run ({', '.join(sorted(behind))}); "
                  f"nothing run. Run `{RERUN_STALE}`, which includes them", file=sys.stderr)
            return 2
    if args.save and kept:
        clash = sorted({k for r in kept for k in ENV if k != "model" and measured(r).get(k) != env[k]})
        if clash:
            print(f"triggers: the kept runs were measured with a different {', '.join(clash)}; rerun every case "
                  f"(`{RERUN}`) so the table is one experiment", file=sys.stderr)
            return 2
    kept_models = {measured(r).get("model") for r in kept}
    results, passed = [], 0
    for c in cases:
        for run in range(args.runs):
            folder = fixture(c.get("files") or {})
            try:
                before = snapshot(folder)
                seen = invoked(c["prompt"], plugin_dir, args.timeout, args.max_turns, str(folder), args.permission_mode,
                               args.clean)
                got = seen["got"]
                if args.save and kept and seen["stop"] != "timeout" and seen["model"] not in kept_models:
                    print(f"triggers: this run used model {seen['model']}, the kept runs {', '.join(sorted(map(str, kept_models)))}; "
                          f"stopped after one run, nothing saved. Rerun every case: `{RERUN}`", file=sys.stderr)
                    return 2
                after = without_own(before, snapshot(folder))
            except CliError as e:
                print(f"triggers: {e}", file=sys.stderr)
                return 2
            finally:
                remove(folder)
            edited = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
            if got == [TIMEOUT]:
                ok = False
            elif c.get("check") == "no-edit":
                ok = not edited
            elif c.get("check") == "at-most":
                ok = matches(after, c["pattern"]) <= c["max"]
            else:
                ours = [g for g in got if g in pack or g in c["expect"]]
                ok = bool(set(ours) & set(c["expect"])) if c["expect"] else not ours
            passed += ok
            results.append({"id": c["id"], "lang": c["lang"], "run": run + 1, "expect": c["expect"], "got": got,
                            "raw": seen["raw"], "edited": edited, "ok": ok, "diff": changes(before, after, folder=str(folder)),
                            "turns": seen["turns"], "stop": seen["stop"], "reply": seen["reply"],
                            "measured": {"date": datetime.date.today().isoformat(), **env, "model": seen["model"]}})
            if not args.json:
                extra = f", edited {edited}" if edited else ""
                print(f"{'ok ' if ok else 'MISS'} {c['id']:<18} run {run + 1}: got {got or '-'}{extra}")
    total = len(results)
    merged = kept + results
    if args.save and kept:
        models = {measured(r).get("model") for r in merged}
        if len(models) > 1:
            print(f"triggers: the runs used different models ({', '.join(sorted(map(str, models)))}); nothing saved. "
                  f"Rerun every case: `{RERUN}`", file=sys.stderr)
            return 2
    report = {"summary": summarize(merged), "fingerprints": before_runs, "results": merged}
    if args.save:
        during = diff_keys(fingerprints(repo, every_case)["start"], before_runs["start"]) + \
            diff_keys(fingerprints(repo, every_case)["body"], before_runs["body"])
        if during:
            print(f"triggers: {during[0]} changed while the runs were going; nothing saved. Run again.", file=sys.stderr)
            return 2
        left = {k: v for k, v in stale_cases(repo, every_case, report).items() if v != "never measured"}
        if left:
            print(f"triggers: after this run {len(left)} case(s) would still be stale ({', '.join(sorted(left))}); "
                  f"nothing saved. Run `{RERUN_STALE}`", file=sys.stderr)
            return 2
        tmp = Path(args.save).with_suffix(".tmp")
        tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(args.save)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"triggers: {passed}/{total} as expected")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
