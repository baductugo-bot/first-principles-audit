#!/usr/bin/env python3
"""Validate a repository's governance registry (registry.json). Read-only.

Scope: ONE repo with a declared registry. Cross-root discovery without a registry is
inventory.py's job; this script does not scan outside --root.

This docstring is the canonical definition of the rule IDs (governance.md §9 refers here):
  R1 coverage      every file (tracked + untracked, minus ignored) is matched by exactly one
                   artifact; paths are literal (no globs), unique, and exist
  R2 contract      required fields present; layer and status from the fixed vocabularies;
                   purpose is one specific sentence
  R3 no-duplicate  unique ids; one owner per concern; purposes and file *contents* must not
                   overlap (purpose Jaccard; 5-word shingle containment, or >= 25 shared
                   shingles for a copied paragraph, after removing declared fact spans and code
                   idioms such as imports and CLI setup; in .md and .html only prose
                   counts, not code samples, URLs or markup); a file whose text
                   can't be read must declare "binary": true (fail closed)
  R4 communicates  read_by entries are registered ids or built-in actors; a reader id must
                   really mention the artifact (repo path, path relative to the reader, a
                   2+-component path suffix, a root file name, or `mentioned_as`); every
                   `file.md#anchor` reference in a .md file resolves (missing target = error);
                   `mentioned_as` must be the file name, or a stem with '-'/'_' matched as a
                   whole word; audience from a fixed set
  R5 no-contradict each fact has one source; EVERY occurrence in a declared mirror matches it;
                   `forbid` patterns catch other copies (in mirror files too, outside the
                   mirror's own matches; `forbid_except` needs a registered file + reason);
                   every fact has `forbid` or a `forbid_waiver`; waivers and forbid_except
                   entries need {reason, expires, approved_by} and fail once expired;
                   `forbidden_copies` bans volatile values or patterns (optionally per extension,
                   optionally also in the HEAD commit message)
  R6 lifecycle     deprecated/merged artifacts name a registered superseded_by
  R7 evidence      verified_by is {"auto": <file of layer check>, "case": <name of a test in it>}
                   or {"manual": <how>}. The test file must mention the artifact; its marker
                   must be one of BUILTIN_MARKERS; commented-out lines don't count
                   (counted and printed as unverified-by-machine)
  R8 derived       a file may declare "copy_of": <id> (a byte-identical copy, e.g. so a skill
                   stays self-contained) or "generated_by": <id of a check or distribution
                   script>. A copy must equal its source, which is not itself derived, and owns
                   nothing (owns may be empty for any derived file); a generated file needs an automatic verified_by. Derived files are
                   skipped by the R3 overlap and R5 copy checks, because their source is checked

Usage: registry_check.py [--root DIR] [--registry registry.json] [--json]
Exit code: 0 = pass, 1 = contract violations, 2 = registry missing/unreadable.
"""
from __future__ import annotations

import argparse
import datetime
from collections import defaultdict
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _report import Findings, emit  # noqa: E402
from inventory import jaccard, tokens  # noqa: E402  (one shared tokenizer)

LAYERS = {"principle", "rule", "check", "capability", "memory", "doc", "distribution", "meta"}
STATUSES = {"proposed", "active", "deprecated", "merged"}
REQUIRED = ("id", "path", "layer", "purpose", "owns", "audience", "read_by", "verified_by", "status")
ACTORS = {"user", "contributor", "claude-runtime", "claude-plugin-runtime", "agent-runtime", "codex-runtime",
          "cursor-runtime", "gemini-runtime", "github-actions", "github-pages", "llm-crawler", "git", "github"}
AUDIENCES = ACTORS | {"claude", "agents", "subagents", "ci"}
COUNT_WORDS = {"once": "1", "twice": "2", "thrice": "3"}
PURPOSE_SIM = 0.5          # same threshold as inventory.py --threshold (registry fact overlap-threshold)
CONTENT_CONTAIN = 0.5      # share of the smaller file's 5-word shingles found in the other file
MIN_SHINGLES = 40          # ignore tiny files for content overlap
CONTENT_ABS = 25           # shared 5-word shingles that flag a copied paragraph, whatever the file sizes
BUILTIN_MARKERS = {        # the only accepted ways to name a test (registry can't invent its own)
    r'(?:ok|bad) "([^"$]+)"', r'case\("([^"]+)"', r'report\("([^"]+)"', r'^\s*- run: (.+)$', r'^\s*\("([^"]+)"',
}
ANCHOR_RE = re.compile(r"([\w./-]+\.md)#([\w-]+)")


