# Issue #38 — Plan

**Issue:** [#38](https://github.com/Ace-jorge/autoprice-copilot/issues/38) "NVIDIA NIM fallback loses the tool calls made by another provider". Track: maintenance (`00-triage.md`). Branch: `fix/issue-38-nvidia-tool-call-history`.

> **The live check confirms high priority.** NVIDIA does not reject the broken history: it answers with 200 and can **swap the prices of two cars**, with no error (3 of 3 attempts; 0 of 3 with the fix).
>
> **It also changes one detail of constraint 3.** Calls with invalid arguments must be sent with `{}`, not with their raw text. The raw text gets a 400, in a case that works today.

## Cause

`ChatNVIDIA` (`langchain-nvidia-ai-endpoints` 1.5.0) builds the assistant message in `convert_message_to_dict` from `additional_kwargs["tool_calls"]` or `additional_kwargs["function_call"]`, and never reads the standard `AIMessage.tool_calls`. Gemini fills only `function_call`, overwriting it on each parallel call, so only the last one is left and it has no id. OpenAI fills neither.

Our tool results do not repeat which car they belong to. Only the call says it, so when the call is lost the model has to guess.

### Live check (constraint 7)

NVIDIA's free endpoint, `nvidia/nemotron-3.5-lightning-30b-a3b`, temperature 0, 2026-12-31, about 50 requests, no keys shown. A real `CopilotAgent` with the real Gemini and NVIDIA classes and our real tools over a fake price model (Camry 21,500 USD, Civic 13,250 USD). Gemini was always a fake HTTP server; only the NVIDIA requests were live. "After" is a prototype of this fix, outside the repo.

| Scenario | Before (`main`) | After (prototype) |
|---|---|---|
| One tool, same turn | 200, correct price, 3 of 3 | 200, correct, 3 of 3 |
| Two parallel calls, in the order of the question | 200, correct, 3 of 3 | 200, correct, 3 of 3 |
| The same, asked about in a later turn | 200, correct, 3 of 3 | 200, correct, 3 of 3 |
| **Two parallel calls, in the opposite order** | 200, **prices swapped, 3 of 3** | 200, **correct, 3 of 3** |

Example before the fix: "Toyota Camry 2018 [...] 13 250 USD [...] Honda Civic 2015 [...] 21 500 USD". With calls in the order of the question the model guesses right by position, which hides the problem.

Edge cases, also live:

| Call in the history | Before | Sent as `tool_calls` |
|---|---|---|
| Invalid JSON arguments | 200, the model retries, 3 of 3 | Raw text: **400, 3 of 3**. With `{}`: 200 and it retries, 2 of 2 |
| Invalid call without a name | 200, 2 of 2 | `null`: **400, 2 of 2**. With `""`: 200, 2 of 2 |
| Name with a leading space (Gemini sends it sometimes) | 200, 2 of 2 | 200, 2 of 2 |

These are small samples of one model on one day. They show that the failure is real, not how often it happens.

## Fix

Only `src/autoprice_copilot/providers/nvidia_nim.py` changes in `src/`:

1. A private function that receives a message and returns the one to send:
   - Not an `AIMessage`, without calls, or already with `additional_kwargs["tool_calls"]` (NVIDIA's own): **the same object**, so the request does not change.
   - Otherwise, a **copy** (`model_copy`) with `additional_kwargs["tool_calls"]` in the OpenAI format and without `function_call`. The message in memory keeps everything, including Gemini's signatures.
   - Valid calls carry their id, their name as it came and `arguments` as a JSON string. Invalid calls carry their id, their name (or `""`) and `"{}"`; the `tool` message that follows already tells the model why they failed.
2. A small subclass of `ChatNVIDIA` that overrides `_generate` to convert the messages and then call the original. `build_chat_model` returns it.

| Option | Why it is chosen or not |
|---|---|
| **Subclass that overrides `_generate`** (chosen) | `_generate` is the method that LangChain defines for chat models to implement, not a private helper of this SDK. `bind_tools`, retries and errors keep working unchanged. The SDK plans for subclasses: it passes `cls="ChatNVIDIA"` "to assist in subclassing ChatNVIDIA". |
| Override `_prepare_inputs_and_payload` | One place for normal, streaming and async calls, but it is a private method of the SDK, which constraint 5 asks to avoid. |
| Compose `RunnableLambda(convert) \| ChatNVIDIA` | The result is not a `BaseChatModel` and has no `bind_tools`, so the factory's contract would break. |
| Convert in `agent/`, or patch the SDK's function | Forbidden by constraints 1 and 5. |

**Streaming and async are not covered.** The project only uses `invoke` (no `stream`, `astream` or `ainvoke` in `src/`, `app/` or `scripts/`), so overriding three more methods would be code that nobody runs. The class docstring will say it.

| Other files | Change |
|---|---|
| `tests/test_providers_wire.py` | Regression tests (below). The module docstring now includes NVIDIA NIM. |
| `tests/test_providers.py`, `tests/test_wiring.py` | They replace `nvidia_nim.ChatNVIDIA` with a fake; they will replace the new class. |
| `docs/PROVIDERS.md` | One line in the NVIDIA NIM section: why the adapter converts the history. |

## Regression test

In `tests/test_providers_wire.py`: a real `CopilotAgent`, the real Gemini SDK over a fake HTTP server that asks for tools and then fails, and the real `ChatNVIDIA` with its HTTP request intercepted. No internet, no keys.

| Case | Before the fix |
|---|---|
| One tool, same turn | fails |
| Two parallel tools, same turn | fails |
| A later turn of the same session | fails |

Each case checks the real request body: every `tool_call_id` has a matching call **before** it, all the calls are there with their arguments as JSON, no `function_call` is left and our three tools are still sent. I will paste the failure in `04-implementacion.md`.

Other tests:

- **Invalid calls:** `{}` as arguments, and `""` for a missing name. The fake server applies the two 400 rules seen live, so sending the raw text or `null` would fail the test.
- **NVIDIA's own messages:** a full turn sends back exactly the tool call the API returned (passes before and after).
- **Memory:** after the fallback, Gemini's message still has its `function_call` and its signatures.

After the implementation I will repeat the live check with the final code, mainly the opposite-order scenario, and record it in `04-implementacion.md`.

## Risks

1. **The SDK may fix this in a later version.** If it starts to read the standard `tool_calls`, our conversion becomes redundant but not wrong, and the tests check the body, not the SDK's internals.
2. **The model does not see the malformed arguments it has to correct**, only the error. In the live check it retried correctly.
3. **Streaming or async use in the future** would bring the bug back for those calls. See above.

## Out of scope

- **[#41](https://github.com/Ace-jorge/autoprice-copilot/issues/41), found in the live check:** if NVIDIA itself makes a call with invalid JSON, its next request gets a 400. It already happens on `main`. Constraint 4 says that NVIDIA's own messages do not change, so I recorded it instead of adding it. **For the coordinator:** the same function could fix it with one more condition. I will only do it if `03-decision.md` says so.
- Adding the car to the tool results, which would also make them clear on their own: it changes `tools/`.
- The default provider, the fallback order, the retry policy and the other SDKs' conversions.
- #28, #37 and #40.
