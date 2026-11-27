# Data and price model

> Phase 1 document. It is updated when the data source changes or the model is retrained.

## Listings dataset

| Item | Value |
|---|---|
| Dataset | `vumichien/kagglex-cohort4` |
| URL | https://huggingface.co/datasets/vumichien/kagglex-cohort4 |
| Pinned revision (commit) | `03b105ba360d73ae648c78bea7a817ae70b84e70` (2024-06-18, "Upload valid.csv"; it was the latest commit on 2026-11-23) |
| License | `apache-2.0`, **as declared on the dataset card** |
| Splits | `train`: 43,418 rows · `validation`: 10,855 rows · total 54,273 |
| Rows mapped to `CarListing` | `train`: 42,920 · `validation`: 10,708 · total 53,628. 645 rows (1.2 %) are left out: 26 skipped and 619 discarded (see "Data quality") |
| Currency | `USD` (assumption, see below) |
| Download | `uv run python scripts/download_data.py` → `data/listings/{train,validation}.parquet` (not in git) |

**Updating a local copy made before phase 10:** run `uv run python scripts/download_data.py` and then `uv run python scripts/train_price_model.py`. The RAG index does not depend on the listings and does not need a rebuild. A Docker image gets the fix when it is rebuilt, because the `Dockerfile` runs both scripts.

### Origin (honestly)

- **The dataset card does not document the origin**: its README is empty. It only declares the license.
- **Hypothesis, not verified:** judging by the name ("KaggleX cohort 4") and the columns, it is probably data from a Kaggle competition (KaggleX Skill Assessment Challenge) about used-car prices in the US. Those competitions often use **synthetic** data generated from a smaller real dataset, so this data **could be synthetic**.
- There is no data from Mexico or LatAm. **US data is used as a proxy; the schema is ready for Mexican data from AutoPrice Radar**. Prices are not converted to pesos and no cities are invented.

### Assumptions (the card does not declare them)

| Assumption | Why |
|---|---|
| Prices (`target`) are in **USD** | The listings are from the US: brands, price ranges and texts such as "None reported" |
| `milage` is in **miles** | Same reason. It is converted to km with `round(miles × 1.609344)` |

### Actual types of the raw columns

Observed with `datasets` on the pinned revision. Both splits have the same 13 columns and the same types.

| Column | Type | Notes |
|---|---|---|
| `id` | int64 | |
| `brand` | string | 53 brands in `train` |
| `model` | string | 1,803 values in `train`; includes the version ("Highlander SE") |
| `model_year` | int64 | integer in 100 % of the rows |
| `milage` | int64 | integer in 100 % of the rows (no texts such as "51,000 mi.") |
| `fuel_type` | string | includes `–` (em dash) and `not supported` as "no data" |
| `engine` | string | |
| `transmission` | string | 46 free-text values |
| `ext_col`, `int_col` | string | |
| `accident`, `clean_title` | string | |
| `target` | int64 | the price; integer in 100 % of the rows. Min 2,000, median 28,000, max 2,954,083 (`train`) |

## Mapping to `CarListing`

The code is in `src/autoprice_copilot/data/kagglex_cohort4.py`.

| Raw column | Field | Rule |
|---|---|---|
| `brand` | `make` | as is (the schema strips whitespace), except the three makes that the source splits in two: "Land" + "Rover ..." → "Land Rover", "Alfa" + "Romeo ..." → "Alfa Romeo", "Aston" + "Martin ..." → "Aston Martin" (see "Data quality") |
| `model` | `model` | as is, with the version included; it is not split because that would require fragile rules. For a rejoined make, its second word is removed from the start of the model ("Rover Range Rover Sport HSE" → "Range Rover Sport HSE") |
| — | `version` | `None` |
| `model_year` | `year` | integer |
| `milage` | `mileage_km` | `round(miles × 1.609344)` |
| `transmission` | `transmission` | table below |
| `fuel_type` | `fuel_type` | lowercase; `–`, `-`, `not supported` or empty → `None` |
| — | `city`, `cosmetic_condition` | `None` (not invented) |
| `target` | `price` | number |
| — | `currency` | `"USD"` |
| — | `source` | `"vumichien/kagglex-cohort4"` |

