# Phase 12 — Plan: prepare the public Streamlit demo for Streamlit Community Cloud

## Objective

Make `app/streamlit_app.py` deployable on **Streamlit Community Cloud (free tier)** as a public portfolio demo (issue #33), without changing how it runs locally or in Docker:

1. **Secrets → settings.** On Community Cloud, settings come from the app's secrets (TOML pasted in the app's settings), not from `.env`. Root-level secrets must reach `Settings()` as environment variables before it is built.
2. **Data built at startup.** The host never runs the Dockerfile, so the listings, the baseline price model and the Chroma index do not exist. When enabled, the app builds whatever is missing by running the existing scripts (`download_data.py`, `train_price_model.py`, `build_index.py`) in subprocesses, in the same order as the Dockerfile. `app/` keeps every `import-linter` contract.
3. **Per-session question limit** with a Spanish message, so a public link does not use up the free LLM quota as fast.
4. **Startup failures are shown clearly** in Spanish, not as a raw traceback (Antigravity's O1 on the triage).
5. **Deploy steps** in `README.md` and `README.es.md`, honest about what the limit protects, with **no live-demo link** until the owner has deployed the app.

Technologies covered (from the phase row): **Delivery, Deployment**. In interview terms: deploying an LLM app to a free PaaS, secrets management, cold-start data bootstrapping, and basic abuse/quota protection.

### Inherited items and open issues

`gh issue list --state open` (2026-12-12): #33 (this phase), #28, #26, #16, #7.

- **#33** is fixed by this phase. The PR uses `Fixes #33`.
- **#26** and **#28** are pending triage (note under the "Phases" table); not this phase's topic. Left open.
- **#7** and **#16** are documented known issues with no phase. Left open.

The draft on branch `feat/streamlit-cloud-deploy` (commit `b98ffbb`, PR #32 closed) is used **only as a reference**. The plan below differs from it where the draft was wrong or did not cover the triage's points (see decisions 1, 4, 5 and 8).

## Files

### Modified

- `app/streamlit_app.py` — secrets loading, the build-missing-data step with error handling, the question limit and its Spanish messages.
- `src/autoprice_copilot/config.py` — two optional settings: `demo_question_limit: int | None = None` and `demo_build_missing_data: bool = False`.
- `.env.example` — the two new variables, commented, with their defaults.
- `.gitignore` — ignore `.streamlit/secrets.toml`.
- `.dockerignore` — ignore `.streamlit/secrets.toml` (the Dockerfile does `COPY .streamlit/ .streamlit/`, so a local secrets file would otherwise end up in the image).
- `tests/fakes.py` — add `DEMO_QUESTION_LIMIT` and `DEMO_BUILD_MISSING_DATA` to `SETTINGS_ENV_VARS`.
- `tests/test_streamlit_app.py` — tests for the new behavior (see "Test plan").
- `tests/test_config.py` — defaults and validation of the two new settings.
- `tests/test_dockerignore.py` — also require `.streamlit/secrets.toml`.
- `README.md` and `README.es.md` — section "Deploying the demo on Streamlit Community Cloud" and one row in the "tested live / with mock" table.
- `docs/explicaciones/fase-12.md` (created) — explanation in Spanish, including "Arquitectura y principios en esta fase".

### Not modified (on purpose)

- `pyproject.toml`, `uv.lock` — no new dependency; no `requirements.txt` (the phase row says so).
- `scripts/*.py`, `Dockerfile`, `src/autoprice_copilot/wiring.py` — reused as they are.
- `.streamlit/config.toml` — it already sets `headless = true` and turns off usage stats.

## Technical decisions

### 1. Secrets: rely on Streamlit's own promotion, plus booleans

Streamlit already copies every **root-level** secret whose value is a `str`, `int` or `float` into `os.environ` when it parses the secrets (checked in the installed `streamlit/runtime/secrets.py`, 1.67.0, `_maybe_set_environment_variable`; documented in "Secrets management"). It **excludes booleans** and secrets inside TOML sections. It parses lazily, so the app calls `st.secrets.load_if_toml_exists()` before `Settings()`, then copies the root-level booleans as `"true"`/`"false"` itself, so `DEMO_BUILD_MISSING_DATA = true` works with or without quotes.

**Precedence:** Streamlit **overwrites** an existing variable with the secret (`os.environ[k] = str(v)`). The plan accepts that and documents it: on Community Cloud the secrets are the only source, and locally there is no secrets file, so local runs and Docker do not change. The copied booleans follow the same rule, so all secrets behave the same way.

Discarded:
- **"The environment wins"** (the draft, with `os.environ.setdefault`): Streamlit has already overwritten the variable by the time the app's code runs, so `setdefault` does nothing for strings and numbers. The draft's docstring and its test claim the opposite. Keeping the environment's value would need a snapshot of `os.environ` before Streamlit parses the secrets, which the app cannot guarantee (parsing can happen at server start).
- **Reading `st.secrets` inside `Settings`** (a custom pydantic-settings source): `config.py` must not import `streamlit` (contract "streamlit is imported directly only by app").
- **Asking users to quote booleans:** a forgotten quote fails silently (the data is not built and the user sees "run scripts/..."). Copying booleans is three lines.

### 2. Two optional settings in `config.py`

- `demo_build_missing_data: bool = False`. Off by default: locally and in Docker the data is built explicitly, and an app that downloads a dataset by surprise is worse than the clear "run `scripts/...`" error it shows today.
- `demo_question_limit: int | None = Field(default=None, ge=1, le=1000)`. `None` = no limit.

Discarded: a default limit of 10 (the draft). It changes local and Docker runs, where the user is the owner with their own keys. The deploy steps set `DEMO_QUESTION_LIMIT = 10` in the secrets template. If the owner forgets it, the cost is still zero (free tiers do not charge, constraint 1); the quota runs out sooner and the provider fallback answers or the agent says the providers failed.

These are configuration, not a contract change (triage, rule 4).

### 3. Building missing data: subprocess over the existing scripts

`load_agent()` (still `@st.cache_resource`, so it runs once per process) checks, **by path only**, whether the listings (`*.parquet` in `listings_dir`), the price model file and a non-empty `chroma_dir` exist. If any is missing and `demo_build_missing_data` is on, it runs the three scripts in order with `subprocess.run([sys.executable, script], check=True, cwd=REPO_ROOT)`, under a spinner with a Spanish message, and then calls `wiring.build_agent(settings)`.

- **All three run when anything is missing.** The model trains on the listings and the order is the Dockerfile's. A partial state (for example the host restarted mid-build) is repaired by running everything again: the download overwrites, training overwrites and `build_index.py` replaces the index.
- **Subprocesses also help with memory:** the dataset download and training free their memory when each script exits, before the app loads PyTorch and the embedding model.
- `cwd=REPO_ROOT` because the default paths in `Settings` are relative to the repository root, and the scripts read the same environment (the copied secrets included) as the app.

Discarded:
- **Importing `data/`, `pricing/`, `rag/` from `app/`**: breaks the contract "app is an entry layer".
- **Calling the scripts' `main()` in-process**: `scripts/` is not a package, and everything would stay in the app's memory.
- **A new builder function in `wiring.py`**: `wiring` may import everything, but it would duplicate what the scripts already do (DRY), and the in-process memory problem remains.
- **Committing prebuilt data or downloading it from a release asset**: constraint 2 forbids committing data.
- **A setup command of the host**: Community Cloud has no build hook for running scripts.

### 4. Startup failures: one clear Spanish error, then retry on next load

If a script fails (`subprocess.CalledProcessError`) or cannot start (`OSError`), the app shows `st.error` with a Spanish message that names the failing script and says the server log has the details, then `st.stop()`. It raises a small project exception (`DemoDataBuildError`) inside `load_agent()` so `st.cache_resource` **does not cache the failure**: the next page load tries again (useful after a transient network error). A host that runs out of memory kills the whole process; there is nothing to catch, and the README says so (risk 2).

Other startup errors keep today's behavior (Streamlit shows them; their messages already name the command to run). That existing test stays.

Discarded: catching `Exception` (clean-code rule); building in a background thread (more state for a demo; KISS).

### 5. Question limit: per browser session, kept across "Nueva conversación"

`st.session_state.questions_asked` starts at 0 and is **not** reset by "Nueva conversación". When it reaches the limit, `st.chat_input(..., disabled=True)` and `st.info` with: "Llegaste al límite de N preguntas de esta demo. Gracias por probarla: el código está en GitHub." The counter goes up when a question is submitted, before calling the agent, so a question whose providers fail still counts (it still used quota).

What it **does not** protect, stated in both READMEs: reloading the page or opening another browser starts a new session with a new count. It slows down casual use; it is not a security control. The real protection of the quota is the providers' own free-tier limits plus the fallback.

Discarded: a global or persistent counter (a file or a database: new state, and storage on Community Cloud is not guaranteed to persist; YAGNI, as the triage says); rate limiting by IP (the app does not see client IPs reliably).

### 6. Dependencies and Python version

Community Cloud lists `uv.lock` as a supported dependency file (handled with `uv`), and only the first dependency file it finds is used, so the repository must keep **only** `uv.lock`/`pyproject.toml` (no `requirements.txt`). Python 3.12 is chosen in the app's "Advanced settings" at deploy time; the README says so. `torch` already comes from the CPU-only index on Linux (`[tool.uv.sources]`), which keeps the install away from the multi-GB CUDA wheels.

### 7. `import-linter`

No new contract and no change: `app/` only adds `os`, `subprocess`, `sys` and `pathlib` imports. `uv run lint-imports` must stay green.

### 8. READMEs

A section "Deploying the demo on Streamlit Community Cloud" after "Web demo (Streamlit)" in both READMEs: main file `app/streamlit_app.py`, Python 3.12, `uv.lock` as the only dependency file, a secrets template with **placeholder values only** (`"..."`) and root-level keys, `DEMO_BUILD_MISSING_DATA = true` and `DEMO_QUESTION_LIMIT = 10`, a note that `.streamlit/secrets.toml` is git-ignored if they test locally, what the first start does (minutes), and what the limit does and does not protect. One row in the "tested live / with mock" table: "Streamlit Community Cloud: prepared and tested with mocks; not deployed by this PR". **No "Live demo" line or placeholder link** (the draft had `<link coming soon>`; the phase row forbids it).

### 9. Branch, commits and PR

Branch `fase-12-streamlit-cloud` from `main`. Small Conventional Commits (`feat(app): ...`, `test(app): ...`, `docs: ...`). One PR to `main` with `Fixes #33`. The old branch `feat/streamlit-cloud-deploy` is not reused or merged.

### Rules of "Architecture and design principles" that this plan strains

- **Separation of concerns / clean code:** `app/streamlit_app.py` grows (from about 100 to about 170 lines) with deployment concerns. Moving them to a new module (`app/cloud.py`) was considered; KISS wins for now because the three helpers are short and only this entry point uses them. If the file passes ~200 lines during implementation, they move to `app/cloud.py`, with no change to the contracts (`app` is already a root package).
- **Configuration over code:** the script list and their order are a constant in `app/`, not configuration: they mirror the Dockerfile, and making them configurable would be YAGNI.

## Test plan

Everything runs without internet or keys (constraint 4). `subprocess.run` is replaced with a fake that records the commands; no real script runs. The agent is the existing fake (`build_test_agent`, `FakeToolCallingModel`). Data paths point to `tmp_path`.

### `tests/test_streamlit_app.py` (`AppTest`)

- `test_root_level_secrets_reach_the_settings`: string, number **and boolean** root-level secrets (`FALLBACK_PROVIDER = "none"`, `DEMO_QUESTION_LIMIT = 3`, `DEMO_BUILD_MISSING_DATA = true`) appear in the `Settings` passed to `wiring.build_agent`. It writes a real temporary `secrets.toml` and points Streamlit to it (config option `secrets.files`) if `AppTest.secrets` does not go through the same parsing path; the implementation checks which one is faithful and says so in `04-implementacion.md`.
- `test_without_a_secrets_file_settings_come_from_the_environment`: no secrets file → the environment's values are used, nothing else changes (local runs unchanged).
- `test_missing_data_is_built_with_the_scripts_in_order`: enabled + empty paths → the three scripts in Dockerfile order, with `check=True` and `cwd` at the repository root, then the agent is built.
- `test_data_already_on_disk_is_not_rebuilt`: files present → no subprocess.
- `test_missing_data_is_not_built_unless_enabled`: disabled → no subprocess (today's error path stays).
- `test_failed_build_shows_a_spanish_error_and_does_not_build_the_agent`: the fake raises `CalledProcessError` for `train_price_model.py` → `app.error` names that script, `build_agent` is not called, no traceback (`not app.exception`).
- `test_failed_build_is_retried_on_the_next_load`: first run fails, second run (same process, cache not cleared) calls the scripts again.
- `test_question_limit_disables_the_input_even_in_a_new_conversation`: limit 2 → after two questions the input is disabled, the Spanish message is shown, and "Nueva conversación" does not re-enable it; the model was called exactly twice.
- `test_no_limit_by_default`: with no `DEMO_QUESTION_LIMIT`, the input stays enabled after several questions.
- Existing tests stay green, including `test_startup_error_is_shown_with_its_message`.

### `tests/test_config.py`

- Defaults: `demo_question_limit is None`, `demo_build_missing_data is False`.
- `DEMO_QUESTION_LIMIT=0` is rejected; `DEMO_BUILD_MISSING_DATA=true` parses to `True`.

### `tests/test_dockerignore.py` and a new `.gitignore` check

- `.streamlit/secrets.toml` is in `.dockerignore`.
- `.streamlit/secrets.toml` is ignored by git: the test runs `git check-ignore` only if `git` is available, otherwise it reads `.gitignore` (the CI runner has git).

### Manual checks (outputs pasted in `04-implementacion.md`)

- `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports`.
- Local run with a temporary `.streamlit/secrets.toml` (placeholders except my own keys, deleted afterwards and never committed) and an empty temporary data folder: the app builds the data and answers; `git status` shows the secrets file ignored.
- `uv run --env-file .env streamlit run app/streamlit_app.py` without a secrets file behaves as before.
- The real deployment on Community Cloud is done by the owner after the merge (decision 8, risk 1).

## Risks and open questions

### Risks

1. **Unverified on the real host until the owner deploys.** Only the owner can log in to Community Cloud and set the secrets. In particular, the docs do not say whether the `uv.lock` install also installs the project itself (`autoprice_copilot` from `src/`, needed by `app/` and by the scripts). If it does not, the app fails at `import autoprice_copilot`. I will **not** add a `sys.path` workaround on my own: if the owner's deploy shows this, it goes back to the coordinator as a follow-up issue.
2. **Memory (690 MB to 2.7 GB on Community Cloud, documented as changeable).** The app process loads PyTorch, the e5-small embedding model, Chroma, scikit-learn and ~54k listings. Running the build in subprocesses keeps the download and training out of the app's memory, but the app itself may be close to the limit. If the host kills it, Community Cloud shows its own "over resource limits" page; there is nothing to catch. The README says so. Measuring the app's local peak memory (RSS) goes in `04-implementacion.md` as a reference.
3. **First start takes minutes** (dataset download, training, embedding model download, indexing), and the app sleeps after 12 hours without traffic, so a recruiter may hit a cold start. The spinner message says it takes a few minutes. Disk storage is not guaranteed to persist, so the data may be rebuilt after a restart; this is expected.
4. **Two sessions at a cold start.** `st.cache_resource` computes a value once per key and makes concurrent callers wait, so the scripts should not run twice in parallel. I will confirm it in Streamlit's code during implementation and note it; if it is not guaranteed, a module-level `threading.Lock` around the build is the minimal fix.
5. **Secrets precedence** (decision 1) is the opposite of the draft. It is documented in the module docstring and the README.

### Questions for the coordinator

1. Default of `DEMO_QUESTION_LIMIT`: `None` (no limit unless set, local runs unchanged; my proposal) or `10` everywhere (protection even if the owner forgets it in the secrets)?
2. Is accepting Streamlit's precedence (a secret overwrites an existing environment variable) fine, given that no secrets file exists locally or in Docker?

## Out of scope

- Deploying the FastAPI API or the MCP server; paid hosting; AWS, GCP or Azure (phase row).
- The actual deployment and a live-demo link in the READMEs (done by the owner after the merge; a later small PR can add the real URL).
- A global or persistent question counter, rate limiting by IP, authentication.
- `requirements.txt`, changes to `pyproject.toml`/`uv.lock` or to the Dockerfile.
- Issues #7, #16, #26 and #28.
