#!/usr/bin/env python3
"""Build the generated files of this repo, or check that they are current.

A per-skill install (`npx skills add <repo> --skill X`) copies only skills/X/, so every skill
must be self-contained. Files that several skills need have one source and generated copies.

  python3 scripts/build.py          write shared copies, the runtime manifests, catalog.json,
                                    docs/catalog.json, docs/llms.txt and docs/index.html
  python3 scripts/build.py --check  change nothing; exit 1 if a generated file is stale or a skill
                                    breaks the layout rules below

Layout rules, checked in both modes:
  L1 skills/<name>/SKILL.md exists and its frontmatter name equals <name>
  L2 the description is 1..1024 characters
  L3 the body has an "**Input:**" line, an "**Output:**" line and a "## Output" section
  L4 no link or path leaves the skill folder ("../")
  L5 every skill named in backticks under "## Hand-offs" or in the router exists, or is a companion
     that references/companions.md covers
  L6 docs/index.html has a section id for every skill and loads no remote script, style or image
  L7 no file in a skill names an install location (~/.claude/skills/<name>/...); paths are relative
     to the skill folder, because npx skills installs into many places
  L8 every unquoted frontmatter value is a plain YAML scalar: no ": ", no " #", no leading indicator
  L9 every SKILL.md frontmatter has "license:" equal to the license named in LICENSE, because a
     single-skill install copies only the skill folder
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/baductugo-bot/first-principles-audit"
ROUTER = "first-principles-audit"
NOT_SKILLS = {"fp-auditor", "repeat-intent"}
COMPANIONS = {"outcome-rubric", "ux-audit"}  # separate installs; references/companions.md covers a missing one
SHARED = {
    "skills/first-principles-audit/references/output-contract.md": [
        f"skills/{s}/references/output-contract.md"
        for s in ("clarify-intent", "grill-plan", "verify-done", "debrief-repeat", "sprawl-gate", "audit-75")
    ],
    "skills/first-principles-audit/references/companions.md": [
        f"skills/{s}/references/companions.md"
        for s in ("grill-plan", "verify-done", "audit-75", "first-principles-coach")
    ],
    "skills/sprawl-gate/scripts/_report.py": ["skills/verify-done/scripts/_report.py"],
}
PLUGIN = ".claude-plugin/plugin.json"
TEMPLATE = "scripts/demo.template.html"
TRIGGERS = "evals/triggers.jsonl"
CATALOG = "catalog.json"
DOCS_CATALOG = "docs/catalog.json"
LLMS = "docs/llms.txt"
RESULTS = "evals/results.json"
README = "README.md"
RATES = re.compile(r"(?ms)^(?:Measured on |Not measured yet\.).*?\n(?=## )")
sys.path.insert(0, str(ROOT / "evals"))
import run_triggers  # noqa: E402
from run_triggers import RERUN  # noqa: E402


def field(text: str, key: str) -> str:
    m = re.search(rf"^\*\*{key}:\*\* (.+(?:\n(?!\*\*|\n).+)*)", text, re.M)
    return " ".join(m.group(1).split()) if m else ""


def skills(root: Path = ROOT) -> list[dict]:
    out = []
    for path in sorted(root.glob("skills/*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        fm = re.match(r"---\n(.*?)\n---\n", text, re.S)
        meta = dict(re.findall(r"^(\w[\w-]*): (.+)$", fm.group(1), re.M)) if fm else {}
        out.append({
            "name": meta.get("name", ""),
            "folder": path.parent.name,
            "path": str(path.relative_to(root)),
            "description": meta.get("description", ""),
            "input": field(text, "Input"),
            "output": field(text, "Output"),
            "router": path.parent.name == ROUTER,
            "thinking_tools": sorted(set(re.findall(r"https://untools\.co/[\w-]+/", text))),
            "body": text[fm.end():] if fm else text,
            "frontmatter": re.findall(r"^(\w[\w-]*): (.*)$", fm.group(1), re.M) if fm else [],
        })
    return out


def lint(items: list[dict], root: Path = ROOT) -> list[str]:
    errs, names = [], {s["name"] for s in items}
    lic = root / "LICENSE"
    m = re.match(r"(\S+) License", lic.read_text(encoding="utf-8")) if lic.is_file() else None
    license_id = m.group(1) if m else None
    if lic.is_file() and not license_id:
        errs.append("L9 LICENSE: the first line must name the license, such as 'MIT License'")
    for s in items:
        tag = s["path"]
        if s["name"] != s["folder"]:
            errs.append(f"L1 {tag}: name '{s['name']}' must equal folder '{s['folder']}'")
        if not 0 < len(s["description"]) <= 1024:
            errs.append(f"L2 {tag}: description has {len(s['description'])} characters")
        for key, value in s.get("frontmatter", []):
            if value[:1] not in {'"', "'"} and (": " in value or " #" in value or value.endswith(":")
                                                 or value[:1] in set("!&*[]{}|>%@`#,?:-")):
                errs.append(f"L8 {tag}: frontmatter '{key}' is not a plain YAML scalar; strict YAML parsers reject it")
        given = dict(s.get("frontmatter", [])).get("license")
        if license_id and given != license_id:
            errs.append(f"L9 {tag}: frontmatter license is {given!r}; LICENSE says {license_id!r}")
        if not s["router"] and (not s["input"] or not s["output"] or "\n## Output" not in s["body"]):
            errs.append(f"L3 {tag}: needs **Input:**, **Output:** and a '## Output' section")
        for f in sorted((root / s["path"]).parent.rglob("*")):
            try:
                text = f.read_text(encoding="utf-8") if f.is_file() else ""
            except UnicodeDecodeError:
                text = ""
            if "../" in text:
                errs.append(f"L4 {f.relative_to(root)}: '../' leaves the skill folder; a single-skill install breaks it. Name another skill in backticks instead")
            if re.search(r"~/\.claude/skills/[\w-]+/", text):
                errs.append(f"L7 {f.relative_to(root)}: names an install location; use a path relative to the skill folder")
        if s["router"]:
            scope = s["body"]
        elif "## Hand-offs" in s["body"]:
            scope = s["body"].split("## Hand-offs", 1)[1].split("\n## ", 1)[0]
        else:
            scope = ""
        for ref in re.findall(r"`([a-z0-9]+(?:-[a-z0-9]+)+)`", scope):
            if ref not in names | NOT_SKILLS | COMPANIONS:
                errs.append(f"L5 {tag}: names skill '{ref}', which does not exist")
    page = root / "docs/index.html"
    html = page.read_text(encoding="utf-8") if page.exists() else ""
    for s in items:
        if f'id="{s["name"]}"' not in html:
            errs.append(f"L6 docs/index.html: no element with id=\"{s['name']}\"")
    for remote in re.findall(r'<(?:script|img|link)[^>]+(?:src|href)="(https?://[^"]+)"', html):
        if not remote.startswith("https://baductugo-bot.github.io/"):
            errs.append(f"L6 docs/index.html: loads {remote}; the page must work offline")
    return errs


def dump(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def manifests() -> dict[str, str]:
    """Every runtime manifest is derived from the Claude Code plugin.json, the one source of
    name, version, description, author, license and keywords."""
    base = json.loads((ROOT / PLUGIN).read_text(encoding="utf-8"))
    common = {k: base[k] for k in ("name", "description", "version", "author", "homepage", "repository", "license", "keywords")}
    return {
        ".claude-plugin/marketplace.json": dump({
            "name": base["name"], "owner": {"name": base["author"]["name"]},
            "plugins": [{"name": base["name"], "source": "./", "description": base["description"]}]}),
        ".cursor-plugin/plugin.json": dump({**common, "displayName": "First Principles Audit", "skills": "./skills/"}),
        ".codex-plugin/plugin.json": dump({**common, "skills": "./skills/", "interface": {
            "displayName": "First Principles Audit",
            "shortDescription": "Evidence checks for prompts, plans and done claims",
            "longDescription": "Asks are you sure? before work ships: clarifies vague prompts, grills plans, verifies done "
                               "claims with an independent checker, debriefs repeated asks, coaches first-principles "
                               "thinking and stops rule sprawl. Replies in the user's language.",
            "developerName": base["author"]["name"], "category": "Developer Tools", "capabilities": ["Interactive", "Read"],
            "defaultPrompt": ["Is this really done? Verify it.", "Grill my plan before I run it.",
                              "Help me think this problem through from first principles."],
            "websiteURL": base["homepage"]}}),
        "gemini-extension.json": dump({k: base[k] for k in ("name", "description", "version")} | {"contextFileName": "GEMINI.md"}),
    }


def demo_page(items: list[dict]) -> str:
    cases = run_triggers.load_cases(ROOT / TRIGGERS)
    cards = []
    order = ["clarify-intent", "grill-plan", "debrief-repeat", "sprawl-gate", "first-principles-coach", "audit-75"]
    for s in sorted(items, key=lambda s: order.index(s["name"]) if s["name"] in order else len(order)):
        if s["name"] == "verify-done":
            continue
        example = next((c["prompt"] for c in cases if c["lang"] == "en" and c["expect"] and c["expect"][0] == s["name"]
                        and c.get("check") != "no-edit"), "")
        e = html.escape
        cards.append(
            f'    <article class="card" id="{e(s["name"])}">\n'
            f'      <h3>{e(s["name"])}</h3>\n'
            f'      <p><strong>Give it:</strong> {e(s["input"] or "a situation where you are not sure which skill fits.")}</p>\n'
            f'      <p><strong>You get:</strong> {e(s["output"] or "the right skill for the job, and the shared principles.")}</p>\n'
            + (f'      <details><summary>Example prompt</summary><pre><code>{e(example)}</code></pre></details>\n' if example else "")
            + f'      <p><a href="{REPO_URL}/blob/main/{e(s["path"])}">Read the skill</a></p>\n'
            f'    </article>')
    return (ROOT / TEMPLATE).read_text(encoding="utf-8").replace("{{SKILL_CARDS}}", "\n".join(cards))


def started_in(got: list) -> int:
    """Runs in which any skill the case expects started, not only the first one listed."""
    return sum(1 for c, r in got if set(c["expect"]) & set(r["got"]))


def rates_block() -> str:
    """The README's trigger-rate table, printed from evals/results.json; prose never copies the numbers."""
    cases = run_triggers.load_cases(ROOT / TRIGGERS)
    path = ROOT / RESULTS
    if not path.is_file():
        return f"Not measured yet. Run `{RERUN}`, then `python3 scripts/build.py`.\n\n"
    data = json.loads(path.read_text(encoding="utf-8"))
    s = data["summary"]
    rows: dict[str, list] = {}
    for c in cases:
        rows.setdefault(c["row"], [])
    by_id = {c["id"]: c for c in cases}
    for r in data["results"]:
        if r["id"] in by_id:
            rows[by_id[r["id"]]["row"]].append((by_id[r["id"]], r))
    lines = [measured_line(data["results"], s), "",
             "| Situation | Skill | Passes when | As expected |", "|---|---|---|---|"]
    first = {c["row"]: c for c in reversed(cases)}
    for label, got in rows.items():
        c0 = first[label]
        skill = f"`{c0['expect'][0]}`" if c0["expect"] else "none"
        when = {"no-edit": "no file changed", "at-most": f"at most {c0.get('max')} copy of the rule is left"}.get(
            c0.get("check"), "that skill started" if c0["expect"] else "none of the pack's skills started")
        if not got:
            lines.append(f"| {label} | {skill} | {when} | not measured |")
            continue
        cell = f"{sum(r['ok'] for _, r in got)}/{len(got)}"
        if c0.get("check"):
            started = started_in(got)
            cell += f"; an expected skill started in {started}" if started else "; no skill started"
            if c0.get("check") == "at-most":
                cell += f"; no file changed in {sum(1 for _, r in got if not r['edited'])}"
        cell = with_dates(cell, row_dates(got, s, latest(data["results"], s)))
        lines.append(f"| {label} | {skill} | {when} | {cell} |")
    lines += ["", shortfall(rows)]
    stale = run_triggers.stale_cases(ROOT, cases, data)
    if stale:
        reasons = sorted(set(stale.values()))
        lines += ["", f"**Out of date:** {len(stale)} of {len(cases)} cases ({'; '.join(reasons[:3])}"
                      f"{'; …' if len(reasons) > 3 else ''}). Run `{run_triggers.RERUN_STALE}`."]
    return "\n".join(lines) + "\n\n"