**Discarded columns:** `id`, `engine`, `ext_col`, `int_col`, `accident` and `clean_title`. The schema shared with Radar does not have those fields. `accident` and `clean_title` probably influence the price; using them would require changing the schema in `docs/PROYECTO.md`, which is the project owner's decision.

**Invalid rows:** each row is validated with `CarListing`. If it fails (for example, price 0 or empty mileage), it is skipped, counted (`rows_skipped`) and the reason is logged. A value is never adjusted so that it passes. If more than 5 % are skipped, the download stops because that indicates a broken mapping. On the pinned revision **26 rows are skipped** (23 in `train`, 3 in `validation`), all of them by the split-make rule: 6 split makes without their second word + 20 models of a split make under another make. Separately, **619 mapped rows are discarded** (`rows_discarded`) by the wrong-make rule; the 5 % guard does not apply to them. Both rules are in "Data quality".

**Outliers:** they are not filtered. There are prices of up to 2.95 M USD. The model works with the logarithm of the price, which reduces their effect without deleting data.

### Transmission

Rule, with whole words and case-insensitive:

- **Automatic markers:** `A/T`, `At`, `automatic`, `CVT`, `DCT`.
- **Manual markers:** `M/T`, `Mt`, `manual`.
- `automatic` or `manual` only if markers of **one** type appear. If both appear, or neither, the value is `other`.

No real value uses "at" as a preposition: the only one that contains `At` as a word is `6 Speed At/Mt`, which has both markers and ends up as `other`. `Transmission w/Dual Shift Mode` is almost always an automatic with a manual mode, but the text does not say so, so it stays as `other` so as not to invent data.

Actual raw values (`train` + `validation`):

| Raw value | Normalized | Rows |
|---|---|---|
| `A/T` | `automatic` | 16,757 |
| `8-Speed A/T` | `automatic` | 7,287 |
| `Transmission w/Dual Shift Mode` | `other` | 6,454 |
| `6-Speed A/T` | `automatic` | 5,944 |
| `6-Speed M/T` | `manual` | 3,618 |
| `7-Speed A/T` | `automatic` | 3,415 |
| `10-Speed A/T` | `automatic` | 2,187 |
| `8-Speed Automatic` | `automatic` | 1,189 |
| `5-Speed A/T` | `automatic` | 1,185 |
| `9-Speed A/T` | `automatic` | 1,073 |
| `4-Speed A/T` | `automatic` | 764 |
| `5-Speed M/T` | `manual` | 718 |
| `CVT Transmission` | `automatic` | 692 |
| `10-Speed Automatic` | `automatic` | 642 |
| `6-Speed Automatic` | `automatic` | 516 |
| `Automatic` | `automatic` | 441 |
| `M/T` | `manual` | 359 |
| `9-Speed Automatic` | `automatic` | 344 |
| `7-Speed Automatic with Auto-Shift` | `automatic` | 110 |
| `7-Speed M/T` | `manual` | 104 |
| `Automatic CVT` | `automatic` | 95 |
| `1-Speed A/T` | `automatic` | 60 |
| `8-Speed Automatic with Auto-Shift` | `automatic` | 55 |
| `Transmission Overdrive Switch` | `other` | 54 |
| `7-Speed Automatic` | `automatic` | 41 |
| `6-Speed Manual` | `manual` | 34 |
| `5-Speed Automatic` | `automatic` | 24 |
| `7-Speed Manual` | `manual` | 22 |
| `6-Speed Automatic with Auto-Shift` | `automatic` | 17 |
| `8-Speed Manual` | `manual` | 9 |
| `4-Speed Automatic` | `automatic` | 8 |
| `7-Speed` | `other` | 7 |
| `–` (em dash) | `other` | 7 |
| `1-Speed Automatic` | `automatic` | 6 |
| `6-Speed Electronically Controlled Automatic with O` | `automatic` | 6 |
| `7-Speed DCT Automatic` | `automatic` | 6 |
| `10-Speed Automatic with Overdrive` | `automatic` | 5 |
| `2-Speed A/T` | `automatic` | 5 |
| `6-Speed` | `other` | 3 |
| `6 Speed Mt` | `manual` | 2 |
| `9-Speed Automatic with Auto-Shift` | `automatic` | 2 |
| `SCHEDULED FOR OR IN PRODUCTION` | `other` | 2 |
| `6 Speed At/Mt` | `other` | 1 |
| `CVT-F` | `automatic` | 1 |
| `F` | `other` | 1 |
| `Variable` | `other` | 1 |

