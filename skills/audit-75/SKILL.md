---
name: audit-75
description: Scores a whole workflow, an agent run or a person's recent AI practice on 16 checks in four pillars (craft, AI operating discipline, compounding lessons, first-principles verification), with a 75% floor and a rule that unproven top scores count as low. Use when the user asks to score, grade, benchmark or rate how they or their agents work, says "audit-75", "chấm điểm", "đánh giá quy trình", "how mature is my setup", or wants a remediation plan for the weakest pillar.
license: MIT
---

# audit-75

A scored audit for when a ship/no-ship verdict is not enough. It adapts the "Audit 75%"
self-assessment by Jang Trịnh (https://jangtrinh.github.io/audit-75/).

**Input:** the workflow, agent run or practice to score, and the evidence for it: repos,
commands, logs, links.
**Output:** a score per check with its evidence, the total against the floor, the weakest
pillar and its remediation plan. Ends with the audit block.

## Procedure

1. Read `references/rubric-75.md`.
2. Score observed behaviour only, never intentions. Cite evidence for every score.
3. Apply the scoring rules in the rubric, including the floor and the proof downgrade.
4. Name the weakest pillar and give its remediation plan from the rubric.

## Thinking tools

- Decision matrix: the rubric is one, with equal weights per check:
  https://untools.co/decision-matrix/

## Output

End with the block in `references/output-contract.md`. Use the rubric ids, such as `2.4`, as
check ids, and put the total in the Goal or Next line.

## Not for

A single change or claim. For that, use `verify-done`. Scoring options against each other is the job of
`outcome-rubric`; if it is not installed, follow `references/companions.md`.
