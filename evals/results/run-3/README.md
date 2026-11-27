# Run 3 (archived)

Third run of the evaluation (2026-11-27, 19:18–19:46 UTC), made in phase 9 with the code of commit `dbb5abe` (after the fix of issue #6) and the system prompt `c261f27c47a9`. Both providers completed 60 of 60 graded turns. It was the main report of `docs/EVALS.md` until phase 10.

It was archived in phase 10, when the fix for issue #21 (kagglex data quality: split two-word makes and rows with a model of another make) changed the listings and the retrained price model, and the evaluation was repeated under the same conditions (run 4, in `evals/results/`). None of the 24 `search_similar_listings` calls recorded here returns a different result with the new listings; all 39 valid `estimate_price` calls return a different estimate with the retrained model. `run_evals.py --report` no longer reads this folder. Comparison with run 4 in `docs/EVALS.md`, section "Run 4 (phase 10, after the #21 data fix)".
