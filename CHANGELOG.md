# Changelog

## Unreleased

- `install.sh` compares `settings.json` right before it replaces the file, and starts again if another program changed it
  meanwhile. A change made in the instant between that check and the replacement can still be lost. You may notice: a
  failed write prints one line instead of a traceback (it exits 1, as before); a new `settings.json` gets mode 600 (was
  644 with the usual umask); and a `settings.json` that links into a folder you cannot write to is now refused.

## 1.2.0 — 2026-12-26
- `grill-plan` has twelve checks. P1 also asks that each request traces to an acceptance check, and P6 that the live
  state is read again right before acting. New: P11, every result has a next step, and P12, an unknown state is named
  and holds the part it touches. They come from a spec that passed its checks while a request had no check, most
  results led nowhere, and a setting it did not know was skipped in silence.
- `verify-done` has a check V7: who else writes each file the work writes, and was a second writer or a damaged input
  tried? A tool passed its tests and several audits while it could write over somebody else's change. For this check the
  `fp-auditor` agent may damage or write to its own copy in a new temp folder; the real files stay read-only for it.
- The audit block has a `Use` line under the verdict: `READY`, `LIMITED` or `NOT-READY`, and what not to rely on. `GAPS`
  alone did not say whether the work can be used now. The three verdicts stay as they were, and a block without the line
  is still valid. `contract_check.py` (C9) refuses a value that the gaps do not support, and another line between
  the verdict and the gaps that gives one of the three values in capitals right after a short key, such as `Status: READY`.
- Trigger runs: `--clean` also turns off your claude.ai connectors and your other MCP servers. A connector had stopped a
  measurement at its first run.

## 1.1.0 — 2026-12-24
- The skills now know their companions. `references/companions.md` names the separate skills an audit may
  need (`outcome-rubric` for scored choices, a UX audit skill for screens), what is handed over and back,
  and what to do when one is missing: look for an installed skill with the same job, then offer a scan
  of the local skills or a GitHub search. The router, `grill-plan`, `verify-done`, `audit-75` and
  `first-principles-coach` point to it. Nothing is installed without the user's yes.
- `sprawl-gate` asks which rule stays when a new rule contradicts an existing one, and edits nothing
  until then. The two trigger cases for this now fail on any edit; before, replacing the old rule passed.
- `fp-auditor` no longer starts commands that wait for input, and reports the ID of a command that is
  still running when it replies.
- Trigger runs: the empty `.claude/.cc-writes` folder that newer Claude Code versions make in the working
  folder no longer counts as an edit by the agent, and `--clean` measures this pack without your user
  settings. A run that ends in an API error, such as a usage limit, now stops the measurement instead of
  being scored.
- `verify-done` gets `scripts/done_gate.py`: `mark` fingerprints the git worktree after the last
  check, and an optional Stop hook (`./install.sh --evidence-gate`) blocks a stop once when files
  changed after that mark (D2) or when `verify-done` ran and the reply lacks a valid audit block
  (D3). Ideas adapted from gstack's skill contracts and review fingerprint, rebuilt in standard-library
  Python with no state file.
- The Stop hook that `./install.sh --evidence-gate` writes now fails open: if the gate script is
  moved or deleted, the hook exits 0 instead of blocking every stop. Running `--evidence-gate` again
  replaces an entry written by the earlier version.

## 1.0.0 — 2026-12-10
- Eight self-contained skills: `first-principles-audit` (router), `verify-done`, `clarify-intent`,
  `grill-plan`, `debrief-repeat`, `first-principles-coach`, `sprawl-gate` and `audit-75`. Each installs
  alone with `npx skills add baductugo-bot/first-principles-audit --skill <name>`.
- Replies follow the user's language; the output contract keys (`Goal`, `Verdict`, `Gaps`,
  `Assumptions`, `Next`) stay in English and are machine-checked.
- Thinking tools from Untools are linked per skill, with a full map in `first-principles-coach`.
- Scripts: `inventory.py`, `registry_check.py` (rules R1–R8, including derived copies),
  `contract_check.py` (C1–C8, with Vietnamese, English and Chinese hearsay patterns),
  `repeat_intent.py` (opt-in hook), `scripts/build.py` (shared copies, `catalog.json`, `llms.txt`,
  layout lint) and `scripts/adoption.py` (public adoption funnel).
- Manifests for Claude Code, Codex, Cursor and Gemini CLI; `AGENTS.md`; demo page in `docs/`;
  issue forms for audit misses, proposals and bugs; trigger evals in `evals/`.
- `install.sh` touches only symlinks that point into its own clone, keeps other hooks that share a
  group with its hook, writes `settings.json` only when something changes, skips settings shapes it
  does not understand, and moves a hook left at the old path on a plain install.
- Check scripts exit 2 when they cannot run (unreadable input, missing CLI, unknown case id), so
  exit 1 always means "violations found". `tests/run.sh` fails when a case file crashes, and checks
  that every test case named in `registry.json` ran.
