#!/usr/bin/env python3
"""Governance inventory for agent instruction artifacts (read-only).

Scans skill, agent and instruction files and reports:
  - duplicate names (same name at different real paths: copy vs diverged)
  - overlapping descriptions (token Jaccard >= threshold)
  - instruction files over a line budget
  - broken symlinks and broken relative links inside skills/agents
  - --query: rank existing artifacts by purpose keywords (the sprawl-gate search)

Stdlib only. Never modifies anything.

Usage:
  inventory.py [ROOT ...] [--query "keywords"] [--threshold 0.5] [--budget 150]
               [--max-depth 8] [--json] [--out FILE]
Default roots: global skills/agents dirs (~/.claude and $CLAUDE_CONFIG_DIR) + cwd.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

INSTRUCTION_NAMES = {"CLAUDE.md", "AGENTS.md", "GEMINI.md", "CLAUDE.local.md"}
SKIP_DIRS = {
    ".git", "node_modules", ".trash", "archive", "backups", "dist", "build", ".next",
    "__pycache__", ".venv", "venv", ".cache", "cache", "file-history", "paste-cache",
    "transcripts", "shell-snapshots", "projects", "telemetry", "sessions",
}
SKIP_SUFFIXES = (".npm-cache", ".npm-logs", ".staging", ".tmp", ".bin")
STOP = set("""
a an the and or of to in on for with by from as is are be use used using when this that it its
into via any all not no can may will your you their them they than then also etc e g ie
và của cho các những được khi là có một này đó với trong để từ theo hoặc không thì người
skill skills agent agents claude code use user users file files based
""".split())
LINK_RE = re.compile(r"\]\(((?!https?:|mailto:|#)[^)\s#]+)(?:#[^)]*)?\)")
TOKEN_RE = re.compile(r"[^\W\d_][\w-]{2,}", re.UNICODE)


def tokens(text: str) -> set[str]:
    return {t for t in (m.group(0).lower() for m in TOKEN_RE.finditer(text)) if t not in STOP}


def parse_frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    meta, key = {}, None
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            meta[key] = val.strip("\"'") if val not in ("|", ">", ">-", "|-") else ""
        elif key and line.startswith((" ", "\t")):
            meta[key] = (meta[key] + " " + line.strip()).strip()
    return meta


def classify(path: Path) -> str | None:
    name = path.name
    if name == "SKILL.md":
        return "skill"
    if name in INSTRUCTION_NAMES:
        return "instruction"
    parent = path.parent.name
    if path.suffix == ".md" and parent == "agents":
        return "agent"
    if path.suffix in (".md", ".mdc") and parent == "rules" and path.parent.parent.name in (".claude", ".cursor"):
        return "rule"
    return None


def walk(root: Path, max_depth: int, broken: list):
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        d = Path(dirpath)
        if len(d.parts) - root_depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = [
            n for n in dirnames
            if n not in SKIP_DIRS and not n.endswith(SKIP_SUFFIXES) and "backup" not in n.lower()
        ]
        for n in dirnames + filenames:
            p = d / n
            if p.is_symlink() and not p.exists():
                broken.append({"kind": "symlink", "path": str(p), "target": os.readlink(p)})
        for n in filenames:
            p = d / n
            kind = classify(p)
            if kind:
                yield p, kind


def load(path: Path, kind: str) -> dict | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    meta = parse_frontmatter(text)
    name = meta.get("name") or (path.parent.name if kind == "skill" else path.stem if kind in ("agent", "rule") else str(path.parent))
    desc = meta.get("description", "")
    if not desc and kind in ("instruction", "rule"):
        body = re.sub(r"^---.*?\n---", "", text, flags=re.S)
        desc = " ".join(l.strip("# ").strip() for l in body.splitlines()[:40] if l.strip())[:800]
    return {
        "kind": kind,
        "name": name,
        "path": str(path),
        "real": str(path.resolve()),
        "lines": text.count("\n") + 1,
        "sha": hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:10],
        "description": desc,
        "_tokens": tokens(f"{name} {desc}"),
        "_text": text,
    }


def check_links(item: dict, broken: list):
    if item["kind"] not in ("skill", "agent"):
        return
    base = Path(item["path"]).parent
    for m in LINK_RE.finditer(item["_text"]):
        target = m.group(1)
        if target.startswith(("/", "~", "<")) or "{" in target:
            continue
        if not (base / target).exists():
            broken.append({"kind": "link", "path": item["path"], "target": target})


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def overlaps(items: list, threshold: float) -> list:
    index = defaultdict(set)
    for i, it in enumerate(items):
        for t in it["_tokens"]:
            index[t].add(i)
    seen, out = set(), []
    for i, it in enumerate(items):
        cands = set()
        for t in it["_tokens"]:
            if len(index[t]) < 200:  # very common tokens add noise and cost
                cands |= index[t]
        for j in cands:
            if j <= i or (i, j) in seen:
                continue
            seen.add((i, j))
            other = items[j]
            if it["real"] == other["real"] or it["kind"] != other["kind"]:
                continue
            s = jaccard(it["_tokens"], other["_tokens"])
            if s >= threshold:
                out.append({"score": round(s, 2), "a": it["path"], "b": other["path"],
                            "a_name": it["name"], "b_name": other["name"]})
    return sorted(out, key=lambda x: -x["score"])


def default_roots() -> list[Path]:
    roots = []
    homes = [Path.home() / ".claude"]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        homes.append(Path(os.environ["CLAUDE_CONFIG_DIR"]))
    for h in homes:
        for sub in ("skills", "agents", "rules"):
            if (h / sub).exists():
                roots.append(h / sub)
        for f in INSTRUCTION_NAMES:
            if (h / f).exists():
                roots.append(h / f)
    roots.append(Path.cwd())
    return roots


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("roots", nargs="*")
    ap.add_argument("--query")
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--budget", type=int, default=150, help="line budget for instruction/rule files")
    ap.add_argument("--skill-budget", type=int, default=250)
    ap.add_argument("--max-depth", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()

    roots = [Path(r).expanduser() for r in args.roots] or default_roots()
    missing = [str(r) for r in roots if args.roots and not r.is_dir()]
    if missing:
        print(f"inventory: not a directory: {', '.join(missing)}", file=sys.stderr)
        return 2
    broken, items, seen_paths = [], [], set()
    for root in roots:
        if root.is_file():
            pairs = [(root, classify(root) or "instruction")]
        elif root.is_dir():
            pairs = walk(root, args.max_depth, broken)
        else:
            continue
        for p, kind in pairs:
            key = str(p.resolve())
            if (key, str(p)) in seen_paths:
                continue
            seen_paths.add((key, str(p)))
            it = load(p, kind)
            if it:
                items.append(it)

    # Same real file reached via several paths (symlinks) counts once for analysis.
    uniq = {}
    for it in items:
        uniq.setdefault(it["real"], it)
    canon = list(uniq.values())
    for it in canon:
        check_links(it, broken)

    by_name = defaultdict(list)
    for it in canon:
        if it["kind"] in ("skill", "agent"):
            by_name[(it["kind"], it["name"].lower())].append(it)
    dup_names = []
    for (kind, name), group in sorted(by_name.items()):
        if len(group) > 1:
            shas = {g["sha"] for g in group}
            dup_names.append({"kind": kind, "name": name,
                              "status": "identical-copies" if len(shas) == 1 else "diverged",
                              "paths": [g["path"] for g in group]})

    over_budget = [
        {"path": it["path"], "kind": it["kind"], "lines": it["lines"],
         "budget": args.skill_budget if it["kind"] == "skill" else args.budget}
        for it in canon
        if it["lines"] > (args.skill_budget if it["kind"] == "skill" else args.budget)
        and it["kind"] in ("skill", "instruction", "rule")
    ]
    over_budget.sort(key=lambda x: -x["lines"])
    pairs = overlaps(canon, args.threshold)

    query_hits = []
    if args.query:
        q = tokens(args.query)
        for it in canon:
            s = len(q & it["_tokens"]) / len(q) if q else 0
            if s > 0:
                query_hits.append({"score": round(s, 2), "kind": it["kind"], "name": it["name"],
                                   "path": it["path"], "description": it["description"][:160]})
        query_hits.sort(key=lambda x: -x["score"])
        query_hits = query_hits[:15]

    counts = defaultdict(int)
    for it in canon:
        counts[it["kind"]] += 1
    report = {
        "roots": [str(r) for r in roots],
        "counts": dict(counts),
        "duplicate_names": dup_names,
        "overlapping_descriptions": pairs,
        "over_budget": over_budget,
        "broken": broken,
        "query": args.query,
        "query_hits": query_hits,
    }

    out = json.dumps(report, ensure_ascii=False, indent=2) if args.json else render_md(report, args)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(out, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(out)
    return 0


def render_md(r: dict, args) -> str:
    L = ["# Governance inventory", "", "Roots: " + ", ".join(f"`{x}`" for x in r["roots"]), "",
         "Counts: " + ", ".join(f"{k}={v}" for k, v in sorted(r["counts"].items())), ""]
    if r["query"]:
        L += [f"## Sprawl-gate search: `{r['query']}`", ""]
        if r["query_hits"]:
            L += ["| score | kind | name | path |", "|---|---|---|---|"]
            L += [f"| {h['score']} | {h['kind']} | {h['name']} | `{h['path']}` |" for h in r["query_hits"]]
            L += ["", "Hint: a score of 0.5 or more means extend that artifact instead of creating a new one."]
        else:
            L += ["No existing artifact matches. New artifact may pass gate Q2."]
        L.append("")
    L += [f"## Duplicate names ({len(r['duplicate_names'])})", ""]
    for d in r["duplicate_names"]:
        L.append(f"- **{d['kind']} `{d['name']}`**: {d['status']}")
        L += [f"  - `{p}`" for p in d["paths"]]
    L += ["", f"## Overlapping descriptions ≥ {args.threshold} ({len(r['overlapping_descriptions'])})", ""]
    for p in r["overlapping_descriptions"][:60]:
        L.append(f"- {p['score']} · `{p['a_name']}` ↔ `{p['b_name']}`  \n  `{p['a']}`  \n  `{p['b']}`")
    if len(r["overlapping_descriptions"]) > 60:
        L.append(f"- … {len(r['overlapping_descriptions']) - 60} more (use --json)")
    L += ["", f"## Over line budget ({len(r['over_budget'])})", ""]
    L += [f"- {o['lines']}/{o['budget']} lines · {o['kind']} · `{o['path']}`" for o in r["over_budget"][:40]]
    L += ["", f"## Broken symlinks / links ({len(r['broken'])})", ""]
    L += [f"- {b['kind']}: `{b['path']}` → `{b['target']}`" for b in r["broken"][:60]]
    L += ["", "Next: cluster by layer (references/governance.md §1), propose a merge plan, wait for the user's approval."]
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
