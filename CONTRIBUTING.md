# Contributing

This repo eats its own cooking: every change goes through the governance in
`skills/first-principles-audit/references/governance.md`. This file only says *how to submit*; it
does not restate the rules (they live in governance.md §3 and §9).

1. **Search before adding.** Run `python3 skills/first-principles-audit/scripts/inventory.py . --query "<purpose>"`.
   If something already owns the concern, extend it.
2. **Register every new file** in `registry.json` with the contract from governance.md §9.
   An unregistered file fails CI.
3. **One home per fact.** If you need a value that already exists (version, modes, thresholds), link
   to the source or declare a mirror in `registry.json` `facts`. Undeclared copies fail CI.
4. **Run `bash tests/run.sh`** — it runs the self-tests and `registry_check.py`. Paste its last line in
   the PR description as evidence.
5. **Found a blind spot** (a way to break the contract while CI stays green)? Add a negative case to
   `tests/registry_negative.py` first, then fix the checker. If it can't be checked mechanically, add a
   row to "Known blind spots" in governance.md §9. Read that table before a release review.
6. **Call out registry exemptions.** If the PR adds a `forbid_except` or `forbid_waiver` to
   `registry.json`, say so in the PR description with the reason. Reviewers check these first.
7. **Retire, don't delete.** Set `status: deprecated|merged` with `superseded_by` in the registry.
