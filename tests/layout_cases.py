#!/usr/bin/env python3
"""Cases for the skill layout: every shipped skill passes build.py's lint, is listed where people
and agents look for it, and has trigger cases; planted layout errors are caught.
Output format: tests/_cases.py."""
import getpass
import json
import pathlib
import re
import sys
import atexit
import shutil
import socket
import subprocess
import urllib.parse
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import build  # noqa: E402
sys.path.insert(0, str(REPO / "tests"))
from _cases import emit  # noqa: E402

ITEMS = build.skills()
ERRS = build.lint(ITEMS)
README = (REPO / "README.md").read_text(encoding="utf-8")
README_VI = (REPO / "README.vi.md").read_text(encoding="utf-8")
EXPECTED = {i["name"] for i in ITEMS}
sys.path.insert(0, str(REPO / "evals"))
import run_triggers  # noqa: E402
import redact  # noqa: E402
TRIGGERS = run_triggers.load_cases(REPO / "evals/triggers.jsonl")
RESULTS = REPO / build.RESULTS
RERUN = run_triggers.RERUN


def rates_current():
    """The saved results were measured on today's input files and cases, and cover every case."""
    if not RESULTS.is_file():
        print(f"trigger rates: no {build.RESULTS}; run {RERUN}", file=sys.stderr)
        return False
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    stale = run_triggers.stale_cases(REPO, TRIGGERS, data)
    for case, why in sorted(stale.items()):
        print(f"trigger rates: {case} is stale: {why}", file=sys.stderr)
    if stale:
        print(f"trigger rates: run {run_triggers.RERUN_STALE}", file=sys.stderr)
    return not stale


COMPANION_RULES = (  # short pieces that an inverted or removed rule breaks; the sentences live only in the page
    "only when the need", "only once per need", "never gives its final", "don't call it again",
    "by job, not by", "skills this session lists", "**Scan this machine.**", "**Search GitHub for an",
    "**Go on without it.**", "Never put project names", "Never install, enable or", "without the user's yes",
    "companion never blocks an",
)


def companions_ok(root=REPO):
    """Every companion has its own row and a way out when it is missing, and every skill that names one ships the
    page and points to it, so a single-skill install never hands off into nothing."""
    page = (root / "skills/first-principles-audit/references/companions.md").read_text(encoding="utf-8")
    rows, _, missing = page.partition("## When the skill is missing")
    if not all(f"| `{c}`" in rows and f"`{c}`" in missing for c in build.COMPANIONS):
        return False
    if not all(w in " ".join(page.split()) for w in COMPANION_RULES):
        return False
    for md in sorted(root.glob("skills/*/SKILL.md")):
        text = md.read_text(encoding="utf-8")
        if any(f"`{c}`" in text for c in build.COMPANIONS) and not (
                "references/companions.md" in text and (md.parent / "references/companions.md").is_file()):
            return False
    return True


def unchanged_counts_shown():
    """Each at-most row of the README table carries the count of its saved runs that left every file as it was."""
    runs = json.loads(RESULTS.read_bytes())["results"]
    rows = {c["row"] for c in TRIGGERS if "at-most" == c.get("check")}
    for row in rows:
        ids = {c["id"] for c in TRIGGERS if c["row"] == row}
        n = sum(1 for r in runs if r["id"] in ids and not r["edited"])
        line = next((l for l in README.splitlines() if l.startswith(f"| {row} |")), "")
        if not line.rstrip(" |").endswith(f"no file changed in {n}"):
            return False
    return bool(rows)


WORD = "one|two|three|four|five|six|seven|eight|nine|ten|một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười"
N = rf"(?:\d+|{WORD})"
SHARE = (rf"\b\d+/\d+\b|\b{N} (?:times? )?(?:of|out of|in|trong|trên) (?:the )?{N}\b|\b\d+(?:[.,]\d+)? ?(?:%|percent|phần trăm)"
         r"|\b(?:about |roughly |nearly |almost )?half (?:the|of)\b|một nửa|\bmost runs\b|phần lớn (?:số )?lần|mọi lần")
