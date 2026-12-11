# Contributing

Thanks for helping. Pick the size that fits your time.

| Time | Contribution | How |
|---|---|---|
| 5 minutes | Tell us an audit was wrong, missed something, or replied in the wrong language | [audit-miss form](https://github.com/baductugo-bot/first-principles-audit/issues/new?template=audit-miss.yml) |
| 15 minutes | A skill didn't start when it should have, or started when it shouldn't | Add a line to `evals/triggers.jsonl`, then open a pull request (an agent asks the owner first) |
| 1 hour | A new check, a fixture for a blind spot, or a translation of the README | Follow the steps below |
| More | A new skill | Open a [proposal](https://github.com/baductugo-bot/first-principles-audit/issues/new?template=skill-proposal.yml) first; it must pass `sprawl-gate` |

This repo eats its own cooking: every change goes through the governance in
`skills/sprawl-gate/references/governance.md`. This file says *how to submit*. The rules live in
governance.md §3 and §9, and the agent-facing summary is in `AGENTS.md`.

## Steps for a code or docs change

1. **Search before adding.** Run `python3 skills/sprawl-gate/scripts/inventory.py . --query "<purpose>"`.
   If something already owns the concern, extend it.
2. **Register every new file** in `registry.json` with the contract from governance.md §9.
   An unregistered file fails CI.
3. **One home per fact.** If you need a value that already exists (version, verdicts, thresholds),
   link to the source or declare a mirror in `registry.json` `facts`. Undeclared copies fail CI.
4. **Edit sources, then build.** Shared files have one source and generated copies. Run
   `python3 scripts/build.py` after editing a source, and never edit a copy by hand.
5. **Run `bash tests/run.sh`** after your last change. Paste its last line in the pull request.
6. **Found a blind spot** (a way to break the contract while CI stays green)? Add a negative case to
   `tests/registry_negative.py` first, then fix the checker. If it can't be checked mechanically, add a
   row to "Known blind spots" in governance.md §9.
7. **Call out registry exemptions.** If the pull request adds a `forbid_except` or `forbid_waiver`,
   say so with the reason. Reviewers check these first.
8. **Retire, don't delete.** Set `status: deprecated|merged` with `superseded_by` in the registry.

## Checking trigger behaviour

`python3 evals/run_triggers.py --plugin-dir . --permission-mode acceptEdits` runs every case in `evals/triggers.jsonl` against
your Claude Code login. It costs model usage, so it is not part of CI; an agent asks the owner
before running it. Include its summary line when you change a file under `skills/`, `agents/` or
`.claude-plugin/`, the runner or a case; a maintainer measures again before the merge, because the
README table is marked out of date until then. After a body-only edit, `--stale` reruns just the cases
that can depend on it. Before building that, we checked for an existing tool with the same job:
skill-creator's `run_eval.py` measures triggers but reruns everything, the DESIGN:OS Knowledge
Builder refuses evidence whose source hash changed but re-verifies all of it, and pstack's shipping
playbook keeps a verdict only for an identical patch. None reruns just the affected cases, so this
extends `run_triggers.py` and borrows their ideas instead of adding a skill. Saved replies and
diffs go through `evals/redact.py`; change the mask there, not in the runner, and run
`python3 evals/redact.py evals/results.json` to apply it without measuring again. Before a
measurement or a release, set `FP_AUDIT_PRIVATE_WORDS` to the comma-separated words that must never
be published (an organisation or client name, and any spelling of your own name that differs from
your login); the mask and `bash tests/run.sh` then check for them
too, and `--save` refuses to start without it. Every word you list must be absent from the repo, so
such a word in a test or a doc makes the public-files check fail. Keep the list in your shell, never in a file of this repo.

## Repository settings (maintainers)

Only a maintainer runs this; an agent asks the owner before changing repository settings.

The GitHub repository settings come from `.claude-plugin/plugin.json`, so they never drift from
the manifests: the description from `description`, the website from `homepage`, and the topics
from `keywords` (`tests/layout_cases.py` checks they are valid GitHub topics).

```
python3 -c "import json, shlex; m = json.load(open('.claude-plugin/plugin.json')); print(' '.join(['-d', shlex.quote(m['description']), '-h', m['homepage']] + ['--add-topic ' + k for k in m['keywords']]))" | xargs gh repo edit
```

## Say how it was written

State in the pull request whether it was written by a person, by a person with AI help, or by an
agent. Agent-written pull requests are welcome when a person has read them.