def repo_files(root: Path) -> list[str]:
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, text=True, check=True).stdout
        return sorted({f for f in out.splitlines() if f and (root / f).is_file()})
    except (OSError, subprocess.CalledProcessError):
        return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and ".git" not in p.parts)


def read(root: Path, f: str):
    try:
        return (root / f).read_text(encoding="utf-8", errors="strict")
    except (UnicodeDecodeError, OSError):
        return None


def normalize(v, spec):
    if spec.get("normalize") == "count":
        f = lambda x: re.sub(r"\b(once|twice|thrice)\b", lambda m: COUNT_WORDS[m.group(1)], x.lower())
        return f(v) if isinstance(v, str) else tuple(sorted({f(x) for x in v}))
    if spec.get("normalize") == "words":
        return tuple(sorted(set(re.findall(r"[\w-]+", v if isinstance(v, str) else " ".join(v)))))
    return v


def extract(root: Path, spec: dict, every: bool = False):
    p = root / spec["file"]
    if not p.exists():
        raise ValueError(f"missing file {spec['file']}")
    text = p.read_text(encoding="utf-8", errors="replace")
    if "json" in spec:
        node = json.loads(text)
        for key in spec["json"].split("."):
            node = node[int(key)] if key.isdigit() else node[key]
        return normalize(str(node), spec)
    rx = re.compile(spec["regex"], re.M)
    found = ["->".join(m.groups()) for m in rx.finditer(text)]
    if not found:
        raise ValueError(f"pattern not found in {spec['file']}: {spec['regex']}")
    if spec.get("all"):
        return normalize(tuple(sorted(set(found))), spec)
    if every:
        return [normalize(x, spec) for x in found]
    return normalize(found[0], spec)


def strip_matches(text: str, spec: dict) -> str:
    return re.sub(spec["regex"], " ", text, flags=re.M) if "regex" in spec else text


CODE_IDIOM = re.compile(r"^\s*(?:#!|import |from \S+ import |if __name__ ==|sys\.(?:path\.insert|exit)\(|ap(?: = argparse|\.add_argument)|args = ap\.|def main\(|return emit\()")


DOC_CODE = re.compile(r"```.*?```|`[^`\n]+`|<pre>.*?</pre>|<code>.*?</code>|https?://\S+|<[^>]+>", re.S)


def code_body(f: str, t: str) -> str:
    """Drop language idioms (imports, CLI setup) so shared boilerplate doesn't read as copied logic.
    In docs, compare prose only: commands, code samples, URLs and markup are meant to repeat."""
    if f.endswith((".md", ".html")):
        return DOC_CODE.sub(" ", t)
    if not f.endswith((".py", ".sh")):
        return t
    return "\n".join(l for l in t.splitlines() if not CODE_IDIOM.match(l))


