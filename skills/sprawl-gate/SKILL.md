---
name: sprawl-gate
description: Checks a rule before it is written. Use it first whenever the user asks to add a rule or instruction to CLAUDE.md, AGENTS.md or settings, even a one-line one, because the same rule may already live in another rule file such as AGENTS.md, or contradict one there. Also use it before you write a new skill, agent, hook or principle, when skills or rules overlap, duplicate or contradict each other, when two files do the same job from different paths, or when the user says "too many rules", "clean up my skills", "refactor rules", "thêm rule", "dọn skill", "trùng lặp" or "mâu thuẫn". It searches for an existing home and asks six questions; for existing sprawl it maps every artifact to one layer and one owner and plans merges.
license: MIT
---

# sprawl-gate

Agents add rules faster than anyone removes them. This skill makes every new artifact earn its
place, and gives existing ones an ontology, one owner per concern and a lifecycle.

**Input:** a proposed new artifact, or a set of folders that hold skills, agents and rules.
**Output:** for a proposal, extend, merge or create, with the home named. For an inventory,
duplicates, overlaps, budget overruns and a merge plan. Ends with the audit block.

## Procedure

1. **Search first.** Run the inventory with your topic as the query:

   ```
   python3 scripts/inventory.py <roots...> --query "<what the new artifact would do>"
   ```

2. **Found it in another file?** When the rule already lives elsewhere (AGENTS.md, a rules
   file, another skill), never copy its text into a second file; two copies drift apart. Name
   the file and line, then offer one home: import it (`@AGENTS.md` in CLAUDE.md for Claude Code)
   or move the rule. If nobody can answer, edit nothing and report where the rule lives.
3. **Does it contradict a rule that is already there?** Edit nothing. Quote the old rule with its
   file and line, and ask which one stays. A request to add a rule is not a yes to replace or
   delete another one. If nobody can answer, report the conflict and stop.
4. **Answer the six gate questions** in `references/governance.md` §3. A "no" means extend or
   merge, not create.
5. **For existing sprawl**, run the inventory without a query and follow the refactor procedure
   in `references/governance.md`.
6. **In a repo with a `registry.json`**, register the new file and run the registry check:

   ```
   python3 scripts/registry_check.py --root <repo>
   ```

   The rule ids, vocabularies and fields of that check are defined in `scripts/registry_check.py`.

| Id | Check |
|---|---|
| G1 | Search done: existing homes were looked for and named |
| G2 | One owner per concern; no second file does the same job |
| G3 | The artifact has one layer, a purpose and named readers |
| G4 | Facts repeated in several files are declared and checked |
| G5 | A lifecycle state and, when merged, a pointer to the survivor |
| G6 | Growth stays inside the budgets in `references/governance.md` |

## Thinking tools

- Reinforcing feedback loop: more rules bring more conflicts, which bring more rules:
  https://untools.co/reinforcing-feedback-loop/
- Balancing feedback loop: budgets and the gate are the brake:
  https://untools.co/balancing-feedback-loop/
- Concept map, to draw how artifacts relate before merging them: https://untools.co/concept-map/

## Output

End with the block in `references/output-contract.md`. Use the ids G1–G6 as check ids.

## Not for

Editing an artifact in its existing home. That needs no gate.
