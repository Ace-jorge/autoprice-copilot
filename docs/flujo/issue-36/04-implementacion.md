# Issue #36 — Implementation

Branch `fix/issue-36-openai-reasoning-effort`. Implements `01-plan.md` with the changes of `03-decision.md`. No live OpenAI calls were made.

## What I did

- **`config.py`**: optional `openai_reasoning_effort` (`OPENAI_REASONING_EFFORT`), unset by default. An unknown value stops the app at startup and the message lists the valid ones.
- **`providers/openai.py`**: passes the effort, and `_temperature()` decides whether the temperature is sent. The `gpt-6` prefix (`REASONING_BY_DEFAULT_PREFIX`) is compared case-insensitively and only while the variable is unset.
- **Wire tests**: `OpenAIResponsesWire`, a fake server with the Responses API format that answers 400 to any request with `temperature` and an effort other than `none`. The regression test checks the endpoint, `temperature`, `reasoning` and the tool schemas in both requests of the turn; "absent" means that the key is not in the body.
- **Adapter and settings tests**: the four rows of the behavior table with temperature 0.3, plus `GPT-6-luna`; default, empty, valid and invalid values of the variable.
- **Documentation**: `docs/PROVIDERS.md`, `README.md`, `README.es.md`, `.env.example` and the stale comments (R3, O1).

## What changed compared to the plan

- The coordinator's instructions 2 to 6 and 8, as written.
- `test_providers.py` has one case more than requested: effort `low` with a model that is not `gpt-6*`, because `docs/PROVIDERS.md` recommends that way out for other models that reject `temperature`.
- "Mock-only" became "paid providers" in the comments that group the five phase 6 providers. The other four adapters keep "mock-only", which is still true for them.
- In both READMEs, OpenAI has its own row in the "Tested live vs. with mocks" table and its own line in the diagram.

**A mistake of mine in the fake server, already fixed.** Its first version gave both responses of a turn the same `id`. That ID becomes the message ID, and LangGraph's `add_messages` replaces a message that repeats one, so the turn failed after the fix with a `TypeError`. The real API gives each response its own ID, so the agent did not change; the fake now does the same.

## How to run it

```powershell
cd <path-to-repo>
uv sync
uv run pytest tests/test_providers_wire.py tests/test_providers.py tests/test_config.py
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

Optional, **paid**, and only for the owner: with `OPENAI_API_KEY`, `OPENAI_MODEL_ID=gpt-6-luna` and `OPENAI_REASONING_EFFORT=none` in `.env`:

```powershell
uv run --env-file .env python scripts/ask.py --provider openai "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
```

## Test results

**Regression test before the fix** (final version of the tests, `config.py` and `providers/openai.py` from `main`):

```
> uv run pytest tests/test_providers_wire.py
E       AssertionError: ["OpenAIInvalidRequestError: Error code: 400 - Unsupported parameter: 'temperature' is not supported with this model."]
FAILED tests/test_providers_wire.py::test_gpt_6_turn_sends_temperature_only_when_the_model_does_not_reason[none-sends-temperature]
FAILED tests/test_providers_wire.py::test_gpt_6_turn_sends_temperature_only_when_the_model_does_not_reason[low-omits-temperature]
FAILED tests/test_providers_wire.py::test_gpt_6_turn_sends_temperature_only_when_the_model_does_not_reason[unset-omits-both]
3 failed, 9 passed
```

The three cases fail with that same error, the one quoted in the issue. `test_other_openai_models_keep_temperature_and_get_no_effort_by_default` passes before and after: other models do not change.

**After the fix:**

```
> uv run pytest tests/test_providers_wire.py
12 passed

> uv run pytest
600 passed            (584 on main)

> uv run ruff check .
All checks passed!

> uv run ruff format --check .
97 files already formatted

> uv run lint-imports
Contracts: 34 kept, 0 broken.
```

## Not verified

- The merged code was never called live. The owner's manual check used a temporary change equivalent to it, only with `gpt-6-luna`, effort `none` and temperature 0.
- The unset default on `gpt-6*` and the other efforts rest on OpenAI's documentation and the offline tests.

## Known issues (out of scope)

- [#37](https://github.com/Ace-jorge/autoprice-copilot/issues/37): the Azure AI Foundry adapter sends `temperature` to reasoning models.
- [#38](https://github.com/Ace-jorge/autoprice-copilot/issues/38): the NVIDIA NIM fallback loses the tool calls made by another provider.
