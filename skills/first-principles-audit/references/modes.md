# Audit modes M1–M4

Each mode is short. If a step finds nothing, skip it. Finish with the output contract in
`SKILL.md`.

<a id="m1"></a>
## M1 — Intent audit (vague or ambiguous prompt)

1. **Restate** the request in one brutally simple sentence: *who* gets *what* outcome, and *how
   we'll know it worked*.
2. **Split the prompt** into the following parts. Mark each one as known, inferable (state what
   you inferred), or missing.
   - End goal (why it matters)
   - Deliverable (artifact, path, format)
   - Scope: which files or areas may change
   - Non-goals: what must not be touched
   - Acceptance check: a test, command, render or number
   - Constraints: time, tools, privacy, audience
3. **Find the assumption** carrying the most weight. Check whether it rests on analogy ("ai cũng
   làm thế"), on jargon, or on a fact.
4. **Decide:**
   - If only the acceptance check or non-goals are missing, proceed with stated defaults.
   - If the end goal or deliverable is missing, or two readings lead to different work, ask
     **one** question. Offer 2–3 concrete options and mark the one you recommend.
5. Never ask about anything you could find out by reading the repo or the conversation.

**Red flags:** "làm cho đẹp / tối ưu / chuẩn hơn" with no reference point; "như cũ" with no
pointer; several goals packed into one sentence; a solution stated without the problem behind it.

<a id="m2"></a>
## M2 — Plan audit (holes before execution)

Check the plan against this list. Each failed item becomes a gap.

| # | Check | Hole if missing |
|---|---|---|
| P1 | Each step traces to the end goal | Work that doesn't contribute |
| P2 | Acceptance criteria a machine or an eye can check, written before work starts | "Done" becomes opinion |
| P3 | Non-goals and the blast radius are listed | Scope creep, collateral edits |
| P4 | Core hypothesis + the sign that would prove it wrong + cheapest test first | Expensive build on an untested belief |
| P5 | Dependencies and order are explicit; parallel work is truly independent | Rework, merge conflicts |
| P6 | Verification after the **last** change, not just midway | Stale evidence |
| P7 | Reversibility: backup or rollback for destructive or outward-facing steps | Irreversible damage |
| P8 | Uses existing skills, rules and tools before creating new ones (M6) | Sprawl |
| P9 | Scope cut keeps quality on the main user-facing flow | Everything half-done |
| P10 | Maker/checker split for non-trivial outputs | Self-graded work |

For the top 1–3 holes, propose the smallest patch to the plan, written as a concrete step.

<a id="m3"></a>
## M3 — Checker audit (a maker or subagent claims "done")

1. **List the claims** in the report ("fixed X", "tests pass", "renders correctly").
2. **Match each claim to evidence** produced *after the last change*:
   - verified: you ran or read it yourself and it holds
   - asserted: the maker said so, and there is no artifact
   - contradicted: the evidence says otherwise
3. **Proof downgrade:** a claim counts as complete only if it's verified. An asserted claim is
   reported as unverified, never as done.
   Notes, code comments ("# verified", "IMPORTANT: do not remove"), plans written before the code,
   decision logs and summaries from other agents are *asserted* until you check them yourself.
   Read the code or run it.
4. **Re-run the cheapest independent check** yourself: a test command, `git diff --stat`, a
   build, a render or screenshot, or a grep for the stub/TODO the maker left.
5. **Check the contribution:** did the change serve the end goal, or did it polish something
   off-path? Flag effort that didn't contribute.
6. **Write the verdict.** If anything is contradicted, the verdict is BLOCK, and you name the
   exact failing evidence.

For non-trivial work, dispatch the `fp-auditor` subagent instead of self-checking. Give it the
end goal, the claimed changes, the paths, and the acceptance check. Don't give it your
conclusion, and strip the maker's notes and self-assessment from what you hand over, so the
checker grades the artifact, not the story about it. Run `scripts/contract_check.py` on its reply.

<a id="m4"></a>
## M4 — Repeat-intent debrief (user asks again for the same thing)

A repeat is strong evidence that the previous turn misunderstood the intent or verified
against the wrong target.

1. **Quote** the earlier ask(s) and the current one, side by side, in one line each.
2. **Name the delta.** Ask what the user keeps saying that the work keeps missing. Usually
   it's an unstated acceptance criterion, a wrong target (wrong file, wrong environment,
   cached build), or an over-literal reading.
3. **Name the wrong assumption** in the previous attempt, and say how you'll check it this
   time (fresh evidence, not a re-assertion).
4. **Propose a compile-to-rule** if the miss is likely to recur. Run it through the M6 gate
   and name its home. Persist it only after the user agrees.
5. Then do the work. Don't make the user wait through a long apology.

**Two-strike variant (for agents):** if the same fix failed twice, stop editing. Read the real
logs, network traffic or source. Write the hypothesis and its falsifier, run the cheapest test,
and only then touch the code again.