def shingles(text: str, n: int = 5) -> set:
    w = re.findall(r"\w+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def exemption_problem(x) -> str:
    """An exemption is {reason, expires: YYYY-MM-DD, approved_by}; returns what is wrong, or ''."""
    if not isinstance(x, dict):
        return "must be an object {reason, expires, approved_by}"
    if len(str(x.get("reason", ""))) < 15:
        return "needs a reason of at least 15 chars"
    if len(str(x.get("approved_by", ""))) < 3:
        return "needs approved_by (a human)"
    try:
        if datetime.date.fromisoformat(str(x.get("expires"))) < datetime.date.today():
            return f"expired on {x['expires']}; re-review it or remove it"
    except ValueError:
        return "needs expires as YYYY-MM-DD"
    return ""


def valid_alias(path: str, alias: str) -> bool:
    stem = Path(path).stem
    return alias == Path(path).name or (alias == stem and ("-" in stem or "_" in stem))


def mentions(reader_path: str, reader_text: str, art: dict) -> bool:
    p = art["path"]
    rel = os.path.relpath(p, os.path.dirname(reader_path) or ".")
    parts = Path(p).parts
    needles = {p, rel}
    if Path(p).suffix:
        needles.add(Path(p).name)
    for m in art.get("mentioned_as", []):
        if valid_alias(p, m) and re.search(r"(?<![\w-])" + re.escape(m) + r"(?![\w-])", reader_text):
            return True
    if len(parts) >= 2:
        needles |= {"/".join(parts[i:]) for i in range(len(parts) - 1)}
    else:
        needles.add(p)  # root file: its name is its path
    return any(n and n in reader_text for n in needles)


def check(root: Path, reg: dict) -> tuple[Findings, int]:
    errs = Findings()
    add = errs.add
    arts = reg.get("artifacts", [])
    ids = [a.get("id") for a in arts]
    by_id = {a.get("id"): a for a in arts}
    by_path = {a.get("path"): a for a in arts}
    files = repo_files(root)
    raw = {f: read(root, f) for f in files}
    texts = {f: t for f, t in raw.items() if t is not None}
    self_name = reg.get("_self", "registry.json")

    # R2 contract
    for a in arts:
        name = a.get("id", a.get("path"))
        for f in REQUIRED:
            if f == "owns" and (a.get("copy_of") or a.get("generated_by")):
                if a.get("copy_of") and a.get("owns"):
                    add("R8", f"{name}: a copy owns nothing; its source {a['copy_of']} owns the concerns")
                continue
            if a.get(f) in (None, "", [], {}):
                add("R2", f"{name}: missing '{f}'")
        if a.get("layer") and a["layer"] not in LAYERS:
            add("R2", f"{name}: layer '{a['layer']}' not in {sorted(LAYERS)}")
        if a.get("status") and a["status"] not in STATUSES:
            add("R2", f"{name}: status '{a['status']}' not in {sorted(STATUSES)}")
        for au in a.get("audience", []):
            if au not in AUDIENCES:
                add("R2", f"{name}: audience '{au}' not in {sorted(AUDIENCES)}")
        for m in a.get("mentioned_as", []):
            if not valid_alias(a.get("path", "x"), m):
                add("R4", f"{name}: mentioned_as '{m}' must be the file name or a '-'/'_' stem of {a.get('path')}")
        pur = a.get("purpose", "")
        if pur and (len(pur) < 25 or re.search(r"[.!?]\s+\S", pur)):
            add("R2", f"{name}: purpose must be one specific sentence")

    derived = {a.get("path") for a in arts if a.get("copy_of") or a.get("generated_by")}

    # R1 coverage (literal paths only: a glob would let new files in without their own contract)
    for a in arts:
        p = a.get("path", "")
        if any(ch in p for ch in "*?["):
            add("R1", f"{a.get('id')}: glob path '{p}' not allowed; register each file")
        elif p and p not in files:
            add("R1", f"{a.get('id')}: path '{p}' does not exist")
    paths = [a.get("path") for a in arts]
    for p in sorted({x for x in paths if paths.count(x) > 1}):
        add("R1", f"path '{p}' registered more than once; one file, one contract")
    for f in files:
        if f not in by_path:
            add("R1", f"unregistered file: {f}; add an entry for it to {self_name}, copying a neighbouring entry "
                     f"(fields: {', '.join(REQUIRED)})")

    # R3 duplication
    for i in sorted({x for x in ids if ids.count(x) > 1}):
        add("R3", f"duplicate id: {i}")
    owner: dict[str, str] = {}
    for a in arts:
        for c in a.get("owns", []):
            if c in owner and owner[c] != a.get("id"):
                add("R3", f"concern '{c}' owned by both {owner[c]} and {a.get('id')}")
            owner.setdefault(c, a.get("id"))
    for f, t in raw.items():
        if t is None and not by_path.get(f, {}).get("binary"):
            add("R3", f"{f}: content is not readable UTF-8 text, so duplication can't be checked; fix it or declare \"binary\": true")
    specs = defaultdict(list)
    for fact in reg.get("facts", {}).values():
        for spec in [fact.get("source", {}), *fact.get("mirrors", [])]:
            if "file" in spec and "regex" in spec:
                specs[spec["file"]].append(spec)
    def scrubbed(f, t):
        for spec in specs.get(f, []):
            t = strip_matches(t, spec)
        return t
    sh = {f: shingles(code_body(f, scrubbed(f, t))) for f, t in texts.items() if f != self_name}
    for i, a in enumerate(arts):
        for b in arts[i + 1:]:
            if a.get("path") in derived or b.get("path") in derived:
                continue
            s = jaccard(tokens(a.get("purpose", "")), tokens(b.get("purpose", "")))
            if s >= PURPOSE_SIM:
                add("R3", f"purposes overlap {s:.2f}: {a.get('id')} ~ {b.get('id')}")
            sa, sb = sh.get(a.get("path"), set()), sh.get(b.get("path"), set())
            shared = len(sa & sb)
            c = shared / min(len(sa), len(sb)) if min(len(sa), len(sb)) >= MIN_SHINGLES else 0
            if c >= CONTENT_CONTAIN or shared >= CONTENT_ABS:
                add("R3", f"content overlap ({shared} shared 5-word runs, {c:.2f}): {a['path']} ~ {b['path']} (merge, or link instead of copying)")

    # R4 communication
    for name in reg.get("actors", []):
        if name not in ACTORS:
            add("R4", f"actor '{name}' is not a built-in actor {sorted(ACTORS)}")
    for a in arts:
        for r in a.get("read_by", []):
            if r in ACTORS:
                continue
            if r not in by_id:
                add("R4", f"{a.get('id')}: read_by '{r}' is neither a registered id nor a built-in actor")
                continue
            rp = by_id[r].get("path", "")
            if not mentions(rp, texts.get(rp, ""), a):
                add("R4", f"{a.get('id')}: declared read_by {r}, but {rp} never mentions {a.get('path')}")
    for f, t in texts.items():
        if not f.endswith(".md"):
            continue  # anchors are a docs contract; code may hold example strings
        for target, anchor in set(ANCHOR_RE.findall(t)):
            cands = [c for c in files if c == target or c.endswith("/" + target)]
            if not cands:
                add("R4", f"{f}: anchor reference '{target}#{anchor}' points to a file that does not exist")
                continue
            body = texts.get(cands[0], "")
            slugs = {re.sub(r"[^\w\- ]", "", h).strip().lower().replace(" ", "-") for h in re.findall(r"^#+\s+(.*)$", body, re.M)}
            if f'id="{anchor}"' not in body and anchor not in slugs:
                add("R4", f"{f}: anchor '{target}#{anchor}' does not exist")

    # R5 canonical facts
    for name, fact in reg.get("facts", {}).items():
        try:
            truth = extract(root, fact["source"])
        except (ValueError, KeyError, IndexError, json.JSONDecodeError) as e:
            add("R5", f"fact '{name}': source unreadable ({e})")
            continue
        for m in fact.get("mirrors", []):
            try:
                vals = extract(root, m, every=True)
            except (ValueError, KeyError, IndexError, json.JSONDecodeError) as e:
                add("R5", f"fact '{name}': mirror {m.get('file')} unreadable ({e})")
                continue
            for v in (vals if isinstance(vals, list) else [vals]):
                if v != truth:
                    add("R5", f"fact '{name}': {m['file']} says {v!r}, source {fact['source']['file']} says {truth!r}")
        scrub = {fact["source"]["file"]: [fact["source"]]}
        for m in fact.get("mirrors", []):
            scrub.setdefault(m["file"], []).append(m)
        if not fact.get("forbid") and "forbid_waiver" not in fact:
            add("R5", f"fact '{name}': needs forbid patterns for undeclared copies, or a forbid_waiver")
        if "forbid_waiver" in fact and exemption_problem(fact["forbid_waiver"]):
            add("R5", f"fact '{name}': forbid_waiver {exemption_problem(fact['forbid_waiver'])}")
        exempt = fact.get("forbid_except", {})
        for f, ex in exempt.items():
            if f not in by_path:
                add("R5", f"fact '{name}': forbid_except '{f}' is not a registered file")
            elif exemption_problem(ex):
                add("R5", f"fact '{name}': forbid_except '{f}' {exemption_problem(ex)}")
        for pat in fact.get("forbid", []):
            rx = re.compile(pat, re.M)
            for f, t in texts.items():
                if f == self_name or f in exempt or f in derived:
                    continue
                for spec in scrub.get(f, []):
                    t = strip_matches(t, spec) if "regex" in spec else t.replace(str(truth), " ", 1)
                if rx.search(t):
                    add("R5", f"fact '{name}': undeclared copy in {f} (pattern {pat!r}); link to the source or declare a mirror")
    commit_msg = ""
    try:
        commit_msg = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%B"],
                                    capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pass
    for fc in reg.get("forbidden_copies", []):
        rx = re.compile(fc["pattern"], re.M)
        exc = fc.get("except", {})
        if not isinstance(exc, dict):
            add("R5", f"forbidden_copies '{fc['pattern'][:30]}': except must map file -> {{reason, expires, approved_by}}")
            exc = {}
        for f, ex in exc.items():
            if f not in by_path or exemption_problem(ex):
                add("R5", f"forbidden_copies except '{f}': {'not a registered file' if f not in by_path else exemption_problem(ex)}")
        if fc.get("include_commit_message") and commit_msg and rx.search(commit_msg):
            add("R5", f"forbidden text in the HEAD commit message: {fc['reason']}")
        only = tuple(fc.get("only_ext", []))
        for f, t in texts.items():
            if only and not f.endswith(only):
                continue
            m = rx.search(t) if f not in fc.get("except", {}) and f != self_name and f not in derived else None
            if m:
                add("R5", f"forbidden copy in {f}:{t.count(chr(10), 0, m.start()) + 1}: {fc['reason']}")

    # R6 lifecycle
    for a in arts:
        if a.get("status") in ("deprecated", "merged") and a.get("superseded_by") not in by_id:
            add("R6", f"{a.get('id')}: status {a['status']} needs superseded_by pointing to a registered id")

    # R8 derived files
    for a in arts:
        name, src, gen = a.get("id"), a.get("copy_of"), a.get("generated_by")
        if src:
            s = by_id.get(src)
            if s is None:
                add("R8", f"{name}: copy_of '{src}' is not a registered id")
            elif s.get("copy_of") or s.get("generated_by"):
                add("R8", f"{name}: copy_of '{src}' is itself derived; copy from the real source")
            elif raw.get(a.get("path")) != raw.get(s.get("path")):
                add("R8", f"{name}: {a.get('path')} differs from its source {s.get('path')}; regenerate the copy (in this repo: edit the source, then run python3 scripts/build.py)")
        if gen:
            g = by_id.get(gen)
            if g is None or g.get("layer") not in ("check", "distribution"):
                add("R8", f"{name}: generated_by '{gen}' must be a registered check or distribution script")
            if not (isinstance(a.get("verified_by"), dict) and "auto" in a["verified_by"]):
                add("R8", f"{name}: a generated file needs an automatic verified_by that proves it is current")

    # R7 evidence
    manual = 0
    for a in arts:
        v = a.get("verified_by")
        if isinstance(v, dict) and "auto" in v:
            tgt, case = v["auto"], v.get("case", "")
            marker = reg.get("test_markers", {}).get(tgt)
            if marker and marker not in BUILTIN_MARKERS:
                add("R7", f"{a.get('id')}: test_markers for '{tgt}' must be one of the built-in markers")
                continue
            if tgt not in by_path or by_path[tgt].get("layer") != "check" or tgt == self_name:
                add("R7", f"{a.get('id')}: verified_by auto '{tgt}' must be a registered file of layer 'check'")
            elif not marker:
                add("R7", f"{a.get('id')}: '{tgt}' has no test_markers entry, so its test names can't be resolved")
            else:
                live = "\n".join(l for l in texts.get(tgt, "").splitlines() if not l.lstrip().startswith("#"))
                names = [m.group(1) for m in re.finditer(marker, live, re.M)]
                if len(case) < 8 or not any(case in n for n in names):
                    add("R7", f"{a.get('id')}: case '{case}' is not (part of) a live test name in {tgt}")
                elif tgt != a.get("path") and not mentions(tgt, texts.get(tgt, ""), a):
                    add("R7", f"{a.get('id')}: test file {tgt} never references {a.get('path')}, so it can't be its evidence")
        elif isinstance(v, dict) and v.get("manual"):
            manual += 1
        elif v not in (None, "", {}):
            add("R7", f"{a.get('id')}: verified_by must be {{'auto','case'}} or {{'manual'}}, got {v!r}")
    return errs, manual + 1000 * sum(1 for f in reg.get("facts", {}).values() if f.get("forbid_waiver"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--registry", default="registry.json")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    try:
        reg = json.loads((root / args.registry).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"registry unreadable: {root / args.registry}: {e}", file=sys.stderr)
        return 2
    reg["_self"] = args.registry
    errs, packed = check(root, reg)
    manual, waived = packed % 1000, packed // 1000
    n = len(reg.get("artifacts", []))
    summary = (f"registry: {n} artifacts, {len(reg.get('facts', {}))} facts, {len(errs)} violations, "
               f"{manual} manual-only verifications, {waived} forbid waivers")
    return emit(errs, summary, args.json, manual_verifications=manual, forbid_waivers=waived)


if __name__ == "__main__":
    sys.exit(main())
