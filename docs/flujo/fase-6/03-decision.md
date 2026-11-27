# Phase 6 — Coordinator decision on the plan

> Author: coordinator (Claude Code). Date: 2026-11-26.
> Read: `CLAUDE.md`, `docs/PROYECTO.md`, `docs/flujo/fase-6/01-plan.md`, `docs/flujo/fase-6/02-revision-antigravity.md`.
> Checked against the code: `providers/factory.py`, `providers/errors.py`, `providers/gemini.py`, `providers/nvidia_nim.py`, `config.py`, `wiring.py` (`build_agent`), `.env.example`, `tests/test_config.py`, `tests/test_providers.py`, `tests/fakes.py`, `tests/conftest.py`, the `import-linter` contracts in `pyproject.toml`, `langchain_core.exceptions` (installed version) and `uv.lock` (`google-genai` 3.6.1).

## 1. Verdict

**APPROVED WITH CHANGES**

The plan stays inside phase 6, costs nothing (the five new providers are mock-only, as constraint 1 says), does not touch `tools/`, `agent/` or `wiring.py`, and keeps every SDK confined to its adapter. The verification done before writing the plan is real and useful (the Vertex dependency conflict, `botocore` errors not being typed, `GOOGLE_API_KEY` leaking into Vertex).

The changes below are small. One of them is mine and is about constraint 4 ("tests run without internet"): building real AWS and Google Cloud SDK objects can try to reach the cloud metadata services when there are no credentials. That must be prevented and proven.

### Answers to the developer's questions

1. **Vertex AI through `langchain-google-genai` (`vertexai=True`): YES.** The spec asks for "Google Vertex AI" as a technology. `langchain_google_vertexai` appears only in the list of libraries that must stay confined to `providers/`; it is a confinement rule, not an order to use that package. `ChatGoogleGenerativeAI(vertexai=True, project, location)` talks to the real Vertex AI backend (Google Cloud project, IAM, regional endpoint), adds no dependency and leaves the Gemini adapter that phase 4 evaluated untouched. Downgrading the Gemini SDK would force a new evaluation: rejected. The confinement rule still holds: `langchain_google_genai` stays inside `providers/` (two adapters instead of one). The developer does **not** edit `docs/PROYECTO.md`; the coordinator tells the user, who may update that list.
2. **Anthropic `temperature != 1`: keep a single shared `LLM_TEMPERATURE`, no `ANTHROPIC_TEMPERATURE`** (YAGNI; nobody runs Claude live in this project, and the evaluation protocol needs one temperature). But see instruction 9: the test must lock the real moment at which the `ValueError` happens.
3. **Wire-level tests: YES, kept minimal** (instruction 11). They are what makes "tested with mocks" mean something: the real SDK serializes our three tools, parses the provider's tool call and reports a 429 the way our classifier expects. They need no new dependency.

## 2. Table of the reviewer's comments

| Comment | Accepted / rejected | Reason |
|---|---|---|
| R1. `tests/test_config.py` uses `"openai"` as an unknown provider (lines 114 and 199) | **Accepted** | Checked: both tests would break as soon as `openai` joins `ProviderName`. The plan said only two tests in `test_providers.py` change; the list must be complete. |
| R2. Bedrock timeout and stale timeout comments | **Accepted** | Decision 5 says the shared settings apply to all seven providers; if Bedrock ignores `LLM_TIMEOUT_SECONDS` the plan contradicts itself. `providers/bedrock.py` may import `botocore` (its `Config`) if that is how the timeout is passed. The comments in `config.py` and `.env.example` ("Only Gemini's SDK accepts a timeout") become false in this phase and must be fixed. |
| R3a. Safe lookup of `response["ResponseMetadata"]["HTTPStatusCode"]` | **Accepted (blocking for the code)** | The classifier runs inside the agent's error handling: if it raises `KeyError`/`TypeError`, the fallback never runs and the turn crashes. A classifier must never fail. |
| R3b. More error cases: OpenAI/Anthropic 400 and 404, connection and timeout errors, Anthropic 529 | **Accepted** | Cheap and it locks behavior. Checked in `langchain_core.exceptions`: 400/401/403/404 map to `ModelInvalidRequestError`, `ModelAuthenticationError`, `ModelPermissionDeniedError`, `ModelNotFoundError`, which are **not** `ModelAPIError`, so today they are `fatal`. The tests confirm it with the real SDK classes. |
| R3c. Read `status_code` and add an explicit "4xx is fatal" rule | **Accepted only if a test shows it is needed** | YAGNI: if the R3b tests pass with the current rules (529 → `ModelAPIError` → `transient`, 4xx → `fatal`), nothing is added. If one is misclassified, add the smallest rule that fixes it and explain it in `04-implementacion.md`. |
| R4. `GOOGLE_GENAI_USE_VERTEXAI` in the shell sends Gemini traffic to Vertex | **Accepted** | A real risk of cost (a free-tier call going to a billed endpoint) and of tests that depend on the shell. Clearing the variable in tests and a warning in the guide are enough; no code in `gemini.py` to fight the environment (KISS). |
| R5. Check whether Anthropic's `ValueError` happens at construction or at call time | **Accepted** | Checked in `wiring.build_agent`: only `ProviderNotConfiguredError` is caught there. If the error happens at construction, the app fails at startup and never reaches the fallback, so a test that says "classified `fatal`, the agent falls back" would describe something that does not happen. |
| R6. `gemini.py` docstring says it is the only module importing `langchain_google_genai` | **Accepted** | Checked: line 3. It becomes false and contradicts the changed contract. A one-line docstring change; `gemini.py` leaves the "Not modified" list (its behavior does not change). |
| O1. Assert Vertex's regional endpoint and missing key on `model.client._api_client...` | **Rejected as written** | Tests on private attributes of another library break on any SDK update without any behavior change. Accepted only through a **public** attribute of the SDK, if one exists; otherwise the public fields (`vertexai`, `project`, `location`, no key) are enough. |
| O2. Check `openai`, `anthropic`, `botocore`, `azure` in the lazy-import test | **Accepted** | Same test, four more names; it matches the new contracts. |
| O3. Document the exact `AZURE_FOUNDRY_ENDPOINT` shape | **Accepted** | It is the most common Azure mistake and this adapter is never tried live. The shape must come from what the wire test sends, not from memory. |
| O4. `Settings.model_id` raises `ValueError` for an unknown provider | **Accepted** | One line, same message as `get_chat_model`. Clearer than a raw `KeyError`. |

