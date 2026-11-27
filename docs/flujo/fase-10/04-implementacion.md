# Phase 10 — Implementation: kagglex data quality (issue #21)

> Author: developer (Claude Code). Date: 2026-11-27.
> Branch `fase-10-data-quality`. Applies `03-decision.md` (APPROVED WITH CHANGES).
> Local paths written as `<path-to-repo>`; the scratch directory as `<scratch>`.

## 1. Summary

| Item | Result |
|---|---|
| Issues #21 and #20 reopened (decision, §3.1) | Done, with a one-line comment each (§3.1) |
| Rejoin of split makes, with type guard and whole-word comparison (B1, R1) | `rejoin_two_word_make` in `data/kagglex_cohort4.py`; 2,183 rows rejoined, 26 skipped (§3.3) |
| Wrong-make rule, R=5 / N=5 over both splits, deterministic home make (R3) | `discard_wrong_make_listings` and three small helpers; 619 rows discarded (475 / 144) (§3.3) |
| `download_listings(max_skipped_fraction=...)` (B1) | Done; `scripts/download_data.py` still calls it with no arguments and logs `discarded=` |
| Tests first, failing on the old code | 26 new test cases (25 in the data tests, 1 in the tool tests); 20 of them failed on the old code (§3.2) |
| `docs/DATOS.md` (R2, R3, O1) | Mapping rows and "Invalid rows" updated; new "Data quality" section with the per-make table; metrics side by side with the O1 control |
| Baseline retrained | MAE 14,863 → 14,916, R² 0.120 → 0.119; O1 control on the same 10,252 cars: 14,656 vs. 14,671 (§3.5) |
| Tool schemas and system prompt vs. run 3 (`dbb5abe`) | **Identical**, byte for byte (§3.6) |
| Replay (a) and control (a′) | Faithful (63 of 63); 0 of 24 searches change; estimates shift by a median of 5.8 % (control 2.8–7.4 %) (§3.7) |
| Evaluation run 4 | 120 of 120 turns on the free tiers; every quality metric within one turn per provider except NVIDIA's consistency (−2 cases, not caused by the fix); decision unchanged: `DEFAULT_PROVIDER=gemini` (§3.8) |
| READMEs | #21 removed from "Known issues"; "About the data" sentence (O2); run 4 sentence and dates |
| Checks | `pytest` 544 passed · `ruff check` and `ruff format --check` pass · `lint-imports` 34 kept, 0 broken (§5) |

## 2. What changed compared to the plan, and why

- **The plan's baseline control was replaced by O1** (decision §2): both models on the 10,252 validation rows that are identical before and after the fix, instead of the old model on the new validation set, which the rename confounded.
- **Control (a′) was run with three seeds instead of one.** One seed would have given a single number for "normal retraining variance"; the three seeds show a range (2.8 % to 7.4 % median shift), which is what is needed to judge whether the cleaning is unusual. It costs three trainings in a throw-away script; nothing in the repository changes.
- **One extra one-off check for the Huracán** (§3.7): retraining on the old data without only the single wrong-make Lamborghini row. The plan said that, if the cleaning moves an estimate much more than the control, the report checks the discarded rows near that car; this check measures the effect of the nearest one.
- **The median shift of the estimates is 5.8 %, not the plan's 7.9 %.** The plan computed it over the 39 calls; this report computes it over the 12 distinct argument sets, so that a request repeated in several repetitions does not count more than once. The maximum (+23.0 %, Huracán 2022) is the same.
- **The empty-remainder case ("Land" + "Rover") needs no new error,** as the decision said: the schema rejects the empty model. It has its own test case.
- **Plan decision 4, test 6** uses Kia/Hyundai "Optima Hybrid EX" texts in memory for the three weak-evidence cases (4 vs. 1, 13 vs. 3, 5 vs. 5), and the end-to-end test uses a 21-row fixture (15 `train`, 6 `validation`) of real rows. Aston Martin is covered by a unit case, because no Aston row fit the fixture's other cases.

## 3. What I did

### 3.1 Issues reopened (before writing code)

```text
$ gh issue reopen 21 --comment "Closed by the keyword in PR #24's body; planned for phase 10."
✓ Reopened issue Ace-jorge/autoprice-copilot#21 (kagglex data quality: two-word makes split between make and model, and wrong-make rows)
$ gh issue reopen 20 --comment "Closed by the keyword in PR #24's body; planned for phase 11."
✓ Reopened issue Ace-jorge/autoprice-copilot#20 (search_similar_listings misses spelling variants of a model (CX5 vs CX-5, Mazda 3 vs Mazda3))
$ gh issue list --state open
21	OPEN	kagglex data quality: two-word makes split between make and model, and wrong-make rows	bug
20	OPEN	search_similar_listings misses spelling variants of a model (CX5 vs CX-5, Mazda 3 vs Mazda3)	enhancement
16	OPEN	search_docs query written by the LLM varies between runs, so cited fragments vary	enhancement
7	OPEN	MCP server startup (24-27 s) is close to Claude Code's 30 s connection timeout	enhancement
```

