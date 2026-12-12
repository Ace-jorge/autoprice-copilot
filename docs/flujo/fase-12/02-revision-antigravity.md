# Phase 12 — Plan review (Antigravity)

The plan is solid, stays strictly within Phase 12's scope, respects all constraints in `docs/PROYECTO.md` (zero cost, no committed data, no secrets in git/image, offline tests, `import-linter` boundaries), and makes sensible KISS/YAGNI choices. Adding `.streamlit/secrets.toml` to `.dockerignore` alongside `.gitignore` is a good security catch.

On the two open questions for the coordinator:
1. **`DEMO_QUESTION_LIMIT` default:** `None` is the right choice — the Phase 12 row explicitly requires *"without changing local runs"*, and a default of `10` would alter local and Docker sessions.
2. **Secrets precedence:** accepting Streamlit's overwrite behavior is KISS and accurate; no `secrets.toml` exists locally or in Docker, so local runs remain unchanged.

## Blocking

None.

## Recommended

1. **Copy all root-level scalar secrets explicitly instead of relying on Streamlit's internal promotion** (`01-plan.md`, Decision 1)
   - **What is wrong:** The plan relies on Streamlit's internal `_maybe_set_environment_variable` to promote root-level `str`/`int`/`float` secrets to `os.environ` and only copies `bool` values itself.
   - **Why it matters:** `st.secrets.load_if_toml_exists()` parses lazily only once per process; if `os.environ` is later cleared (as in `isolated_app` between tests) or if `AppTest.secrets` populates `st.secrets` without going through `_maybe_set_environment_variable`, relying on Streamlit's side effect becomes brittle. It also ties the app to an internal implementation detail of Streamlit 1.67.
   - **Proposal:** In the secrets helper in `app/streamlit_app.py`, after confirming `st.secrets.load_if_toml_exists()` is truthy, iterate root-level items and copy all scalar types (`bool` checked before `int` because `isinstance(True, int)` is `True`: `bool` → `"true"`/`"false"`, `str | int | float` → `str(value)`) into `os.environ`. It adds two lines, keeps the exact same overwrite precedence, and works identically with real `secrets.toml` and `AppTest.secrets`.

2. **Avoid nesting `st.spinner` inside `@st.cache_resource(show_spinner=...)`** (`01-plan.md`, Decision 3)
   - **What is wrong:** `load_agent()` is decorated with `@st.cache_resource(show_spinner=LOADING_MESSAGE)`, and Decision 3 proposes running the three build scripts *"under a spinner with a Spanish message"* inside `load_agent()`.
   - **Why it matters:** Calling Streamlit UI elements inside a `@st.cache_resource` function can produce nested spinners or trigger Streamlit's cached-element replay/warning behavior.
   - **Proposal:** Keep a single spinner — either rely on `show_spinner` on `@st.cache_resource` with a message that covers initial data preparation when needed, or set `show_spinner=False` on `load_agent()` and handle the spinner cleanly outside the cached function if you want distinct messages. Verify during implementation that no Streamlit cache warning is emitted.

3. **Ensure test isolation for `st.secrets` and promoted environment variables** (`01-plan.md`, Test plan — `tests/test_streamlit_app.py`)
   - **What is wrong:** `test_root_level_secrets_reach_the_settings` will load secrets into the `st.secrets` singleton and write values into `os.environ` directly (not via `monkeypatch.setenv`).
   - **Why it matters:** `st.secrets` caches its parsed dictionary across runs in the same process, and direct `os.environ` writes are not rolled back by `monkeypatch` unless explicitly cleaned up. Without resetting `st.secrets` (and ensuring any test secret keys are cleaned up), the secrets test can leak state into `test_without_a_secrets_file_settings_come_from_the_environment` or other tests.
   - **Proposal:** Reset `st.secrets` state (and any overridden `secrets.files` config option) in a fixture or `try`/`finally` / `monkeypatch` teardown, and restrict test secrets to keys listed in `SETTINGS_ENV_VARS` (which `isolated_app` clears).

## Optional

1. **Clarify where `Settings()` is built relative to `load_agent()`** (`01-plan.md`, Decisions 1, 3 and 5)
   - **What is wrong:** `main()` now needs `demo_question_limit` from `Settings()`, while `load_agent()` also needs `Settings()` to check data paths and call `wiring.build_agent(settings)`.
   - **Why it matters:** Making sure the secrets helper runs in `main()` before both `Settings()` and `load_agent()` (so `demo_question_limit` also picks up root-level secrets) prevents an easy ordering bug where `load_agent()` sees secrets but `main()` does not.
   - **Proposal:** Call the secrets helper once at the start of `main()`, construct `settings = Settings()` (or have `load_agent()` read `Settings()` after secrets are loaded), and keep the ordering explicit in `main()`.
