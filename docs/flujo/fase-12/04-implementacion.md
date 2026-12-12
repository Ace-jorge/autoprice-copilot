# Phase 12 — Implementation: prepare the public Streamlit demo for Streamlit Community Cloud

Branch `fase-12-streamlit-cloud`, from `main` after PR #34. It applies `01-plan.md` with the changes in `03-decision.md` (APPROVED WITH CHANGES). Fixes #33.

## What I did

| File | Change |
|---|---|
| `src/autoprice_copilot/config.py` | `demo_question_limit: int \| None = None` (1 to 1000) and `demo_build_missing_data: bool = False`. |
| `.env.example` | `DEMO_QUESTION_LIMIT=` (empty = no limit) and `DEMO_BUILD_MISSING_DATA=false`, with a comment. |
| `.gitignore`, `.dockerignore` | `.streamlit/secrets.toml`. |
| `app/streamlit_app.py` | `copy_secrets_to_environment()`, the data build inside `load_agent()`, `DemoDataBuildError`, the Spanish error in `main()` and `question_limit_reached()`. 199 lines. |
| `tests/test_streamlit_app.py` | 9 new tests (secrets, data build, build failure and retry, question limit). The isolation fixture also undoes the variables that the app writes. |
| `tests/test_config.py` | Defaults, reading from the environment, `DEMO_QUESTION_LIMIT=0` rejected. |
| `tests/test_dockerignore.py` | Also requires `.streamlit/secrets.toml` in `.dockerignore`, and a new test for `.gitignore`. |
| `tests/fakes.py` | The two new variables in `SETTINGS_ENV_VARS`. |
| `README.md`, `README.es.md` | "Deploying the demo on Streamlit Community Cloud" and a row in the "tested live / with mock" table. No live-demo link. |
| `docs/explicaciones/fase-12.md` | Explanation in Spanish. |

How the coordinator's instructions were applied:

1. **Branch:** `fase-12-streamlit-cloud` from `main`. `feat/streamlit-cloud-deploy` was neither reused nor merged.
2. **Secrets (R1, O1):** `copy_secrets_to_environment()` calls `st.secrets.load_if_toml_exists()`. If it returns `True`, it copies every root-level scalar into `os.environ` and overwrites what is there. `bool` is checked first and becomes `"true"`/`"false"`; `str | int | float` becomes `str(value)`. Sections are skipped. It is the first statement of `main()` after `st.set_page_config`, before anything builds `Settings()`.
3. **Spinner and errors (R2):** `load_agent()` makes no `st.*` UI calls. Its only spinner is `show_spinner=LOADING_MESSAGE`, which now says that on a new server the first start also prepares the data and takes a few minutes. `build_data()` turns `CalledProcessError` and `OSError` into `DemoDataBuildError(script)`. `main()` catches only that error, shows `st.error` with the script name (never its stderr) and a pointer to the server log, then calls `st.stop()`. Nothing catches `Exception`. Other startup errors still reach Streamlit as before (`test_startup_error_is_shown_with_its_message` is unchanged).
4. **Concurrent cold start (risk 4):** Streamlit 1.67.0 already guarantees that the value is computed once, so no `threading.Lock` was added. In `streamlit/runtime/caching/cache_utils.py`:
   - Lines 541-549 (`compute_value_lock`): *"many sessions may try to access a not-yet-cached value simultaneously. We use a lock to ensure that only one of those sessions computes the value, and the others block until the value is computed."*
   - Lines 851-875 (`_handle_cache_miss`): the miss path holds `compute_value_lock(value_key)` (line 868). Once a waiting session has the lock, it reads the cache again ("double-checked locking") and returns the value that the first session computed.
   - An exception is not written to the cache. This is why the next load tries the build again (`test_failed_build_is_tried_again_on_the_next_load`).
