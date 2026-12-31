# Issue #36 — Triage

**Issue:** [#36](https://github.com/Ace-jorge/autoprice-copilot/issues/36) "OpenAI adapter fails with gpt-6-luna: temperature is rejected (400)".

## Track

**maintenance.** The four rules hold:

| Rule | Holds? | Evidence |
|---|---|---|
| 1. No product feature | Yes | The OpenAI adapter exists since phase 6 and fails with its own documented example model. `OPENAI_REASONING_EFFORT` is configuration needed by the fix, like `NVIDIA_ENABLE_THINKING`; the user of the assistant sees nothing new. |
| 2. No new technology or dependency | Yes | The installed `langchain-openai` 1.8.5 already has `reasoning_effort` and already supports the Responses API. |
| 3. No architecture or dependency-rule change | Yes | The fix fits in `config.py` and `providers/openai.py`. |
| 4. No contract change in `docs/PROYECTO.md` | Yes | The schema, `PriceModel`, `Retriever`, the public API and the constraints do not change. |

## Summary and evidence

**Cause.** `providers/openai.py` always passes `temperature=settings.llm_temperature` (0 by default) and never a reasoning effort. `langchain-openai` drops `temperature` by itself only for names that start with `gpt-5` (`validate_temperature` and `_construct_responses_api_payload` in `chat_models/base.py`). For `gpt-6*` it sends it.

**Reproduced offline**, with the real SDK, a fake key and an HTTP `MockTransport`. First request body, with tools bound:

| Model | Arguments | Endpoint | `temperature` sent | Effort sent |
|---|---|---|---|---|
| `gpt-6-luna` | `temperature=0` (today) | `/v1/responses` | **0.0** | none sent |
| `gpt-6-luna` | `temperature=0`, `reasoning_effort="none"` | `/v1/responses` | 0.0 | `reasoning: {"effort": "none"}` |
| `gpt-6-luna` | `reasoning_effort="low"`, no temperature | `/v1/responses` | absent | `reasoning: {"effort": "low"}` |
| `gpt-5-nano` | `temperature=0` (today) | `/v1/chat/completions` | absent (dropped by the SDK) | none sent |
| `gpt-fake` | `temperature=0` (today) | `/v1/chat/completions` | 0.0 | none sent |
| `gpt-fake` | `temperature=0`, `reasoning_effort="none"` | `/v1/chat/completions` | 0.0 | `reasoning_effort: "none"` |

**Full agent turn**, through our adapter, against a fake API that returns the 400 quoted in the issue: one request, classified as `fatal`, and with no fallback the user gets the "cannot connect" message. When the fake API accepts the request, the same turn completes over the Responses API (tool call, tool result, final text). So the agent already handles that response format, and the rejected parameter is the only failure found.

**Why the tests missed it.** `tests/test_providers_wire.py` uses the model name `gpt-fake`, so the SDK takes the Chat Completions path, and the fake server never checks `temperature`. The Responses API path that `gpt-6*` uses has no test at all.

**The documentation is also wrong.** `docs/PROVIDERS.md` says the adapter uses the "Chat Completions API". For `gpt-6*` the SDK switches to the Responses API when the request has tools, and the agent binds its tools. Without tools it still uses Chat Completions.

**Live evidence, reported by the owner.** Manual calls with the owner's own key on 2026-12-31 (UTC), only with `gpt-6-luna`. No agent made or repeated them:

- Current code: failed with 400, `temperature` not supported.
- Temporary local change (`reasoning_effort="none"`, `temperature=0`): the question was answered.
- Same change, evaluation run: 60 answers, no API errors.

So `gpt-6-luna` accepts `temperature=0` when the effort is `none`. The temporary change was removed and never committed. **Still not verified live:** any other OpenAI model, and any effort other than `none`.

## Priority

**Medium.** Every call with the documented example model fails, but OpenAI is neither the default provider nor the default fallback, and the failure is an explicit error: no wrong answers, data or security problem.

## Plan review by Antigravity

**Required.** The fix touches more than one module (`config.py` and `providers/openai.py`), and the default value has a compatibility question (constraint 2).

## Constraints

1. **Test the real request body.** The regression test uses a `gpt-6*` model name with the real SDK and a fake HTTP server, and checks the endpoint, `temperature` and the reasoning effort. Cover both cases: effort `none` (temperature sent) and another effort (temperature absent). It must fail before the fix. No internet, no keys.
2. **Do not break other OpenAI models.** With a default of `none`, the effort would also be sent to models that do not reason or that do not accept `none`, and the API may reject it. That would repeat this bug with another parameter. The plan must check OpenAI's official documentation, cite it, and say what happens with those models. If the default needs a condition, choose the simplest one and justify it.
3. **`env_ignore_empty=True`:** an empty `OPENAI_REASONING_EFFORT=` means "use the default", so it cannot mean "do not send it". Take this into account in constraint 2.
4. **Invalid values fail at startup** with a clear message, like the other settings. Add the variable to `.env.example`, and to the list of variables that `tests/fakes.py` clears.
5. **The logic stays in `providers/openai.py`.** No changes in `agent/`, `tools/` or the factory, no shared base class for providers, and no change to `LLM_TEMPERATURE` or to the other adapters.
6. **Correct `docs/PROVIDERS.md`:** which API is used and when, the new setting and the temperature restriction.
7. **Be honest about what ran live.** `docs/PROVIDERS.md`, `README.md` and `README.es.md` say or imply OpenAI was "never called live", which is no longer true. They must say that OpenAI was tested live **manually, only with `gpt-6-luna`** (2026-12-31 UTC, effort `none`, temperature 0), besides the offline tests. Update every place that counts or lists the mock-only providers (tables, headings, the diagram in both READMEs, the comments in `config.py`, `.env.example` and `providers/openai.py`). The live call used a temporary change equivalent to the fix, not the merged code, so do not say that the final code ran live. Mention that an evaluation ran only if needed, and never its results.
8. **Zero cost.** No agent makes live OpenAI calls, and none run in tests or CI. The manual test was a one-off paid by the owner: constraint 1 of `docs/PROYECTO.md` does not change, and NVIDIA NIM and Gemini stay as the two live providers of the project.

## Out of scope

- Everything the issue excludes: live calls in tests or CI, changing the default provider, and publishing OpenAI eval results (the owner's run of 2026-12-31 is not published in this issue: nothing in `docs/EVALS.md`, `README.md` or `evals/results/`). Gemini stays as the default provider.
- `azure_foundry`: it also always sends `temperature`, so a deployment of a reasoning model may fail the same way. Not verified. If the developer confirms it in the official documentation, record it as a separate issue.
- `evals/records.py`: it stores `LLM_TEMPERATURE` even when the adapter does not send it. This only matters if OpenAI is evaluated with an effort other than `none`; mention it in the plan's risks.

## Next step

`/fase-plan issue-36` with the developer, then `/revisa-plan issue-36` in Antigravity.