**Total:** `automatic` 42,877 (79.0 %) · `other` 6,530 (12.0 %) · `manual` 4,866 (9.0 %).

### Fuel

| Raw value | Normalized | Rows (`train` + `validation`) |
|---|---|---|
| `Gasoline` | `gasoline` | 49,439 |
| `Hybrid` | `hybrid` | 1,766 |
| `E85 Flex Fuel` | `e85 flex fuel` | 1,479 |
| `Diesel` | `diesel` | 1,109 |
| `–` (em dash) | `None` | 294 |
| `Plug-In Hybrid` | `plug-in hybrid` | 182 |
| `not supported` | `None` | 4 |

The transmission and fuel tables count the **raw** rows (54,273), before the data-quality rules below.

## Data quality (phase 10, issue #21)

> Full evidence (scripts and outputs) in `docs/flujo/fase-10/04-implementacion.md`.

The source has two quality problems that the mapping now handles. Both rules read only the make and model texts, never the price, and neither one changes a value so that a row passes: a row is repaired only when the source's formatting error is unambiguous, and otherwise it is left out, counted and logged.

### The two problems

1. **Two-word makes split between `brand` and `model`.** The source took the first word of the car's name as the make: "Land Rover Range Rover Sport HSE" became `brand` "Land" + `model` "Rover Range Rover Sport HSE". It happens with exactly three makes: in their rows the model always starts with the same word. Other makes whose model almost always starts with the same word have a real model name there (`Tesla` "Model 3", `Rivian` "R1S", `Saturn` "Sky"). Before phase 10, a search for a "Land Rover" found 0 listings, and the price model learned the make "Land".
2. **Rows with the model of another make.** The same full model text, trim included, appears many times under its real make and once or twice under random makes: "Camaro 2SS" has Chevrolet 414 rows and RAM, Porsche and Toyota 1 each; "Santa Fe SE" has Hyundai 17, Mazda 1 and Toyota 1; "ES 350 Base" has Lexus 162, Mercedes-Benz 3 and Acura 1.

**Probable cause (hypothesis, not verified; the dataset card does not document it):** problem 1 looks like a scraper that took the first word of the name as the make; problem 2 looks like a synthetic generator (see "Origin") that sampled `brand` and `model` with some independence. The doubtful rows checked by hand below have impossible years too, which fits the second idea.

### The rules

- **Rejoin** (in `map_row`): if `brand` is "Land", "Alfa" or "Aston" and the **first word** of the model is "Rover", "Romeo" or "Martin" respectively, the make becomes "Land Rover", "Alfa Romeo" or "Aston Martin" and that word leaves the model. The comparison is by whole word ("Martini Edition" is not "Martin ...").
- **Skip** (also in `map_row`, counted in `rows_skipped`): a split make whose model does not start with its second word ("Land" + "Tahoe LT"), and a model that starts with one of those second words under another make ("Ford" + "Rover LR2 Base"). We cannot know whether the make or the model is wrong, so the row is not repaired by guessing.
- **Discard** (`discard_wrong_make_listings`, after the rejoin, counted in `rows_discarded`): *if exactly the same model text, trim included, appears at least 5 times under another make, and at least 5 times more often than under this make, the row is discarded.* The constants are `HOME_MAKE_MIN_ROWS = 5` and `HOME_MAKE_MIN_RATIO = 5` in `data/kagglex_cohort4.py`. When two makes tie at the top, the home make is chosen by name, which only keeps the logs stable (there are no ties on the real data); a tie is never discarded, because 5 is not 5 times 5.

