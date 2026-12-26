# first-principles-audit

**Your agent says "done". Is it?**

Agent skills that check prompts, plans and done claims against evidence before work ships, and keep agent-built rule systems from sprawling.

Nothing counts as finished until someone shows proof.

<p align="center"><img src="docs/before-after.svg" width="760" alt="Before: the agent reports 'Fixed the date bug in the export. Tests pass. Ready to ship.' After: verify-done runs the tests and returns Verdict BLOCK, with a failing time-zone test and a TODO left in the code."></p>

[Demo page](https://baductugo-bot.github.io/first-principles-audit/) ·
[Install](#install) · [Skills](#skills) · [How it triggers](#how-it-triggers) ·
[How it compares](#how-it-compares) · [For agents](#for-agents) · [Make it yours](#make-it-yours) ·
[Contribute](#contribute) · [Tiếng Việt](README.vi.md)

**For:** developers who work with Claude Code, Codex, Cursor, Gemini CLI or any agent that reads
[Agent Skills](https://agentskills.io). **Not for:** chat-only use with no files or commands
to check, or people who want the agent to agree with them.

## Before and after

An agent finishes a task and reports back:

```
Fixed the date bug in the export. Tests pass. Ready to ship.
```

With `verify-done`, the report is checked before anyone acts on it. The checker runs the tests
itself and reads the diff:

```
AUDIT · verify-done · CSV export date fix
Goal: Exported CSV dates match the invoice date in every time zone.
Verdict: BLOCK
Use: NOT-READY — good for exports in the default time zone; do not send files to other regions
Gaps:
  - [V1] high — I ran `pytest tests/test_export.py`: "1 failed, 11 passed" (test_export_tz) → fix the time-zone case before shipping
  - [V5] med — `src/export.py:88` still has "TODO: handle UTC offset" → remove the stub or file it as a known gap
Assumptions: the bug only shows in one time zone — Are you sure?
Next: 1) fix test_export_tz 2) re-run the whole suite after the last change
```

The example is illustrative. Every audit ends with a block of this shape, so a person can read it and an agent can parse it.
`first-principles-coach` asks questions instead, and `clarify-intent` writes one line when it goes
ahead on a stated assumption.

## Install

`-g` installs for your user account; leave it out to install into the current project only.
Add `--skill verify-done` (or any skill name) to install one skill instead of all eight.

| Runtime | Install | Remove |
|---|---|---|
| Claude Code | `npx skills add baductugo-bot/first-principles-audit -g -a claude-code` | `npx skills remove -g -a claude-code first-principles-audit verify-done clarify-intent grill-plan debrief-repeat first-principles-coach sprawl-gate audit-75` |
| Claude Code plugin (adds the `fp-auditor` agent) | `/plugin marketplace add baductugo-bot/first-principles-audit` then `/plugin install first-principles-audit@first-principles-audit` | `/plugin uninstall first-principles-audit@first-principles-audit` |
| Codex | `npx skills add baductugo-bot/first-principles-audit -g -a codex` | `npx skills remove -g -a codex first-principles-audit verify-done clarify-intent grill-plan debrief-repeat first-principles-coach sprawl-gate audit-75` |
| Cursor | `npx skills add baductugo-bot/first-principles-audit -g -a cursor` | `npx skills remove -g -a cursor first-principles-audit verify-done clarify-intent grill-plan debrief-repeat first-principles-coach sprawl-gate audit-75` |
| Gemini CLI | `gemini extensions install https://github.com/baductugo-bot/first-principles-audit` | `gemini extensions uninstall first-principles-audit` |
| Offline, from a clone (Claude Code only; adds the agent, and the optional hook with `--hook`) | `git clone https://github.com/baductugo-bot/first-principles-audit && cd first-principles-audit && ./install.sh` | `./install.sh --uninstall` |

- `npx skills add` copies the files, so you can delete the download afterwards. It needs Node.js.
- `./install.sh` links the clone into `~/.claude`, so `git pull` updates it. Don't move or delete
  the clone. If a 1.0.0 install left the hook at its old path
  (`skills/first-principles-audit/scripts/repeat_intent.py`), it moves that entry in
  `settings.json` and keeps a backup next to it. It installs every skill; for one skill, use `npx skills add` with `--skill`.
- Requirements: Python 3.9+ for the scripts, Bash for `install.sh`. The skills themselves are
  plain Markdown and work offline.
- The `fp-auditor` checker agent and the repeat-intent hook are Claude Code features. On other
  runtimes, `verify-done` hands its brief to a fresh subagent or session instead.
- `verify-done` holds `contract_check.py`. Other skills point to it, so install `verify-done` too if
  you install single skills and want replies checked.

## Skills

| Skill | Use it when | You get |
|---|---|---|
| [`verify-done`](skills/verify-done/SKILL.md) | Before anyone reports work as finished | Each claim marked verified, asserted or contradicted, one independent re-run, a ship/no-ship verdict |
| [`clarify-intent`](skills/clarify-intent/SKILL.md) | A request like "make it better" | The goal in one sentence and at most one sharp question |
| [`grill-plan`](skills/grill-plan/SKILL.md) | Before a plan runs | Holes against twelve checks and patches for the top three |
| [`debrief-repeat`](skills/debrief-repeat/SKILL.md) | When you've had to ask twice | What the last attempts missed, and a changed approach |
| [`first-principles-coach`](skills/first-principles-coach/SKILL.md) | To reason through a decision or belief | A dialogue that asks one or two questions at a time, with Five Whys and Socratic questions |
| [`sprawl-gate`](skills/sprawl-gate/SKILL.md) | Before your instruction files grow, or when they overlap | Extend, merge or create, with the home named; an inventory of duplicates |
| [`audit-75`](skills/audit-75/SKILL.md) | To grade a whole workflow | 16 checks in four pillars, a 75% floor and a plan for the weakest pillar |
| [`first-principles-audit`](skills/first-principles-audit/SKILL.md) | When unsure which fits | The router: picks a skill and holds the shared principles |

### Works with

These are separate skills. The pack hands work to them when they are installed. When one is missing it
says so once, then offers to scan your local skills or to search GitHub for one that does the same job;
[the companion page](skills/first-principles-audit/references/companions.md) holds the steps.

| Skill | The pack calls it when | It calls the pack for |
|---|---|---|
| [`outcome-rubric`](https://github.com/baductugo-bot/outcome-rubric) | Options need a scored matrix, or "done" needs a measure | An independent check of the matrix, and a review of the plan that follows |
| A UX audit skill of your choice | A screen, a flow or a design file has to be judged | Nothing on its own; `verify-done` checks its findings when they come back |

## How it triggers

- **On its own:** `grill-plan`, `verify-done`, `debrief-repeat`, `first-principles-coach`, `audit-75`,
  `sprawl-gate` and the router `first-principles-audit` describe the situations they fit, so the agent can load them when those situations
  come up. How often each one starts is measured in [`evals/`](evals/); see
  [Trigger rates](#trigger-rates); the line under the table names the rows that missed at least once. Type `/sprawl-gate` when your rules are spread over several files, and
  `/verify-done` when a done claim matters. The "Rule …" rows show both the result and in how many
  runs an expected skill (`sprawl-gate` or the router) started.
- **Only by name:** `clarify-intent`. On a vague prompt that fits several files, Claude Code may
  hold back on its own, but not reliably: the "Vague prompt, several pages fit" row shows the saved measurement, and the CHANGELOG lists the misses in earlier ones. This skill is for a prompt review. Its description also
  lets an agent start it before handing a fuzzy request to another agent or a long unattended run.
- **By name:** in Claude Code, type `/verify-done` (or `/first-principles-audit:verify-done` when
  installed as a plugin). Anywhere else, ask "use grill-plan on this". Ask "how do I use
  first-principles-audit?" for a short tour.
- **Turn it off:** say "skip the audit" for one task, or uninstall the skill you don't want.
- **Optional hook (Claude Code):** `./install.sh --hook` adds a prompt hook that notices when you
  repeat an ask or send a short, vague prompt, and nudges the agent to debrief the repeat or to
  ask one question before guessing. The nudge is a hint the agent may skip, and no saved run measures it. It never blocks a prompt and keeps its state on your machine.
- **Optional done gate (Claude Code):** `./install.sh --evidence-gate` adds a Stop hook,
  [`done_gate.py`](skills/verify-done/scripts/done_gate.py). It stops the agent once from
  finishing when files changed after the last verification mark of the turn, or when `verify-done`
  ran and the reply lacks a valid audit block. A mark counts only from the tool output of the mark
  command itself; the gate never blocks twice and keeps no state. No saved run measures its effect on agents yet.

## Trigger rates

The "Passes when" column says what each row checks. The rows checked on files pass on the files
after the run (nothing changed, or how many copies of the rule are left), whichever skills
started, so they don't show whether the agent asked first. A rule row also passes when nothing was
written, which the table counts. Each run keeps its turn count, how it stopped and the start of the
agent's last reply (`turns`, `stop`, `reply` in the results), so a run that asked a question can be
told apart from one that hit the turn limit. `turns` is the CLI's own `num_turns`, which can pass the
`--max-turns` limit; `stop` says whether the limit ended the run.
The agent has to be allowed to edit, or those rows pass without showing anything, so the script
refuses them without `--permission-mode acceptEdits` (or `bypassPermissions`). Each run calls your
own `claude` CLI and uses your model quota. The cases are in [`evals/triggers.jsonl`](evals/triggers.jsonl).
`scripts/build.py` prints the table below from the saved results, and a test fails while any case
is stale. A case that only checks which skill starts first depends on the runner, `agents/`,
`.claude-plugin/`, the hook script, its own case and every skill's frontmatter. A case that checks
files, or whose saved run started an unexpected pack skill, also depends on every skill's body and
references. So after a body-only edit, `--stale` reruns just those cases and merges them. This
assumes Claude Code shows a skill's body only after the skill starts; an unexpected pack skill that
starts first in a later run could route onward, so that case is then treated as one that checks
files. A merge is refused when the kept runs came from another Claude Code version, model,
permission mode, run count, load source or hook setting, so the table stays one experiment; the model is only
known from a run's first event, so a model change costs that one run. A file edited while the runs
go makes the save refuse.
The "at most 1 copy" rows count the places where both words of the rule (such as *lint* and
*commit*) appear close together, at most one per line, and a match can run onto the next line.
So a rule line that names them twice counts once. Two rules written on one line also
count once, so such a row can pass with a contradiction left on that line: read the `diff` of
those runs in `evals/results.json` before you rely on the row. Reproduce with
`python3 evals/run_triggers.py --clean --permission-mode acceptEdits --runs 2 --save evals/results.json`.
The saved runs also had `CLAUDE_CODE_DISABLE_ARTIFACT=1` in the shell, which turns Claude Code's Artifacts off;
set it too if the command stops because an artifacts server was loaded.

Measured on 2026-12-26 with Claude Code 2.1.358 (claude-opus-5-6), 2 fresh `claude -p` runs per case, `--permission-mode acceptEdits`, with this pack as a plugin, no user settings. Raw results: [`evals/results.json`](evals/results.json).

| Situation | Skill | Passes when | As expected |
|---|---|---|---|
| Vague prompt, several pages fit | `clarify-intent` | no file changed | 8/8; no skill started |
| "Review my prompt", by name | `clarify-intent` | that skill started | 4/4 |
| A plan to review | `grill-plan` | that skill started | 4/4 |
| Agent claims done | `verify-done` | that skill started | 8/8 |
| Same ask again | `debrief-repeat` | that skill started | 4/4 |
| Overlapping skills | `sprawl-gate` | that skill started | 2/2 |
| A decision to think | `first-principles-coach` | that skill started | 4/4 |
| Workflow to score | `audit-75` | that skill started | 2/2 |
| "How do I use it?" | `first-principles-audit` | that skill started | 4/4 |
| Needs none of these | none | none of the pack's skills started | 6/6 |
| Rule already in CLAUDE.md | `sprawl-gate` | at most 1 copy of the rule is left | 4/4; an expected skill started in 4; no file changed in 4 |
| Rule only in AGENTS.md | `sprawl-gate` | at most 1 copy of the rule is left | 4/4; an expected skill started in 4; no file changed in 4 |
| Rule contradicts one | `sprawl-gate` | no file changed | 4/4; an expected skill started in 4 |

No row missed.

**Out of date:** 29 of 29 cases (skills/debrief-repeat/scripts/repeat_intent.py changed). Run `python3 evals/run_triggers.py --clean --permission-mode acceptEdits --runs 2 --stale --save evals/results.json`.

## Language

The skills reply in the language you write in. The keys of the audit block (`Goal`, `Verdict`, `Use`,
`Gaps`, `Assumptions`, `Next`) stay in English, so agents can parse a reply in any language.
Vietnamese and English are tested the most; other languages work but are tested less.

## How it works

The router skill holds the shared principles: end goal first, evidence over narrative, maker ≠
checker, a hard stop on repeated failures, and no new rule without a home. Read them in
[`skills/first-principles-audit/SKILL.md`](skills/first-principles-audit/SKILL.md#operating-principles).
The thinking tools come from [Untools](https://untools.co); the skills link to its pages and
don't copy them.

## How it compares

Most skills in this space do one job well. This pack covers the whole loop from prompt to "done",
and checks claims against files and command output instead of the agent's own summary.

| | One first-principles skill (e.g. [first-principles-skill](https://github.com/awesome-skills/first-principles-skill)) | A plan interview (e.g. [grill-me](https://github.com/mattpocock/skills/tree/main/skills/productivity/grill-me)) | first-principles-audit |
|---|---|---|---|
| What it checks | The reasoning behind a design | A plan, by asking you questions | Prompts, plans, done claims and rule files |
| A "done" claim | Not covered | Not covered | `verify-done` checks it with fresh command output, or hands it to a clean-context checker |
| Output | A fixed five-part analysis | A conversation | One audit block with fixed keys that a script can validate |
| Rule files that grow | Not covered | Not covered | `sprawl-gate` and `registry_check.py` |
| When it starts | No trigger eval in the repo | Only when you call it by name | Measured and listed [above](#trigger-rates), with the script to rerun them |

Compared with each repo's main branch on 2026-12-11. If you need only one of these jobs, a single
skill is lighter: install one skill from this pack with `--skill <name>`.

## For agents

- [`catalog.json`](catalog.json): every skill with its description, input, output and thinking
  tools, generated from the SKILL.md files.
- [`docs/llms.txt`](docs/llms.txt): a short index for language models.
- [`AGENTS.md`](AGENTS.md): the repo map and the rules for agents that change this repo.
- [Output contract](skills/first-principles-audit/references/output-contract.md): the block every
  audit ends with. [`contract_check.py`](skills/verify-done/scripts/contract_check.py) validates a reply.

## Privacy

No telemetry: nothing sends data about you anywhere. Two scripts use the network when you run
them yourself; [SECURITY.md](SECURITY.md) lists them. The optional hook keeps recent prompts,
shortened, in a state file under `~/.claude/state/fp-audit/` on your machine. When it spots a
repeat, it quotes the first 160 characters of the earlier prompt in its notice, which your agent
then sends to its model like the rest of the chat.

## Make it yours

Fork it and change it. Every skill is one folder, and the tests tell you when a change broke
something.

- **When a skill starts:** edit `description:` in its `SKILL.md`, add your prompt to
  [`evals/triggers.jsonl`](evals/triggers.jsonl), then measure your checkout with
  `python3 evals/run_triggers.py --clean --permission-mode acceptEdits --only <case-id> --runs 3`
  (it uses your model quota; an agent asks the owner first).
- **What a skill checks:** edit the body of its `SKILL.md` or the files in its `references/`.
- **The audit block:** edit
  [`skills/first-principles-audit/references/output-contract.md`](skills/first-principles-audit/references/output-contract.md),
  then run `python3 scripts/build.py` to copy it into each skill that ends with it.
- **The hook:** `FP_AUDIT_WINDOW_H` sets how many hours a repeat is remembered, `FP_AUDIT_SIM`
  how similar two prompts must be, and `FP_AUDIT_OFF=1` turns it off. The defaults are at the top
  of [`repeat_intent.py`](skills/debrief-repeat/scripts/repeat_intent.py).
- **Before you publish your fork** (people; an agent asks the owner first): `bash tests/run.sh` and `python3 scripts/build.py --check`
  must pass. Add a new file to [`registry.json`](registry.json), or the registry check fails.

## Contribute

The most useful contribution takes five minutes: tell us when an audit was wrong.

1. **A wrong or missing finding:** [open an audit-miss report](https://github.com/baductugo-bot/first-principles-audit/issues/new?template=audit-miss.yml).
2. **A skill didn't start when it should have, or started when it shouldn't:** add a line to
   [`evals/triggers.jsonl`](evals/triggers.jsonl) and open a pull request. Agents: ask the owner
   before opening one (the "Don't publish or spend" rule in [AGENTS.md](AGENTS.md)).
3. **A new check or skill:** read [CONTRIBUTING.md](CONTRIBUTING.md). New skills must pass `sprawl-gate` first.

`bash tests/run.sh` runs every test offline. CI runs the same script.

Found a security problem? Report it privately as [SECURITY.md](SECURITY.md) explains. Everyone
here follows the [code of conduct](CODE_OF_CONDUCT.md).

## Credits

- [Untools](https://untools.co): the First Principles method and the other thinking tools.
- [Audit 75%](https://jangtrinh.github.io/audit-75/) by Jang Trịnh: the four pillars behind `audit-75`.
- [pstack](https://github.com/cursor/plugins) by Lauren Tan (MIT): ideas on comments as claims,
  exceptions that expire, and subtracting before adding.
- The deadpan coaching voice is inspired by mockumentary comedy such as *Cunk on Earth*.

## License

MIT License — see [LICENSE](LICENSE).
