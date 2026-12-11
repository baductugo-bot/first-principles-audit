---
name: clarify-intent
description: Reviews a fuzzy prompt or request before work starts and turns it into one goal, with at most one sharp question that names the candidates, or a stated assumption when one small target fits. Use when the user asks for it ("review my prompt", "is this prompt clear?", "what would you ask before doing this?", "chưa rõ", "mơ hồ", "hiểu ý tôi không", "review prompt này giúp", "这个需求清楚吗") or before handing a fuzzy request ("make it better", "làm cho trang này đẹp hơn đi", "把这个页面优化一下") to another agent or a long unattended run. Claude Code may already hold back when several files fit a vague prompt (see the pack's trigger rates), so this skill is called by name rather than starting on every vague prompt.
license: MIT
---

# clarify-intent

Stop work that is likely to be wrong, and let the rest go ahead. Call it by name, or before a
fuzzy request goes to another agent or a long run where nobody can answer a question later. A question costs the user one
reply; a wrong guess costs them a review and a redo. Ask only when the guess costs more.

**Input:** a prompt, a ticket or a request, plus the conversation and repo around it.
**Output:** either a one-line statement of the goal and assumption followed by the work, or the
goal, what is known, inferred and missing, and one question with 2–3 named options. A question
ends with the audit block.

## Decide

Read just enough of the repo to list what the request could point at: the pages, files,
components or behaviours its words fit. Never ask about something the repo or the conversation
already answers. Then pick one row.

| What fits the words | Cost to undo | Do this |
|---|---|---|
| Exactly one target | Small: a few files, easy to revert | Do the work. The first line of the reply says what you took the request to mean and the main assumption |
| Exactly one target | Large: many files, a migration, a public interface, data, anything shipped | State the goal and confirm the riskiest assumption before you change anything |
| Two or more targets, or none | Any | Change nothing. Ask one question that names the candidates, with your recommended option first |
| Two readings that lead to different work | Any | Change nothing. Ask which reading, naming both |

A change you would ask about is never made "just to show an example".

## Procedure for a question

1. **Restate** the request in one plain sentence: who gets what outcome, and how both of you
   will know it worked.
2. **Split** the prompt into the parts below. Mark each one known, inferred (say what you
   inferred) or missing.

   | Id | Part |
   |---|---|
   | I1 | End goal: why it matters |
   | I2 | Deliverable: artifact, path, format |
   | I3 | Scope: what may change |
   | I4 | Non-goals: what must not be touched |
   | I5 | Acceptance check: a test, command, render or number |
   | I6 | Constraints: time, tools, privacy, audience |

3. **Find the assumption** carrying the most weight. Check whether it rests on analogy ("everyone
   does it"), on jargon, or on a fact.
4. **Ask one question** with 2–3 concrete options built from what you found in the repo, for
   example "`dashboard.html`, `billing.html`, or all four pages?". Fill I4 and I5 with stated
   defaults instead of asking about them.

## Thinking tools

- Abstraction laddering, to move up ("why?") to the real goal or down ("how?") to a concrete
  deliverable: https://untools.co/abstraction-laddering/
- Ladder of inference, to separate what the user said from what you concluded:
  https://untools.co/ladder-of-inference/

## Hand-offs

- A plan already exists: call `grill-plan`.
- The user is asking for the same thing again: call `debrief-repeat` first.

## Output

A question ends with the block in `references/output-contract.md`, using I1–I6 as check ids.
Going ahead on a stated assumption needs no block: one line, then the work.

## Not for

Clear requests, and fuzzy ones with exactly one small, easy-to-undo target. Those go ahead with
one line of assumption.
