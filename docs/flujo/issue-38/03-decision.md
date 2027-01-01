# Issue #38 — Coordinator decision on the plan

## Verdict: APPROVED WITH CHANGES

The cause, the place and the design of the fix are right. The changes below are about details that are easy to get wrong in the code, and about making the parallel test cover the failure seen live.

**Triage rules:** the four still hold. In `src/`, only `providers/nvidia_nim.py` changes, with no new dependency and no contract change. The plan has a regression test that fails before the fix.

**Priority stays high.** The plan's live check reports that the API answers 200 with the prices of two cars swapped. A wrong price with no error is the worst result this product can give.

## What I checked

Offline, on `main` (`6549790`), with a throwaway prototype outside the repo: a real `CopilotAgent`, the real Gemini and NVIDIA classes, and the HTTP request intercepted.

| Check | Result |
|---|---|
| One tool, two parallel tools, later turn, before the fix | Broken history, as in the triage |
| The same with the plan's subclass | Every call is sent, with the ids of its `tool` messages and no `function_call` |
| `bind_tools` followed by `invoke` reaches the overridden `_generate` | Yes |
| The subclass works with the SDK | Yes. The constructor passes `cls="ChatNVIDIA"`, so the model lookup does not depend on the class name |
| The original message after the conversion, with a new `additional_kwargs` dict | Unchanged |
| `stream`, `astream`, `ainvoke` or `with_structured_output` in `src/`, `app/`, `scripts/` | Not used |

I did not repeat the live check. Its results are the developer's: small samples of one model on one day.

## Answers to the plan's open points

1. **Constraint 3 changes.** Invalid calls are sent with `"{}"` as arguments and `""` for a missing name. My constraint did not consider that the API validates the history, and sending the raw text would turn a case that works today into a 400. This replaces the triage text.
2. **Subclass with `_generate`: accepted.** It is the smallest option that still returns a `BaseChatModel` with a working `bind_tools`.
3. **Streaming and async: not covered, accepted (YAGNI).** The docstring must say it.
4. **#41 stays out.** It is one more condition in the same function, but it is a different failure (a 400 on NVIDIA's own messages), nobody has seen the model cause it, and it needs its own test. Mixing it in would also break constraint 4, which is what proves that this fix does not touch the healthy path. It goes through `/coord-triage 41` after this PR.

## Reviewer's comments

| Comment | Decision | Reason |
|---|---|---|
| R1a. Build a new `additional_kwargs` dict, because `model_copy()` is shallow | **Accepted, mandatory** | I checked it: writing into the copy's dict also changes the message in memory, which breaks constraint 2. |
| R1b. Test whether `additional_kwargs["tool_calls"]` has content, not whether the key exists | **Accepted** | Same cost, and an empty list would otherwise hide the calls. |
| R2a. Valid calls first, then invalid ones | **Accepted** | It is the order in which `run_tools` writes the `tool` messages. |
| R2b. `call.get("name") or ""` for invalid calls | **Accepted** | `null` gets a 400. |
| R2c. `call.get("id") or ""` for invalid calls | **Rejected** | A call without id never stays in memory: `route_after_llm` sends it to `give_up`, which removes the message. The default would be dead code, and if that rule ever broke it would hide the error behind an empty id. Use `call["id"]`. |
| R2d. Check each call's id, name and arguments in the parallel test | **Accepted, extended** | See instruction 4. |
| R3. Link #41 under "Known issues" in the PR | **Accepted** | It is a rule of `CLAUDE.md`. |
| O1. `ensure_ascii=False` | **Accepted** | `arguments` is a string inside the JSON body, so the escapes may reach the model as literal text. It is one argument, with no new complexity. |

## Instructions for the developer

1. Implement the subclass and the private conversion function in `providers/nvidia_nim.py`, as planned. No changes in `agent/`, `tools/` or the other adapters.
2. Convert only an `AIMessage` that has calls (valid or invalid) and no content in `additional_kwargs["tool_calls"]`. Any other message is returned as the **same object**.
3. Build the copy with `model_copy(update={"additional_kwargs": <new dict>})`. Never write into the copy's dict. Valid calls first, with `json.dumps(args, ensure_ascii=False)`. Then the invalid ones, with `"{}"` and `name or ""`. Use `call["id"]` in both.
4. In the parallel regression test, use **two calls to `estimate_price` for two different cars**, which is the case that swapped the prices. Check that each `tool` message points to the call with the right car: compare id, name and parsed arguments with the `tool_calls` of Gemini's message in `agent.history(...)`.
5. In the memory test, take a **serialized snapshot** of Gemini's message before NVIDIA is called and compare it afterwards. Comparing the object with itself would always pass. Include the signatures and `function_call`.
6. Keep the other planned tests: one tool, later turn, invalid calls (the fake server applies the two 400 rules), and NVIDIA's own messages without changes. No internet, no keys.
7. Paste in `04-implementacion.md` the output of the regression tests failing on the code before the fix, and passing after it.
8. Repeat the live check with the **final code**: the opposite-order scenario (3 attempts) and the invalid-arguments one. Record the model, the date and the number of attempts. Do not show keys. If the endpoint is not available, say so.
9. The class docstring says why the class exists, that it covers only `invoke`, and when it can be removed (when the SDK reads `AIMessage.tool_calls`; the wire tests will confirm it).
10. In `docs/PROVIDERS.md`, one short note. Any live result there must say it is a small manual check of one model.
11. PR with `Fixes #38`, and #41 under "Known issues" without `Fixes`.

## Out of scope

- #41, #28, #37 and #40.
- Streaming and async calls in the NVIDIA adapter.
- Repeating the car in the tool results (`tools/`).
- The default provider, the fallback order, the retry policy and the other SDKs' conversions.
