# Phase 6 — Plan Review (Antigravity)

> Reviewer: Antigravity.
> Reviewed: `docs/flujo/fase-6/01-plan.md` against `docs/PROYECTO.md`, `CLAUDE.md`, `pyproject.toml`, `.env.example`, `src/autoprice_copilot/config.py`, `wiring.py`, `providers/` (`factory.py`, `errors.py`, `nvidia_nim.py`, `gemini.py`), `agent/resilience.py`, `evals/records.py`, `scripts/ask.py`, `tests/test_config.py`, `tests/test_providers.py`, `tests/test_providers_errors.py`, and `tests/fakes.py`.

## Overall assessment

The plan is solid, well-verified before writing code, stays strictly inside Phase 6 scope, and respects the zero-cost constraint and ports-and-adapters architecture of `docs/PROYECTO.md`. Leaving `tools/`, `agent/`, and `wiring.py` untouched demonstrates the Open/Closed Principle prepared in Phase 2, and the verification table surfaces real SDK quirks (`langchain-google-vertexai` conflict, `botocore` error structure, `GOOGLE_API_KEY` leakage, `anthropic` 2.x `httpx2`) before implementation starts.

There are **no blocking issues**. Below are recommended adjustments to catch a few concrete test/behavior gaps before implementation, optional polish items, and recommendations on the three coordinator questions.

---

## Blocking

None.

The architecture, dependency rules, zero-cost constraint, and phase scope are respected. Using `langchain-google-genai` (`vertexai=True`) for Vertex AI does not violate the dependency rules in `docs/PROYECTO.md` (which confine provider SDKs to `providers/`), and the exception to the named package `langchain_google_vertexai` is justified by an actual dependency conflict (`google-genai<2` vs. `>=3.3`) and upstream deprecation.

---

## Recommended

### R1. Two existing tests in `tests/test_config.py` use `"openai"` as an unknown provider and will fail

- **What is wrong:** `01-plan.md` ("Test plan — Existing tests") states that all existing tests keep passing unchanged except two in `tests/test_providers.py`. However, `tests/test_config.py` also uses `"openai"` as an invalid provider name in `test_unknown_provider_is_rejected` (line 114) and `test_unknown_fallback_provider_is_rejected` (line 199).
- **Why it matters:** Both tests will fail as soon as `"openai"` is added to `ProviderName`.
- **Proposal:** Update both tests in `tests/test_config.py` to use a name that remains unknown (such as `"mistral"`), matching `tests/test_providers.py`, and reflect that in the plan's file/test summary.

### R2. Clarify `LLM_TIMEOUT_SECONDS` support for Bedrock and update stale timeout comments

- **What is wrong:**
  1. `01-plan.md` ("Files — Modified", `config.py`) says *"now five SDKs accept a timeout, only `ChatNVIDIA` does not"*. There are seven providers across six SDK classes (`ChatNVIDIA`, `ChatGoogleGenerativeAI`, `ChatOpenAI`, `ChatAnthropic`, `ChatBedrockConverse`, `AzureAIOpenAIApiChatModel`), and the `providers/bedrock.py` description and verification table mention `max_retries=0` for Bedrock but never mention `timeout` (in `langchain-aws`, `ChatBedrockConverse` typically takes `botocore.config.Config(read_timeout=..., connect_timeout=...)` rather than a `timeout=` kwarg).
  2. `.env.example` line 20 still says `# Only Gemini's SDK accepts a timeout (ChatNVIDIA has none)`, which is not listed among the `.env.example` changes.
- **Why it matters:** Either Bedrock silently ignores `LLM_TIMEOUT_SECONDS` (contrary to decision 5: *"Shared settings apply to all seven"*), or the comments in `config.py` and `.env.example` will be inaccurate.
- **Proposal:** Verify whether `ChatBedrockConverse` accepts `timeout` directly or via `botocore.config.Config(read_timeout=..., connect_timeout=...)` (`providers/bedrock.py` is already allowed to import `botocore`). Wire `settings.llm_timeout_seconds` into Bedrock if supported, verify it in `tests/test_providers.py`, and update the `LLM_TIMEOUT_SECONDS` comments in both `src/autoprice_copilot/config.py` (line 50) and `.env.example` (line 20) to match reality.

### R3. Harden `providers/errors.py` against non-standard `response` dicts and expand error classification tests