## 3. Instructions for the developer

1. **Branch.** Create `fase-6-providers` from `main` only **after PR #9 is merged**. If it is not merged, stop and tell the user. The files in `docs/flujo/fase-6/` are committed on `fase-6-providers`, not on `chore-docs-english`.
2. **Tests that use `"openai"` as unknown (R1).** Change `test_unknown_provider_is_rejected` and `test_unknown_fallback_provider_is_rejected` in `tests/test_config.py`, and `test_unknown_provider_is_rejected` in `tests/test_providers.py`, to a name that does not exist (`"mistral"`). List all three in `04-implementacion.md`.
3. **Timeout for every SDK (R2).** Check how `ChatBedrockConverse` (in the installed `langchain-aws`) accepts a timeout and pass `settings.llm_timeout_seconds` to it. If it takes a `botocore.config.Config`, keep the single-attempt retries in that same `Config`. A test with the real class checks the timeout and the single attempt. Fix the comments in `config.py` and `.env.example`: the only provider without a timeout is `ChatNVIDIA`.
4. **Safe `botocore` reading (R3a).** In `_http_status`, read the status only when `response` is a `dict`, `ResponseMetadata` is a `dict` and `HTTPStatusCode` is an `int`. Tests: a `response` dict without `ResponseMetadata`, with a non-dict value, and with a string status → no exception, falls through to the other rules. Keep the plan's test with an `httpx` response object.
5. **Error cases (R3b, R3c).** In `tests/test_providers_errors.py`, with the real SDK error classes over fake `httpx`/`httpx2` responses: OpenAI and Anthropic 400, 401, 404 → `fatal`; 429 → `rate_limit`; 500 and Anthropic 529 → `transient`; their connection and timeout errors → `transient`. Add rules to `errors.py` only if one of these tests fails with today's rules.
6. **No network while building the real SDK classes (my instruction; constraint 4).** Building `ChatBedrockConverse` without credentials can make `botocore` walk its credential chain, which includes the EC2 metadata service (an HTTP request); Google's ADC can query the GCE metadata server. In every test that builds a real Bedrock or Vertex class:
   - set `AWS_EC2_METADATA_DISABLED=true` and fake static AWS credentials (`AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` with dummy values) with `monkeypatch`, except in `test_bedrock_and_vertex_build_without_cloud_credentials`, which keeps only the metadata service disabled;
   - set `NO_GCE_CHECK=True` for Vertex (google-auth's switch to skip the GCE metadata check);
   - and prove it: a small fixture in `tests/fakes.py` that makes `socket.socket.connect` raise, used by the real-class tests in `test_providers.py` and by all of `test_providers_wire.py`. No new dependency.
   Paste in `04-implementacion.md` that those tests pass with the socket blocked.
7. **SDK variables cleared in tests (R4).** The tuple in `tests/fakes.py` includes, besides the ones in the plan, `GOOGLE_GENAI_USE_VERTEXAI`, `GEMINI_API_KEY`, `GOOGLE_APPLICATION_CREDENTIALS`, `AWS_PROFILE`, `AWS_DEFAULT_REGION`, `AWS_BEARER_TOKEN_BEDROCK`, `OPENAI_BASE_URL`, `ANTHROPIC_BASE_URL` and the three `AZURE_*` endpoint variables named in the plan. `docs/PROVIDERS.md` warns, under Gemini and Vertex, not to export `GOOGLE_GENAI_USE_VERTEXAI`: the backend is chosen with `DEFAULT_PROVIDER` / `--provider`.
8. **`gemini.py` docstring (R6).** Line 3 says the module shares `langchain_google_genai` with `vertex.py`. Nothing else changes in `gemini.py`.
9. **Anthropic temperature (question 2, R5).** Check in the installed `langchain-anthropic` whether the `ValueError` for `temperature != 1` happens when the class is built or when it is called. Write one test that locks what really happens:
   - if at construction: the test checks that `get_chat_model("anthropic", ...)` raises it, and the guide says "the app stops at startup with this message; use a model that accepts temperature 0". Do **not** add error handling to `wiring.py`: failing at startup on a misconfigured provider is the expected behavior.
   - if at call time: the test checks it is classified `fatal` and the agent goes to the fallback.
   The example Claude model in `docs/PROVIDERS.md` is one that accepts temperature 0.
10. **`Settings.model_id` (O4).** Unknown provider → `ValueError(f"Unsupported provider: {provider!r}")`. Test included.
11. **Wire tests, minimal.** `tests/test_providers_wire.py` has **two** tests parametrized over `openai`, `anthropic`, `azure_foundry`, `bedrock`: the tool turn and the 429. The checks of `test_requests_go_to_the_configured_endpoint_or_region` (Azure URL, Bedrock region, no other host) go inside the tool-turn test as assertions, not as a third test. Each fake response has a comment with the link to the provider's official API reference it was copied from. The asserts are on what the SDK parsed and on what it sent (tool schemas, tool result), not on our own fake. No new test dependency (`respx`, `moto`, `vcrpy` are out).
12. **Lazy-import test (O2).** `test_requesting_gemini_loads_no_other_provider_sdk` checks that none of `langchain_nvidia_ai_endpoints`, `langchain_openai`, `openai`, `langchain_anthropic`, `anthropic`, `langchain_aws`, `boto3`, `botocore`, `langchain_azure_ai`, `azure` are in `sys.modules`.
13. **Configuration guide (O3 and the plan's decision 9).** `docs/PROVIDERS.md` in English:
    - a first table: live (NVIDIA NIM, Gemini), mocks with wire tests (OpenAI, Anthropic, Bedrock, Azure AI Foundry), mocks with adapter tests only (Vertex AI);
    - the exact `AZURE_FOUNDRY_ENDPOINT` shape (with or without `/openai/v1`), taken from the URL the wire test sees;
    - every example model ID marked "checked in the official docs on <date>, not tested live";
    - that no key is needed to run the tests;
    - the bold warning about `ANTHROPIC_API_KEY` and Claude Code (keep it in `.env`, never export it in the shell);
    - why Vertex uses `langchain-google-genai` and not `langchain-google-vertexai` (question 1).
14. **`.env.example`.** New blocks with empty values (no model IDs, no regions), as the plan says, plus the fixed timeout comment.
15. **README.** `README.md` and `README.es.md`: the "Tested live vs. with mocks" rows say the same as the first table of `docs/PROVIDERS.md` (Vertex: "adapter tests only, no wire test").
16. **Contracts.** As in decision 10 of the plan. Break each new contract on purpose and paste the `lint-imports` output in `04-implementacion.md`.
17. **Dependencies and regression.** Record in `04-implementacion.md` the exact versions added, the `python-dateutil` 4.0.0 → 2.9.0.post0 change, the size added to `.venv` and the beta packages brought by `langchain-azure-ai`. Run the live regression check with `--provider gemini` and `--provider nvidia_nim` (one question each) and paste the output. If anything breaks because of the dependency change, stop and report it before pinning or replacing a package.
18. **Before the PR:** `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run lint-imports` green, with the results pasted in `04-implementacion.md`. The agent, MCP and eval tests do not change; say so explicitly as evidence that `tools/` and `agent/` were not touched.

## 4. Out of scope

- Calling any of the five new providers live, evaluating them with `run_evals.py`, or changing `docs/EVALS.md`.
- Changing `DEFAULT_PROVIDER`, `FALLBACK_PROVIDER`, the system prompt, the retry policy, the agent or `wiring.py`.
- `ANTHROPIC_TEMPERATURE` or any per-provider temperature.
- Entra ID / `DefaultAzureCredential`, AWS or Google credential fields in `Settings`, `base_url` options for OpenAI/Anthropic, `AzureChatOpenAI`, and providers beyond the seven in the spec.
- `langchain-google-vertexai` and downgrading `langchain-google-genai`.
- Optional extras for the SDKs and the Docker image size (phase 7, if needed).
- Editing `docs/PROYECTO.md` (the confined-library list is the user's decision).
- Issues #6 and #7. They stay open.
- FastAPI, Streamlit, Docker and the final README with diagram and GIF (phase 7).
