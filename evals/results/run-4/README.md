# Run 4 (archived)

Fourth run of the evaluation (2026-11-27, 22:45–23:12 UTC), made in phase 10 with the code of commit `757eab1` (after the data fix of issue #21; `src/` is the same at `0439786`, the merge of phase 10) and the system prompt `c261f27c47a9`. Both providers completed 60 of 60 graded turns. It was the main report of `docs/EVALS.md` until phase 11.

It was archived in phase 11, when the fix for issue #20 (`search_similar_listings` did not recognize spelling variants of a model, such as "CX5" vs. "CX-5" or "Mazda 3" vs. "Mazda3") changed the matching rule of the tool, and the evaluation was repeated under the same conditions (run 5, in `evals/results/`). None of the 24 `search_similar_listings` calls recorded here returns a different result with the new rule, and `estimate_price` does not use the matching. `run_evals.py --report` no longer reads this folder. Comparison with run 5 in `docs/EVALS.md`, section "Run 5 (phase 11, after the #20 fix)".