- `clarify-intent` is called by name: for a prompt review, or before a fuzzy request goes to
  another agent. Claude Code did not load the skill on its own. On a vague prompt that fit several
  files it held back in most runs but not all: on 2026-12-11 the `vi-vague-wide` case edited all
  four pages in one of two runs in each of three full measurements, and in neither run of the
  fourth, which is the one saved. The README table shows only the saved measurement. The skill now decides by
  the cost of a wrong guess.
- Trigger cases can carry their own project files and pass on behaviour: `"check": "no-edit"`
  (nothing changed) or `"check": "at-most"` (a rule left at most once). The "add a rule" cases now
  hold an existing rule in CLAUDE.md, in AGENTS.md, or a contradicting one. Every run starts in a
  fresh temp folder that is removed afterwards; timeouts are misses, malformed cases exit 2.
  Results keep a diff of what the agent wrote and the claude version.
- `sprawl-gate` gained a step for a rule that already lives in another file: name it, offer an
  import (`@AGENTS.md`) or a move, never copy the text, and edit nothing when nobody can answer.
- Public-repo basics: a before/after image at the top of both READMEs, "How it compares" and
  "Make it yours" sections, `SECURITY.md`, `CODE_OF_CONDUCT.md`, and `license: MIT` in every
  SKILL.md so a single-skill install keeps its license (lint L9). GitHub topics come from the
  `keywords` in `.claude-plugin/plugin.json`, checked by a test.
- Agent-facing wording checked against blind readers: the "Don't publish or spend" rule in `AGENTS.md` also covers pull requests,
  repository settings, global installs and the trigger eval (it spends model quota); `GEMINI.md`
  points contributors to `AGENTS.md`; the router handles the VAGUE-INTENT notice; install lines name
  `-g -a <agent>` and Gemini CLI instead of "any agent" (`catalog.json` keys `skills_cli`, `gemini_cli`);
  the README states the eval's permission mode and hedges what was only observed in our runs.
  `evals/run_triggers.py` takes `--permission-mode` and refuses the no-edit and at-most cases without it (or with `default`).
- `AGENTS.md` keeps only the rules no check can enforce (run the tests last, `sprawl-gate` first,
  don't publish or spend). The registry and lint messages now name the fix (R1, R8, L4), with tests,
  instead of repeating the rules in prose. `README.vi.md` gained a privacy section.
- Trigger rates come from saved evidence: `run_triggers.py --save evals/results.json` stores the
  results with a hash of every file under `skills/`, `agents/` and `.claude-plugin/`, of
  `run_triggers.py` and of each case. The folders are walked, so a new file is hashed without
  editing a list. `scripts/build.py` prints the README table, the rows that missed and any file
  changed since the measurement, and a test fails until it is measured again. `--save` refuses
  when the profile's skills are not links to this checkout, unless `--plugin-dir .` loads it.
  `tests/run.sh` points HOME and CLAUDE_CONFIG_DIR into its temp dir, and `install.sh` refuses a
  HOME other than the account's own when CLAUDE_CONFIG_DIR is outside it. Prose no longer copies rates: a test scans the READMEs,
  the demo, CONTRIBUTING, AGENTS.md, `llms.txt` and every skill's Markdown for shares such as `N/M`,
  "N of M", percentages and "about half" next to a word about runs or starting, and for frequency
  words such as "usually" or "thường" before a verb like "starts". `sprawl-gate` gained a
  "found it in another file?" step for the AGENTS.md "add a rule" case, and its description now
  opens with that trigger (a rule asked for in CLAUDE.md may already live in another rule file);
  the README table shows how that case does in the latest saved results (earlier runs were not saved). The at-most check now scores one hit per line where a match begins, instead of one per
  regex match, so a
  replaced rule that names its words twice on one line counts once. Two rules written on one line
  also count once; the README says so. The "started" note counts any expected skill, the router
  included.
- Scoped re-measurement: `run_triggers.py --stale --save` reruns only the stale cases and merges
  them; how a case is judged stale, and when a merge is refused, is in the README "Trigger rates"
  section. Each saved run now carries its environment, raw skill names, turns, stop reason and the
  start of its last reply. `evals/redact.py` masks that text. The first live run showed agents
  writing paths in shapes no list of path patterns keeps up with, so it replaces the closed set of
  personal details instead, in any shape: the fixture, temp and home folders, the owner's user,
  full and host names (each part of the full name too), emails, temp roots, the name after `Users/`, `home/` or `~`, and the words
  in `FP_AUDIT_PRIVATE_WORDS`, a list kept outside the repo. It is not a
  measurement input, so a stricter mask never makes results stale; `python3 evals/redact.py
  evals/results.json` re-masks saved results. A layout test, written apart from the mask and
  decoding URL and JSON escapes, fails on any such detail left in saved text; another fails on a
  local user, temp folder or personal email in any public file.
- Ideas on comments as claims and expiring exemptions adapted from Lauren Tan's pstack (MIT).
