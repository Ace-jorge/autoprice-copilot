# Issue #41 — Implementation

Branch `fix/issue-41-nvidia-malformed-calls`. Implements `01-plan.md` with the changes of `03-decision.md`.

## What I did

- **`providers/nvidia_nim.py`** (the only file changed in `src/`):
  - `_with_openai_tool_calls` returns NVIDIA's own message as the same object only if every raw call passes `_is_accepted`. Otherwise it converts it from the calls that LangChain read, as in #38. If LangChain read none, the copy has no `tool_calls` key.
  - `_is_accepted`: a name, and a JSON object as text. It never raises. `_arguments_json`: today's `json.dumps`, or `"{}"`. Both use `allow_nan=False`.
  - The docstrings say the two reasons for the class and when it can be removed.
- **`tests/test_providers_wire.py`**: 11 new cases, and `NvidiaWire` answers 400 only to what the API rejected live. It accepts `arguments` as an object.
- **`docs/PROVIDERS.md`**: the note of #38 now mentions NVIDIA's own malformed calls.
- **New issue [#43](https://github.com/Ace-jorge/autoprice-copilot/issues/43)** for the answer of turn 1 (instruction 10).

## What changed compared to the plan

- The coordinator's instructions, as written.
- **Three more live checks before writing the fake server**, because instruction 5 only allows what was seen live: a raw call without `arguments`, without `name` or without `function` gets a 400 (2 of 2 each, on `main`, with text in the same response).
- One test case more than requested: a raw call without `function`, which instruction 3 names.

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

**Before the fix** (final tests, `src/` from `main`; repeated lines left out):

```
> uv run pytest tests/test_providers_wire.py -k nvidia
E  AssertionError: [None, 'Exception: [400] Unknown Error
E    Invalid tool call: Expecting value: line 1 column 10 (char 9)', 'Exception: [400] Unknown Error
E    Invalid tool call: Expecting value: line 1 column 10 (char 9)']
E  assert ['providers_failed', 'providers_failed'] == ['answered', 'answered']
...
E  AssertionError: calls without their result
E  assert ['bad-1'] == []
FAILED ...::test_nvidia_can_retry_after_its_own_malformed_tool_call[cut]
FAILED ...::test_nvidia_can_retry_after_its_own_malformed_tool_call[empty]
FAILED ...::test_nvidia_can_retry_after_its_own_malformed_tool_call[list]
FAILED ...::test_nvidia_can_retry_after_its_own_malformed_tool_call[null-as-text]
FAILED ...::test_nvidia_can_retry_after_its_own_malformed_tool_call[nan]
FAILED ...::test_nvidia_can_retry_after_its_own_malformed_tool_call[null-name]
FAILED ...::test_nvidia_can_retry_after_its_own_malformed_tool_call[cut-next-to-a-valid-one]
FAILED ...::test_nvidia_does_not_get_back_its_own_call_that_nobody_could_read[null-arguments]
FAILED ...::test_nvidia_does_not_get_back_its_own_call_that_nobody_could_read[no-arguments]
FAILED ...::test_nvidia_does_not_get_back_its_own_call_that_nobody_could_read[no-function]
FAILED ...::test_nvidia_does_not_get_back_its_own_call_that_nobody_could_read[object-arguments]
11 failed, 6 passed
```

Ten fail because of the 400. `object-arguments` is the one that fails with "calls without their result", as instruction 6 asks. The six that pass are the tests of #38, which did not change.

**After the fix:**

```
> uv run pytest tests/test_providers_wire.py -k nvidia
17 passed, 12 deselected

> uv run pytest
617 passed            (606 on main)

> uv run ruff check .
All checks passed!

> uv run ruff format --check .
97 files already formatted

> uv run lint-imports
Contracts: 34 kept, 0 broken.
```

**Do the tests catch mistakes?** I broke the fix on purpose and then restored it:

| Mistake | Cases that fail |
|---|---|
| `_is_accepted` ignores `NaN` | `nan` |
| The conversion writes the `NaN` again | `nan` |
| `_is_accepted` raises on a missing field | `no-arguments`, `no-function` |
| The raw calls stay when LangChain read none | The four unreadable ones |
| Always convert NVIDIA's messages | The "unchanged" test of #38 and the seven retry cases |
| Write into the message in memory | The memory test of #38 and the seven retry cases |

## Live check with the final code

NVIDIA's free endpoint, `nvidia/nemotron-3.5-lightning-30b-a3b`, temperature 0, 2027-01-01. Same setup as in the plan: the malformed call is written by hand as the first response and everything after it is live. No keys shown. No request got a 400.

| NVIDIA's own call | Attempts | Turn 1 | Turn 2 |
|---|---|---|---|
| Valid (control) | 3 | Correct price, 3 of 3 | Correct price, 3 of 3 |
| Cut arguments | 8 | Answered, 8 of 8 | Answered, 8 of 8 |
| `NaN` | 8 | Answered, **7 of 8** | Answered, 8 of 8 |
| Name `null` | 3 | Correct price, 3 of 3 | Correct price, 3 of 3 |
| One valid and one cut | 3 | Correct price, 3 of 3 | Correct price, 3 of 3 |
| Text plus `arguments: null` | 3 | "Voy a calcularlo." (#43) | Correct prices, 3 of 3 |
| Text plus an object | 3 | "Voy a calcularlo." (#43) | Correct prices, 3 of 3 (on `main`, the other car's price, 4 of 4) |

**The attempt that did not answer.** With `NaN`, one turn 1 used its three rounds of tools without a good call and ended as `incomplete` ("No pude completar la respuesta"). I did not record the calls of that attempt. In five more attempts, two needed an extra retry because the model sent only the corrected field (`{"mileage_km": 80000}`): the history shows its previous call as `{}`, so it does not see the other fields. That is risk 3 of the plan, and the plan was too optimistic when it said that the model always corrects the call. On `main` the same case fails in both turns.

Of the eight attempts with cut arguments and the eight with `NaN`, I read the answers of the first three; for the other five I checked the status and the tool results (21,500 USD for the Camry).

These are small samples of one model. They show that the history is accepted, not how often NVIDIA writes such a call.

## Not verified

- A malformed call really written by the model. Nobody has seen one.
- Other NVIDIA NIM models.

## Known issues (out of scope)

- [#43](https://github.com/Ace-jorge/autoprice-copilot/issues/43): when a response has text and a call that LangChain cannot read, that text is given as the final answer.
