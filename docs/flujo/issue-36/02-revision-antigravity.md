# Issue #36 — Plan review (Antigravity)

**Reviewed:** `docs/flujo/issue-36/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/issue-36/00-triage.md`, and issue [#36](https://github.com/Ace-jorge/autoprice-copilot/issues/36).

**Summary:** The plan is solid, concise, and stays strictly within the maintenance track. No architecture or dependency rules are violated (`config.py` and `providers/openai.py` only), zero-cost and offline-test constraints hold, the cause is verified against `langchain-openai` 1.8.5 and OpenAI's documentation, the regression test genuinely fails before the fix and passes after it, and the out-of-scope Azure AI Foundry finding is already filed as [#37](https://github.com/Ace-jorge/autoprice-copilot/issues/37) and planned for the PR's "Known issues" section.

**On the default value ("Decision to review"):** Leaving `OPENAI_REASONING_EFFORT` unset (`None`) by default with the `gpt-6` prefix check is the right call under constraints 2 and 3 of `00-triage.md`. Defaulting to `none` would trigger 400 errors on models that reject `none` (GPT-6 Astra, GPT-6.1/6.2 Sol, GPT-6.2/6.3 Astra), send an undocumented parameter to non-reasoning models like `gpt-4.1`, and require a synthetic sentinel value because of `env_ignore_empty=True`. With the proposed default, issue #36's exact reproduction steps succeed without setting the new variable, and `docs/PROVIDERS.md` recommends `none` for `gpt-6-luna`. The coordinator should confirm this deviation from the issue's "default `none`" expectation in `03-decision.md`, noting Risk 2 (unset on `gpt-6-luna` uses paid default `medium` reasoning and ignores `LLM_TEMPERATURE`).

## Blocking

None.

## Recommended

1. **Match the `gpt-6` model prefix case-insensitively (`src/autoprice_copilot/providers/openai.py`).**
   - **What is wrong:** The plan specifies a named constant for the `gpt-6` prefix in the private temperature helper, without stating whether the prefix check is case-insensitive.
   - **Why it matters:** In `langchain-openai` 1.8.5, `BaseChatOpenAI._use_responses_api` checks `(self.model_name or "").lower().startswith("gpt-6")` (and `validate_temperature` uses `model_lower.startswith("gpt-5")`). A case-sensitive check in our adapter would silently disagree with the SDK if someone sets `OPENAI_MODEL_ID=GPT-6-luna`, sending `temperature` to `/v1/responses` and reintroducing the 400.
   - **Proposal:** Use `model_id.lower().startswith(...)` in the private helper and include one uppercase model name (e.g., `GPT-6-luna`) in `tests/test_providers.py`.

2. **Cover all four branches of the behavior table in `tests/test_providers.py` and verify every request in `tests/test_providers_wire.py`.**
   - **What is wrong:** The plan for `tests/test_providers.py` lists "the variable unset, `none` and another effort" without distinguishing the two unset branches (`gpt-6*` vs. other models), and the wire-test plan does not state whether `temperature` and `reasoning` are asserted on both requests of the tool-calling turn.
   - **Why it matters:** The private helper has four distinct branches (unset + non-`gpt-6`, unset + `gpt-6*`, `none`, and any other effort); unit-testing all four directly in `tests/test_providers.py` (with `CONFIGURED`'s non-zero `llm_temperature: 0.3`) locks both the prefix rule and non-zero temperature forwarding. In the wire test, a tool turn sends two `/v1/responses` requests (initial question and tool-result follow-up); checking both requests guarantees neither leaks `temperature` nor drops `reasoning`.
   - **Proposal:** Parametrize `tests/test_providers.py` over all four rows of the behavior table, and check `temperature` and `reasoning` across every request in `fake.requests` in `tests/test_providers_wire.py`.

3. **Update the stale "mock-only" and "Chat Completions" comments in the test files already being edited (`tests/test_config.py`, `tests/test_providers_wire.py`).**
   - **What is wrong:** The plan updates the provider testing status in `docs/PROVIDERS.md`, `README.md`, `README.es.md`, `config.py`, `providers/openai.py`, and `.env.example`, but leaves three matching comments/docstrings untouched in test files it is already modifying: `tests/test_config.py` line 13 (`# The settings of the mock-only providers (phase 6)...`), `tests/test_providers_wire.py` line 1 (`...of each mock-only provider.`), and `tests/test_providers_wire.py` line 108 (`"""Chat Completions format, used by OpenAI and by Azure AI Foundry's v1 endpoint.`).
   - **Why it matters:** Constraint 7 of `00-triage.md` asks to update every place that labels OpenAI as mock-only so the repository stays internally consistent, and `OpenAIWire` will no longer be the only wire format used by OpenAI once the Responses API test is added to the same file.
   - **Proposal:** Update those three lines while editing `tests/test_config.py` and `tests/test_providers_wire.py` (for example, "phase 6 providers" / "paid providers", and clarifying that `OpenAIWire` covers Chat Completions for Azure AI Foundry and non-`gpt-6` OpenAI models).

## Optional

1. **Mention `none` for `gpt-6-luna` in `.env.example`'s comment line.**
   - **What is wrong:** Because `OPENAI_REASONING_EFFORT=` will be empty in `.env.example`, a user setting `OPENAI_MODEL_ID=gpt-6-luna` from the docs might leave it unset and incur default `medium` reasoning tokens (Risk 2) without realizing `none` is recommended.
   - **Why it matters:** A brief hint right above the variable reduces surprises without changing the safe unset default.
   - **Proposal:** Keep `OPENAI_REASONING_EFFORT=` empty (no inline comment, so `test_env_example_values_read_the_same_with_uv_and_docker` stays green) and note on the comment line above it that `none` is recommended for `gpt-6-luna`.
