# Issue #36 — Coordinator decision (plan)

## Verdict

**APPROVED WITH CHANGES**

The plan finds the real cause, fixes it only in `config.py` and `providers/openai.py`, adds no dependency and has a regression test that fails before the fix. It still meets the four triage rules, so it stays in the maintenance track. The changes below are small.

Checked by me, offline (real SDK, fake keys, intercepted HTTP):

- `gpt-6-luna` with `temperature=None`: the parameter is absent in both requests of a tool turn, with the effort unset and with `low`. With `none`, both requests carry `temperature` 0.0 and `{"effort": "none"}`.
- The SDK routes `gpt-6*` with `.lower().startswith("gpt-6")`, as Antigravity says.
- `Settings` ignores unknown fields, so before the fix the three regression cases fail because of the 400 and not because of a missing field.
- Baseline on `main`: `uv run pytest`, 584 passed.

I did not open OpenAI's documentation pages myself. The plan cites them and Antigravity reports having checked the cause against them.

## The default: unset, not `none`

**Accepted, although the issue expected `none`.** The purpose of the issue is that `gpt-6-luna` works, and it does with the issue's exact steps. A global `none` would send a new parameter to every OpenAI model, including those documented to reject it, and because of `env_ignore_empty=True` an empty value could not turn it off. That breaks constraint 2 of the triage.

The cost is accepted and must be documented: with the variable unset, `gpt-6-luna` reasons at its own default, which is slower, bills reasoning tokens and ignores `LLM_TEMPERATURE`. `none` is the recommended value for that model. The owner approves this change to the issue's expectation by merging or authorizing the PR, so the PR body must state it (instruction 7).

The `gpt-6` prefix in the adapter is accepted under KISS: it is one rule, the SDK has the same kind for `gpt-5*`, and it applies only while the variable is unset. Do not add a table of models.

## Reviewer's comments

| Comment | Accepted or rejected | Reason |
|---|---|---|
| R1: compare the `gpt-6` prefix case-insensitively | Accepted | The SDK does it. Without it, `GPT-6-luna` would bring the 400 back. |
| R2: test the four branches, and check every request of the wire turn | Accepted | The rule has four branches, and a tool turn sends two requests. Checking only the first would leave the second unprotected. |
| R3: update the stale comments in the test files | Accepted | Constraint 7 of the triage, in files the plan already edits. |
| O1: hint about `none` in `.env.example` | Accepted | It reduces the surprise of paid reasoning. It goes on the comment line above; the value stays empty. |

## Instructions for the developer

1. Implement the plan as written, on branch `fix/issue-36-openai-reasoning-effort` from `main`.
2. **Prefix (R1):** compare with `model_id.lower().startswith(...)`. The prefix is a named constant whose comment says why it exists and that it applies only while the variable is unset.
3. **Adapter tests (R2):** parametrize `tests/test_providers.py` over the four rows of the behavior table, with the non-zero temperature that `CONFIGURED` already has (0.3), plus one case with `GPT-6-luna`.
4. **Wire tests (R2):** check the endpoint, `temperature` and `reasoning` in **every** request of the turn. "Absent" means the key is not in the body, not that it is `null`. The fake server's 400 rule applies to all requests. Paste the failure before the fix in `04-implementacion.md`.
5. **Comments (R3, O1):** update the three lines Antigravity lists, and add the `none` hint for `gpt-6-luna` on the comment line above `OPENAI_REASONING_EFFORT=` in `.env.example`.
6. **`docs/PROVIDERS.md`:**
   - Say which combination ran live and which rest only on documentation and offline tests.
   - Models other than `gpt-6*` keep today's behavior while the variable is unset. If one of them rejects `temperature`, setting an effort it supports stops sending it.
   - Do not copy the list of models that reject `none`: it goes stale. Say that some do, name one as an example, and link the reasoning guide with the date it was read.
   - The `gpt-5.6-terra` / `gpt-5.6-luna` note comes from Microsoft's page about Azure. Say so; do not present it as OpenAI's statement.
7. **PR:** one PR to `main` with `Fixes #36`. The body states that the default is unset instead of the `none` the issue expected, and why. Under "Known issues", link #37 and #38 without `Fixes`.
8. **Testing status:** use the wording of the plan in `docs/PROVIDERS.md`, `README.md` and `README.es.md` (in Spanish there). Do not mention the evaluation run or its results. In the diagrams, OpenAI must appear neither as mocks only nor as equal to the two live providers.
9. In `04-implementacion.md`, paste the output of `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports`. No live OpenAI calls.

## Out of scope

- **#38** (new, found during this review): when NVIDIA NIM takes over as the fallback, it loses the tool calls made by another provider, or gets them in the legacy format. It already happens on `main`, also with Gemini, so this fix does not cause it. Do not touch `agent/` or `providers/nvidia_nim.py`. Pending triage.
- **#37**: `temperature` in the Azure AI Foundry adapter. Pending triage.
- `evals/records.py`, a validation of model and effort pairs, and a per-provider temperature.
- Live calls by agents, tests or CI; changing the default provider; publishing OpenAI evaluation results.
