# Issue #38 — Implementation

Branch `fix/issue-38-nvidia-tool-call-history`. Implements `01-plan.md` with the changes of `03-decision.md`.

## What I did

- **`providers/nvidia_nim.py`** (the only file changed in `src/`): `StandardToolCallsChatNVIDIA`, a subclass of `ChatNVIDIA` that converts the messages in `_generate`, and two private functions. `build_chat_model` returns it.
  - Without calls, or with content in `additional_kwargs["tool_calls"]` (NVIDIA's own): the same object.
  - Otherwise: a copy with a **new** `additional_kwargs`, with the valid calls first and then the invalid ones (`"{}"`, and `""` for a missing name), and without `function_call`.
- **`tests/test_providers_wire.py`**: a fake NVIDIA server (`requests.Session.send` replaced) that applies the two 400 rules seen live, a fake Gemini server that fails after its last reply, and six test cases:

| Test | What it checks |
|---|---|
| `..._gets_every_tool_call_made_by_gemini` (one tool, parallel, later turn) | Regression. Id, name and parsed arguments of every call against Gemini's message in `agent.history(...)`; every result comes after its own call; no `function_call`; our three tools |
| `..._gets_invalid_tool_calls_in_a_form_the_api_accepts` | One valid, one cut and one nameless call in the same message, in the order of their results |
| `test_nvidia_gets_its_own_tool_call_back_unchanged` | The whole assistant message, as the API returned it |
| `..._does_not_change_the_messages_in_memory` | Serialized snapshot before NVIDIA is called, with `function_call` and the signatures, compared afterwards |

- **`tests/test_providers.py`, `tests/test_wiring.py`**: they replace the new class with their fake.
- **`docs/PROVIDERS.md`**: one note in the NVIDIA NIM section.

## What changed compared to the plan

- The coordinator's instructions, as written.
- **A different price for each car in the tests.** The parallel cases use two cars in the opposite order to the question, with their own prices, so the test checks that each price arrives with its car and not only that the ids match.
- One of the cars is a Citroën: the accent shows that `ensure_ascii=False` is applied to converted calls, and that NVIDIA's own are not converted.

## How to run it

```powershell
cd <path-to-repo>
uv sync
uv run pytest tests/test_providers_wire.py -k nvidia
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

No keys and no internet are needed.

## Test results

**Before the fix** (final tests, `src/` from `main`; ids and long lines shortened):

```
> uv run pytest tests/test_providers_wire.py -k nvidia
E  AssertionError: assert [] == [('163d8e24-...', 'function', 'estimate_price', {'make': 'Toyota', 'model': 'Camry', ...})]
E  AssertionError: assert [] == [('b2f51520-...', 'function', 'estimate_price', {'make': 'Citroën', 'model': 'C3', ...}), ('b81456ca-...', ..., {'make': 'Toyota', 'model': 'Camry', ...})]
E  AssertionError: assert [] == [('ca9eef84-...', 'function', 'estimate_price', {'make': 'Citroën', 'model': 'C3', ...}), ('64158d0e-...', ..., {'make': 'Toyota', 'model': 'Camry', ...})]
E  assert [] == [('valid-1', 'estimate_price', '{"make": "Citroën", ...}'), ('cut-1', 'estimate_price', '{}'), ('nameless-1', '', '{}')]
FAILED ...::test_nvidia_fallback_gets_every_tool_call_made_by_gemini[one-tool]
FAILED ...::test_nvidia_fallback_gets_every_tool_call_made_by_gemini[parallel-tools]
FAILED ...::test_nvidia_fallback_gets_every_tool_call_made_by_gemini[later-turn]
FAILED ...::test_nvidia_fallback_gets_invalid_tool_calls_in_a_form_the_api_accepts
4 failed, 2 passed
```

`[]` is the list of `tool_calls` that NVIDIA received. The two tests that pass are the ones about what must not change.

**After the fix:**

```
> uv run pytest tests/test_providers_wire.py -k nvidia
6 passed, 12 deselected

> uv run pytest
606 passed            (600 on main)

> uv run ruff check .
All checks passed!

> uv run ruff format --check .
97 files already formatted

> uv run lint-imports
Contracts: 34 kept, 0 broken.
```

**Do the tests catch mistakes?** I broke the fix on purpose and then restored it:

| Mistake | Tests that fail |
|---|---|
| Write into the message's own `additional_kwargs` | The memory one |
| Convert NVIDIA's own messages too | The "unchanged" one |
| Give the calls each other's ids | Parallel, later turn and invalid calls |

## Live check with the final code

NVIDIA's free endpoint, `nvidia/nemotron-3.5-lightning-30b-a3b`, temperature 0, 2027-01-01. Same setup as in the plan: Gemini (or the scripted primary) is fake, only NVIDIA is live. No keys shown.

| Scenario | Before (plan, `main`) | Final code |
|---|---|---|
| Two parallel calls, in the opposite order to the question | 200, prices swapped, 3 of 3 | 200, **correct prices, 3 of 3** |
| Call with invalid JSON arguments | 200, the model retries, 3 of 3 | 200, the model retries and gives the correct price, 3 of 3 |

In one of the invalid-arguments attempts the model needed two retries: the first one used `automatico` as the transmission, our tool rejected it and the model corrected it.

This is a small sample of one model. It shows that the history is accepted and read correctly, not a failure rate.

## Not verified

- A real fallback from a live Gemini to a live NVIDIA: the Gemini side was always fake.
- OpenAI as the provider that made the calls. It fills only the standard `tool_calls`, which is the case the invalid-calls test uses through a scripted model.
- Other NVIDIA NIM models.

## Known issues (out of scope)

- [#41](https://github.com/Ace-jorge/autoprice-copilot/issues/41): NVIDIA rejects the history after one of its **own** calls with invalid JSON arguments. It already happens on `main` and this PR does not change it.