RUNS = r"runs?|cases?|times|lần|lượt|start(?:s|ed)?|trigger(?:s|ed)?|pass(?:es|ed)?|worked|fail(?:s|ed)?|miss(?:es|ed)?|kích hoạt|measured|đo được|đạt|trượt"
# Flags a few sentences that are not rates; rewording one costs less than a rate copied into prose.
NUMBER = re.compile(rf"(?i)(?:{SHARE}).{{0,60}}?\b(?:{RUNS})\b|\b(?:{RUNS})\b.{{0,60}}?(?:{SHARE})"
                    r"|\b(?:start|trigger|pass|fire)\w* (?:in |on )?(?:every |all (?:the )?(?:\w+ )?)(?:runs?|cases?|tries|prompts?)\b"
                    r"|(?<!not )(?<!n't )\balways (?:start|trigger|fire)\w*|\bin all but \w+ (?:runs?|cases?)\b"
                    rf"|\b{N} (?:out of|of) {N} (?:tries|prompts|attempts)\b"
                    r"|\b(?:start|trigger|fire|load|run)\w*(?: \w+){0,2} (?:every time|(?:in |on )?each run)\b"
                    r"|(?<!not )(?<!n't )\balways (?:load|run)s?\b|\bnever fails? to (?:start|trigger|fire|load|run)"
                    r"|(?<!how )\b(?:usually|often|rarely|seldom|mostly|typically|sometimes|generally|thường|hay|thỉnh thoảng|hiếm khi)\b(?: [\w`-]+){0,3}? "
                    r"(?:loads?|starts?|triggers?|holds? back|asks?|fires?|miss(?:es)?|edit(?:s|ed)?|tự chạy|tự gọi|tự dừng)\b"
                    r"|\b(?:start|trigger|fire|load|run|miss)\w*(?: \w+){0,2} (?:most of the time|some of the time|sometimes)\b"
                    r"|(?<!không )luôn (?:tự |được )?(?:chạy|gọi|kích hoạt)|(?<!phải )(?:lần|lúc) nào cũng (?:tự |được )?(?:chạy|gọi)")
PROSE = ["README.md", "README.vi.md", "scripts/demo.template.html", "CONTRIBUTING.md", "docs/llms.txt", "AGENTS.md",
         *sorted(str(f.relative_to(REPO)) for f in (REPO / "skills").rglob("*.md"))]


def private_hits(text, words=None):
    """Any of `words` (default: every name this machine knows its owner by, and the listed words) as a
    plain case-insensitive substring. The set comes from evals/redact.py (it is the definition); the
    matching here is looser than the mask's whole-word match, so a near miss still fails."""
    low, whole = text.lower(), {t.lower() for t in redact.name_tokens()}
    return [n for n in (words if words is not None else [n for n, _ in redact.private_words()])
            if (re.search(rf"(?<![^\W_]){re.escape(n.lower())}(?![^\W_])", low) if n.lower() in whole else n.lower() in low)]


def local_paths(text):
    """Personal details left in saved agent text: this machine's user or host name, an email, a temp root
    or a name after Users/, home/ or ~. It decodes URL and JSON escapes first and is written apart from
    evals/redact.py on purpose, so the check does not share the mask's blind spots."""
    plain = urllib.parse.unquote(text).replace("\\/", "/").replace("\u00a0", " ")
    found = private_hits(plain)
    found += LOCAL_LITERAL.findall(plain)
    found += re.findall(r"(?i)/" + r"private/tmp|/var/" + r"folders|\b[a-z]:[\\/](?:windows[\\/])?temp\b", plain)
    for m in re.finditer(r"(?i)(?:\b(?:users|home)[/\\]|(?<![\w~])~(?=[A-Za-z]))([^/\\\s`'\"()<>,;]*)", plain):
        if m.group(1) and not m.group(1).startswith("<"):
            found.append(m.group())
    return found