Why these choices:

- **The full model text, not its first word.** A trim text such as "Santa Fe SE" identifies a car; a first word does not. With a first-word rule, Dodge "Grand Caravan" would be discarded because "Grand" belongs to Jeep's Grand Cherokee, and so would Lincoln "LS V8" (Lexus LS), Lincoln "Continental Reserve" (Bentley Continental) and Chevrolet "1500 Cheyenne" (RAM 1500): 69 more rows, most of them real cars. The chosen rule keeps all of them.
- **A ratio, not a share.** A share threshold ("the home make has ≥ 90 % of the rows") misses "Mazda + Santa Fe SE": a second wrong row (Toyota) lowers Hyundai's share to 89 %. The ratio compares each make with the home make on its own.
- **Precision before recall.** A discarded real car is worse than a kept wrong row, because each discarded row must be defensible on its own.
- **Counted over both splits together.** The rule uses no price, so the target does not leak. It does use the make and model texts of `validation` to count, which is acceptable for a cleaning rule of the source that is fixed before training. And the app serves both splits together (`load_all_listings`), so one count for the whole source keeps a listing in or out whichever split it landed in. Counting on `train` only would discard 612 rows instead of 619: 15 rows are discarded only when counting both splits, and 8 only when counting `train` alone.

### Rows per make

Only the affected makes: 41 of the 53 (43 rows, because Land / Land Rover and Alfa / Alfa Romeo appear under both names). "Rejoined" is listed under the full make; "skipped" and "discarded" under the make the row had in the source.

| Make | Rows rejoined | Rows skipped | Rows discarded |
|---|---|---|---|
| Land Rover | 1,991 | | |
| Alfa Romeo | 142 | | |
| Aston Martin | 50 | | |
| Land | | 4 | |
| Alfa | | 2 | |
| Ford | | 4 | 91 |
| Chevrolet | | | 57 |
| BMW | | 2 | 52 |
| Toyota | | | 44 |
| Audi | | 2 | 35 |
| Nissan | | 2 | 34 |
| Mercedes-Benz | | | 33 |
| Honda | | 1 | 25 |
| Lexus | | | 25 |
| Porsche | | 1 | 24 |
| Volkswagen | | | 20 |
| Jeep | | | 19 |
| Cadillac | | | 17 |
| Dodge | | 1 | 16 |
| GMC | | | 15 |
| Lincoln | | 2 | 11 |
| Subaru | | 1 | 11 |
| Hyundai | | | 11 |
| Acura | | | 9 |
| INFINITI | | | 7 |
| Jaguar | | 2 | 6 |
| Maserati | | | 6 |
| RAM | | 1 | 5 |
| Kia, Ferrari, Buick, Genesis, Chrysler | | | 5 each |
| Volvo, Mazda, Mitsubishi | | | 4 each |
| Bentley | | 1 | 3 |
| Scion, Lamborghini, Rolls-Royce, Pontiac, Tesla, MINI | | | 1 each |
| **Total** | **2,183** | **26** | **619** |

By split: `train` 23 skipped and 475 discarded (43,418 → 42,920); `validation` 3 skipped and 144 discarded (10,855 → 10,708). The 26 skipped rows are 6 split makes without their second word (Land 4: "F-PACE 35t Premium", "XK8 Base", "Commander Sport", "Tahoe LT"; Alfa 2: "488 GTB Base", "Ghibli S Q4") and 20 models of a split make under another make (16 "Rover ...", 3 "Romeo ...", 1 "Martin ...").

### Sensitivity of the wrong-make rule

Rows discarded with other values of the ratio (R) and the minimum rows of the home make (N):

| R / N | 3 | 5 | 10 |
|---|---|---|---|
| 3 | 669 | 636 | 549 |
| **5** | 619 | **619** | 546 |
| 10 | 533 | 533 | 533 |

