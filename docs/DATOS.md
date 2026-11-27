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
| Rows mapped to `CarListing` | `train`: 43,418 · `validation`: 10,855 (0 discarded) |
| Currency | `USD` (assumption, see below) |
| Download | `uv run python scripts/download_data.py` → `data/listings/{train,validation}.parquet` (not in git) |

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
| `brand` | `make` | as is (the schema strips whitespace) |
| `model` | `model` | as is, with the version included; it is not split because that would require fragile rules |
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

**Invalid rows:** each row is validated with `CarListing`. If it fails (for example, price 0 or empty mileage), it is discarded, counted and the reason is logged. A value is never adjusted so that it passes. If more than 5 % are discarded, the download stops because that indicates a broken mapping. On the pinned revision no row was discarded.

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

## Baseline price model

The code is in `src/autoprice_copilot/pricing/baseline.py`.

| Item | Value |
|---|---|
| Algorithm | `HistGradientBoostingRegressor` on `log(price)` (`TransformedTargetRegressor`) |
| Variables | categorical `make`, `model`, `transmission`, `fuel_type` (`OrdinalEncoder`, at most 255 categories per variable) and numeric `year`, `mileage_km` |
| Unused variables | `version`, `city` and `cosmetic_condition`: always `None` in this dataset |
| `model` categories | 1,803 values in `train`; the 1,549 least frequent are grouped into an "infrequent" category to respect the 255 limit |
| Range | quantiles 10 and 90 of the log residuals, measured with out-of-sample predictions (5-fold cross-validation on `train`): `[-0.5262, 0.5207]`. The range is approximately `[0.59 × estimate, 1.68 × estimate]` |
| Training | `uv run python scripts/train_price_model.py` → `data/models/baseline_price_model.joblib` and `data/models/baseline_metrics.json` (not in git), ~20 s |
| Versions | scikit-learn 1.9.1, Python 3.12, dataset at the pinned revision |
| Currency of the estimates | `USD`, that of the training data |

### Metrics (`validation` split, 10,855 listings, in USD)

| Metric | Value |
|---|---|
| **MAE** of the baseline | **14,863** |
| MAE of the median (reference: always predicts the `train` median) | 23,084 |
| **R²** | **0.120** |
| Range coverage (actual prices inside `[minimum, maximum]`) | 79.6 % (target: ~80 %) |

**How to read them:**

- The model **does learn**: its mean error is 36 % lower than always predicting the median.
- The **range is well calibrated**: it says "80 %" and on data it did not see it covers 79.6 %.
- **R² is low** because of the outliers. Diagnosis done once (not part of the code):
  - The most expensive 1 % of `validation` (over 210,000 USD, with a maximum of 2.95 M) generates **89 % of the squared error**.
  - Without that 1 %, R² rises to 0.48 and MAE drops to 11,362.
  - Measured on the logarithm of the price (relative error, which is what the model optimizes), R² is 0.63.
  - The median absolute error is 5,981 USD.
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