5. **Test isolation (R3):** test secrets go through `AppTest.secrets`, and `start_app()` asserts that every secret name is in `SETTINGS_ENV_VARS`. `isolated_app` removes those variables from `os.environ` in its teardown, because the app writes them outside `monkeypatch`. `AppTest` puts the real `st.secrets` object back after each run (`app_test.py`, lines 672-677 and 723-726). No `secrets.files` override was needed.
   - **Why `AppTest.secrets` is faithful:** `AppTest` replaces `st.secrets` with a `Secrets` object whose values are already loaded. Streamlit's own promotion to environment variables does not run on that path. The app's helper still runs its normal path: `load_if_toml_exists()` returns `True`, then `items()`. So the tests exercise our copy, not Streamlit's. The overwrite test proves it: the environment has `RAG_TOP_K=2`, the secret has `"9"`, and the settings get `9`. The real file path was also checked once by hand (see "Manual checks").
6. **`.gitignore` test:** it reads `.gitignore` with the same `read_patterns()` helper as `.dockerignore`, with no `git` subprocess.
7. **Zero cost in the READMEs:** a step asks for keys from accounts without billing enabled, and says why the question limit does not prevent charges. The secrets template only has `"..."` placeholders, plus `DEMO_BUILD_MISSING_DATA = true` and `DEMO_QUESTION_LIMIT = 10`.
8. **No live-demo link.** The table row says "Prepared and tested with mocks; not deployed by this PR".
9. **Risk 1:** no `sys.path` workaround (see "Risks").
10. `docs/explicaciones/fase-12.md` explains why a subprocess is used instead of imports, why the limit is per session, and the precedence of the secrets.
11. The outputs are below.
12. `app/streamlit_app.py` has **199 lines**, so nothing moved to `app/cloud.py` (see "Changes compared to the plan").
13. One PR to `main` with `Fixes #33`.

## Changes compared to the plan

- **Every scalar secret is copied, not only booleans.** This is the coordinator's instruction 2 (R1). The plan relied on Streamlit's promotion for strings and numbers.
- **One spinner.** The plan had a second spinner inside `load_agent()`; it was dropped (instruction 3, R2).
- **Retry test, renamed:** `test_failed_build_is_tried_again_on_the_next_load` (in the plan: `..._retried_on_the_next_load`). It checks the same behavior.
- **Secrets tests:** the plan's `test_root_level_secrets_reach_the_settings` became `..._and_overwrite_the_environment`, because it also asserts the precedence. The boolean secret is tested in `test_missing_data_is_built_with_the_scripts_in_order`: there `DEMO_BUILD_MISSING_DATA = True` is a TOML boolean, and the build really starts.
- **Module docstring shortened.** The first version was 204 lines. Moving the helpers to `app/cloud.py` would need an import that works both under `streamlit run` and in the tests: `streamlit run` puts `app/` on `sys.path`, not the repository root, and `app` is not part of the installed package. That would mean a `sys.path` change or a packaging change, which is more than four lines are worth (KISS). The docstring was condensed instead, to 199 lines, keeping the precedence rule in it.

## How to run it (Windows / PowerShell)

```powershell
cd <path-to-repo>
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports

# Local demo, as before (no secrets file): no data build, no question limit
uv run --env-file .env streamlit run app/streamlit_app.py
```

To try the Community Cloud behavior locally, create `.streamlit/secrets.toml` (git-ignored). It needs no keys, because the keys still come from `--env-file`. Point the data to an empty folder:

```toml
LISTINGS_DIR = "<empty-folder>/listings"
PRICE_MODEL_PATH = "<empty-folder>/models/baseline_price_model.joblib"
CHROMA_DIR = "<empty-folder>/chroma"
DEMO_BUILD_MISSING_DATA = true
DEMO_QUESTION_LIMIT = 2
```

Then run the same `streamlit run` command, and delete the file afterwards.

The deploy steps for Community Cloud are in `README.md`, "Deploying the demo on Streamlit Community Cloud".

## Test results

```
> uv run pytest -q
584 passed in 113.48s (0:01:53)

> uv run ruff check .
All checks passed!

> uv run ruff format --check .
97 files already formatted

> uv run lint-imports
Contracts: 34 kept, 0 broken.
```

The 15 tests in `tests/test_streamlit_app.py` (6 existing and 9 new) run in about 60 s. No real script runs and nothing goes to the network: `subprocess.run` and `wiring.build_agent` are replaced with fakes, and the data paths point to `tmp_path`.

