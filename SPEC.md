# SPEC

One row per claim. Run the command to check the claim.

| # | claim | command |
|---|---|---|
| 1 | Four failure classes each fail without the fix and pass with it, and the table prints | `python3 evaluate.py` |
| 2 | Nine ring-simulation classes: the unfixed healer fails its oracle, the fixed healer passes, over 200 seeded injections per class | `pytest -q tests/test_ring.py` |
| 3 | Each fix is load-bearing: every planted mutant that removes one is caught by its tests | `make mutants` |
| 4 | The README results and mutant tables are generated from code, never hand edited | `make regen` |
| 5 | The whole suite runs offline, with no cluster, model or network | `make test` |
| 6 | No IP literal appears in a tracked file | `make scrub` |
| 7 | One command runs evaluate, tests and mutants and exits 0 only if all pass | `make proof` |
