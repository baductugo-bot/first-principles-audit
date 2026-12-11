#!/usr/bin/env python3
"""Mask personal details in the free text that trigger evals save (a run's reply and its file diff).

The text comes from a live agent, so a path can show up in any shape: shortened, rewritten, URL- or
JSON-encoded, from another OS. Guessing path shapes always misses the next one and hides text a reader
needs (/etc/hosts, a /verify-done command). What must not be published is a closed set, so it is
replaced exactly, in whatever shape it appears:
  1. the fixture, temp and home folders, by readable names (<fixture>, <tmp>, ~);
  2. every name this machine knows its owner by (user name, full name, host) and the words
     listed in $FP_AUDIT_PRIVATE_WORDS, by <user> / <host> / <private>;
  3. any email address that is not an example or noreply one, by <email>;
  4. the temp roots a publish check looks for (the macOS private tmp and var folders roots, and Windows Temp), by <tmp>;
  5. the name after any Users/ or home/ folder, or after ~, by <user>, for paths from other machines.

This file is not a measurement input: masking never changes which skill started or which file changed,
so a change here never makes evals/results.json stale. To apply a stricter mask to saved results
without a new measurement, run `python3 evals/redact.py evals/results.json`.
"""
from __future__ import annotations

import functools
import getpass
import json
import os
import re
import socket
import sys
import tempfile
from pathlib import Path

STOP = r"\s`'\"()<>\[\]{}|,;"
EMAIL = re.compile(r"(?i)[\w.+%-]+@(?!example\.|users\.noreply\.)[\w-]+(?:\.[\w-]+)+")
TEMP_ROOT = re.compile(rf"(?i)(?<![\w~.-])(?:/private)?/(?:var/folders|tmp)(?![\w-])[^{STOP}]*|(?<![\w-])[a-z]:[\\/](?:windows[\\/])?temp(?![\w-])[^{STOP}]*")
# A name may hold spaces only when a separator follows it ("C:\\Users\\Bob Smith\\x"), so prose after
# "/Users/<name> is empty" is not swallowed.
NAME = rf"[^/\\%{STOP}]+(?:[ \u00a0][^/\\%{STOP}]+)*(?=\\?[/\\]|%2F|%5C)|[^/\\%{STOP}]+"
USER_DIR = re.compile(rf"(?i)(?:(?<![\w-])|(?<=%2F)|(?<=%5C))(users|home)(\\?[/\\]|%2F|%5C)(?!<)(?:{NAME})")
TILDE_USER = re.compile(r"(?<![\w~])~(?!<)[A-Za-z][\w.-]*(?=[/\\])")
FIELDS = ("reply", "diff")


def known(cwd: str | None) -> list[tuple[str, str]]:
    """The fixture, the temp root and the home folder, raw and resolved, longest first."""
    pairs = [(cwd, "<fixture>"), (tempfile.gettempdir(), "<tmp>"), (str(Path.home()), "~")]
    found = {(p, m) for raw, m in pairs if raw for p in (raw, str(Path(raw).resolve()))}
    return sorted(found, key=lambda x: -len(x[0]))


PRIVATE_ENV = "FP_AUDIT_PRIVATE_WORDS"


def listed_words() -> list[str]:
    """The words the owner listed in $FP_AUDIT_PRIVATE_WORDS."""
    return [w.strip() for w in re.split(r"[,\n]", os.environ.get(PRIVATE_ENV, "")) if len(w.strip()) >= 3]


def public_file_words() -> list[str]:
    """What a public file is checked for. On a GitHub Actions runner only the listed words: the runner's own user
    and host names ("runner") are ordinary words there and no one's secret. Anywhere else, every name
    the machine knows its owner by as well, so a contributor's own name can't slip into a file."""
    return listed_words() if on_ci() else [n for n, _ in private_words()]


def full_name() -> str:
    """The account's full name (the first GECOS field), or "" where there is none."""
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    except (ImportError, KeyError, AttributeError):
        return ""


def name_tokens() -> set[str]:
    """Each part of the full name of 3 or more letters, so a given name alone is caught too. Checks match
    these only as whole words: as substrings, a short name would match inside ordinary words."""
    return {t for t in re.split(r"[\s,.]+", full_name()) if len(t) >= 3}


def on_ci() -> bool:
    """True on a GitHub Actions runner. Not $CI: many local tools set CI=1, which would quietly turn off
    the check for this machine's own names."""
    return os.environ.get("GITHUB_ACTIONS") == "true"


@functools.lru_cache(maxsize=1)
def private_words() -> tuple[tuple[str, str], ...]:
    """Every name this machine knows its owner by, plus the words the owner lists outside the repo.

    The user name, the account's full name, the host name and its short form, and the comma- or
    newline-separated words in $FP_AUDIT_PRIVATE_WORDS (an organisation name, a client: words that must
    never be written into a public repo, even as a test). The git author name is left out: every commit
    publishes it anyway."""
    names = {(getpass.getuser(), "<user>")}  # the home folder itself is masked by known()
    names |= {(n, "<user>") for n in [full_name(), *name_tokens()]}
    host = socket.gethostname()
    names |= {(host, "<host>"), (host.split(".")[0], "<host>")}
    names |= {(w, "<private>") for w in listed_words()}
    return tuple(sorted({(n.strip(), m) for n, m in names if len(n.strip()) >= 3}, key=lambda x: -len(x[0])))


def identities() -> list[tuple[re.Pattern, str]]:
    """private_words() as whole-word, case-insensitive patterns, longest first."""
    return [(re.compile(rf"(?i)(?<![^\W_]){re.escape(n)}(?![^\W_])"), m) for n, m in private_words()]


def masked(text: str, cwd: str | None = None, limit: int | None = None) -> str:
    """Replace the closed set of personal details (see the module notes); cut at `limit` without splitting
    a placeholder. Idempotent."""
    for p, m in known(cwd):
        if len(re.findall(r"[/\\]", p)) >= 3:  # a deep, specific folder: replace it wherever it appears
            text = text.replace(p, m)
        else:  # a short root such as Linux's /tmp: only as a whole path, not inside a URL or src/tmp
            text = re.sub(rf"(?<![\w.~-]){re.escape(p)}(?![\w-])", m, text)
    text = EMAIL.sub("<email>", text)  # before names, so a listed word inside an address leaves no half email
    for pattern, m in identities():
        text = pattern.sub(m, text)
    text = TEMP_ROOT.sub(lambda hit: "<tmp>" + hit.group()[len(hit.group().rstrip(".:!?")):], text)
    text = USER_DIR.sub(lambda hit: f"{hit.group(1)}{hit.group(2)}<user>", text)
    text = TILDE_USER.sub("~<user>", text)
    if limit is not None and len(text) > limit:
        text = re.sub(r"<[a-z]*$", "", text[:limit])  # only a placeholder cut in half
    return text


def remask(path: Path) -> int:
    """Re-apply masked() to every saved reply and diff; return how many fields changed."""
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for run in data.get("results", []):
        for field in FIELDS:
            if isinstance(run.get(field), str) and masked(run[field]) != run[field]:
                run[field] = masked(run[field])
                changed += 1
    if changed:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    return changed


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 evals/redact.py evals/results.json")
    print(f"redact: {remask(Path(sys.argv[1]))} saved fields re-masked")