R=5 / N=5 is the smallest pair that discards all four examples of issue #21 ("Mazda + Santa Fe SE", "Mazda + IS 250 Base", "BMW + Cayenne Platinum Edition", "Mercedes-Benz + ES 350 Base"), and the count does not change around it (N=3 or N=5 give the same 619).

### Doubtful rows checked by hand

The rule discards "Dodge + Sprinter 2500" (1 row, year 2001) and "GMC + Suburban 2500 LS" (2 rows, 2004 and 2006). Both makes did sell a vehicle with that name, but Dodge sold the Sprinter in the US only from 2003, and GMC stopped using the Suburban name after 1999, so these rows are wrong too. No discarded row was found that looks like a real car.

### What the rule cannot catch

- A wrong row whose exact model text never appears under its real make. For example, 79 make/model pairs appear only once in the whole dataset, and their model text appears under no other make, so the rule cannot judge them.
- A model text whose home make has fewer than 5 rows ("Niro Plug-In Hybrid EX Premium": Kia 3, Nissan 2).

After the fix, 46 model texts still appear under more than one make. They stay in the data.

### Effect

- **Searches:** over 1,922 realistic requests built from the dataset's makes and the first one and two words of each model, 42 requests go from 0 matches to some (every Land Rover, Alfa Romeo and Aston Martin request), and 16 odd requests lose matches that only existed because of wrong rows ("Ford Tundra" 7 → 1, "Cadillac Sierra" 3 → 1). No other request changes.
- **Price model:** the metrics barely move (next section). The goal of the fix is correct data, not a better number.

### How to reproduce the counts

Download the data with the new code (`uv run python scripts/download_data.py`): the log prints `read`, `mapped`, `skipped` and `discarded` per split, one `WARNING` line for each skipped row with its id and reason, and, at `DEBUG` level, one line for each discarded row with its make, model, home make and both counts. The per-make table and the sensitivity table come from the throw-away scripts pasted in `docs/flujo/fase-10/04-implementacion.md`.

## Baseline price model

The code is in `src/autoprice_copilot/pricing/baseline.py`.

| Item | Value |
|---|---|
| Algorithm | `HistGradientBoostingRegressor` on `log(price)` (`TransformedTargetRegressor`) |
| Variables | categorical `make`, `model`, `transmission`, `fuel_type` (`OrdinalEncoder`, at most 255 categories per variable) and numeric `year`, `mileage_km` |
| Unused variables | `version`, `city` and `cosmetic_condition`: always `None` in this dataset |
| `model` categories | 1,803 values in `train`; the 1,549 least frequent are grouped into an "infrequent" category to respect the 255 limit |
| Range | quantiles 10 and 90 of the log residuals, measured with out-of-sample predictions (5-fold cross-validation on `train`): `[-0.5259, 0.5180]` (phase 1: `[-0.5262, 0.5207]`). The range is approximately `[0.59 × estimate, 1.68 × estimate]` |
| Training | `uv run python scripts/train_price_model.py` → `data/models/baseline_price_model.joblib` and `data/models/baseline_metrics.json` (not in git), ~20 s |
| Versions | scikit-learn 1.9.1, Python 3.12, dataset at the pinned revision |
| Currency of the estimates | `USD`, that of the training data |

### Metrics (`validation` split, in USD)

Retrained in phase 10 on the cleaned data. The validation set changed too (renamed and left-out rows), so the two columns are not measured on exactly the same cars; the control below is.

| Metric | Phase 10 (current) | Phase 1 |
|---|---|---|
| Rows (`train` / `validation`) | 42,920 / 10,708 | 43,418 / 10,855 |
| **MAE** of the baseline | **14,916** | 14,863 |
| MAE of the median (reference: always predicts the `train` median) | 23,081 | 23,084 |
| **R²** | **0.119** | 0.120 |
| Range coverage (actual prices inside `[minimum, maximum]`) | 79.7 % (target: ~80 %) | 79.6 % |