- **What is wrong:**
  1. Decision 6 describes reading `error.response["ResponseMetadata"]["HTTPStatusCode"]` when `error.response` is a `dict`. A dict without those keys (or with a non-integer value) would raise `KeyError`/`TypeError`.
  2. The `tests/test_providers_errors.py` plan covers OpenAI/Anthropic 429, 5xx, and 401, but does not include 400 (`BadRequestError`), 404 (`NotFoundError`), connection/timeout errors, or Anthropic's HTTP 529 (`overloaded_error`, common in production).
- **Why it matters:** `classify_provider_error` is called inside `except Exception` in `src/autoprice_copilot/agent/resilience.py` (line 105). Any unhandled `KeyError`/`TypeError` inside the classifier would bypass fallback and crash the turn. Additionally, if an SDK maps Anthropic's 529 outside `ModelAPIError` (or maps a 4xx inside it), `classify_provider_error` would misclassify retries vs. fallback.
- **Proposal:**
  - In `_http_status` (`src/autoprice_copilot/providers/errors.py`), guard the `botocore` lookup safely (`.get("ResponseMetadata")` + `isinstance(..., dict)` + `.get("HTTPStatusCode")` + `isinstance(..., int)`).
  - In `tests/test_providers_errors.py`, add cases for OpenAI/Anthropic 400, 404, connection/timeout errors, and Anthropic 529. If Anthropic 529 does not inherit from `ModelAPIError`, check `getattr(error, "status_code", None)` (when `isinstance(..., int)`) in `_http_status` and treat non-429 4xx statuses explicitly as `"fatal"` before falling through to `_TRANSIENT_ERROR_TYPES`.

### R4. Guard against `GOOGLE_GENAI_USE_VERTEXAI` leaking from the environment into `gemini`

- **What is wrong:** Risk 2 identifies `GOOGLE_API_KEY` leaking into Vertex, but misses the reverse direction: `GOOGLE_GENAI_USE_VERTEXAI=true` in the shell hijacks `providers/gemini.py`. Verified against the installed `langchain-google-genai` 4.5.2: when `GOOGLE_GENAI_USE_VERTEXAI=true` is set in the environment, `ChatGoogleGenerativeAI` routes calls to `aiplatform.googleapis.com` (Vertex AI) even if `vertexai=False` is passed, because the underlying `google.genai.Client` reads `GOOGLE_GENAI_USE_VERTEXAI` directly from `os.environ`.
- **Why it matters:** A user trying Vertex AI who exports `GOOGLE_GENAI_USE_VERTEXAI=true` could accidentally route free-tier `gemini` traffic to a billed Vertex AI endpoint, and local tests could fail depending on the developer's shell.
- **Proposal:**
  - Include `"GOOGLE_GENAI_USE_VERTEXAI"` and `"GEMINI_API_KEY"` in the SDK environment variable tuple cleared by tests in `tests/fakes.py`.
  - Add a short note in `docs/PROVIDERS.md` (under Vertex AI / Gemini) warning not to export `GOOGLE_GENAI_USE_VERTEXAI`, since the app chooses the backend through `DEFAULT_PROVIDER` / `--provider`.

### R5. Verify when `langchain-anthropic` raises `ValueError` for `temperature != 1` (Question 2)

- **What is wrong:** Question 2 proposes adding a test that `langchain-anthropic`'s `ValueError` on `temperature != 1` for certain Claude 5 models is classified as `fatal` so *"the agent falls back instead of crashing"*.
- **Why it matters:** If `ChatAnthropic` raises `ValueError` at **construction time** (`__init__`, inside `wiring.build_agent` line 119), `wiring.py` only catches `ProviderNotConfiguredError`; `agent/resilience.py` and `classify_provider_error` never run, so the app fails at startup rather than falling back. Only if the `ValueError` is raised at **call time** (`invoke`) does fallback happen (and `tests/test_providers_errors.py` line 30 already covers `ValueError -> "fatal"`).
- **Proposal:** Keep a single shared `LLM_TEMPERATURE` (no `ANTHROPIC_TEMPERATURE`, YAGNI). During implementation, check in `langchain-anthropic` 1.7.13 whether that `ValueError` happens at `__init__` or at `invoke`, and make the test and `docs/PROVIDERS.md` describe the exact runtime behavior.

### R6. Update the outdated module docstring in `src/autoprice_copilot/providers/gemini.py`

