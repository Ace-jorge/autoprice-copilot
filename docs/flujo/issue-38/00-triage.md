# Issue #38 — Triage

**Issue:** [#38](https://github.com/Ace-jorge/autoprice-copilot/issues/38) "NVIDIA NIM fallback loses the tool calls made by another provider" (label `bug`).

## Track

**maintenance.** The four rules hold:

| Rule | Holds? | Evidence |
|---|---|---|
| 1. No product feature | Yes | The automatic fallback exists since phase 4. The fix makes it send a correct history. |
| 2. No new technology or dependency | Yes | It can be fixed with the installed SDK. Upgrading does not help: `langchain-nvidia-ai-endpoints` 1.5.0 is the latest version on PyPI (checked 2026-12-31). |
| 3. No architecture or dependency-rule change | Yes | It is a quirk of one SDK, and `providers/nvidia_nim.py` is the module that hides that SDK. |
| 4. No contract change in `docs/PROYECTO.md` | Yes | `get_chat_model()` still returns a `BaseChatModel`. The schema, the ports and the public API do not change. |

## Summary and evidence

**Cause.** `convert_message_to_dict` (`_utils.py` of the SDK) builds the assistant message from `additional_kwargs["tool_calls"]` or `additional_kwargs["function_call"]` and never reads the standard `AIMessage.tool_calls`. Only NVIDIA's own messages carry the first field. Gemini's carry the second, a legacy format without id that holds **one** call.

**Reproduced offline** on `main` (`6549790`): a real `CopilotAgent` with the real Gemini and NVIDIA classes, fake keys and the HTTP request to NVIDIA intercepted. Gemini asks for tools and then fails:

| Scenario | What NVIDIA receives |
|---|---|
| Same turn, one tool | `function_call: estimate_price` without id, then a `tool` message whose `tool_call_id` appears nowhere else |
| Same turn, two tools in parallel | Only the **last** call (`search_similar_listings`). `estimate_price` is lost, but both `tool` results are sent |
| A later turn of the same session | The same broken history from the earlier turn |
| A later turn, no tools used before | Correct |

The parallel case is worse than the issue says: a whole call disappears. The later-turn case means that one tool call by Gemini affects every later NVIDIA request of that session, because the memory keeps the message.

The issue's comment, checked during the review of #36, adds that calls made by OpenAI are lost completely. Conversations that stay on NVIDIA NIM are not affected. In the opposite direction, Gemini's SDK reads the standard `tool_calls`.

**Why the tests missed it.** `test_fallback_mid_turn_keeps_previous_tool_messages` checks that the fallback **model object** receives the messages. It uses a fake model, so no HTTP body is ever built. NVIDIA NIM has no wire test.

**Not verified:** how the NVIDIA API reacts. It may reject the request, ignore the legacy field, or answer without knowing which car a result belongs to.

## Priority

**High.** It affects the default setup (Gemini, then NVIDIA NIM) exactly when the fallback is needed, and it can produce a wrong or missing answer. If the live check (constraint 7) shows that NVIDIA handles this history well, the plan must say so and the priority drops to medium.

## Plan review by Antigravity

**Required.** The fix may touch a single module, but it changes the conversation history that the agent's default fallback receives.

## Constraints

1. **Fix it in `providers/nvidia_nim.py`.** The agent must not learn about one SDK's quirks. No changes in `agent/`, `tools/` or the other adapters.
2. **Never modify the messages in memory.** They are shared with Gemini, which needs its thought signatures (`test_original_ai_messages_are_kept_unchanged`). Any conversion works on a copy, only for the NVIDIA request.
3. **Send every call:** all of them when they are parallel, with the same ids as their `tool` messages, `arguments` as a JSON string, and no leftover `function_call`. Include `invalid_tool_calls`, because the agent also answers those with a `ToolMessage`.
4. **NVIDIA's own messages produce the same request as today.** A test must check it.
5. **Do not patch the SDK globally** (no monkeypatching of its module) and rely on its private functions as little as possible. Choose the simplest option that keeps `bind_tools` working, and justify it.
6. **Regression test on the real request body:** a real `CopilotAgent`, a Gemini tool call followed by the NVIDIA fallback, and the HTTP request intercepted. Cover one tool, two parallel tools and a later turn. Check that every `tool_call_id` has a matching call before it. It must fail before the fix. No internet, no keys.
7. **One live check, before and after the fix,** with NVIDIA's free endpoint: send this kind of history and record what the API does. It costs nothing, and it is the only way to know the real impact. Do not show or copy the keys. If it cannot be done, say so instead of assuming the result.

## Out of scope

- The default provider, the fallback order and the retry policy.
- Histories converted by the other SDKs (OpenAI, Anthropic, Bedrock, Vertex AI, Azure AI Foundry). If the developer finds the same problem in one of them, it is a new issue.
- #28, #37 and #40.

## Next step

`/fase-plan issue-38` with the developer, then `/revisa-plan issue-38` in Antigravity.