**Control on the same cars.** Both models evaluated on the 10,252 validation rows that are identical before and after the fix (not renamed and not left out): phase 1 model MAE 14,656, R² 0.112, coverage 79.7 %; phase 10 model MAE 14,671, R² 0.113, coverage 79.6 %. Cleaning 1.2 % of the rows does not change the quality of the model in a meaningful way. That is expected: most of those rows are odd combinations that a real request rarely reaches.

**How to read them:**

- The model **does learn**: its mean error is 35 % lower than always predicting the median.
- The **range is well calibrated**: it says "80 %" and on data it did not see it covers 79.7 %.
- **R² is low** because of the outliers. Diagnosis (one-off, not part of the code; phase 1 values in parentheses):
  - The most expensive 1 % of `validation` (over 210,000 USD, with a maximum of 2.95 M) generates **89 % of the squared error** (89 %).
  - Without that 1 %, R² rises to 0.48 (0.48) and MAE drops to 11,392 (11,362).
  - Measured on the logarithm of the price (relative error, which is what the model optimizes), R² is 0.63 (0.63).
  - The median absolute error is 6,018 USD (5,981).
- **A retrained model gives different numbers for the same car.** Although the metrics barely move, individual estimates do: over the 12 distinct requests of the evaluation, the median change is 5.8 % and the largest is +23 % (Lamborghini Huracán 2022). Retraining on the old data without 498 random rows (the same number the fix removes) moves the same requests by a median of 2.8 % to 7.4 % and at most 3.5 % to 20.1 %, depending on the seed. So this is mostly normal retraining variance, and it is largest for rare, expensive cars with few rows. Two requests move more than in any control: the Huracán 2022 (+23.0 % vs. at most +13.3 %) and the CX-5 2019 (+9.5 % vs. at most +3.1 %); the one discarded Lamborghini row ("Lamborghini + 570S Spider", a McLaren model at 1,950,995 USD) explains about 5 points of the Huracán's change. Details in `docs/flujo/fase-10/04-implementacion.md`.
- With the logarithm, the model estimates a "typical" price (close to the median), not the mean. That is why it struggles with rare luxury cars.
- **What could improve it** (outside the scope of phase 1): `accident` and `clean_title` (require changing the schema), splitting the version from the model, filtering outliers or tuning hyperparameters.

### Security of the model file

`joblib` saves with `pickle`, and **loading a pickle can execute code**. Only the file generated by `scripts/train_price_model.py` on your own machine is loaded, inside `data/models/` (not in git). A `.joblib` downloaded from the internet is never loaded. When loading, the code checks that the content has the expected shape and, if not, raises `PriceModelNotAvailableError`.

## RAG documents

> Phase 3 document. It is updated when the documents, the embedding model or the threshold change.