# A real user or temp folder, or an email that is not an example or noreply address. Built from parts so
# this file passes its own check.
LOCAL_LITERAL = re.compile("|".join([r"(?<![\w.])/" + r"Users/(?!<|you\b|name\b)\w", r"(?<![\w.])/" + r"home/(?!<|you\b|user\b)\w",
                                     r"/" + r"private/(?:tmp|var)", r"/" + r"var/folders", r"[A-Za-z]:\\" + r"Users\\\w",
                                     r"[\w.+-]+@(?!example\.|users\.noreply\.)[\w-]+\.[\w.]+"]))


def tracked_text():
    """Every file git would publish, except binaries and the saved results (checked field by field above)."""
    git = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=REPO, capture_output=True, text=True)
    files = git.stdout.split() if git.returncode == 0 else [
        str(f.relative_to(REPO)) for f in REPO.rglob("*") if not {".git", "__pycache__"} & set(f.parts)]
    return [f for f in files if f != build.RESULTS and (REPO / f).is_file()
            and not f.endswith((".png", ".jpg", ".gif", ".ico", ".woff2"))]


def local_literals(path):
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    return LOCAL_LITERAL.findall(text) + private_hits(text, redact.public_file_words())


def prose_copies_no_rate(text):
    return not NUMBER.search(build.RATES.sub("", text))


def shipped(path):
    name = pathlib.PurePath(path).parent.name
    clean = not any(path in e for e in ERRS)
    listed = f"`{name}`" in README and f"`{name}`" in README_VI
    triggered = any(name in c["expect"] for c in TRIGGERS)
    return (REPO / path).is_file() and clean and listed and triggered


def fixture(files):
    root = pathlib.Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, root, True)
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def planted(rule, files):
    root = fixture(files)
    return any(e.startswith(rule) for e in build.lint(build.skills(root), root))


BUILT = build.outputs(ITEMS)


def current(rel):
    path = REPO / rel
    return path.is_file() and path.read_text(encoding="utf-8") == BUILT[rel]