- **What is wrong:** `src/autoprice_copilot/providers/gemini.py` line 3 reads `The only module that imports ``langchain_google_genai``.`, while the plan marks `providers/gemini.py` as unmodified.
- **Why it matters:** Once `providers/vertex.py` also imports `langchain_google_genai`, that docstring becomes factually wrong and contradicts the updated `import-linter` contract.
- **Proposal:** Update line 3 of `src/autoprice_copilot/providers/gemini.py` to reflect that `gemini.py` and `vertex.py` share `langchain_google_genai` (and remove `providers/gemini.py` from the "Not modified" list).

---

## Optional

### O1. Assert the regional Vertex AI endpoint in `tests/test_providers.py`

- **What could be improved:** Vertex AI has no wire-level test (reasonable and honestly declared). In `test_vertex_uses_the_vertex_backend_and_ignores_the_gemini_key`, checking only `model.vertexai`, `model.project`, `model.location`, and `model.google_api_key` checks Pydantic fields on the wrapper.
- **Why it helps:** Adding two lines to also assert `model.client._api_client.api_key is None` and that `model.client._api_client._http_options.base_url` matches the configured `GOOGLE_CLOUD_LOCATION` (e.g., `https://<location>-aiplatform.googleapis.com/`) confirms the underlying `google-genai` client was actually built for the regional Vertex endpoint without an API key.
- **Proposal:** Add those assertions to the existing Vertex adapter test (no new test file or mocking hooks needed).

### O2. Check underlying SDK packages in the lazy-import subprocess test

- **What could be improved:** `test_requesting_gemini_loads_no_other_provider_sdk` checks `langchain_*` and `boto3`, but not `openai`, `anthropic`, `botocore`, or `azure`.
- **Why it helps:** Matches the exact top-level modules listed in the new `import-linter` contracts and guarantees none of those heavy SDKs are pulled in transitively when using Gemini.
- **Proposal:** Include `openai`, `anthropic`, `botocore`, and `azure` in the `sys.modules` assertion.

### O3. Document the exact `AZURE_FOUNDRY_ENDPOINT` URL shape in `docs/PROVIDERS.md`

- **What could be improved:** The plan mentions `AzureAIOpenAIApiChatModel` talks to Foundry's `/openai/v1` endpoint, without specifying whether `AZURE_FOUNDRY_ENDPOINT` must include `/openai/v1` or if the SDK appends it.
- **Why it helps:** Endpoint formatting is the most common misconfiguration on Azure AI Foundry, especially since this adapter is mock-only.
- **Proposal:** Confirm the exact URL format `AzureAIOpenAIApiChatModel` expects (verified in the wire test) and show a concrete placeholder example in `docs/PROVIDERS.md`.

### O4. Reject unknown provider names explicitly in `Settings.model_id`

- **What could be improved:** The plan describes `Settings.model_id(provider)` as a dict lookup in `config.py`, without specifying behavior on an unknown provider string.
- **Why it helps:** Raising `ValueError(f"Unsupported provider: {provider!r}")` (consistent with `get_chat_model`) is clearer than a raw `KeyError` or silently returning `None`, especially since `scripts/ask.py`'s `_describe` takes `provider: str`.
- **Proposal:** Raise `ValueError` when `provider` is not in the mapping.

---

## Recommendations on the coordinator's open questions

1. **Vertex AI via `langchain-google-genai` (`vertexai=True`) instead of `langchain-google-vertexai`?**
   **Recommend YES.** `langchain-google-vertexai` is incompatible with our evaluated `langchain-google-genai>=4.5.2` dependency tree and `ChatVertexAI` is deprecated. Using `ChatGoogleGenerativeAI(vertexai=True, project=..., location=..., google_api_key=None)` targets the real Vertex AI regional backend, preserves the evaluated Gemini setup untouched, adds zero dependencies, and keeps `langchain_google_genai` confined to `providers/`. (Remember R4 and R6.)
2. **Anthropic `temperature != 1` restriction on Claude 5 models?**
   **Recommend keeping one shared `LLM_TEMPERATURE`** (no `ANTHROPIC_TEMPERATURE` override — YAGNI and keeps the evaluation protocol uniform), documenting the restriction in `docs/PROVIDERS.md`, and checking R5 so the test/docs match whether the `ValueError` fires at startup or at invocation time.
3. **Wire-level tests (`tests/test_providers_wire.py`) in scope?**
   **Recommend YES, kept minimal.** Without wire-level tests, "tested with mocks" only checks constructor kwargs via `RecordingChatModel` and would miss real SDK serialization, tool-call parsing, or `botocore` 429 retry issues. Because the tests rely only on `MockTransport` and `Stubber` already bundled with the SDKs (no new test dependencies), the cost is one focused file with high confidence value.