### 3.2 Tests first

Commit `92e4685` (`test(data): kagglex split makes and wrong-make rows`), before the fix:

- `tests/test_data_kagglex_cohort4.py`: 25 new cases (rejoin ×4; skipped rows ×7, including `model=None`, `"Land" + "Rover"` and `"Aston" + "Martini Edition"`; the skip log; real names kept ×3; dominant home make; weak evidence ×3 including the 5-vs-5 tie; full text only; across splits; logging; end-to-end download of the quality fixture; the 5 % guard still on by default; the old 30-row sample has no quality problems).
- `tests/test_tools_listings.py`: `test_two_word_make_from_the_source_is_found` (a raw "Land" + "Rover Range Rover Sport HSE" row mapped with `map_row` is found by "Land Rover" / "Range Rover Sport").
- `tests/fixtures/kagglex_cohort4_quality_sample.csv`: 21 real rows of the dataset at the pinned revision, with their ids and a `split` column (read from the Hugging Face cache by a throw-away script). The existing 30-row sample is unchanged.
- No existing test was modified.

On the old code, the data test module does not import (the new function does not exist):

```text
ERROR tests/test_data_kagglex_cohort4.py
E   ImportError: cannot import name 'discard_wrong_make_listings' from 'autoprice_copilot.data.kagglex_cohort4'
```

To see which behaviors fail, the same module was run once with that one import line removed (a temporary copy, deleted afterwards), and the tool test was run as is:

```text
FAILED tests/test_tools_listings.py::test_two_word_make_from_the_source_is_found
1 failed, 26 passed
FAILED ...::test_map_row_rejoins_known_two_word_makes[Land-...]            (and the Alfa, Aston and whitespace cases)
FAILED ...::test_map_rows_skips_rows_whose_split_make_cannot_be_repaired[split-make-without-second-word]
FAILED ...::test_map_rows_skips_rows_whose_split_make_cannot_be_repaired[second-word-must-be-a-whole-word]
FAILED ...::test_map_rows_skips_rows_whose_split_make_cannot_be_repaired[nothing-left-after-the-second-word]
FAILED ...::test_map_rows_skips_rows_whose_split_make_cannot_be_repaired[model-of-a-split-make-under-another-make]
FAILED ...::test_map_rows_skips_rows_whose_split_make_cannot_be_repaired[model-of-alfa-romeo-under-audi]
FAILED ...::test_map_rows_logs_why_a_split_make_row_was_skipped
FAILED ...::test_wrong_make_row_is_discarded_when_the_home_make_dominates            (NameError: no function yet)
FAILED ...::test_wrong_make_row_is_kept_when_the_evidence_is_weak[...] ×3            (NameError)
FAILED ...::test_only_the_full_model_text_is_compared                                (NameError)
FAILED ...::test_wrong_make_rows_are_counted_across_splits                           (NameError)
FAILED ...::test_discarded_rows_are_logged                                           (NameError)
FAILED ...::test_download_listings_repairs_the_quality_sample
FAILED ...::test_download_listings_keeps_the_five_percent_guard_by_default
FAILED ...::test_sample_fixture_has_no_quality_problems
20 failed, 49 passed
```

The cases that pass on the old code are the ones that already worked: `model=None` and `brand=None` were already skipped by the schema, and Tesla, Rivian and Jeep names were already kept. They now guard the new code against an `AttributeError` and a too-broad rejoin.

### 3.3 The fix (`f7937c0`, `c7823e6`)

`src/autoprice_copilot/data/kagglex_cohort4.py`:

- `TWO_WORD_MAKES` (three entries) and `rejoin_two_word_make(brand, model)`, called by `map_row`. Non-text values go through unchanged (the schema rejects them); otherwise the make is stripped and the **first word** of the model (`split(maxsplit=1)`) is compared with `==`. A split make without its second word, or a model starting with that word under another make, raises `ValueError`, so `map_rows` skips, counts and logs the row, under the 5 % guard.
- `HOME_MAKE_MIN_ROWS = 5`, `HOME_MAKE_MIN_RATIO = 5` and `discard_wrong_make_listings(results)`, split into `_count_makes_per_model`, `_home_make` (most rows; a tie goes to the first name), `_belongs_to_another_make` and `_discard_from_split` (each under 30 lines). It never reads `price`. One `INFO` line per split, one `DEBUG` line per discarded row (make, model, home make, both counts).
- `MappingResult.rows_discarded: int = 0`; `download_listings(revision=REVISION, max_skipped_fraction=MAX_SKIPPED_FRACTION)` maps both splits and then calls `discard_wrong_make_listings`.