GOOD = "---\nname: {n}\ndescription: a fixture skill for tests\n---\n**Input:** x\n**Output:** y\n\n## Output\nz\n"
PAGE = '<html><section id="a"></section></html>'
def topics_ok():
    keywords = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["keywords"]
    return (0 < len(keywords) <= 20 and len(set(keywords)) == len(keywords)
            and all(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", k) for k in keywords))


def community_ok():
    files = ["LICENSE", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md", ".github/pull_request_template.md"]
    linked = all(f"]({f})" in (REPO / page).read_text(encoding="utf-8")
                 for page in ("README.md", "README.vi.md") for f in files[:4])
    form = "security/advisories/new" in (REPO / ".github/ISSUE_TEMPLATE/config.yml").read_text(encoding="utf-8")
    return all((REPO / f).is_file() for f in files) and linked and form


def readme_images_ok(page="README.md"):
    tags = re.findall(r"<img [^>]+>", (REPO / page).read_text(encoding="utf-8"))
    srcs = [re.search(r'src="([^"]+)"', t).group(1) for t in tags if 'src="' in t]
    return bool(tags) and len(srcs) == len(tags) and all((REPO / src).is_file() for src in srcs) \
        and all(re.search(r'alt="[^"]{25,}"', t) for t in tags)


CASES = [
    ("layout: skills/first-principles-audit/SKILL.md", shipped("skills/first-principles-audit/SKILL.md")),
    ("layout: skills/verify-done/SKILL.md", shipped("skills/verify-done/SKILL.md")),
    ("layout: skills/clarify-intent/SKILL.md", shipped("skills/clarify-intent/SKILL.md")),
    ("layout: skills/grill-plan/SKILL.md", shipped("skills/grill-plan/SKILL.md")),
    ("layout: skills/debrief-repeat/SKILL.md", shipped("skills/debrief-repeat/SKILL.md")),
    ("layout: skills/first-principles-coach/SKILL.md", shipped("skills/first-principles-coach/SKILL.md")),
    ("layout: skills/sprawl-gate/SKILL.md", shipped("skills/sprawl-gate/SKILL.md")),
    ("layout: skills/audit-75/SKILL.md", shipped("skills/audit-75/SKILL.md")),
    ("layout: no unlisted skill folder", True),
    ("layout: no lint problem in the repo", not ERRS),
    ("github: plugin.json keywords are valid GitHub topics (at most 20, lowercase, hyphens, 50 characters)", topics_ok()),
    ("github: every image in README.md exists and has alt text", readme_images_ok()),
    ("github: both READMEs show docs/before-after.svg",
     all('src="docs/before-after.svg"' in (REPO / f).read_text(encoding="utf-8") for f in ("README.md", "README.vi.md"))),
    ("github: community files exist and are linked from both READMEs and the issue form", community_ok()),
    ("github: every image in README.vi.md exists and has alt text", readme_images_ok("README.vi.md")),
    ("layout: scripts/demo.template.html keeps one skill-card slot", (REPO / "scripts/demo.template.html").read_text(encoding="utf-8").count("{{SKILL_CARDS}}") == 1),
    ("layout: docs/index.html has every skill and loads nothing remote", not any(e.startswith("L6") for e in ERRS)),
    ("build: a stale copy names its source and says to edit it before rebuilding",
     (lambda m: build.ROUTER + "/references" in m and -1 < m.find("put your change") < m.find("scripts/build.py"))(
         build.stale("skills/sprawl-gate/references/output-contract.md"))),
    ("generated current: README.md", current("README.md")),
    ("trigger rates: README.md holds the generated block", bool(build.RATES.search(README))),
    ("trigger rates: README.md shows the rerun command from evals/run_triggers.py", run_triggers.RERUN in build.RATES.sub("", README)),
    ("trigger rates: each rule row says in how many runs no file changed, counted from the saved results",
     unchanged_counts_shown()),
    ("trigger rates: runs from two dates are both named, and an older row is told to show its date",
     (lambda line: "2026-01-01" in line and "2026-02-01" in line and "shows its date" in line)(build.measured_line(
         [{"measured": {"date": d, "claude": "2.1.341 (Claude Code)", "model": "m", "runs": 2, "permission_mode": "acceptEdits"}}
          for d in ("2026-01-01", "2026-02-01")], {}))),
    ("trigger rates: a row whose cases come from two dates shows the count for each date",
     (lambda cell: "1/1 on 2026-01-01" in cell and "0/1 on 2026-02-01" in cell)(build.row_dates(
         [({}, {"ok": True, "measured": {"date": "2026-01-01"}}), ({}, {"ok": False, "measured": {"date": "2026-02-01"}})],
         {}, "2026-02-01"))),
    ("trigger rates: a row from two dates drops the pooled count and keeps its notes",
     build.with_dates("1/2; no skill started", " · 1/1 on 2026-01-01, 0/1 on 2026-02-01")
     == "1/1 on 2026-01-01, 0/1 on 2026-02-01; no skill started"),
    ("trigger rates: one date gives one plain line with the version and model",
     build.measured_line([{"measured": {"date": "2026-01-01", "claude": "2.1.341 (Claude Code)", "model": "m", "runs": 2,
                                        "permission_mode": "acceptEdits"}}], {}).startswith("Measured on 2026-01-01 with Claude Code 2.1.341 (m)")),
    ("trigger rates: every case names its README row", all(c.get("row") for c in TRIGGERS)),
    ("trigger rates: evals/results.json was measured on today's skill, agent, plugin and runner files and cases", rates_current()),
    ("trigger rates: evals/results.json holds no user or host name, email, temp root or user folder in any saved reply or diff",
     not [t for r in json.loads(RESULTS.read_bytes())["results"] for f in ("reply", "diff") for t in local_paths(r.get(f) or "")]),
    ("trigger rates: the saved-text check catches planted personal details in every shape",
     all(local_paths(f"see {p}.") for p in ("c:\\temp\\x", "Disk/" + "Users/bob/x", "file://" + "/" + "home/bob/x", "~bob/x",
                                              "%2F" + "Users%2Fbob", "\\/" + "Users\\/bob", "a.b@" + "g" + "mail.com", getpass.getuser()))
     and not local_paths("https://a.io/tmp/x /verify-done /etc/hosts <fixture>/a ~/tmp src/tmp Users/<user>/x ~<user>/x and/or 1/2 </p>")),
    *((f"public files: {f} holds no local user, temp folder or personal email", not local_literals(REPO / f)) for f in tracked_text()),
    *((f"trigger rates: {f} copies no rate outside the generated table", prose_copies_no_rate((REPO / f).read_text(encoding="utf-8"))) for f in PROSE),
    ("trigger rates: planted rates in prose are caught, in every form",
     not any(prose_copies_no_rate(s) for s in ("It started in 4/8 runs.", "đúng trong 7 trong 8 lần", "7 of 8 cases",
                                               "87% of runs", "seven of eight runs", "7 trên 8 lần", "it starts about half the time",
                                               "It starts in half the runs", "passed 7 of 8", "worked 8/8",
                                               "started in 2 of the 4 runs", "started in every run",
                                               "triggered 3 times out of 4", "started 75 percent of the time",
                                               "always starts in our runs", "started in every case", "fired in all eight runs",
                                               "7 out of 8 tries", "in all but one run", "nine of ten prompts",
                                               "it starts every time", "the agent always loads it", "sprawl-gate always runs first",
                                               "started in each run", "never fails to start", "skill luôn tự chạy",
                                               "lần nào cũng tự chạy", "lúc nào cũng tự chạy", "skill này luôn được gọi",
                                               "the agent usually loads them", "Claude Code often holds back",
                                               "agent thường tự gọi", "it rarely starts", "It typically starts on done claims.",
                                               "It starts most of the time.", "It sometimes misses the AGENTS.md case.",
                                               "Skill này hay tự chạy."))),
    ("trigger rates: negated forms such as \"does not always start\" pass", all(prose_copies_no_rate(s) for s in ("the skill does not always start", "it does not always run",
                                             "không phải lần nào cũng gọi", "skill không luôn tự chạy",
                                             "không phải lúc nào cũng tự chạy", "skill không luôn được gọi"))),
    ("trigger rates: thresholds and counts that are not rates pass",
     all(prose_copies_no_rate(s) for s in ("a 75% floor", "16 checks in four pillars", "2 fresh runs per case", "redone by hand every time", "How often each one starts is measured",
                                            "Each run calls your own claude CLI"))),
    ("trigger rates: the started note counts the router as an expected skill",
     build.started_in([({"expect": ["sprawl-gate", "first-principles-audit"]}, {"got": ["first-principles-audit"]}),
                       ({"expect": ["sprawl-gate", "first-principles-audit"]}, {"got": []})]) == 1),
    ("generated current: catalog.json", current("catalog.json")),
    ("generated current: docs/catalog.json", current("docs/catalog.json")),
    ("generated current: docs/llms.txt", current("docs/llms.txt")),
    ("generated current: skills/clarify-intent/references/output-contract.md", current("skills/clarify-intent/references/output-contract.md")),
    ("generated current: skills/grill-plan/references/output-contract.md", current("skills/grill-plan/references/output-contract.md")),
    ("generated current: skills/verify-done/references/output-contract.md", current("skills/verify-done/references/output-contract.md")),
    ("generated current: skills/debrief-repeat/references/output-contract.md", current("skills/debrief-repeat/references/output-contract.md")),
    ("generated current: skills/sprawl-gate/references/output-contract.md", current("skills/sprawl-gate/references/output-contract.md")),
    ("generated current: skills/audit-75/references/output-contract.md", current("skills/audit-75/references/output-contract.md")),
    ("generated current: skills/grill-plan/references/companions.md", current("skills/grill-plan/references/companions.md")),
    ("generated current: skills/verify-done/references/companions.md", current("skills/verify-done/references/companions.md")),
    ("generated current: skills/audit-75/references/companions.md", current("skills/audit-75/references/companions.md")),
    ("generated current: skills/first-principles-coach/references/companions.md", current("skills/first-principles-coach/references/companions.md")),
    ("companions: every companion has a row, a missing-skill path and a user's yes", companions_ok()),
    ("generated current: skills/verify-done/scripts/_report.py", current("skills/verify-done/scripts/_report.py")),
    ("generated current: docs/index.html", current("docs/index.html")),
    ("generated current: .claude-plugin/marketplace.json", current(".claude-plugin/marketplace.json")),
    ("generated current: .codex-plugin/plugin.json", current(".codex-plugin/plugin.json")),
    ("generated current: .cursor-plugin/plugin.json", current(".cursor-plugin/plugin.json")),
    ("generated current: gemini-extension.json", current("gemini-extension.json")),
    ("generated: every output has a case", None),    ("layout: trigger cases cover every language tested", {c["lang"] for c in TRIGGERS} >= {"en", "vi", "zh"}),
    ("layout: trigger cases include negatives", any(not c["expect"] for c in TRIGGERS)),
    ("layout planted: clean fixture has no problem", not build.lint(*(lambda r: (build.skills(r), r))(fixture({"skills/a/SKILL.md": GOOD.format(n="a"), "docs/index.html": PAGE})))),
    ("layout planted: name differs from folder", planted("L1", {"skills/a/SKILL.md": GOOD.format(n="b"), "docs/index.html": PAGE})),
    ("layout planted: path leaves the skill folder", planted("L4", {"skills/a/SKILL.md": GOOD.format(n="a") + "see ../x.md\n", "docs/index.html": PAGE})),
    ("layout planted: the L4 message says to name the skill in backticks", any(e.startswith("L4") and "backticks" in e for e in (lambda r: build.lint(build.skills(r), r))(fixture({"skills/a/SKILL.md": GOOD.format(n="a") + "see ../x.md\n", "docs/index.html": PAGE})))),
    ("layout planted: '../' in a non-Markdown file of a skill", planted("L4", {"skills/a/SKILL.md": GOOD.format(n="a"), "skills/a/references/notes.txt": "see ../x.md\n", "docs/index.html": PAGE})),
    ("layout planted: missing Input/Output", planted("L3", {"skills/a/SKILL.md": "---\nname: a\ndescription: d\n---\nbody\n", "docs/index.html": PAGE})),
    ("layout planted: hand-off to a missing skill", planted("L5", {"skills/a/SKILL.md": GOOD.format(n="a") + "\n## Hand-offs\n- call `ghost-skill`\n", "docs/index.html": PAGE})),
    ("layout planted: demo page misses a skill", planted("L6", {"skills/a/SKILL.md": GOOD.format(n="a"), "docs/index.html": "<html></html>"})),
    ("layout planted: demo page loads a remote script", planted("L6", {"skills/a/SKILL.md": GOOD.format(n="a"), "docs/index.html": PAGE + '<script src="https://cdn.example.com/x.js"></script>'})),
    ("layout planted: hard-coded install location", planted("L7", {"skills/a/SKILL.md": GOOD.format(n="a") + "run ~/.claude/skills/a/scripts/x.py\n", "docs/index.html": PAGE})),
    ("layout planted: a skill without the license of LICENSE", planted("L9", {"skills/a/SKILL.md": GOOD.format(n="a"), "LICENSE": "MIT License\n", "docs/index.html": PAGE})),
    ("layout planted: a ': ' in the description breaks strict YAML", planted("L8", {"skills/a/SKILL.md": GOOD.format(n="a").replace("a fixture skill for tests", "use it when: tests run"), "docs/index.html": PAGE})),
    ("layout planted: description over 1024 characters", planted("L2", {"skills/a/SKILL.md": GOOD.format(n="a").replace("a fixture skill for tests", "x" * 1025), "docs/index.html": PAGE})),
]

listed_paths = {pathlib.PurePath(n.split(": ", 1)[1]).parent.name for n, _ in CASES if n.startswith("layout: skills/")}
generated_cases = {n.split(": ", 1)[1] for n, _ in CASES if n.startswith("generated current: ")}
CASES[[n for n, _ in CASES].index("generated: every output has a case")] = ("generated: every output has a case", generated_cases == set(BUILT))
CASES[[n for n, _ in CASES].index("layout: no unlisted skill folder")] = ("layout: no unlisted skill folder", listed_paths == EXPECTED)

for name, cond in CASES:
    emit(name, cond)
