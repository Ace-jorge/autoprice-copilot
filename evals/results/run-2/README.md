# Run 2 (archived)

Second run of phase 4 (2026-11-26, 01:47–02:21 UTC), made with the code of commit `876d62a` (after the tool-name and accent fixes found by run 1) and the system prompt `c261f27c47a9`. Both providers completed 60 of 60 graded turns. It was the main report of `docs/EVALS.md` until phase 9.

It was archived in phase 9, when the fix for issue #6 (`search_similar_listings` matched "CX-5" with "CX-30 2.5" listings) changed an evaluated tool and the evaluation was repeated under the same conditions (run 3, in `evals/results/`). None of the 24 `search_similar_listings` calls recorded here returns a different result with the fix. `run_evals.py --report` no longer reads this folder. Comparison with run 3 in `docs/EVALS.md`, section "Run 3 (phase 9, after the #6 fix)".
