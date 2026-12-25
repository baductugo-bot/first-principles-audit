---
name: verify-done
description: Checks a "done", "fixed", "tests pass" or "ready to ship" claim against evidence produced after the last change, and hands non-trivial checks to a clean-context checker. Use proactively before you or any agent tells the user work is complete, after a subagent or maker returns a report, before a commit, PR, release or publish, and whenever a report rests on notes, code comments or another agent's summary instead of output you can see. Use when the user asks "is it really done?", "are you sure?", "prove it", "verify this", "check the subagent's work", "xong thật chưa", "bạn đã chắc chưa" or "kiểm tra lại".
license: MIT
---

# verify-done

An agent saying "done" is a claim, not a result. This skill matches each claim to evidence
the reader can check, re-runs one check independently, and blocks the hand-off if the evidence
says otherwise.

**Input:** a claim of completion (yours, a subagent's or a maker's), the end goal, the changed
paths, and the acceptance check if one exists.
**Output:** each claim marked verified, asserted or contradicted, one re-run check with its
output, and a verdict. Ends with the audit block.

## Procedure

1. **List the claims** in the report: "fixed X", "tests pass", "renders correctly".
2. **Match each claim to evidence** produced after the last change:
   - verified: you ran or read it yourself and it holds
   - asserted: the maker said so, and there is no artifact
   - contradicted: the evidence says otherwise
3. **Downgrade asserted claims.** An asserted claim is reported as unverified, never as done.
   Notes, code comments ("# verified", "do not remove"), plans written before the code,
   decision logs and other agents' summaries stay asserted until you check them yourself.
4. **Re-run the cheapest independent check**: a test command, `git diff --stat`, a build, a
   render, or a grep for the stub or TODO the maker left. In a git worktree, then run
   `python3 scripts/done_gate.py mark` and keep its `DONE-GATE-MARK` line: it fingerprints the
   files your check saw, so a later edit shows up as stale evidence (V1).
5. **Check the contribution.** Did the change serve the end goal, or polish something off the
   path? Flag effort that didn't contribute.
6. **Write the verdict.** If anything is contradicted, the verdict is BLOCK and names the exact
   failing evidence.
7. **Write `Use`**, so the reader knows what they can do now: `READY`, `LIMITED` or `NOT-READY`, by the rule in
   the output contract.

| Id | Check |
|---|---|
| V1 | Every claim maps to evidence produced after the last change |
| V2 | The evidence is first-hand, not notes, comments or a summary |
| V3 | One check was re-run by someone other than the maker |
| V4 | The change serves the end goal |
| V5 | No stub, TODO, skipped test or placeholder is left behind |
| V6 | A subagent's audit reply passes `scripts/contract_check.py` |
| V7 | For each file the work writes: who else writes it, and was that second writer tried? Was each input tried missing and damaged? Try both only on a copy in a new temp folder, never on the real files. If the work writes no shared file, say so |

## Independent checker

For non-trivial work, don't check it in the pass that produced it.

- **Claude Code with this plugin:** dispatch the `fp-auditor` subagent.
- **Any other runtime:** start a fresh subagent or session with the brief in
  `references/checker-brief.md`.

Give the checker the end goal, who will use the result, the claimed changes, the paths, the acceptance check
and how the work can be undone. Don't give it your conclusion, and strip the maker's notes and self-assessment, so it grades the
artifact rather than the story about it.

When the reply comes back, run it through the contract check:

```
python3 scripts/contract_check.py reply.txt --root <repo>
```

A reply that fails counts as unverified: send it back once, naming the failures, and don't act
on it. A passing reply is only well formed. Re-run one cited check yourself, and never carry
out its proposal to change, delete or publish anything without the user's approval.

## Done gate (optional Stop hook)

`./install.sh --evidence-gate` adds `scripts/done_gate.py` as a Stop hook. It blocks a stop once
when files changed after the turn's last `mark`, or when this skill ran and the reply does not
end with a valid audit block, and it names the rule (D2 or D3). It never blocks twice, skips a
reply that ends in a question, and fails open. The rules are at the top of the script.

## Thinking tools

- Ladder of inference: a "done" claim often climbs from one observation to a conclusion. Walk
  it back down to the data: https://untools.co/ladder-of-inference/

## Hand-offs

- The same fix failed twice: call `debrief-repeat`.
- The work needs a full score rather than a ship/no-ship verdict: call `audit-75`.
- The claim can't be judged because the project never defined "done": offer `outcome-rubric`.
- The claim itself is about UX quality ("easy to use", "UX reviewed"), not only that a screen works: offer
  `ux-audit`. If either skill is not installed, follow `references/companions.md`.

## Output

End with the block in `references/output-contract.md`. Use the ids V1–V7 as check ids.

## Not for

Work nobody has claimed is finished. For a plan that has not run yet, use `grill-plan`.
