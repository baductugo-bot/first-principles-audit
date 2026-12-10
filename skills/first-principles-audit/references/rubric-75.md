# Rubric 75 — four pillars for humans and agents

This rubric adapts the "Tự kiểm định: Bạn còn cách sàn 75% bao xa?" self-assessment by Jang
Trịnh (https://jangtrinh.github.io/audit-75/) to audit a **workflow, an agent run or a
person's last 90 days of practice**.

## Scoring

- 16 checks, each scored 0–3. The maximum is 48.
- **Floor:** 36/48 (75%) **and** every pillar at least 8/12. A single pillar below 8 means
  the floor is failed, whatever the total.
- **Anti-hallucination rule:** a check scored 3 without cited evidence (path, command output,
  link, number) is automatically scored 1.
- Score observed behaviour only, never intentions or theory.

| Band | Range | Meaning |
|---|---|---|
| Consumer / vibe-prompt | 0–15 | AI does odd jobs; nothing checks the output |
| Builder rời rạc | 16–25 | Work gets done, but quality varies per session and errors repeat |
| Pre-75 | 26–35 | 1–2 pillars have holes; fix the weakest one |
| In the ring | 36–42 | A real independent builder with AI leverage |
| Architect | 43–48 | Stop optimising tools; the edge is commercial focus, distribution and live feedback |

## Pillar 1 — Craft tripod (Taste + System + Build)

| ID | Check | 0 | 3 |
|---|---|---|---|
| 1.1 | Ships end-to-end | Idea, slide or static file only | Real, repeatable release; fixes its own bugs |
| 1.2 | Works at the system layer | Screens or one-offs, ad hoc | A decision framework or tokens that others (or AI) can follow to get correct output |
| 1.3 | Diagnoses structurally | "Feels off" | Names the structural gap against 3–5 references, fixes it in 1–2 rounds, writes a criterion |
| 1.4 | Understands under the hood | Accepts whatever AI generates | Decides the architecture and constraints first, then delegates; catches invented APIs |

## Pillar 2 — AI operating discipline (Model proposes, code acts)

| ID | Check | 0 | 3 |
|---|---|---|---|
| 2.1 | Evidence after the last change | Trusts "done" | Test, CLI, real render or number required after the final change |
| 2.2 | Maker/Checker split | One chat does it and praises itself | Separate session or model family with an adversarial checklist |
| 2.3 | Brief contract | 1–2 vague lines | Machine- or eye-checkable acceptance, non-goals, blast radius |
| 2.4 | Two-strike stop | Repeats the prompt 5–10 times | Hard stop once the same fix failed twice; remodels the root cause or escalates |

## Pillar 3 — Compounding (taste-to-rule compilation)

| ID | Check | 0 | 3 |
|---|---|---|---|
| 3.1 | Error becomes a rule | Fixed by hand in that session | Rule + criterion + automated gate, reused across projects |
| 3.2 | Repeat becomes a tool | Redone by hand every time | A skill, script or workflow that runs consistently |
| 3.3 | Pre-ship rubric | "Looks fine" | A quantified rubric with per-criterion floors and evidence |
| 3.4 | Portability | Everything lives in chat history | Principles, skills and handoffs in open files; switching runtime loses nothing |

> **Sprawl counterweight (audit-75 tier 2.5, "keep the harness minimal"):** check 3.1 or 3.2
> scores 3 only if the new rule or tool passed the governance gate in `governance.md`. An
> ungoverned pile of rules scores 2 at most.

## Pillar 4 — First principles and empirical verification

| ID | Check | 0 | 3 |
|---|---|---|---|
| 4.1 | Primary sources | Social summaries, generic AI answers | Inspects DOM, network, source or benchmarks; cites only verified sources |
| 4.2 | Falsification first | Jumps in | Writes the hypothesis + falsifier, runs the cheapest test before building |
| 4.3 | Scope cut under pressure | Does everything badly | Cuts scope hard and keeps quality on the user-facing path |
| 4.4 | Contested topics | Follows the crowd | Maps the positions and their shared blind spot, and takes a stance backed by an experiment |

## Applying it to an agent run (not a person)

Score what the transcript and artifacts show:
- 1.x: Is the output real and runnable? Does it reuse the project's system?
- 2.x: Was there evidence after the last edit? Was the checker independent? Did the brief
  have acceptance criteria and non-goals? Was a loop stopped?
- 3.x: Was the lesson persisted to its proper home? Was a script made for the repeat?
- 4.x: Was the source read, or guessed? Was the hypothesis tested cheaply first?

## Weakest-pillar 7-day remediation (for people)

- **P1:** Days 1–2: write the tokens and states for one small flow before building any UI.
  Days 3–4: ship it end-to-end with real data or state. Days 5–7: put it next to 3 leading
  products, fix 5 named deviations.
- **P2:** Days 1–2: use a 3-part brief every time (allowed files, non-goals, verification
  command). Days 3–4: review in a fresh session. Days 5–7: practise the two-strike stop.
- **P3:** Days 1–2: put your last 5 repeated corrections into one project rules file.
  Days 3–4: turn the most repeated process into a pass/fail checklist. Days 5–7: move
  knowledge out of chat into Markdown that survives a tool switch.
- **P4:** Days 1–2: pull 3 real numbers from source or DevTools, never from reviews.
  Days 3–4: test a hypothesis and its falsifier in under 30 minutes. Days 5–7: cut 50% of
  side scope, keep the main flow's quality.

## Beyond the floor (only when the score is 36 or more)

Ask the three "unlock gates" plainly:
1. **Focus:** is at least 80% of your energy locked on one problem that has paying customers?
2. **Distribution engine:** are sales and distribution measured as strictly as design and code?
3. **Live market feedback:** did a real payer's behaviour or refusal change the product last week?
