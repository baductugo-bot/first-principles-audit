---
name: debrief-repeat
description: Debriefs a repeated request or a fix that failed twice, names what the earlier attempts kept missing, and changes the approach instead of retrying. Use proactively, before redoing anything, when the user asks for the same thing again or sounds frustrated that it is still not right, with words such as "again", "still wrong", "it's still broken", "I already told you twice", "as I said", "lại sai", "vẫn sai", "vẫn chưa được", "làm lại", "tôi đã bảo rồi", when the same approach failed twice, or when the repeat-intent hook injects a REPEAT notice.
license: MIT
---

# debrief-repeat

A repeated request is evidence: the last attempt misread the intent or checked the wrong
target. This skill finds the miss before any more work happens.

**Input:** the earlier ask or asks, the current one, and what was done in between.
**Output:** the asks side by side, the missed point, the wrong assumption and how it will be
checked this time, then the work itself. Ends with the audit block.

## Procedure

1. **Quote** the earlier ask(s) and the current one, side by side, in one line each.
2. **Name the delta**: what the user keeps saying that the work keeps missing. It is usually an
   unstated acceptance check, a wrong target (wrong file, environment or cached build), or an
   over-literal reading.
3. **Name the wrong assumption** in the previous attempt, and say how you will check it this
   time with fresh evidence, not a re-assertion.
4. **Propose a rule** if the miss is likely to recur. Run it through `sprawl-gate`, name its
   home, and persist it only after the user agrees.
5. Then do the work. Don't make the user wait through a long apology.

| Id | Check |
|---|---|
| R1 | The missed point is named in the user's own words |
| R2 | The wrong assumption behind the last attempt is named |
| R3 | The new attempt is checked with fresh evidence |
| R4 | A recurring miss has a proposed home that passed `sprawl-gate` |

**Two-strike stop (for agents):** if the same fix failed twice, stop editing. Read the real
logs, network traffic or source. Write the hypothesis and what would prove it wrong, run the
cheapest test, and only then touch the code again.

## Optional hook

`scripts/repeat_intent.py` is a UserPromptSubmit hook for Claude Code. It notices a prompt that
repeats a recent one, carries a repeat marker, or is short and vague, and injects a one-line
notice. It never blocks a prompt, keeps its state on the local machine and sends nothing
anywhere. Install it with `./install.sh --hook` from a clone of the repo.

## Thinking tools

- Five Whys, part of the first-principles method, until the answer stops being a symptom:
  https://untools.co/first-principles/
- Iceberg model: a repeat is an event; look for the pattern and the structure under it:
  https://untools.co/iceberg-model/

## Output

End with the block in `references/output-contract.md`. Use the ids R1–R4 as check ids.

## Not for

A new request that only looks similar. If the ask changed, treat it as new.
