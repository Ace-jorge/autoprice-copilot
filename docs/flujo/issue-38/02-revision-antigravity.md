# Issue #38 — Plan review (Antigravity)

**Reviewed:** `docs/flujo/issue-38/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `docs/flujo/issue-38/00-triage.md`, and issue [#38](https://github.com/Ace-jorge/autoprice-copilot/issues/38).

**Summary:** The plan is thorough, well-evidenced, and stays strictly within the maintenance track. The live check on NVIDIA's free endpoint (zero cost) confirms high priority — parallel tool calls in opposite order silently swap car prices 3/3 before the fix vs. 0/3 with the prototype. Architecture and dependency rules are respected (only `src/autoprice_copilot/providers/nvidia_nim.py` changes in `src/`), and the regression test design genuinely fails before the fix and covers the main path, parallel calls, later turns, invalid tool calls, NVIDIA's own messages, and memory immutability offline without internet or keys.

**Decisions to note for the coordinator:**
- **Change to constraint 3 (`"{}"` and `""` for invalid calls):** Agree. The live check proves NVIDIA NIM rejects raw malformed JSON arguments (400, 3/3) and `null` tool names (400, 2/2), whereas `"{}"` and `""` return 200 and let the model retry using the `ToolMessage` error.
- **Subclassing `ChatNVIDIA` and overriding `_generate`:** Agree. `_generate` is LangChain's public extension point, avoids patching or hooking into SDK private helpers (constraint 5), preserves `bind_tools` and `isinstance(..., ChatNVIDIA)`, and skipping unused streaming/async methods follows YAGNI.
- **Issue [#41](https://github.com/Ace-jorge/autoprice-copilot/issues/41) (NVIDIA's own malformed calls):** Agree with keeping it out of scope. It touches NVIDIA's own messages (which constraint 4 asks to keep unchanged), has not been observed from the real model, and is already filed separately for triage.

## Blocking

None.

## Recommended

1. **Avoid shallow-copy mutation and handle empty `additional_kwargs["tool_calls"]` (`src/autoprice_copilot/providers/nvidia_nim.py`).**
   - **What is wrong:** The plan specifies skipping messages "already with `additional_kwargs['tool_calls']`" and returning a `model_copy` without `function_call`, without noting two subtle edge cases.
   - **Why it matters:** Pydantic's `model_copy()` is shallow, so mutating `copy.additional_kwargs` in place (e.g., `.pop("function_call")`) would silently mutate the original `AIMessage` in LangGraph memory and violate constraint 2 (breaking Gemini's history on subsequent turns). Also, checking key presence (`"tool_calls" in message.additional_kwargs`) instead of truthiness would skip conversion if another provider SDK ever sets `additional_kwargs["tool_calls"] = []` while populating `AIMessage.tool_calls`.
   - **Proposal:** Check `bool(message.additional_kwargs.get("tool_calls"))` for the untouched fast path, and build a new `additional_kwargs` dict (excluding `"function_call"` and setting `"tool_calls"`) passed via `message.model_copy(update={"additional_kwargs": ...})`.

2. **Align valid/invalid call ordering with `run_tools` and assert call-to-result pairing in the parallel-calls wire test (`src/autoprice_copilot/providers/nvidia_nim.py`, `tests/test_providers_wire.py`).**
   - **What is wrong:** The plan describes valid and invalid calls separately without stating their order when an `AIMessage` contains both, and the parallel-calls wire test description checks that every `tool_call_id` has a matching call before it without specifying exact argument-to-ID assertions.
   - **Why it matters:** `agent/graph.py` (`run_tools`, lines 113-116) emits `ToolMessage`s for `request.tool_calls` first and `request.invalid_tool_calls` second; emitting `additional_kwargs["tool_calls"]` in the same order keeps the assistant calls aligned with the tool results. For the parallel-calls regression test (the exact scenario that caused the live price swap), asserting each call's `id`, `name`, and parsed JSON `arguments` against its matching `tool` message proves the car-to-price pairing is intact, not just that two calls exist.
   - **Proposal:** Convert `[valid..., invalid...]` in that order (using `call.get("id") or ""` and `call.get("name") or ""` for `InvalidToolCall`), and in the parallel-calls wire test assert each call's `id`, `name`, and parsed JSON `arguments` alongside the matching `tool_call_id` in the `tool` messages.

3. **Link `#41` under "Known issues" in the PR if it stays out of scope.**
   - **What is wrong:** `#41` is properly recorded as a GitHub issue and listed under "Out of scope" in `01-plan.md`, but the plan does not state that it will be linked in the PR description.
   - **Why it matters:** `CLAUDE.md` requires every out-of-scope finding to be recorded as a GitHub issue and linked from the PR under "Known issues" (without `Fixes`).
   - **Proposal:** If `03-decision.md` keeps `#41` out of scope, link `#41` under "Known issues" in the PR body.

## Optional

1. **Use `ensure_ascii=False` when serializing `arguments` to JSON (`src/autoprice_copilot/providers/nvidia_nim.py`).**
   - **What is wrong:** Default `json.dumps(call["args"])` escapes Spanish accents and characters (e.g., `"Huracán"` → `"Hurac\\u00e1n"`).
   - **Why it matters:** Both are valid JSON and parsed identically by NVIDIA NIM, but `ensure_ascii=False` keeps Spanish tool queries and car model names readable in serialized requests and closer to what the provider originally produced.
   - **Proposal:** Consider `json.dumps(call["args"], ensure_ascii=False)`.