def with_dates(cell: str, dated: str) -> str:
    """Several dates: their per-date counts replace the pooled count at the start of the cell."""
    if dated.startswith(" · ") and " on " in dated:
        return dated[3:] + (cell[cell.find(";"):] if ";" in cell else "")
    return cell + dated


def row_dates(got: list, s: dict, newest: str) -> str:
    """A row from one date older than the newest says so; a row from several dates gives each date's count."""
    by_date: dict[str, list] = {}
    for _, r in got:
        by_date.setdefault(run_triggers.measured(r).get("date") or s.get("date") or "?", []).append(r["ok"])
    if len(by_date) > 1:
        return " · " + ", ".join(f"{sum(v)}/{len(v)} on {d}" for d, v in sorted(by_date.items()))
    if by_date and next(iter(by_date)) != newest:
        return f" · measured {next(iter(by_date))}"
    return ""


def latest(results: list, s: dict) -> str:
    return max((run_triggers.measured(r).get("date") or s.get("date") or "") for r in results) if results else ""


def measured_line(results: list, s: dict) -> str:
    """One sentence on the environment of every kept run; several dates or versions are all named."""
    m = [run_triggers.measured(r) for r in results]
    def each(key, old):
        return sorted({str(x.get(key) if x else s.get(old)) for x in m}) if m else [str(s.get(old))]
    def version(v):
        g = re.match(r"([\d.]+) \((.+)\)$", v)
        return f"{g.group(2)} {g.group(1)}" if g else v
    dates, claude, models = each("date", "date"), each("claude", "claude"), [x for x in each("model", "model") if x != "None"]
    runs, mode = each("runs", "runs"), each("permission_mode", "permission_mode")
    when = f"on {dates[0]}" if len(dates) == 1 else f"on {', '.join(dates)} (a row measured earlier than {dates[-1]} shows its date)"
    model = f" ({', '.join(models)})" if models else ""
    alone = each("loaded_from", "loaded_from") == [run_triggers.CLEAN]
    beside = "with this pack as a plugin, no user settings" if alone else "with this pack and other skills installed"
    return (f"Measured {when} with {' and '.join(map(version, claude))}{model}, {'/'.join(runs)} fresh `claude -p` runs per case, "
            f"`--permission-mode {'/'.join(mode)}`, {beside}. "
            f"Raw results: [`{RESULTS}`]({RESULTS}).")


