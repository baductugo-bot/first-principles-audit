# Changelog

## 1.0.0 — 2026-12-10
- Skill `first-principles-audit`: modes M1–M7, rubric-75, coach mode, governance (ontology, scope map, sprawl gate, budgets, lifecycle, refactor, registry contract §9).
- Scripts: `inventory.py` (cross-root sprawl report), `repeat_intent.py` (opt-in UserPromptSubmit hook), `registry_check.py` (rules R1–R7: coverage, contract, no-duplicate incl. content overlap, real communication links and anchors, canonical facts and forbidden copies, lifecycle, machine-checkable evidence; exemptions need a reason, an expiry date and a human approver; code comments that assert status are linted).
- `contract_check.py` validates an agent's audit reply (inter-agent message contract C1–C6) before anyone acts on it; notes, comments and summaries count as claims, not evidence (ideas adapted from Lauren Tan's pstack, MIT).
- `registry.json` declares every file of this repo; `fp-auditor` read-only checker agent; plugin + marketplace manifests; `install.sh`; CI running `tests/run.sh` (self-tests, installer edge cases, registry check, negative fixtures for every proven blind spot).
