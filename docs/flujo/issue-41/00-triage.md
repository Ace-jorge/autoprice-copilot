# Issue #41 — Triage

**Issue:** [#41](https://github.com/Ace-jorge/autoprice-copilot/issues/41) "NVIDIA NIM rejects the history after one of its own tool calls with invalid JSON arguments" (label `bug`).

## Track

**maintenance.** The four rules hold:

| Rule | Holds? | Evidence |
|---|---|---|
| 1. No product feature | Yes | Retrying after a malformed call exists since phase 4. With NVIDIA NIM it does not work. |
| 2. No new technology or dependency | Yes | The conversion added in #38 already does most of the work. |
| 3. No architecture or dependency-rule change | Yes | It is a rule of one API, hidden in its adapter, `providers/nvidia_nim.py`. |
| 4. No contract change in `docs/PROYECTO.md` | Yes | The schema, the ports and the public API do not change. |

## Summary and evidence

**Cause.** `_with_openai_tool_calls` (from #38) returns NVIDIA's own messages as they are, because constraint 4 of #38 asked for it. If one of those calls is malformed, it goes back to the API, which answers 400. A 400 is `fatal` for the agent: no retry.

**Reproduced offline** on `main` (`57d0540`): a real `CopilotAgent`, the real adapter and a fake API that answers 400 to any call in the history whose arguments are not a JSON object or whose name is `null`. Turn 2 is a new, normal question in the same session:

| NVIDIA's own call | How LangChain reads it | Turn 1, no fallback left | Turn 2 |
|---|---|---|---|
| Valid (control) | valid | answered | answered |
| Arguments cut, or empty text | invalid | **providers failed** | **providers failed** |
| One valid and one cut call | one of each | **providers failed** | **providers failed** |
| Name `null` | **valid**, with an empty name | **providers failed** | **providers failed** |
| Arguments `[]` or `null` as text | **valid**, with `{}` | **providers failed** | **providers failed** |

Two findings beyond the issue:

1. **The failure stays in the session.** The message is kept in memory, so every later NVIDIA request of that session fails too. With a working provider behind NVIDIA, that one answers each time.
2. **One more condition on `invalid_tool_calls` is not enough.** That is what the plan and the decision of #38 suggested. The last two rows never reach `invalid_tool_calls`, but the raw text that goes back is still the malformed one.

**How often it happens: never seen.** In the committed evaluation results (runs 1 to 5), NVIDIA NIM made 333 tool calls and none had arguments that could not be parsed. The live 400 in the issue used a message built by hand.

**Not verified live:** the last row. The API's message says "must be a valid JSON object string", so a 400 is likely, but nobody has tried it. The `null` name was seen live only in a call made by another provider (#38).

## Priority

**Low.** It gives no wrong answer and it was not seen in 333 real calls. It is still worth fixing, because when it happens there is no retry and the session stays broken for NVIDIA.

## Plan review by Antigravity

**Not required.** The fix is one private function of one adapter, and it does not touch the agent, the prompt, data mapping or security. Antigravity still reviews the code.

## Constraints

1. **Fix it in `providers/nvidia_nim.py` only,** by extending the conversion of #38. No second mechanism.
2. **NVIDIA's healthy messages are sent exactly as today.** `test_nvidia_gets_its_own_tool_call_back_unchanged` must pass without changes.
3. **Decide by what the API rejects,** not only by `invalid_tool_calls` (finding 2). Before writing the plan, check live and for free what the API does with `[]`, with `null` as text and with a `null` name in NVIDIA's own message. Cover only the cases it rejects. Do not show keys; if the check cannot be done, say so.
4. **Never modify the messages in memory.** The record of the turn (`raw_arguments`, `parse_error`) must still show what the model really sent.
5. **Calls and results stay paired:** the same ids, and every `tool` message after its own call, also when one message mixes valid and malformed calls.
6. **Regression test on the real request body,** with NVIDIA making the malformed call: it retries and answers in the same turn, and a later turn also works. It must fail before the fix. No internet, no keys.
7. Tighten the fake NVIDIA server of `tests/test_providers_wire.py` so that it also rejects arguments that are valid JSON but not an object, if constraint 3 confirms it (the optional comment left open in #38).
8. Keep it small. If it needs more than a few lines in the existing function, explain why in the plan.

## Out of scope

- Arguments that make the SDK itself fail while it parses the response (for example, a JSON text instead of an object). The turn fails, but nothing stays in memory.
- The agent's rule that a 400 is fatal, and the retry and fallback policy.
- Streaming and async calls.
- #7, #16, #26, #28, #37 and #40.

## Next step

`/fase-plan issue-41` with the developer, then `/coord-plan issue-41`.
