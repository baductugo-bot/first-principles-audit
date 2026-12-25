---
name: grill-plan
description: Finds the holes in a plan, spec or task list before anyone executes it, then patches the top 1–3 as concrete steps. Use proactively when a plan is about to run and lacks acceptance criteria, non-goals, a test of its main assumption, an order of steps, a rollback, or a final check after the last change. Use when the user asks "is this plan solid?", "what am I missing?", "grill my plan", "review my spec", "kế hoạch này có lỗ hổng gì", "phản biện plan" or "stress-test this".
license: MIT
---

# grill-plan

Stress-test a plan against twelve checks, so the expensive part does not rest on an untested belief.

**Input:** a plan, spec, task list or design note, and the end goal it serves.
**Output:** the failed checks with evidence, and the smallest patch for the top 1–3, written as
plan steps. Ends with the audit block.

## Procedure

Check the plan against this list. Each failed check becomes a gap.

| Id | Check | The hole if it is missing |
|---|---|---|
| P1 | Each step traces to the end goal, and each thing the user asked for traces to an acceptance check | Work that doesn't contribute; a request dropped without anyone noticing |
| P2 | Acceptance criteria a machine or an eye can check, written before work starts | "Done" becomes opinion |
| P3 | Non-goals and the blast radius are listed | Scope creep, collateral edits |
| P4 | The main hypothesis, the sign that would prove it wrong, and the cheapest test first | An expensive build on an untested belief |
| P5 | Dependencies and order are explicit; parallel work is truly independent | Rework, merge conflicts |
| P6 | Verification after the **last** change, not only midway; the live state is read again right before a step that acts on it | Stale evidence, a decision made for a state that is gone |
| P7 | A backup or rollback for destructive or outward-facing steps | Damage that cannot be undone |
| P8 | Uses existing skills, rules and tools before creating new ones | Sprawl |
| P9 | A scope cut keeps quality on the main user-facing flow | Everything half done |
| P10 | A maker/checker split for non-trivial outputs | Self-graded work |
| P11 | Every result a step can give, "not sure" included, has a next step and someone who takes it | Safe output that helps nobody decide |
| P12 | A state, value or input the plan does not know is named and holds the part it touches | A new case skipped in silence |

For the top 1–3 holes, write the patch as a concrete step the plan can absorb.

## Thinking tools

- Inversion: ask how this plan would fail, then guard against it:
  https://untools.co/inversion/
- Second-order thinking, for what happens after the first result:
  https://untools.co/second-order-thinking/
- Issue trees, to see if the steps cover the whole problem: https://untools.co/issue-trees/
- Cynefin framework: if the situation is complex, the plan needs small probes, not a big design:
  https://untools.co/cynefin-framework/

## Hand-offs

- The goal itself is unclear: call `clarify-intent`.
- P8 fails because the plan adds a rule, skill or agent: call `sprawl-gate`.
- The plan rests on a choice between options that nobody scored: call `outcome-rubric`. If it is not
  installed, follow `references/companions.md`.
- After execution, call `verify-done` on the result.

## Output

End with the block in `references/output-contract.md`. Use the ids P1–P12 as check ids.

## Not for

A one-step task, or a plan the user already ran. For finished work, use `verify-done`.
