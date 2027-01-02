# Issue #41 — Coordinator decision on the plan

## Verdict: APPROVED WITH CHANGES

The rule is the right one: NVIDIA's own calls go back untouched only if the API accepts all of them; otherwise the message follows the conversion of #38. It is one mechanism, and the healthy path does not change. The changes below simplify the `NaN` rule and correct one detail of the fake server.

**Triage rules:** the four still hold. Only `providers/nvidia_nim.py` changes in `src/`. The regression test is described and fails before the fix. `02-revision-antigravity.md` was not required by the triage.

## What I checked

Offline, on `main` (`57d0540`), with a throwaway prototype outside the repo: a real `CopilotAgent`, the real adapter and a fake API with the 400 rules, two turns per case.

| Check | `main` | Prototype |
|---|---|---|
| Cut, `[]`, `NaN`, name `null`, valid + cut, cut + valid | Both turns fail | Both turns answered, calls and results paired |
| Text plus `arguments: null` | Turn 2 fails | Turn 2 answered |
| Text plus `arguments` as an object | Turn 2 answered, with a call **without its result** in the history | No orphan call |
| Text plus a raw call without the `arguments` key | Turn 2 fails | Turn 2 answered |
| Valid call (control) | Answered | **Exactly the same requests** |

I did not repeat the live check. Its results are the developer's: two to four attempts per case, one model, calls written by hand.

## Decisions the plan asked for

1. **`NaN`: included, in a simpler way.** The API rejects it and the rule is cheap. `json.dumps(..., allow_nan=False)` raises `ValueError` for `NaN`, `Infinity` and also for a number such as `1e999`, which Python reads as infinity. Use it in both functions instead of a separate rule for each constant.
2. **Calls that LangChain cannot read, in a message with text: included.** The triage was wrong here: my probe had no text, so I concluded that nothing stays in memory. It does stay, and in the live check it gave the price of another car with no error. That is the failure this product must avoid most, and the chosen design solves it with one condition.

**Priority stays low:** the effect of that case is serious, but nobody has seen NVIDIA write one.

## Comments on the plan

There is no reviewer file for this item. These are my own:

| Comment | Decision | Reason |
|---|---|---|
| The fake server answers 400 to "arguments that are not text" | **Changed** | The plan's own live table says that the API accepts an object (200) and rejects `null`. If the fake rejected both, the object case would fail for a reason that does not exist, and would hide the real one: a call without its result. |
| About 15 more lines, two small functions | **Accepted** | Each rule was seen live. Repairing calls one by one would be a second mechanism. |
| A mixed message rewrites its valid call | **Accepted** | Same content. The alternative is the second mechanism. |
| The answer of turn 1 ("Voy a calcularlo.") is out of scope | **Accepted, must be recorded** | It is a different failure, in how the response is read. `CLAUDE.md` asks for an issue. |

## Instructions for the developer

1. In `_with_openai_tool_calls`, return NVIDIA's own message as the **same object** only if every raw call is accepted. Otherwise convert it from `tool_calls` and `invalid_tool_calls`, as in #38.
2. If LangChain read no call, send the copy **without** the `tool_calls` key, not with an empty list.
3. `_is_accepted` never raises: a raw call without `function`, `name` or `arguments` is "not accepted". An error there would be fatal and would stay in the session, like the bug we are fixing.
4. Use `allow_nan=False` for the `NaN` rule, as in decision 1. Keep `ensure_ascii=False`.
5. `NvidiaWire` answers 400 only to what the API rejected live: text that is not a JSON object, `NaN`, `arguments: null` and a `null` name. It **accepts** `arguments` as an object.
6. Regression tests as planned, two turns each, plus one case of a raw call without the `arguments` key. The object case must fail before the fix because of the **call without its result**, not because of a 400.
7. `test_nvidia_gets_its_own_tool_call_back_unchanged` and the tests of #38 pass without changes.
8. Update the docstrings: the class now exists for two reasons (calls from other providers, and NVIDIA's own malformed calls), so "remove it when the SDK reads `AIMessage.tool_calls`" must say that the malformed-call tests have to pass without it too.
9. In `04-implementacion.md`, paste the tests failing before and passing after. Repeat the live check with the final code for at least: cut, `NaN`, name `null`, and text plus an object. Record the model, the date and the attempts, without keys.
10. Open an issue (`bug`) for the answer of turn 1: when the model writes text and a call that LangChain cannot read, the user gets that text as the final answer. Say that it was only seen with a hand-written response.
11. PR with `Fixes #41`, and the new issue under "Known issues" without `Fixes`.

## Out of scope

- The answer of turn 1 in a message with text and an unreadable call (new issue).
- Responses that make the SDK raise an error while it reads them.
- That a 400 is fatal, the retry and fallback policy, streaming and async calls.
- #7, #16, #26, #28, #37 and #40.
