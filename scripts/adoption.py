#!/usr/bin/env python3
"""Print the adoption funnel of this repo from public GitHub numbers. Read-only.

  reach         unique visitors and unique cloners over the last 14 days (GitHub traffic API;
                needs push access to the repo, otherwise reported as unknown)
  adoption      new forks over the same 14 days (from the fork list), and the change in stars
                since the previous snapshot in --history (GitHub no longer lists who starred when)
  contribution  people other than the owner who opened issues or pull requests in 90 days,
                and audit-miss reports, the feedback the skills ask for

  fork_rate          new forks / unique visitors
  clone_rate         unique cloners / unique visitors
  contribution_rate  outside contributors in 90 days / total forks

Install counts from `npx skills` and plugin marketplaces are not public, so they are not here.
It sends no data about you: the script only reads through the `gh` CLI.

Usage: adoption.py [--repo OWNER/NAME] [--history FILE.jsonl] [--json]
  --history appends this snapshot to a local JSON-lines file and reports the change since the
  previous line. Keep that file out of the repo.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys

DEFAULT_REPO = "baductugo-bot/first-principles-audit"


def gh(path: str, accept: str = "application/vnd.github+json"):
    r = subprocess.run(["gh", "api", "-H", f"Accept: {accept}", path], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def since(days: int) -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)


def stamp(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def ratio(a, b):
    return round(a / b, 3) if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b else None


def funnel(repo: str) -> dict:
    info = gh(f"repos/{repo}")
    if info is None:
        raise SystemExit(f"cannot read repos/{repo}; is `gh` installed and logged in, and does the repo exist?")
    owner = info["owner"]["login"]
    views = gh(f"repos/{repo}/traffic/views") or {}
    clones = gh(f"repos/{repo}/traffic/clones") or {}
    cutoff = since(14)
    forks = gh(f"repos/{repo}/forks?sort=newest&per_page=100")
    new_forks = None if forks is None else sum(1 for f in forks if stamp(f["created_at"]) >= cutoff)
    capped = forks is not None and len(forks) == 100 and new_forks == 100
    q = since(90).date().isoformat()
    found = gh(f"search/issues?q=repo:{repo}+created:>={q}+-author:{owner}&per_page=100") or {}
    outside = {i["user"]["login"] for i in found.get("items", [])}
    misses = gh(f"search/issues?q=repo:{repo}+label:audit-miss&per_page=1") or {}
    visitors = views.get("uniques")
    return {
        "repo": repo,
        "measured_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "stars": info["stargazers_count"],
        "forks": info["forks_count"],
        "watchers": info.get("subscribers_count"),
        "reach_14d": {"unique_visitors": visitors, "unique_cloners": clones.get("uniques")},
        "adoption_14d": {"new_forks": new_forks, "new_forks_at_least": capped},
        "contribution_90d": {"outside_contributors": len(outside), "audit_miss_reports": misses.get("total_count")},
        "rates": {
            "fork_rate": ratio(new_forks, visitors),
            "clone_rate": ratio(clones.get("uniques"), visitors),
            "contribution_rate": ratio(len(outside), info["forks_count"]),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--history", help="local JSON-lines file of earlier snapshots")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if not shutil.which("gh"):
        print("adoption: needs the GitHub CLI (gh) on PATH, logged in", file=sys.stderr)
        return 2
    f = funnel(args.repo)
    f["since_previous"] = None
    if args.history:
        try:
            lines = [json.loads(l) for l in open(args.history, encoding="utf-8") if l.strip()]
        except OSError:
            lines = []
        prev = next((l for l in reversed(lines) if l.get("repo") == f["repo"]), None)
        if prev:
            days = (stamp(f["measured_at"]) - stamp(prev["measured_at"])).total_seconds() / 86400
            f["since_previous"] = {"days": round(days, 1), "stars": f["stars"] - prev["stars"], "forks": f["forks"] - prev["forks"]}
        with open(args.history, "a", encoding="utf-8") as out:
            out.write(json.dumps({k: v for k, v in f.items() if k != "since_previous"}) + "\n")
    if args.json:
        print(json.dumps(f, indent=2))
        return 0
    r, a, c, rate = f["reach_14d"], f["adoption_14d"], f["contribution_90d"], f["rates"]
    unknown = lambda v: "unknown" if v is None else v
    print(f"{f['repo']} at {f['measured_at']}: {f['stars']} stars, {f['forks']} forks")
    print(f"reach 14d:        {unknown(r['unique_visitors'])} unique visitors, {unknown(r['unique_cloners'])} unique cloners")
    forks14 = unknown(a["new_forks"]) if not a["new_forks_at_least"] else f"{a['new_forks']}+"
    print(f"adoption 14d:     {forks14} new forks")
    if f["since_previous"]:
        d = f["since_previous"]
        print(f"since previous:   {d['stars']:+} stars, {d['forks']:+} forks in {d['days']} days")
    print(f"contribution 90d: {c['outside_contributors']} outside contributors, {unknown(c['audit_miss_reports'])} audit-miss reports")
    print(f"rates:            fork {unknown(rate['fork_rate'])}, clone {unknown(rate['clone_rate'])}, contribution {unknown(rate['contribution_rate'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