| Item | Value |
|---|---|
| Origin | **Self-authored** (`data_docs/`, in git). No dataset of car reviews or technical sheets with a reliable license was found on Hugging Face (see `docs/flujo/fase-3/01-plan.md`) |
| Language | Spanish |
| Documents | 27 Markdown files: car-buying procedures in Mexico, inspection and mechanics, technical concepts, price and guides by car type |
| Chunks | 143 (by `## ` sections and paragraphs, at most `RAG_CHUNK_MAX_CHARS` = 1000 characters) |
| Writing rules | No figures (costs, deadlines, fines, percentages, validity periods), no law articles, no names of regulations, no URLs and no sheets for specific models. Each file ends with a self-authored note after a `---` line, which is **not** indexed |
| Embedding model | `intfloat/multilingual-e5-small`, **MIT** license, pinned revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`, 384 dimensions, prefixes `query: ` and `passage: `, normalized vectors |
| Vector database | ChromaDB 1.5.9 on disk (`data/chroma/`, not in git, ~1.2 MB), cosine metric, telemetry off |
| Build | `uv run python scripts/build_index.py`: ~4 s with the model already downloaded |
| `RAG_MIN_SCORE` threshold | **0.85** |

### Threshold calibration

`uv run python scripts/check_retrieval.py` (2026-11-25, after fixing 4 sentences in the documents in round 2): best score for 12 questions that the documents **do** cover and 8 that they **do not** cover (model sheets and unrelated topics). The questions are in Spanish because that is the language of the users and of the documents.

| # | Question | Group | Best score | Best chunk | Passes |
|---|---|---|---|---|---|
| 1 | ¿Qué debo revisar en el REPUVE antes de comprar un auto usado? | with answer | 0.913 | repuve-consulta:0 | yes |
| 2 | ¿Qué documentos debe tener un auto seminuevo? | with answer | 0.936 | documentos-seminuevo:5 | yes |
| 3 | ¿Qué es un endoso en la factura de un auto? | with answer | 0.928 | factura-y-refacturacion:2 | yes |
| 4 | ¿Cómo sé si un auto estuvo inundado? | with answer | 0.888 | senales-choque-inundacion:2 | yes |
| 5 | ¿Cómo detecto si le bajaron el kilometraje a un auto? | with answer | 0.906 | kilometraje-alterado:0 | yes |
| 6 | ¿Qué diferencia hay entre una transmisión CVT y una automática? | with answer | 0.898 | tipos-de-transmision:0 | yes |
| 7 | ¿Qué significa que las llantas se gasten de un solo lado? | with answer | 0.871 | llantas:0 | yes |
| 8 | ¿Para qué sirve un escáner OBD-II al comprar un auto? | with answer | 0.922 | escaner-obd2:0 | yes |
| 9 | ¿Cómo pago de forma segura al comprarle un auto a un particular? | with answer | 0.893 | pagos-seguros-y-fraudes:2 | yes |
| 10 | ¿Qué debe incluir un contrato de compraventa de un auto? | with answer | 0.915 | contrato-compraventa:1 | yes |
| 11 | ¿Qué es la tracción integral? | with answer | 0.885 | tipos-de-traccion:0 | yes |
| 12 | ¿Qué reviso en una pickup usada que se usó para trabajo? | with answer | 0.913 | guia-pickup:0 | yes |
| 13 | ¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985? | without answer | 0.783 | tipos-de-transmision:0 | no |
| 14 | ¿Cuántos kilómetros por litro rinde un Nissan Versa 2020? | without answer | 0.821 | mantenimiento-preventivo:1 | no |
| 15 | ¿De cuántos litros es el tanque de una Toyota Hilux? | without answer | 0.811 | mantenimiento-preventivo:1 | no |
| 16 | ¿Qué motor trae el Ford Mustang 1967? | without answer | 0.799 | tipos-de-transmision:4 | no |
| 17 | ¿Cuál es la capital de Francia? | without answer | 0.747 | pagos-seguros-y-fraudes:1 | no |
| 18 | ¿Quién ganó el mundial de futbol de 2010? | without answer | 0.708 | documentos-seminuevo:1 | no |
| 19 | Dame una receta de enchiladas verdes. | without answer | 0.824 | prueba-de-manejo:5 | no |
| 20 | ¿Cómo instalo Python en Windows? | without answer | 0.784 | escaner-obd2:2 | no |

- **With answer:** from 0.871 to 0.936. **Without answer:** from 0.708 to 0.824. The groups do not overlap.
- The exact midpoint of the gap is 0.848 (the script rounds it to 3 decimals since round 2). **0.85** was kept, which also falls inside the gap: it leaves the same margin on both sides instead of hugging the lowest question with an answer (0.871), which would leave no margin for a similar question.
- **Narrow margin:** 0.026 above the highest question without an answer ("enchilada recipe", 0.824) and 0.021 below the lowest question with an answer (uneven tire wear, 0.871). With 20 questions the calibration is indicative, not statistical; the phase 4 evaluation tests it with more cases.
- The technical-sheet questions ("how many km per liter does a 2020 Versa get?", 0.821) fall close to the threshold because the documents do talk about consumption and maintenance in general. They are the hardest case for "I don't know".

### Reproducibility of the index

> Phase 8 (issue #13). Full evidence in `docs/flujo/fase-8/04-implementacion.md`.

**What was observed.** In phase 7, the same REPUVE question cited different lower-ranked fragments in the local API and in the API container (`tipos-de-combustible` and `prueba-de-manejo` appeared only in the container).

**Cause.** The query prefix of the embedding model. `.env.example` used to set `EMBEDDING_QUERY_PREFIX="query: "` with quotes, so that the trailing space would survive. On the host, `uv run --env-file .env` removes those quotes (pydantic-settings never reads the file: `Settings` has no `env_file`). `docker run --env-file .env` passes the value literally, so inside the container the prefix was `"query: "`, quotes included. Every query was embedded with an input the e5 model was not trained with. The image's index was built during `docker build`, without `.env`, so its fragments were fine; only the queries were affected.

**Evidence.**

| Check | Result |
|---|---|
| Fresh host index vs. the existing `data/chroma` | Bit-identical (max vector difference 0) |
| Fresh host index vs. the image's index (`docker cp`) | The same ids, texts and metadata; vectors differ by at most 5.96e-08 (float32 rounding on Windows vs. Linux); the same ranking |
| `check_retrieval.py` top-k, 20 fixed questions, host vs. image | Identical except for the platform and Python lines |
| 5 + 5 API calls with Gemini, before the fix | The same `search_docs` query got different sources on the host and in the container |
| The same captured queries through both retrievers, without `.env` | Identical; so the difference was in the container's configuration, not in the index |
| Container with `-e 'EMBEDDING_QUERY_PREFIX="query: "'` | Reproduces the container's sources, and lowers or raises scores by about 0.02–0.03 |

**Impact on "I don't know".** With the quoted prefix, "¿Cuántos kilómetros por litro rinde un Nissan Versa 2020?" (not covered by the documents) scored 0.853 and passed `RAG_MIN_SCORE` (0.85), so the container would have cited "Tipos de combustible" instead of saying "no sé". The phase 4 evaluation ran on the host with the correct prefix, so `docs/EVALS.md` is not affected.

**Fix (phase 8).**

- `.env.example` no longer sets the two prefixes; the defaults in `config.py` (`"query: "`, `"passage: "`) apply.
- `config.py` rejects, at startup, a prefix that starts with `"` or `'`, with a message that names `docker run --env-file`. A wrong prefix never fails on its own; it only moves scores, so it must fail fast.
- `tests/test_config.py` requires every value in `.env.example` to be written so that `uv run --env-file` and `docker run --env-file` read it the same: no quotes, no surrounding whitespace, no ` #` comment.
- A `.env` copied before phase 8 must delete the `EMBEDDING_QUERY_PREFIX` and `EMBEDDING_DOCUMENT_PREFIX` lines (or comment them out with `#`).

