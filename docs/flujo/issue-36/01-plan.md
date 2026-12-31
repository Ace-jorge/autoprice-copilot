# Issue #36 — Plan

**Issue:** [#36](https://github.com/Ace-jorge/autoprice-copilot/issues/36) "OpenAI adapter fails with gpt-6-luna: temperature is rejected (400)". Track: maintenance (`00-triage.md`). Branch: `fix/issue-36-openai-reasoning-effort`.

> **Decision to review: the default differs from the issue.** The issue expects `OPENAI_REASONING_EFFORT` to default to `none`. This plan leaves it **unset** by default, because OpenAI documents that several models answer `none` with a 400. See "The default" below.

## Cause

`providers/openai.py` always passes `temperature` and never a reasoning effort. `langchain-openai` 1.8.5 drops `temperature` by itself only for `gpt-5*` names, so for `gpt-6*` it is sent. `gpt-6-luna` reasons by default (`medium`), and OpenAI does not accept `temperature` while a model reasons.

**Reproduced offline** (real SDK, fake key, HTTP `MockTransport`, one tool bound, first request body):

| Model | Arguments | Endpoint | `temperature` | Effort |
|---|---|---|---|---|
| `gpt-6-luna` | `temperature=0` (today) | `/v1/responses` | **0.0** (the bug) | absent |
| `gpt-6-luna` | `temperature=0`, effort `none` | `/v1/responses` | 0.0 | `none` |
| `gpt-6-luna` | `temperature=None`, effort `low` | `/v1/responses` | absent | `low` |
| `gpt-6-luna` | both `None` | `/v1/responses` | absent | absent |
| `gpt-4.1` | `temperature=0`, effort `None` | `/v1/chat/completions` | 0.0 | absent |
| `gpt-4.1` | `temperature=0`, effort `none` | `/v1/chat/completions` | 0.0 | `none` (sent to a non-reasoning model) |

Passing `None` is the same as not passing the argument. In the `gpt-6-luna` cases the SDK also completed the tool round trip, sending back the reasoning item, the call and its result.

**OpenAI's documentation** (read 2026-12-31):

- [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna): supports `none`, `low`, `medium` (default), `high`, `xhigh`, `max`. Chat Completions supports function calling only with `none`.
- [Deployment checklist](https://developers.openai.com/api/docs/guides/deployment-checklist): "When reasoning effort is not `none`, remove `temperature`, `top_p`, and `top_logprobs`". GPT-6.3 Astra, GPT-6.2 Astra and GPT-6.2 Sol "require at least `low`".
- [Reasoning guide](https://developers.openai.com/api/docs/guides/reasoning#reasoning-effort): for GPT-6 Astra, `none` "returns HTTP 400"; GPT-6.1 Sol does not support it; GPT-6.2 Astra and GPT-6.2 Sol reject it. "Some models support only a subset of these values."
- [GPT-4.1](https://developers.openai.com/api/docs/models/gpt-4.1): a "non-reasoning model". Its page does not list any reasoning effort. I found no official statement on what the API does if it receives one.

## Fix

### Behavior

`OPENAI_REASONING_EFFORT` is optional: `none`, `minimal`, `low`, `medium`, `high`, `xhigh` or `max` (the values in OpenAI's API reference).

| Setting | Effort sent | `temperature` sent |
|---|---|---|
| `none` | `none` | yes, `LLM_TEMPERATURE` |
| any other value | that value | no |
| unset or empty (default), model `gpt-6*` | nothing: the model uses its own default | no |
| unset or empty (default), any other model | nothing | as today: we pass it, and the SDK drops it for `gpt-5*` |

So `gpt-6-luna` works with the issue's exact steps, without the new variable. `docs/PROVIDERS.md` will recommend `OPENAI_REASONING_EFFORT=none` for it: that is the combination the owner tested live, it keeps temperature 0, and it does not pay for reasoning tokens.

### The default

| Option | Result |
|---|---|
| **Unset, with one condition for `gpt-6*`** (chosen) | No model that works today receives a different request, and every `gpt-6*` model works without the variable, according to the documentation. Cost: one model-name prefix in the adapter, the same kind of rule the SDK has for `gpt-5*`. |
| `none` for every model (the issue) | GPT-6 Astra, GPT-6.1 Sol, GPT-6.2 Astra, GPT-6.2 Sol and GPT-6.3 Astra would get a 400 by default: this bug again with another parameter. It would also be sent to non-reasoning models such as `gpt-4.1`, and with `env_ignore_empty=True` an empty value could not turn it off. |
| Unset, and `temperature` sent only with `none` (no prefix) | Simplest code and no 400, but `gpt-4.1` would silently go from temperature 0 to the API default of 1. |
| Unset, no condition | `gpt-6-luna` still fails until the user finds the variable. The bug stays. |

The prefix matters only while the variable is unset. If a future family has the same restriction, setting the variable fixes it without a code change.

### Files

| File | Change |
|---|---|
| `src/autoprice_copilot/config.py` | `OpenAIReasoningEffort` (`Literal`), a constant for `"none"`, and the field `openai_reasoning_effort: OpenAIReasoningEffort \| None = None`. An invalid value fails at startup and the message lists the valid ones. Fix the "Mock-only providers" comment. |
| `src/autoprice_copilot/providers/openai.py` | Pass `reasoning_effort`, and choose `temperature` with the table above in one small private function. The `gpt-6` prefix is a named constant with a comment that says why. Fix the module docstring. |
| `.env.example` | `OPENAI_REASONING_EFFORT=` with a one-line comment; fix the "never live" comment. |
| `tests/fakes.py` | Add the variable to `SETTINGS_ENV_VARS`. |
| `tests/test_providers_wire.py`, `tests/test_providers.py`, `tests/test_config.py` | See "Regression test". |
| `docs/PROVIDERS.md` | OpenAI section: the new variable and the table above; Responses API for `gpt-6*` with tools (always the case in the agent), Chat Completions for most other models; the temperature restriction; models that reject `none`. Testing status: lines 16, 22, 28, 46, 71, 79. |
| `README.md`, `README.es.md` | Testing status: lines 9, 15, 46 (diagram), 230, 236 and 309 in both files. OpenAI gets its own row in the last table. |

**Wording of the testing status (constraint 7).** OpenAI: offline wire tests, plus a manual live check by the owner on 2026-12-31 (UTC), only with `gpt-6-luna`, effort `none` and temperature 0, using a temporary change equivalent to this fix, not the merged code. "Never called live" then applies to four providers: Anthropic, Bedrock, Vertex AI and Azure AI Foundry. No evaluation results are mentioned.

No change in `agent/`, `tools/`, the factory, `LLM_TEMPERATURE` or the other adapters. No new dependency.

## Regression test

In `tests/test_providers_wire.py`, a full agent turn through the real SDK with `gpt-6-luna`, against a fake server that speaks the **Responses API** format. Like the real API, it answers 400 ("Unsupported parameter: 'temperature'...") if `temperature` arrives and the effort is not `none`. No internet, no keys.

| Case | `temperature` in the body | `reasoning` in the body | Before the fix |
|---|---|---|---|
| effort `none` | 0.0 | `{"effort": "none"}` | fails |
| effort `low` | absent | `{"effort": "low"}` | fails |
| unset | absent | absent | fails |

Each case checks that the turn completes with the final text, that both requests went to `/v1/responses`, that our three tool schemas were sent and that the tool result went back with its call ID. I will run them before the fix and paste the failure in `04-implementacion.md`.

Other tests:

- **Other models do not change:** `gpt-fake` with the variable unset still sends `temperature` and no effort to `/v1/chat/completions` (passes before and after).
- **`test_providers.py`:** the arguments the adapter passes with the variable unset, `none` and another effort.
- **`test_config.py`:** unset by default; empty means unset; a valid value is read; an invalid value is rejected and the message names the valid ones.

Baseline before any change: `uv run pytest`, 584 passed.

## Risks

1. **Only one combination has live evidence:** `gpt-6-luna` with effort `none` and temperature 0. The unset case and the other efforts rest on OpenAI's documentation and offline tests. `docs/PROVIDERS.md` will say so.
2. **Unset means paid reasoning on `gpt-6*`.** The model uses its default (`medium` for Luna): slower, billed reasoning tokens, and `LLM_TEMPERATURE` has no effect. Documented, with `none` as the recommendation for Luna.
3. **Not every value works with every model.** We validate the value, not the pair, because a model list would go stale. A bad pair is a 400, which the agent treats as fatal and answers with the fallback, as today. One known case: [Microsoft's page for the same models](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/reasoning) says `gpt-5.6-terra` and `gpt-5.6-luna` reject tools on Chat Completions with an effort other than `none`, and the SDK uses Chat Completions for those names. Leaving the variable unset works there. It will be documented, not handled in code.
4. **`evals/records.py` stores `LLM_TEMPERATURE` even when it is not sent.** It matters only if OpenAI is evaluated without effort `none`. Out of scope by the triage.

## Out of scope

- Live calls, changing the default provider and publishing OpenAI evaluation results.
- **Azure AI Foundry.** Microsoft's documentation confirms that its reasoning models do not support `temperature`, and our adapter sends it (checked offline). Recorded as [#37](https://github.com/Ace-jorge/autoprice-copilot/issues/37), pending triage; the PR will link it under "Known issues".
- `docs/PROYECTO.md`, `docs/EVALS.md` and `docs/explicaciones/fase-6.md` (the record of what was true in phase 6).