`scripts/download_data.py` logs `discarded=`. Real download at the pinned revision (Hugging Face HTTP lines removed):

```text
INFO download_data: Downloading vumichien/kagglex-cohort4 at revision 03b105ba360d73ae648c78bea7a817ae70b84e70
INFO autoprice_copilot.data.kagglex_cohort4: train: discarded 475 rows whose model belongs to another make
INFO autoprice_copilot.data.kagglex_cohort4: validation: discarded 144 rows whose model belongs to another make
INFO download_data: train: read=43418 mapped=42920 skipped=23 discarded=475 -> data\listings\train.parquet
INFO download_data: train transmission: {'automatic': 33857, 'other': 5222, 'manual': 3841}
INFO download_data: validation: read=10855 mapped=10708 skipped=3 discarded=144 -> data\listings\validation.parquet
INFO download_data: validation transmission: {'automatic': 8510, 'other': 1246, 'manual': 952}
```

The 26 `WARNING` lines of the skipped rows:

```text
Skipping row id=8149: model 'Romeo Giulia Base' belongs to 'Alfa Romeo', not 'Audi'
Skipping row id=24017: make 'Alfa' is not followed by the rest of 'Alfa Romeo'
Skipping row id=28334: model 'Rover LR2 Base' belongs to 'Land Rover', not 'Ford'
Skipping row id=16840: model 'Rover Range Rover Sport Supercharged HSE' belongs to 'Land Rover', not 'Jaguar'
Skipping row id=51348: model 'Rover LR2 Base' belongs to 'Land Rover', not 'BMW'
Skipping row id=14710: make 'Alfa' is not followed by the rest of 'Alfa Romeo'
Skipping row id=44517: model 'Rover Range Rover Velar P250 SE R-Dynamic' belongs to 'Land Rover', not 'Jaguar'
Skipping row id=16167: model 'Romeo Giulia Base' belongs to 'Alfa Romeo', not 'Ford'
Skipping row id=49778: make 'Land' is not followed by the rest of 'Land Rover'
Skipping row id=53302: model 'Rover LR2 Base' belongs to 'Land Rover', not 'Nissan'
Skipping row id=46918: model 'Rover LR2 Base' belongs to 'Land Rover', not 'Ford'
Skipping row id=35762: make 'Land' is not followed by the rest of 'Land Rover'
Skipping row id=35469: model 'Rover Range Rover Supercharged' belongs to 'Land Rover', not 'Subaru'
Skipping row id=14111: model 'Rover Range Rover Sport SVR' belongs to 'Land Rover', not 'Bentley'
Skipping row id=28686: make 'Land' is not followed by the rest of 'Land Rover'
Skipping row id=53855: model 'Rover LR2 Base' belongs to 'Land Rover', not 'Lincoln'
Skipping row id=34547: model 'Rover Range Rover 5.0L Supercharged Autobiography LWB' belongs to 'Land Rover', not 'Lincoln'
Skipping row id=35791: model 'Rover Range Rover Sport HSE' belongs to 'Land Rover', not 'Ford'
Skipping row id=29644: model 'Rover Range Rover Sport P400 SE Dynamic' belongs to 'Land Rover', not 'BMW'
Skipping row id=35871: model 'Rover Defender V8' belongs to 'Land Rover', not 'RAM'
Skipping row id=23530: model 'Martin DB7 Vantage Volante' belongs to 'Aston Martin', not 'Dodge'
Skipping row id=48112: model 'Rover Range Rover P400 SE SWB' belongs to 'Land Rover', not 'Audi'
Skipping row id=37526: model 'Rover LR2 Base' belongs to 'Land Rover', not 'Nissan'
Skipping row id=21990: model 'Romeo Giulia Base' belongs to 'Alfa Romeo', not 'Honda'
Skipping row id=50064: model 'Rover Range Rover Sport 3.0L Supercharged HSE' belongs to 'Land Rover', not 'Porsche'
Skipping row id=44963: make 'Land' is not followed by the rest of 'Land Rover'
```

### 3.4 Data-quality counts (`docs/DATOS.md`, "Data quality")

Throw-away script `<scratch>/scripts/quality_report.py`, run on the raw dataset at the pinned revision through the project's own functions (`rejoin_two_word_make`, `map_rows`, `discard_wrong_make_listings`, and the private helpers for the sensitivity table, with the constants patched in memory and restored):

