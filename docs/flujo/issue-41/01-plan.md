# Issue #41 — Plan

**Issue:** [#41](https://github.com/Ace-jorge/autoprice-copilot/issues/41) "NVIDIA NIM rejects the history after one of its own tool calls with invalid JSON arguments". Track: maintenance (`00-triage.md`). Branch: `fix/issue-41-nvidia-malformed-calls`.

> **The live check confirms the cases of the triage and adds two.** The API also rejects `NaN`. And there is one case that the triage left out of scope because "nothing stays in memory": it does stay when the response also has text, and it then gave **a wrong price with no error**. The fix below covers both; the coordinator decides (see "Decisions for the coordinator").

## Cause

`_with_openai_tool_calls` returns any message with content in `additional_kwargs["tool_calls"]` as it is. For NVIDIA's own messages that is the raw text the model wrote, while the agent works with what LangChain read from it. When the raw text is malformed, the API rejects the whole request, a 400 is `fatal`, and the message stays in the session.

### Live check (constraint 3)

NVIDIA's free endpoint, `nvidia/nemotron-3.5-lightning-30b-a3b`, temperature 0, 2027-01-01, about 175 requests, no keys shown. A real `CopilotAgent` with only NVIDIA, the real adapter and our real tools over a fake price model (Camry 21,500 USD, Civic 13,250 USD). **The malformed call was written by hand** as the first API response; everything after it was live. Turn 1 asks about the Camry and turn 2, in the same session, about the Civic. Two attempts per case. "After" is a prototype of this fix, outside the repo.

| NVIDIA's own call | `main`, both turns | After, both turns |
|---|---|---|
| Valid (control) | 200, answered | The same request, answered |
| Arguments cut, or empty text | **400** | Retries, correct prices |
| `[]`, `null`, `false` or `""` as text | **400** | Retries, correct prices |
| An object with `NaN` | **400** | Retries, correct prices |
| One valid and one cut call | **400** | Correct prices |
| Name `null` | **400** | Retries, correct prices |
| Name `""` | 200, retries | The same request |

And two cases in which LangChain reads **no call at all**, because `arguments` is not text. Without other text the agent already drops the message. With text ("Voy a calcularlo."), that text becomes the answer of turn 1 and the message stays:

| NVIDIA's own call, with text | `main`, turn 2 | After, turn 2 |
|---|---|---|
| `arguments: null` | **400** | Correct price, 2 of 2 |
| `arguments` as a JSON object | 200, **"Toyota Camry [...] 13,250 USD"**, the Civic's price, 4 of 4 | Correct price, 2 of 2 |

In the last row the history has a call for the Camry without its result, so the model gives it the next result, the Civic's. It is the failure of #38 by another way.

These are small samples of one model. They show how the API and the model react to such a history, not how often NVIDIA writes one: the triage found none in 333 calls, and I found no `NaN` in the committed results either.

## Fix

Only `src/autoprice_copilot/providers/nvidia_nim.py` changes in `src/`. The rule becomes: **NVIDIA's own calls go back as they came only if the API accepts all of them; otherwise, the message is converted like any other provider's**, from what LangChain read.

1. `_is_accepted(raw_call)`, new and private: the name is text and the arguments are text with a JSON object, without `NaN` or `Infinity`.
2. `_with_openai_tool_calls`: the early return asks for calls that are **all** accepted, instead of any content. If the message is converted, the raw calls are left out of the copy, also when LangChain read none.
3. `_arguments_json(args)`, new and private: the `json.dumps` of today, but `"{}"` if it has a `NaN`. Without it the conversion would write the `NaN` again.

Everything else comes from #38: the new `additional_kwargs`, `""` for a missing name, `"{}"` for invalid calls, and valid calls first, which is the order of their results. The raw text stays in memory, so `raw_arguments` and `parse_error` do not change.

**Size (constraint 8).** About 15 lines more, in two small functions, because "what the API accepts" is not one condition: the name, the type and `NaN` are separate rules.

| Option | Why it is chosen or not |
|---|---|
| **Convert the whole message if any call is malformed** (chosen) | One mechanism. Calls and results stay paired because both come from what LangChain read. |
| Repair only the malformed call, in its place | The valid calls next to it would keep their exact text, but it is a second mechanism, and it would leave a call without its result in the last two cases. |
| Always convert NVIDIA's messages | The simplest code, but it changes the healthy request (constraint 2). |
| Look only at `invalid_tool_calls` | Misses `[]`, `null`, `NaN` and the missing name (finding 2 of the triage). |

| Other files | Change |
|---|---|
| `tests/test_providers_wire.py` | Regression tests (below), a reply with raw calls, and a stricter `NvidiaWire`. |
| `docs/PROVIDERS.md` | Half a sentence in the note of #38: NVIDIA's own malformed calls are converted too. |

## Regression test

In `tests/test_providers_wire.py`, with a real `CopilotAgent`, the real `ChatNVIDIA` and its HTTP request intercepted. No internet, no keys. `NvidiaWire` will answer 400 to every case rejected live: not an object, `NaN`, arguments that are not text, missing name.

**NVIDIA makes a malformed call, retries and answers; then a second question in the same session.** One case for each: cut, empty, `[]`, `null` as text, `NaN`, name `null`, and one valid call next to a cut one. Each case checks:

- Both turns are answered. On `main` both end in `providers_failed`, so **every case fails before the fix**.
- In every request, each `tool` message comes after its own call, with the same id, and no call is left without a result.
- The correct call of the retry goes back with its exact text.
- In memory, `additional_kwargs["tool_calls"]` is still what the API sent, and the record of the turn shows the raw arguments when LangChain read the call as invalid.

**Text plus a call that LangChain cannot read** (`null` and an object): turn 2 is answered and the request has no call without a result. Both fail before the fix.

`test_nvidia_gets_its_own_tool_call_back_unchanged` does not change. After the implementation I will repeat the live check with the final code and record it in `04-implementacion.md`.

## Decisions for the coordinator

1. **`NaN`.** I propose to include it: the API rejects it (constraint 3). It costs `_arguments_json` and one line of the check. Without it, that case stays as it is today.
2. **Calls that LangChain cannot read, in a message with text.** I propose to include them, although the triage put them out of scope and the API accepts one of the two. The reason given there does not hold when there is text, and the result is a wrong price. They cost one condition and one test; the chosen design already leaves the raw calls out.

## Risks

1. **The list of accepted forms is ours.** If the API adds a rule, the 400 comes back for that case. The tests only know the rules seen live.
2. **In a mixed message, the valid call is written again** from its parsed arguments. Its content is the same, but its spacing or escapes can change.
3. **The model does not see its own malformed arguments**, only the error of the tool. In the live check it always corrected the call, sometimes after two retries, within the limit of three rounds.

## Out of scope

- **The answer of turn 1 in the last two cases** ("Voy a calcularlo.", without a price). The call is lost when the SDK reads the response, before our adapter. This fix only keeps it from damaging the next turns.
- Arguments that make the SDK raise an error while it reads the response (for example, `[1]` or `"text"`): the turn fails and nothing stays in memory.
- That a 400 is fatal, the retry and fallback policy, streaming and async calls.
- #7, #16, #26, #28, #37 and #40.