## Manual checks

Driver: a script in my scratchpad, outside the repository. It ran the **real** `app/streamlit_app.py` with `AppTest` and **without** `AppTest.secrets`, so Streamlit read the real `.streamlit/secrets.toml` from the repository root. It also ran the real `wiring`, the real scripts and the live LLMs, with keys from `uv run --env-file .env`. It asked two questions and then read the peak working set of the process (`GetProcessMemoryInfo`). The temporary secrets file had no keys, only the data paths (an empty scratchpad folder), `DEMO_BUILD_MISSING_DATA = true` and `DEMO_QUESTION_LIMIT = 2`.

**1. Cold start, empty data folder** (2026-12-12). The relevant log lines:

```
INFO download_data: train: read=43418 mapped=42920 skipped=23 discarded=475 -> <scratchpad>\demo-data\listings\train.parquet
INFO download_data: validation: read=10855 mapped=10708 skipped=3 discarded=144 -> <scratchpad>\demo-data\listings\validation.parquet
INFO train_price_model: Training on 42920 listings, validating on 10708
INFO train_price_model: Model saved to <scratchpad>\demo-data\models\baseline_price_model.joblib (scikit-learn 1.9.1)
INFO build_index: Read 27 documents from data_docs: 143 chunks
INFO build_index: Index written to <scratchpad>\demo-data\chroma in 11.9s
startup: 129s exception=False errors=[]
answer: El precio estimado para un Toyota Camry 2018 automático con 80,000 km es de **\$30,770.92 USD**, con un rango ...
answer: Basado en mis documentos, al revisar un auto usado antes de comprarlo debes considerar lo siguiente: ...
input disabled after 2 questions: True | info: ['Llegaste al límite de 2 preguntas de esta demo. Gracias por probarla: el código está en GitHub.']
```

The memory reading of this first run printed 0 because the `ctypes` call in my driver was wrong (the driver's fault, not the app's). It was fixed for the next run.

**2. Warm start, same secrets, data already on disk:** no script ran.

```
startup: 44s exception=False errors=[]
input disabled after 2 questions: True | info: ['Llegaste al límite de 2 preguntas de esta demo. ...']
peak working set of the app process: 1474 MB
```

**3. Secrets file ignored by git, then deleted:**

```
> git status --short --ignored .streamlit
!! .streamlit/secrets.toml
> rm .streamlit/secrets.toml; ls .streamlit
config.toml
```

**4. No secrets file (local run unchanged):** it used the repository's `data/`, ran no script and set no limit.

```
startup: 38s exception=False errors=[]
input disabled after 2 questions: False | info: []
peak working set of the app process: 1470 MB
```

**Peak memory (RSS / working set) of the app process: about 1.47 GB** on Windows, after loading PyTorch, the embedding model, Chroma, the price model and about 53.6k listings. The number includes the `AppTest` harness and the two LLM calls. The data scripts run in their own processes and do not add to it. Community Cloud allows between 690 MB and 2.7 GB (risk 2).

## Risks

1. **The host may not install `autoprice_copilot` itself.** Community Cloud lists `uv.lock` as a supported dependency file, but its docs do not say whether the project package (from `src/`) is installed. If it is not, the app fails at `import autoprice_copilot`. As instructed, there is no `sys.path` workaround. If the owner's deploy hits this, it becomes a new issue.
2. **Memory.** The app peaked at about 1.47 GB locally. That fits the 2.7 GB maximum, but not the 690 MB minimum that the host can give. If the host stops the app, it shows its own "resource limits" page; the app cannot catch that. The README says so.
3. **Cold starts.** The first start took 129 s on a laptop and will be slower on the free host. It can happen again after a restart or after 12 hours of sleep, because local files are not guaranteed to persist. The spinner says it takes a few minutes.
4. **Not verified on the real host** until the owner deploys it after the merge. The live-demo link will come in a later small PR.

## Known issues

None found outside the phase. Issues #7, #16, #26 and #28 stay open, unchanged.