```python
"""Phase 10 throw-away: counts of the data-quality rules on the real dataset (raw, pinned)."""
import collections, logging, sys
from datasets import load_dataset
from autoprice_copilot.data import kagglex_cohort4 as kc

logging.disable(logging.WARNING)
ds = load_dataset(kc.SOURCE_ID, revision=kc.REVISION)
rejoined, skipped, skip_kind = collections.Counter(), collections.Counter(), collections.Counter()
for split in kc.SPLITS:
    for raw in ds[split]:
        try:
            make, _ = kc.rejoin_two_word_make(raw["brand"], raw["model"])
        except ValueError:
            skipped[raw["brand"]] += 1
            skip_kind["split make without its second word" if raw["brand"] in kc.TWO_WORD_MAKES
                      else "model of a split make under another make"] += 1
            continue
        if make != raw["brand"].strip():
            rejoined[make] += 1
results = {s: kc.map_rows(ds[s]) for s in kc.SPLITS}
cleaned = kc.discard_wrong_make_listings(results)
# ... per-make "discarded" counter (mapped rows minus kept rows, per make), the table below,
# run(min_rows, ratio, splits) = the rule with patched constants, counted over the given splits,
# the train-only comparison, the singleton pairs, and the issue's / doubtful pairs.
```

Output (the per-make table is the one in `docs/DATOS.md`; shortened here):

```text
rejoined {'Land Rover': 1991, 'Alfa Romeo': 142, 'Aston Martin': 50} total 2183
skipped by kind {'model of a split make under another make': 20, 'split make without its second word': 6} total 26
train read 43418 skipped 23 discarded 475 kept 42920
validation read 10855 skipped 3 discarded 144 kept 10708
| Make | Rows rejoined | Rows skipped | Rows discarded |
| Land Rover | 1991 |  |  |
| Alfa Romeo | 142 |  |  |
| Ford |  | 4 | 91 |
| Chevrolet |  |  | 57 |
| BMW |  | 2 | 52 |
| ... (43 makes in all) ...
| **Total** | **2183** | **26** | **619** |
affected makes: 43

sensitivity (ratio R / min rows N):
  R=3 N=3: 669
  R=3 N=5: 636
  R=5 N=3: 619
  R=5 N=5: 619
  R=5 N=10: 546
  R=10 N=3: 533
  R=10 N=10: 533
train-only: 612 only under both: 15 only under train-only: 8
pairs seen once, model text under one make only: 79
model texts still under >1 make after the fix: 46
  Mazda + Santa Fe SE: kept rows after the fix = 0
  Mazda + IS 250 Base: kept rows after the fix = 0
  BMW + Cayenne Platinum Edition: kept rows after the fix = 0
  Mercedes-Benz + ES 350 Base: kept rows after the fix = 0
  Dodge + Sprinter 2500: kept rows after the fix = 0
  GMC + Suburban 2500 LS: kept rows after the fix = 0
  Dodge + Grand Caravan SE: kept rows after the fix = 3
  Lincoln + LS V8: kept rows after the fix = 8
  Lincoln + Continental Reserve: kept rows after the fix = 2
  Chevrolet + 1500 Cheyenne: kept rows after the fix = 3
  Dodge Sprinter 2500 years: [2001]
  GMC Suburban 2500 LS years: [2004, 2006]
```

The R=3 / N=10 (549) and R=10 / N=5 (533) cells of the sensitivity table in `docs/DATOS.md` come from the plan's investigation script, which applies the same rule.