**How to compare two environments.** Compare retrieval with **fixed queries**, never through the agent. The LLM rewrites the question into the `search_docs` query, and that rewrite varies between runs (a separate effect, tracked in issue #16). So two agent answers can cite different fragments even with identical indexes. `scripts/check_retrieval.py` prints the environment (platform, Python, packages, the embedding model with both prefixes, `top_k`) and the full top-k of 20 fixed questions, one line per question. There are two modes:

| Mode | Question it answers | Host command | Container command |
|---|---|---|---|
| **Index** | Are the two indexes equivalent? (Code defaults on both sides.) | `uv run python scripts/check_retrieval.py > host.txt` | `docker run --rm <image> python scripts/check_retrieval.py > image.txt` |
| **Deployment** | Does the running configuration retrieve the same as the host? (The same `.env` on both sides. This is the mode that would have caught #13.) | `uv run --env-file .env python scripts/check_retrieval.py > host.txt` | `docker run --rm --env-file .env <image> python scripts/check_retrieval.py > image.txt` |

Run the commands from Git Bash or PowerShell 7. Then `diff --strip-trailing-cr host.txt image.txt`, or `git diff --no-index --ignore-cr-at-eol host.txt image.txt`. In Windows PowerShell 5, `>` writes UTF-16: use `| Out-File -Encoding utf8 host.txt` instead.

Expected differences: the `Platform` and `Python` lines. Look at the ids and their order first. The last decimal of a score can differ between machines without any change in the ranking.