def shortfall(rows: dict[str, list]) -> str:
    """The rows that missed in some run, so prose never has to name them by hand."""
    short = []
    for label, got in rows.items():
        what = []
        if got and not all(r["ok"] for _, r in got):
            what.append("result")
        if got and got[0][0].get("check") == "at-most" and started_in(got) < len(got):
            what.append("skill start")
        if what:
            short.append(f'"{label}" ({" and ".join(what)})')
    return f"Missed at least once: {', '.join(short)}." if short else "No row missed."


def readme_with_rates() -> str:
    text = (ROOT / README).read_text(encoding="utf-8")
    if not RATES.search(text):
        return text
    return RATES.sub(lambda m: rates_block(), text, count=1)


def outputs(items: list[dict]) -> dict[str, str]:
    files = {dest: (ROOT / src).read_text(encoding="utf-8") for src, dests in SHARED.items() for dest in dests}
    files.update(manifests())
    files["docs/index.html"] = demo_page(items)
    files[README] = readme_with_rates()
    public = [{k: v for k, v in s.items() if k not in ("body", "folder", "frontmatter")} for s in items]
    catalog = json.dumps({
        "schema": "fp-audit.catalog/v1",
        "repo": REPO_URL,
        "install": {
            "skills_cli": "npx skills add baductugo-bot/first-principles-audit -g -a <agent>",
            "gemini_cli": f"gemini extensions install {REPO_URL}",
            "one_skill": "npx skills add baductugo-bot/first-principles-audit --skill <name>",
            "claude_code": ["/plugin marketplace add baductugo-bot/first-principles-audit",
                            "/plugin install first-principles-audit@first-principles-audit"],
            "offline": "git clone the repo, then ./install.sh",
            "approval": "An agent asks the user before running any install command; skills_cli with -g and gemini_cli install for the whole user account.",
        },
        "output_contract": "skills/first-principles-audit/references/output-contract.md",
        "skills": public,
    }, indent=2, ensure_ascii=False) + "\n"
    files[CATALOG] = catalog
    files[DOCS_CATALOG] = catalog
    lines = [
        "# first-principles-audit",
        "",
        "> Agent skills that check prompts, plans and \"done\" claims against evidence before work ships,",
        "> and keep agent-built rule systems from sprawling. Replies in the user's language.",
        "",
        "Install: `npx skills add baductugo-bot/first-principles-audit -g -a <agent>` (claude-code, codex, cursor, ...)",
        f"Gemini CLI: `gemini extensions install {REPO_URL}`",
        "Both install for the whole user account: an agent asks the user before running either.",
        f"Machine-readable index: {REPO_URL}/blob/main/catalog.json",
        "",
        "## Skills",
        "",
    ]
    for s in public:
        summary = s["output"] or "Picks the right skill and holds the shared principles, language policy and output contract."
        lines.append(f"- [{s['name']}]({REPO_URL}/blob/main/{s['path']}): {summary}")
    lines += [
        "",
        "## Docs",
        "",
        f"- [README]({REPO_URL}/blob/main/README.md): what it is, install, how it triggers",
        f"- [AGENTS.md]({REPO_URL}/blob/main/AGENTS.md): repo map and rules for agents that change this repo",
        f"- [Output contract]({REPO_URL}/blob/main/skills/first-principles-audit/references/output-contract.md)",
        f"- [CONTRIBUTING]({REPO_URL}/blob/main/CONTRIBUTING.md)",
        "",
    ]
    files[LLMS] = "\n".join(lines)
    return files


def stale(rel: str) -> str:
    """The --check message for a generated file that differs from what the build would write."""
    src = next((s for s, dests in SHARED.items() if rel in dests), None)
    fix = f"it is a copy of {src}; put your change there, then run" if src else "run"
    return f"stale {rel}: {fix} python3 scripts/build.py"


def main() -> int:
    check = "--check" in sys.argv[1:]
    items = skills()
    errs = []
    for rel, content in outputs(items).items():
        path = ROOT / rel
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == content:
            continue
        if check:
            errs.append(stale(rel))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            print(f"wrote {rel}")
    errs = lint(items) + errs
    for e in errs:
        print(f"FAIL {e}")
    print(f"build: {len(items)} skills, {len(errs)} problems")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