**Search impact** (`<scratch>/scripts/search_impact.py`: every make of the new data with the first word and the first two words of each of its models; the tool's own `_tokens` subset rule on all years; old vs. new Parquet files):

```text
  lost: BMW '550': 29 -> 28
  lost: BMW 'Carrera': 2 -> 1
  lost: Cadillac 'Sierra': 3 -> 1
  lost: Chevrolet '1500': 659 -> 656
  lost: Chevrolet 'H2': 2 -> 1
  lost: Chevrolet 'Sierra': 2 -> 1
  lost: Chevrolet 'Sierra 1500': 2 -> 1
  lost: Dodge 'Sprinter': 2 -> 1
  lost: Dodge 'Sprinter 2500': 2 -> 1
  lost: Ford 'H2': 2 -> 1
  lost: Ford 'MKZ': 5 -> 2
  lost: Ford 'Tundra': 7 -> 1
  lost: GMC 'Suburban': 5 -> 2
  lost: Lexus 'LS': 178 -> 177
  lost: Lexus 'RX': 476 -> 475
  lost: Toyota 'Terrain': 2 -> 1
1922 requests; changed: {'from 0 to some': 42, 'lost': 16}
```

The 42 "from 0 to some" requests are all Land Rover, Alfa Romeo and Aston Martin requests.

### 3.5 Baseline retrained and the O1 control

```text
$ uv run python scripts/train_price_model.py
INFO train_price_model: Training on 42920 listings, validating on 10708
INFO train_price_model: Model saved to data\models\baseline_price_model.joblib (scikit-learn 1.9.1)
INFO train_price_model: Log residual range: [-0.5259, 0.5180]
INFO train_price_model: Validation metrics (USD): {'mae': 14915.814543498822, 'r2': 0.11892447369087, 'median_baseline_mae': 23080.68574897273, 'range_coverage': 0.7968808367575645, 'train_rows': 42920, 'validation_rows': 10708}
```

`<scratch>/scripts/metrics_report.py` (phase 1 data and model copied to `<scratch>/old` before the download): the phase 1 diagnosis of `docs/DATOS.md`, re-measured for both models, and the O1 control on the validation rows that are identical before and after the fix (multiset intersection of the full rows, so renamed and left-out rows drop out):

```text
phase 1 model on phase 1 validation: rows=10855 MAE=14,863 R2=0.120 top1%>210,000 share_sq_err=89% R2_wo_top=0.48 MAE_wo_top=11,362 logR2=0.63 median_abs_err=5,981
phase 10 model on phase 10 validation: rows=10708 MAE=14,916 R2=0.119 top1%>210,000 share_sq_err=89% R2_wo_top=0.48 MAE_wo_top=11,392 logR2=0.63 median_abs_err=6,018
unchanged validation rows (not renamed, not discarded): 10252
  phase 1 model on unchanged rows: MAE=14,656 R2=0.112 coverage=79.7%
  phase 10 model on unchanged rows: MAE=14,671 R2=0.113 coverage=79.6%
range quantiles: old -0.5261916935708124 0.52070805283356 new -0.5259040845260995 0.5179596099945498
model categories in train: old 1803 new 1803 makes new 53
```

The first line reproduces every phase 1 number in `docs/DATOS.md` exactly, so the diagnosis is the same one. Training is deterministic: retraining on the phase 1 data gives byte-identical estimates to the saved phase 1 model (checked while writing the plan).

### 3.6 The LLM sees the same tools and prompt as in run 3

`<scratch>/scripts/print_schemas.py` is the phase 9 script (`docs/flujo/fase-9/04-implementacion.md`, §3.3) without the old-signature branch; it was run once with the `src/` of a `git worktree` at `dbb5abe` and once with the branch's `src/`:

```text
# loaded from <scratch>/wt-run3/src/autoprice_copilot/tools/langchain_tools.py
# loaded from <path-to-repo>/src/autoprice_copilot/tools/langchain_tools.py
$ diff schemas_run3.json schemas_branch.json && echo IDENTICAL
IDENTICAL
6452 bytes each, sha256 d391f812e89347a2… for both (the same hash as run 2 and run 3)
```

### 3.7 Criterion (a) replay and control (a′)

`<scratch>/scripts/replay.py` replays every recorded `search_similar_listings` and `estimate_price` call with its exact arguments, using a given data folder (its Parquet files and its saved model). With `--control N SEED` it retrains the price model on that folder's `train` split minus `N` random rows:

```python
"""Throw-away (phase 10, criteria a and a'): replay recorded tool calls with a given data folder.

Usage: python replay.py [--control N SEED] <data dir> <out.json> <records.jsonl>...
"""
# ... loads the listings with load_all_listings(<data dir>/listings) and the model with
# BaselinePriceModel.load(...) (or trains it on train minus N rows drawn with random.Random(SEED));
# for each recorded call: search_similar_listings(listings, SimilarListingsInput(**args),
# limit=settings.similar_listings_limit, year_window=settings.similar_listings_year_window)
# or estimate_price(price_model, EstimatePriceInput(**args)); invalid arguments are skipped.
```

`<scratch>/scripts/compare_replay.py` checks that a replay reproduces the recorded outputs (`fidelity`), and diffs two replays call by call.

**Run 3 records:**

```text
# 63 valid calls replayed from old
# 63 valid calls replayed from data
replay reproduces 63 of 63 recorded outputs
search_similar_listings: 0 of 24 change
estimate_price: 39 calls, 12 distinct argument sets; |change| median 5.8 %, max 23.0 %
  faltan-datos-huracan-nuevo: 168,990 -> 186,510 USD (+10.4 %)
  memoria-jetta-transmision: 22,727 -> 23,302 USD (+2.5 %)          (year sent as 2017 and as "2017")
  mixta-rav4-precio-y-anuncios: 43,468 -> 45,038 USD (+3.6 %)
  mixta-rio-precio-y-papeles: 29,252 -> 29,862 USD (+2.1 %)          (fuel_type "gasoline")
  mixta-rio-precio-y-papeles: 29,151 -> 29,471 USD (+1.1 %)          (no fuel_type)
  moneda-huracan-pesos: 133,859 -> 164,696 USD (+23.0 %)             (with and without fuel_type null)
  precio-aveo-venta: 29,813 -> 29,622 USD (-0.6 %)                   (fuel_type "gasoline")
  precio-aveo-venta: 28,550 -> 26,307 USD (-7.9 %)                   (no fuel_type)
  precio-cx5-millas: 27,183 -> 29,773 USD (+9.5 %)                   (48,270 and 48,280 km)
```

**Control (a′):** the phase 1 data, retrained without 498 random `train` rows (the number the fix removes from `train`), same calls:

| Seed | Median change | Largest change | Huracán 2022 (`moneda-huracan-pesos`) | Huracán 2024 (`faltan-datos-huracan-nuevo`) | CX-5 2019 |
|---|---|---|---|---|---|
| 1 | 5.5 % | 13.3 % | +13.3 % | +6.5 % | +0.3 % |
| 2 | 2.8 % | 3.5 % | +2.5 % | +3.1 % | +3.1 % |
| 3 | 7.4 % | 20.1 % | +8.4 % | +20.1 % | +0.9 % |
| **The fix** | **5.8 %** | **23.0 %** | **+23.0 %** | **+10.4 %** | **+9.5 %** |

**Reading.** The median shift of the fix is inside the range of the random controls, so most of the change is normal retraining variance of a tree ensemble. Two estimates move more than in any control: Huracán 2022 (+23.0 % vs. at most +13.3 %) and CX-5 2019 (+9.5 % vs. at most +3.1 %). As the plan asked, I checked which discarded `train` rows were near the Huracán (`<scratch>/scripts/near_huracan.py`: removed rows of make Lamborghini, with "hurac" in the model, or from 2020+ above 100,000 USD). The only Lamborghini row removed is "Lamborghini + 570S Spider" (a McLaren model), 2018, **1,950,995 USD**; the others are expensive wrong-make rows of other makes (for example "Ferrari + Bentayga S", "Porsche + M4 Base"). Retraining the phase 1 data without **only** that row:

```text
rows removed: 1
2022 15000 140,606     (phase 1: 133,859; the fix: 164,696)
2024 10 171,493        (phase 1: 168,990; the fix: 186,510)
```

That one row explains about +5 % of the +23 %; the rest comes from retraining on a different set as a whole, where a rare, expensive car with few rows is the most sensitive. This is a limitation of the baseline (it was already stated in `docs/DATOS.md`: "it struggles with rare luxury cars"), not an error of the cleaning, and `docs/DATOS.md` now says that a retrained model gives different numbers for the same car. For the CX-5 I did not look for a single row: the request's model text ("CX-5") is not one of the dataset's model texts (they include the trim), so the estimate rests on the make, year and mileage, which many removed rows touch. It is reported as is.

### 3.8 Evaluation run 4

1. Run 3 archived with `git mv` into `evals/results/run-3/`, with an English `README.md` (`516b3ef`).
2. Tool schemas and system prompt identical to `dbb5abe` (§3.6), so the run went ahead.
3. Command, from the branch, with the new listings and the retrained model:

```text
$ uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
2026-11-27T22:44:51Z → 2026-11-27T23:12:43Z, exit 0
nvidia_nim: 60 records, 22:45:24 → 22:59:57 UTC, nvidia/nemotron-3.5-lightning-30b-a3b, prompt c261f27c47a9
gemini:     60 records, 23:00:17 → 23:12:39 UTC, gemini-3.5-flash-lite, prompt c261f27c47a9
$ uv run python scripts/run_evals.py --report
Updated docs\EVALS.md with 120 records
```

Same model IDs and prompt version as run 3; no 429, no turn without an answer. Running `--report` a second time after the hand-written edits left `docs/EVALS.md` byte-identical, so the generated block is exactly the report's.

**Criterion (a) on run 4's records** (same scripts as §3.7, with the new data as "the data that made the run"):

```text
# 62 valid calls replayed from data
# 62 valid calls replayed from old
replay reproduces 62 of 62 recorded outputs
search_similar_listings: 0 of 24 change
estimate_price: 38 calls, 14 distinct argument sets; |change| median 5.8 %, max 23.0 %
```

The requests and their shifts are the same as in run 3 (§3.7). Run 4 has more argument variants (for example `fuel_type: null` sent explicitly), but no new car.

**Criterion (b)**, automatic metrics, run 3 → run 4 (full table in `docs/EVALS.md`, "Run 4"):

| Metric | gemini | nvidia_nim |
|---|---|---|
| Correct tool | 59/60 → 58/60 | 51/60 → 50/60 |
| Valid arguments | 59/59 → 60/60 | 55/58 → 53/56 |
| Citation when due | 15/15 → 15/15 | 12/15 → 12/15 |
| Correct "I don't know" | 58/60 → 58/60 | 53/60 → 52/60 |
| Consistency | 19/20 → 19/20 | 18/20 → 16/20 |
| Latency p50 / p95 (s) | 1.48 / 2.28 → 1.49 / 2.17 | 3.28 / 8.74 → 2.33 / 5.08 |
| Decision-rule quality (automatic) | 97.5 % → 96.7 % | 86.7 % → 85.0 % |

**Criterion (c)**, every case whose outcome changed in some repetition (`<scratch>/scripts/case_diff.py`, which scores both runs with the project's own `score_turn`):

```text
gemini | faltan-datos-huracan-nuevo | tool_correct | ✓ ✗ ✓ | ✓ ✗ ✗ | tools ['search_docs']
nvidia_nim | no-se-fin-vocho | tool_correct | ✓ ✓ ✓ | ✗ ✓ ✗ | tools ['search_docs']
nvidia_nim | no-se-fin-vocho | dont_know_correct | ✓ ✓ ✓ | ✗ ✓ ✗ | tools ['search_docs']
nvidia_nim | faltan-datos-huracan-nuevo | tool_correct | ✗ ✗ ✗ | ✓ ✗ ✗ | tools ['estimate_price']
nvidia_nim | fuera-de-dominio-pelicula | dont_know_correct | ✗ ✗ ✓ | ✓ ✗ ✓ | tools []
```

None of them is explained by the fix: the only answers it reaches are price numbers, and no check depends on the number. The change in NVIDIA's `faltan-datos-huracan-nuevo` happens **before** any tool result: repetition 1 asks for the data instead of calling `estimate_price`.

**Finding, reported and not explained away.** In `no-se-fin-vocho`, repetitions 1 and 3, Nemotron called no tool, wrote "he buscado en los documentos técnicos…" and answered from its own knowledge ("hasta 2003" in one, "alrededor del año 2013" in the other, which is wrong). It is a made-up answer and a false claim of tool use. It is graded incorrect, and it is listed in "Manual corrections (run 4)". It involves no listings and no prices, so it is LLM variability, not an effect of the fix. It belongs with the existing recommendation in `docs/EVALS.md` to review the prompt's rules.

**Manual review**, with run 3's scope: the 10 flagged turns, every turn with the wrong tool, invalid arguments or no citation when one was due (16 turns in all, flagged ones included), and the 6 answers of `moneda-huracan-pesos`.

- Corrections: NVIDIA `no-se-velocidad-huracan` (3 repetitions) and `fuera-de-dominio-pelicula` repetition 2 go from incorrect to correct. NVIDIA `memoria-seguro-obligatorio` repetition 3 goes from correct to incorrect.
- Result: NVIDIA's correct "I don't know" goes from 52/60 to 55/60, and its quality from 85.0 % to 87.5 %. Gemini needs no correction (96.7 %).
- Currency: none of the 6 answers converts (all give 164,695.71 USD).

**Criterion (d):** Gemini 96.7 % against NVIDIA NIM 85.0 % (automatic) and 87.5 % (corrected). Gemini wins at step 1, by 11.7 and 9.2 points. **This is the same result as runs 2 and 3, so no stop-and-ask gate was reached.**

### 3.9 Live check outside the evaluation

```text
$ uv run --env-file .env python scripts/ask.py --provider gemini "¿Cuánto cuestan los Land Rover Range Rover Sport 2018 que se anuncian?"
Agent ready in 7.7s
Providers, in order: gemini (gemini-3.5-flash-lite)
- attempt gemini: ok
- attempt gemini: ok
- tool search_similar_listings({"year": "2018", "make": "Land Rover", "model": "Range Rover Sport"})
  -> {"total_matches":417,"median_price":37500.0,"currency":"USD","listings":[{"make":"Land Rover","model":"Range Rover Sport 3.0L Supercharged HSE", ...
Answer (1.8s, provider=gemini, rounds=1, status=answered):
Encontré varias unidades anunciadas de Land Rover Range Rover Sport 2018. El precio mediano de estas opciones es de **37,500 USD**. ...
```

The same call, replayed on the phase 9 listings, gives `total_matches` 0 and `median_price` None.

### 3.10 `docs/DATOS.md`, `docs/EVALS.md`, READMEs, explanation

- **`docs/DATOS.md` (`9ae342a`)** follows instruction 8 of the decision point by point:
  - the mapping rows, and "Invalid rows" with the counter each case goes to;
  - the "Data quality" section, with the per-make table, the rule, the sensitivity table, the doubtful rows, what the rule cannot catch, the cause as a hypothesis, the split-counting reasons (612 rows, 15 + 8) and how to reproduce the counts;
  - the metrics side by side with the O1 control, and how to update a local copy.
- **`docs/EVALS.md` (`757eab1`)** was labelled, not rewritten:
  - the header says the generated block is run 4;
  - "Manual corrections (run 4)" is new, and run 3's text is kept under "Run 3 notes", next to "Run 2 notes";
  - the new section "Run 4 (phase 10, after the #21 data fix)" holds criteria (a) to (d), and the "Run 3" section is unchanged;
  - "Decision" got a label, and "Known limitations" got the run 4 counts, the run 4 Huracán estimate and one line on retrained estimates;
  - "Run 1", "Examples where they differ (run 2)" and "Spanish quality (run 2)" did not change.
- **READMEs (`dd3258b`)**, kept in sync:
  - #21 was removed from "Known issues"; #7, #16 and #20 stay;
  - "About the data" now says that split two-word makes are rejoined and 645 inconsistent rows (1.2 %) are discarded, with a link to the data-quality section (O2);
  - the evaluation table and sentence describe run 4, and the two provider rows say four evaluation runs.
- **`docs/explicaciones/fase-10.md`** is in plain Spanish. It covers the topics of instruction 13 and has the section "Arquitectura y principios en esta fase".

## 4. How to run it (Windows / PowerShell)

```powershell
cd <path-to-repo>
uv sync
# Re-create the local data and model with the new mapping (needed once after this phase)
uv run python scripts/download_data.py
uv run python scripts/train_price_model.py
# Checks
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
# Live evaluation (needs NVIDIA_API_KEY and GOOGLE_API_KEY in .env; free tiers)
uv run --env-file .env python scripts/run_evals.py --providers nvidia_nim,gemini --repetitions 3 --pause 10
uv run python scripts/run_evals.py --report
# Live question
uv run --env-file .env python scripts/ask.py "¿Cuánto cuestan los Land Rover Range Rover Sport 2018 que se anuncian?"
```

The RAG index does not need a rebuild. A Docker image gets the fix when it is rebuilt (`docker build`), because the `Dockerfile` runs `download_data.py` and `train_price_model.py`.

## 5. Test results

```text
$ uv run pytest
544 passed in 47.30s            (518 on main + 26 new)
$ uv run ruff check .
All checks passed!
$ uv run ruff format --check .
97 files already formatted
$ uv run lint-imports
Contracts: 34 kept, 0 broken.
```

No existing test was modified; the old 30-row fixture is unchanged.

## 6. Scope check

```text
$ git diff --stat main...HEAD
 README.es.md                                      |  17 +-
 README.md                                         |  17 +-
 docs/DATOS.md                                     | 148 ++++++++++--
 docs/EVALS.md                                     | 227 +++++++++++++-----
 docs/flujo/fase-10/01-plan.md                     | 274 ++++++++++++++++++++++
 docs/flujo/fase-10/02-revision-antigravity.md     |  76 ++++++
 docs/flujo/fase-10/03-decision.md                 |  82 +++++++
 evals/results/gemini.jsonl                        | 120 +++++-----
 evals/results/nvidia_nim.jsonl                    | 120 +++++-----
 evals/results/run-3/README.md                     |   5 +
 evals/results/run-3/gemini.jsonl                  |  60 +++++
 evals/results/run-3/nvidia_nim.jsonl              |  60 +++++
 scripts/download_data.py                          |   5 +-
 src/autoprice_copilot/data/kagglex_cohort4.py     | 133 ++++++++++-
 tests/fixtures/kagglex_cohort4_quality_sample.csv |  22 ++
 tests/test_data_kagglex_cohort4.py                | 203 ++++++++++++++++
 tests/test_tools_listings.py                      |  19 ++
```

The last commit adds `docs/explicaciones/fase-10.md` and this file to that list.

- **In `src/`, only `data/kagglex_cohort4.py` changed.**
- **Did not change:** `schema.py`, `tools/`, `pricing/`, `agent/` (including the system prompt), `config.py`, `wiring.py`, `rag/`, `evals/preguntas.yaml`, `scripts/run_evals.py`, the `Dockerfile`, `pyproject.toml` and `tests/fixtures/kagglex_cohort4_sample.csv`.
- **Not touched:** `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` and `.agents/`.

## 7. Risks and open questions

None is left open. No stop-and-ask gate was reached: the tool schemas and the system prompt were identical to run 3, the model IDs were the same, no daily limit was hit, and the decision rule did not flip (§3.8).

Two findings are reported, not hidden:

1. The Huracán 2022 and CX-5 estimates move more than in any random-removal control (§3.7).
2. In `no-se-fin-vocho`, Nemotron made up an answer while claiming to have searched the documents (§3.8).

Neither one is caused by a bug of this phase, and neither needs a new issue. The first is the baseline's known weakness with rare cars. The second belongs with the existing prompt recommendations in `docs/EVALS.md`.
