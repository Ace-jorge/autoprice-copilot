# Phase 6 — Plan: OpenAI, Anthropic, Bedrock, Vertex AI and Azure AI Foundry adapters

> Author: developer (Claude Code). Status: pending review.
> Sources: `CLAUDE.md`, `docs/PROYECTO.md` (English version from branch `chore-docs-english`, PR #9, still open), `docs/flujo/fase-0/*` to `docs/flujo/fase-5/*` (especially `fase-2/01-plan.md` decisions 1–4 and `fase-5/06-veredicto.md`), `docs/explicaciones/fase-2.md` and `fase-4.md`, the current code of `providers/`, `config.py`, `wiring.py`, `agent/resilience.py`, `evals/records.py`, `scripts/ask.py`, `scripts/run_evals.py` and `pyproject.toml`, and the open GitHub issues.
> Local paths written as `<path-to-repo>`.

## Objective

Add the five remaining LLM providers from the spec as **configurable adapters behind the existing `get_chat_model()` port**, tested **with mocks only** (zero cost), plus a **per-provider configuration guide**:

| Provider name (`ProviderName`) | Technology from the job opening | LangChain class |
|---|---|---|
| `openai` | OpenAI | `ChatOpenAI` (`langchain-openai`) |
| `anthropic` | Anthropic Claude | `ChatAnthropic` (`langchain-anthropic`) |
| `bedrock` | Amazon Bedrock | `ChatBedrockConverse` (`langchain-aws`) |
| `vertex` | Google Vertex AI | `ChatGoogleGenerativeAI(vertexai=True)` (`langchain-google-genai`, see decision 3 and question 1) |
| `azure_foundry` | Azure AI Foundry | `AzureAIOpenAIApiChatModel` (`langchain-azure-ai`) |

What the phase delivers:

1. **Five adapter modules** in `providers/`, each with `build_chat_model(settings)`, registered with **one line each** in `_ADAPTER_MODULES`. Nothing in `tools/` or `agent/` changes: this is the "O" of SOLID that phase 2 prepared (`docs/explicaciones/fase-2.md`).
2. **Configuration** for each provider in `config.py` and `.env.example` (keys, model IDs, region/project/endpoint), never hard-coded. Any of the seven providers can be `DEFAULT_PROVIDER` or `FALLBACK_PROVIDER`.
3. **Retry and fallback work the same for every provider:** each SDK makes a single attempt (the agent retries and counts every rate limit, as in phase 4), and each SDK's rate-limit and server errors are classified correctly by `providers/errors.py`.
4. **Tests with mocks at two levels** (decision 8): the adapter builds the SDK class with the right arguments, and an **offline wire-level test** runs one real agent turn through the real SDK class against a fake HTTP server (OpenAI, Anthropic, Azure) or a botocore stub (Bedrock): tool schemas sent, tool call parsed, tool result sent back, 429 retried.
5. **`docs/PROVIDERS.md`**: the configuration guide (account, variables, credentials, how to pick a model, known restrictions, how to try it), and the README "Tested live vs. with mocks" table updated honestly: these five are **mock-only**.

**Job-opening technologies covered:** OpenAI, Anthropic Claude, Amazon Bedrock, Google Vertex AI, Azure AI Foundry ("multi-provider"). It also reinforces LLM function calling (five more wire formats for the same tools) and the ports-and-adapters architecture.

**A point for the interview:** none of these five providers is called live. The spec says so (constraint 1), and none of them has a free tier without a card. What *is* proven offline is everything our code controls: configuration, SDK construction, error classification, and that the real SDK serializes our three tools and parses tool calls in each provider's own format.

## Verification done for this plan (2026-11-26)

Done in a temporary copy of `pyproject.toml` + `uv.lock` outside the repo, without touching the project.

| What | Result |
|---|---|
| Versions on PyPI | `langchain-openai` **1.8.5**, `langchain-anthropic` **1.7.13**, `langchain-aws` **1.10.0**, `langchain-azure-ai` **1.4.1**, `langchain-google-vertexai` **3.3.0** (all Python ≥ 3.11). |
| `langchain-google-vertexai` | **Cannot be installed with the project.** It needs `google-cloud-aiplatform`, which needs `google-genai<2`, and our `langchain-google-genai>=4.5.2` (Gemini, phases 2–4) needs `google-genai>=3.3`. `uv add` fails with "requirements are unsatisfiable". Also, `ChatVertexAI` is **deprecated since `langchain-google-vertexai` 3.2.0** in favor of `ChatGoogleGenerativeAI` from `langchain-google-genai` 4.x, which supports the Vertex AI backend (`vertexai=True`, `project`, `location`). See decision 3 and question 1. |
| Resolution of the other four | `uv add langchain-openai langchain-anthropic langchain-aws langchain-azure-ai` resolves. It adds `openai` 3.60.0, `anthropic` 2.14.0 (uses `httpx2`, not `httpx`), `boto3`/`botocore` 1.44.12, `azure-core`, `azure-identity`, `azure-ai-projects`, `langchain` 1.5.2 and others. **One existing version changes:** `python-dateutil` 4.0.0 → 2.9.0.post0, because `botocore` requires `python-dateutil<3` (risk 3). |
| Size | The new SDKs add roughly 80–100 MB to `.venv` (`botocore` 25 MB, `anthropic` 17 MB, `openai` 15 MB, `azure` 15 MB). `torch` is still most of the environment. |
| Azure class | `AzureAIChatCompletionsModel` is **deprecated** (Azure AI Inference SDK; needs the `[v1]` extra). The current class is `AzureAIOpenAIApiChatModel`, a subclass of `ChatOpenAI` that talks to Foundry's OpenAI-compatible `/openai/v1` endpoint, with `endpoint` + `credential` (API key) or `project_endpoint` + Entra ID. Constructor arguments win over the `AZURE_*` environment variables it also reads. |
| Typed errors | `langchain-openai`, `langchain-anthropic` (and therefore Azure, which inherits from `ChatOpenAI`) raise errors that **also inherit from `langchain_core.exceptions`**: a fake HTTP 429 gave `OpenAIRateLimitError` / `AnthropicRateLimitError`, both `ModelRateLimitError`. Vertex uses the same SDK as Gemini (already typed). **Bedrock does not:** a 429 is a `botocore` `ClientError` (`ThrottlingException`) with `response["ResponseMetadata"]["HTTPStatusCode"] == 429`, and today's classifier would call it `fatal` (decision 6). |
| SDK retries | `max_retries=0` gave exactly one HTTP request for OpenAI, Azure and Anthropic. For Bedrock, `max_retries=0` becomes `botocore` `retries={"total_max_attempts": 1}`. Vertex takes `max_retries=1` like Gemini (google-genai counts attempts, not retries). |
| Offline tool calling | With `httpx.MockTransport` (OpenAI, Azure), `httpx2.MockTransport` (Anthropic) and `botocore.stub.Stubber` (Bedrock), the real SDK classes with `bind_tools` sent our tool schema and parsed the provider-native tool call into `AIMessage.tool_calls`. No network, no keys. |
| Without credentials | `ChatBedrockConverse` and `ChatGoogleGenerativeAI(vertexai=True)` **build** without credentials; the first call fails with `NoCredentialsError` / `DefaultCredentialsError` (both classified `fatal` → fallback). |
| Hidden environment reads | `ChatGoogleGenerativeAI(vertexai=True)` **picks up `GOOGLE_API_KEY` from the environment** (our Gemini key) unless `google_api_key=None` is passed explicitly (risk 2). The other SDKs also read their own variables (`OPENAI_BASE_URL`, `ANTHROPIC_BASE_URL`, `AWS_PROFILE`, `AZURE_AI_PROJECT_ENDPOINT`, …). |
| Temperature | `langchain-anthropic` **raises `ValueError`** if `temperature != 1` for some new Claude models (`claude-fable-5*`, `claude-sonnet-5-5*`, `claude-mythos-5-2*`). `langchain-openai` silently drops `temperature` for `gpt-5*` reasoning models. See question 2. |

## Inherited items and open issues

`gh issue list --state open` returns two issues. **Neither belongs to this phase's topic**, so both stay open and this phase does not touch them:

- **#6** (`bug`) "search_similar_listings matches CX-5 with CX-30 2.5 listings": tool logic from phase 2 (`tools/listings.py`), not providers. Fixing it requires re-running `run_evals.py`. Still pending the user's decision on which phase takes it.
- **#7** (`enhancement`) "MCP server startup (24-27 s) is close to Claude Code's 30 s connection timeout": planned for phase 7 in the issue itself. This phase does **not** make it worse: the MCP server does not import `providers/` (contract from phase 5), so the new SDKs are not loaded at its startup.

From the phase 5 verdict: nothing else is pending for phase 6. The system prompt does not change (`SYSTEM_PROMPT_VERSION` stays as it is).

## Files

**Created**

| File | Purpose |
|---|---|
| `src/autoprice_copilot/providers/openai.py` | OpenAI adapter: `ChatOpenAI` with key, model ID, temperature, timeout and no SDK retries. The only module that imports `langchain_openai`. |
| `src/autoprice_copilot/providers/anthropic.py` | Anthropic adapter: `ChatAnthropic`, same settings. The only module that imports `langchain_anthropic`. |
| `src/autoprice_copilot/providers/bedrock.py` | Amazon Bedrock adapter: `ChatBedrockConverse` with model ID and region; credentials from the standard AWS chain (decision 4). The only module that imports `langchain_aws`. |
| `src/autoprice_copilot/providers/vertex.py` | Google Vertex AI adapter: `ChatGoogleGenerativeAI(vertexai=True, project, location, google_api_key=None)`; credentials from Application Default Credentials. |
| `src/autoprice_copilot/providers/azure_foundry.py` | Azure AI Foundry adapter: `AzureAIOpenAIApiChatModel` with endpoint, API key and deployment name. The only module that imports `langchain_azure_ai`. |
| `tests/test_providers_wire.py` | Offline wire-level tests: one agent turn with a tool call, and a 429 that is retried, through the real SDK classes of OpenAI, Anthropic, Azure and Bedrock (decision 8). |
| `docs/PROVIDERS.md` | Per-provider configuration guide, in English (decision 9). |
| `docs/explicaciones/fase-6.md` | Explanation in plain Spanish, with "Arquitectura y principios en esta fase" and interview questions. |
| `docs/flujo/fase-6/04-implementacion.md` | Implementation report (after the coordinator's decision). |

**Modified**

| File | What changes |
|---|---|
| `pyproject.toml` and `uv.lock` | Dependencies `langchain-openai`, `langchain-anthropic`, `langchain-aws`, `langchain-azure-ai` (decision 7), and the `import-linter` contracts of decision 10. |
| `src/autoprice_copilot/config.py` | `ProviderName` with the five new names; the new settings (decision 5); `Settings.model_id(provider)` (decision 5); the `LLM_TIMEOUT_SECONDS` comment (now five SDKs accept a timeout, only `ChatNVIDIA` does not). |
| `src/autoprice_copilot/providers/factory.py` | Five new lines in `_ADAPTER_MODULES`. |
| `src/autoprice_copilot/providers/errors.py` | Read the HTTP status of `botocore` errors without importing `botocore` (decision 6). Docstring updated. |
| `src/autoprice_copilot/evals/records.py` | `run_config` uses `settings.model_id(provider)` instead of the two-way `if`. Output unchanged for `nvidia_nim` and `gemini`. |
| `scripts/ask.py` | `_describe` uses `settings.model_id(provider)`. `--provider` already takes its choices from `ProviderName`. |
| `.env.example` | One commented block per new provider, values empty (decision 9). |
| `tests/fakes.py` | `SETTINGS_ENV_VARS` with the new variables, plus a tuple of SDK variables that adapter tests clear (risk 2). |
| `tests/test_providers.py` | Tests for the five adapters; `test_unknown_provider_is_rejected` uses a name that is still unknown (today it uses `"openai"`); the lazy-import test is generalized to all SDKs. |
| `tests/test_providers_errors.py` | Cases for the new SDK errors (decision 6). |
| `tests/test_config.py` | New settings, `model_id`, and `DEFAULT_PROVIDER=openai` accepted. |
| `tests/test_evals_records.py` | `run_config` records the model ID of a new provider. |
| `README.md` and `README.es.md` | "LLM providers" section (seven providers, link to `docs/PROVIDERS.md`) and five new rows in "Tested live vs. with mocks" marked "mock only". |

**Not modified:** `tools/`, `agent/`, `wiring.py`, `mcp_server/`, `providers/nvidia_nim.py`, `providers/gemini.py`, `.github/workflows/ci.yml` (the new tests run offline with the same `uv run pytest`; CI already does `uv sync --locked`), `docs/EVALS.md` (no new evaluation), `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` and `.agents/`.

## Technical decisions

### 1. One module per provider, no shared base class

- **Chosen:** five modules with the same shape as `nvidia_nim.py` and `gemini.py`: a `PROVIDER` constant, the SDK constants with a comment on the *why*, and `build_chat_model(settings)` that calls `required_setting(...)` for each required value and returns the SDK class. Each is 20–35 lines.
- **Discarded: a `BaseProviderAdapter` class or a table of "required fields per provider".** Each SDK takes different arguments (key vs. region vs. project + location vs. endpoint) and has its own quirks (decisions 3, 4, 6). A generic layer would hide those differences behind configuration data and be harder to read and defend (KISS). The spec defines the port as the factory, not as a class.
- **Discarded: `init_chat_model` from `langchain`.** It picks the class from a string, but each adapter needs provider-specific arguments (no SDK retries, `google_api_key=None`, region), and it would make the factory depend on LangChain's naming instead of ours.
- **Tension with DRY (declared):** the `required_setting` + "build the class" pattern repeats in seven modules. These are 3–6 lines each, and the spec accepts that duplicating a few lines is better than a confusing abstraction.

### 2. Names and the factory

- `ProviderName = Literal["nvidia_nim", "gemini", "openai", "anthropic", "bedrock", "vertex", "azure_foundry"]`, the names in the spec's architecture comment for `providers/`.
- Five new lines in `_ADAPTER_MODULES`, lazy-imported as today: asking for Gemini must not load `boto3` or `azure`. A test runs a subprocess and checks that requesting `gemini` loads **none** of the other SDKs.
- A test checks that every name in `ProviderName` has an adapter module and a model-ID setting, so adding a name without its adapter fails in CI.

### 3. Vertex AI through `langchain-google-genai` (`vertexai=True`), not `langchain-google-vertexai`

- **Chosen:** `providers/vertex.py` uses `ChatGoogleGenerativeAI(model=..., vertexai=True, project=..., location=..., google_api_key=None, temperature, timeout, max_retries=1)`. It is the **Vertex AI backend** (Google Cloud project, IAM, billing, regional endpoints), not the Gemini Developer API that `gemini.py` uses. It is the class LangChain recommends for Vertex since `langchain-google-genai` 4.0, and it needs **no new dependency**.
- **Discarded: `langchain-google-vertexai` (`ChatVertexAI`).** It cannot be installed next to our Gemini SDK (verification table), and `ChatVertexAI` is deprecated.
- **Discarded: downgrading `langchain-google-genai` to 3.x** so both packages fit. It would change the Gemini adapter that phase 4 evaluated and chose as default, and would force a new evaluation.
- **Consequence for the spec:** the spec's list of confined libraries names `langchain_google_vertexai`. With this decision that package is not used, and `langchain_google_genai` is confined to **two** adapters (`gemini.py` and `vertex.py`). It is question 1 for the coordinator.
- `google_api_key=None` is explicit on purpose: without it the SDK takes our `GOOGLE_API_KEY` (the Gemini key) from the environment and would send it to Vertex (risk 2). A test covers it.

### 4. Credentials: API keys in `Settings`; cloud credentials from each cloud's standard chain

- **OpenAI, Anthropic, Azure AI Foundry:** an API key in `Settings` (`SecretStr`), like NVIDIA and Gemini. A missing key → `ProviderNotConfiguredError` at startup, naming the variable.
- **Bedrock:** `Settings` has only `BEDROCK_MODEL_ID` and `AWS_REGION`. Credentials come from the **standard AWS chain** that `boto3` already implements: `AWS_PROFILE`, `AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY`, SSO, an IAM role, or a Bedrock API key (`AWS_BEARER_TOKEN_BEDROCK`).
- **Vertex AI:** `Settings` has `VERTEX_MODEL_ID`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION`. Credentials come from **Application Default Credentials** (`gcloud auth application-default login` or `GOOGLE_APPLICATION_CREDENTIALS`).
- **Why:** AWS and Google Cloud have many credential forms (profiles, SSO, roles, service accounts). Copying them into `Settings` would reimplement what their SDKs already do, and would push people towards long-lived keys in `.env`, which is the worst option for a cloud account (YAGNI, security).
- **Trade-off (declared):** for Bedrock and Vertex, missing *credentials* are not detected at startup but on the first call (`NoCredentialsError` / `DefaultCredentialsError`, verified). They are classified `fatal`, so the agent goes to the fallback and records the error. Missing *model ID, region or project* is still detected at startup.
- **Discarded for Azure: Entra ID (`DefaultAzureCredential`) with a project endpoint.** It is the more "enterprise" option, but the API key + endpoint pattern is enough to show the integration and matches the other key-based providers (KISS). The guide mentions Entra ID as the production option.

### 5. Configuration

New fields in `Settings` (all optional, default `None`, as decided in phase 2 for model IDs: no model or region hard-coded in Python):

| Variable | Field | Provider |
|---|---|---|
| `OPENAI_API_KEY`, `OPENAI_MODEL_ID` | `openai_api_key: SecretStr \| None`, `openai_model_id` | `openai` |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL_ID` | `anthropic_api_key: SecretStr \| None`, `anthropic_model_id` | `anthropic` |
| `BEDROCK_MODEL_ID`, `AWS_REGION` | `bedrock_model_id`, `aws_region` | `bedrock` |
| `VERTEX_MODEL_ID`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | `vertex_model_id`, `google_cloud_project`, `google_cloud_location` | `vertex` |
| `AZURE_FOUNDRY_ENDPOINT`, `AZURE_FOUNDRY_API_KEY`, `AZURE_FOUNDRY_MODEL_ID` | `azure_foundry_endpoint`, `azure_foundry_api_key: SecretStr \| None`, `azure_foundry_model_id` | `azure_foundry` |

- **Standard variable names where the SDK has one** (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `AWS_REGION`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`): users already know them and the docs of each provider use them. `AZURE_FOUNDRY_*` is ours because Azure has several overlapping names (`AZURE_AI_PROJECT_ENDPOINT`, `AZURE_AI_OPENAI_ENDPOINT`, `AZURE_OPENAI_ENDPOINT`) with a precedence order; one explicit name per value is clearer, and the constructor argument wins over all of them (verified).
- **Shared settings apply to all seven:** `LLM_TEMPERATURE`, `LLM_TIMEOUT_SECONDS` and the retry policy. The evaluation protocol (same prompt, same temperature) stays valid if any provider is evaluated later.
- **`ANTHROPIC_API_KEY` and Claude Code:** phase 5 (decision C1) showed that Claude Code bills to `ANTHROPIC_API_KEY` if it is in the shell environment. Our code reads it only through `uv run --env-file .env`, which sets it for that process alone. The guide says it in bold: keep it in `.env`, never export it in the shell where Claude Code runs. **Discarded:** a custom name (`AUTOPRICE_ANTHROPIC_API_KEY`) — safer by accident, but every Anthropic doc and tool uses the standard name, and the risk is solved by not exporting it.
- **`Settings.model_id(provider) -> str | None`**: a dictionary `provider → field name` in `config.py`. Today two places pick the model ID with `if provider == "nvidia_nim" else gemini` (`evals/records.py`, `scripts/ask.py`); with seven providers that `if` would be wrong for five of them. It lives in `config.py` because `evals/` cannot import `providers/` (contract) and the mapping is about settings. **Discarded:** a seven-branch `if` repeated in two files (DRY), and putting the mapping in `providers/factory.py` (forbidden for `evals/`).
- `DEFAULT_PROVIDER` and `FALLBACK_PROVIDER` keep their values (`gemini`, `nvidia_nim`). They now accept the new names; the validator "fallback ≠ default" does not change.

### 6. Errors: one rule for `botocore`, nothing new for the others

- **OpenAI, Anthropic, Azure, Vertex:** no change in `providers/errors.py`. Their 429s are `ModelRateLimitError` and their 5xx are `ModelAPIError` (verified for OpenAI and Anthropic; Azure inherits `ChatOpenAI`; Vertex uses the same SDK as Gemini). Tests build these errors by hand to lock it in.
- **Bedrock:** `_http_status(error)` also reads `error.response["ResponseMetadata"]["HTTPStatusCode"]` when `error.response` is a `dict` (the shape of `botocore`'s `ClientError`). So `ThrottlingException` / `ModelNotReadyException` (429) → `rate_limit`, `ServiceUnavailableException` / `InternalServerException` (5xx) → `transient`, and `AccessDeniedException` (403) / `ValidationException` (400) → `fatal`.
- **Why duck typing and not `isinstance(error, botocore.ClientError)`:** `errors.py` imports no SDK today on purpose (its docstring), because `agent/resilience.py` imports it and the agent must not load `botocore` when Bedrock is not used. Checking the shape of a dict keeps that.
- **Accepted limitation:** `botocore`'s `EndpointConnectionError` (DNS or network down) is not an `OSError`, so it stays `fatal`: the agent goes to the fallback without retrying the same provider. Timeouts (`ReadTimeoutError`, `ConnectTimeoutError`) are `OSError` subclasses and are already `transient` (verified). Adding a class-name check for one more case is not worth it today.
- **Discarded: one `classify_error` function per adapter** (each adapter knows its SDK). The agent would then need to know which adapter built each model, which breaks the "agent does not import concrete providers" contract.

### 7. Dependencies: regular dependencies, not optional extras

- **Chosen:** `langchain-openai>=1.8.5`, `langchain-anthropic>=1.7.13`, `langchain-aws>=1.10.0`, `langchain-azure-ai>=1.4.1` in `[project.dependencies]`. No new package for Vertex (decision 3). `uv sync --locked` in CI installs them, and every test always runs.
- **Discarded: optional extras** (`uv sync --extra bedrock`). They would keep the environment ~100 MB smaller, but tests would need `importorskip` or CI would need `--all-extras`, and a local `uv sync` (without extras) would silently skip the adapter tests. The lazy import of the factory already makes sure an unused SDK is never *loaded*. If the Docker image of phase 7 needs to be smaller, that phase can move them to extras with its own decision.
- **Discarded: `respx`, `moto`, `vcrpy` or similar for the wire tests.** `httpx.MockTransport`, `httpx2.MockTransport` and `botocore.stub.Stubber` come with the SDKs themselves (decision 8).

### 8. Tests with mocks at two levels

1. **Adapter tests** (`tests/test_providers.py`), same style as today: the SDK class is replaced by `RecordingChatModel` and the test checks the exact arguments (model, key, temperature, timeout, retries, region/project/endpoint). Plus one test per provider that builds the **real** SDK class with fake values (no network) and checks what matters at runtime: no SDK retries, the timeout, `vertexai=True` and no API key for Vertex, the endpoint for Azure.
2. **Wire-level tests** (`tests/test_providers_wire.py`): the adapter builds the model with `get_chat_model(...)`, but the SDK class in the adapter module is replaced with `functools.partial(<real class>, http_client=<client with a MockTransport>)`, so our arguments and the real SDK are used and only HTTP is fake. For Bedrock, `Stubber(model.client)` replaces the AWS API. Then a real `CopilotAgent` (fake price model, fake retriever, fixture listings, as in `tests/fakes.py`) answers one question:
   - **Tool turn:** the fake server answers first with a provider-native tool call (`tool_calls` for OpenAI/Azure, a `tool_use` block for Anthropic, `toolUse` for Bedrock), then with a final text. The test checks that the first request carries our three tool schemas, that `estimate_price` ran, that the second request carries the tool result in the provider's format, and the final answer.
   - **Rate limit:** the first response is a 429 (`ThrottlingException` for Bedrock), the second a normal answer. The test checks one `rate_limit` attempt, one injected sleep and the answer from the same provider.
   - **Why this level is worth it:** the agent's fakes (`FakeToolCallingModel`) prove the graph, but not that each SDK serializes our tools, tool results and errors the way we expect. These tests catch, offline, the bugs a real call would show (for example, the `ToolMessage` → `tool_result` conversion, or a 429 classified as `fatal`).
   - **Vertex has no wire-level test.** Its HTTP layer is the same SDK as Gemini but with Google Cloud authentication, and I did not find a supported offline hook for it in this verification. It is covered by the adapter tests, the same error classes as Gemini, and the shared `ChatGoogleGenerativeAI` code that Gemini uses live. Declared in the README.
- **"Mocks go on the ports"** (spec): for the agent and the tools, the mocks stay on the ports as today. For an *adapter*, the external thing is the provider's API, so the mock goes at that boundary (HTTP or the AWS client), never inside our logic.

### 9. Configuration guide and `.env.example`

- **`docs/PROVIDERS.md`** (English, like the other `docs/` files): one section per provider (all seven), each with: what account it needs and whether it costs money; the variables (copyable `.env` block); how to get credentials; how to pick a model with tool calling (a link to the provider's official model list and an **example model ID checked in the official docs on the implementation date, marked "not tested live"**); known restrictions (decision 5, question 2: temperature; Bedrock model access per region; Vertex location); and how to try it: `uv run --env-file .env python scripts/ask.py --provider <name>`. A first table says which providers were tested live (NVIDIA NIM, Gemini) and which only with mocks (the other five).
- **`.env.example`:** one block per new provider with the variables **empty** and a one-line comment pointing to `docs/PROVIDERS.md`. **Discarded:** filling in model IDs, as was done for NVIDIA and Gemini. Those were verified live; these cannot be, and an ID in `.env.example` looks like "this works".
- **Discarded: putting the guide in the README.** Seven providers × credentials would bury the README. The README keeps a short table and the link. **Discarded: a Spanish copy** (`CLAUDE.md` language rules: only `README.es.md` and `docs/explicaciones/` are in Spanish). `docs/explicaciones/fase-6.md` explains the guide in Spanish.

### 10. `import-linter` contracts

1. **New, one per SDK**, same style as the existing ones (`forbidden`, every other module as source, `allow_indirect_imports = true`):
   - `langchain_openai` and `openai` only in `providers.openai`;
   - `langchain_anthropic` and `anthropic` only in `providers.anthropic`;
   - `langchain_aws`, `boto3` and `botocore` only in `providers.bedrock`;
   - `langchain_azure_ai` and `azure` only in `providers.azure_foundry`.
2. **Changed:** "`langchain_google_genai` is imported directly only by the Gemini adapter" → "… by the Gemini and Vertex AI adapters" (question 1).
3. **Changed:** the five new modules are added as sources in the existing contracts that list provider modules one by one (`langchain_nvidia_ai_endpoints`, `langchain_google_genai`), and to the forbidden list of "agent does not import … concrete providers".
4. The contracts that list `autoprice_copilot.providers` as a whole package (adapters independence, adapters do not import upper layers, `sklearn`, `datasets`, `chromadb`, `sentence_transformers`, `langgraph`, `yaml`, `mcp`) already cover the new modules.

As in previous phases, during implementation I break each new contract on purpose (for example, `import langchain_openai` in `providers/anthropic.py`, `import botocore` in `agent/resilience.py`) and paste the `lint-imports` output in `04-implementacion.md`.

### 11. Branch, commits and PR

Branch `fase-6-providers`, created from `main` **after PR #9 is merged** (it holds the English spec this plan is based on). Small commits (Conventional Commits), roughly:

1. `build: add OpenAI, Anthropic, Bedrock and Azure AI Foundry SDKs`
2. `feat(config): settings for the five new providers`
3. `feat(providers): OpenAI and Anthropic adapters` / `… Bedrock` / `… Vertex AI` / `… Azure AI Foundry`
4. `fix(providers): classify botocore errors by HTTP status`
5. `refactor: pick the model ID with Settings.model_id`
6. `test(providers): wire-level tests with fake HTTP and botocore stubs`
7. `chore(lint): contracts for the new provider SDKs`
8. `docs: provider configuration guide, README and phase 6 explanation`

One PR to `main`.

### Rules of "Architecture and design principles" that this plan strains

1. **`langchain_google_genai` is confined to two adapters instead of one, and `langchain_google_vertexai` is not used** (decision 3). The spec names that package, but it cannot be installed with the Gemini SDK and its chat class is deprecated. Question 1.
2. **The adapter pattern repeats in seven modules** (decision 1). KISS over a generic adapter layer; the repetition is a few lines per module.
3. **For Bedrock and Vertex, missing credentials appear on the first call, not at startup** (decision 4). It weakens the "fail at startup with a clear message" habit of earlier phases for credentials only; model ID, region and project are still checked at startup. Not reimplementing cloud credential chains is YAGNI and safer.
4. **Adapter tests mock at the HTTP / AWS-client boundary**, not at a project port (decision 8). For an adapter, that boundary is the external system.

## Test plan

Everything runs without internet or keys, with `HF_HUB_OFFLINE=1`, as in CI. Each test that builds a real SDK class first clears the SDK environment variables (`OPENAI_*`, `ANTHROPIC_*`, `AWS_*`, `AZURE_*`, `GOOGLE_*`) with `monkeypatch`, so the shell can never change a result or reach a real account.

**`tests/test_config.py`**

- `test_new_provider_settings_are_read_from_environment` (one parametrized test over the new variables).
- `test_new_provider_keys_are_secret` (`repr(Settings())` does not show them).
- `test_default_provider_accepts_every_provider_name`
- `test_model_id_returns_the_model_of_each_provider` and `test_every_provider_name_has_a_model_id_setting`.

**`tests/test_providers.py`**

- `test_<provider>_builds_<sdk_class>_from_settings` × 5: exact arguments with `RecordingChatModel`.
- `test_missing_setting_names_the_variable_to_set`: the existing parametrized test extended with the required values of the five new providers (key, model ID, region, project, location, endpoint).
- `test_new_sdks_make_a_single_attempt_so_the_agent_counts_every_retry`: real classes, fake values: `max_retries == 0` (OpenAI, Anthropic, Azure), Bedrock client `total_max_attempts == 1`, Vertex `max_retries == 1`.
- `test_vertex_uses_the_vertex_backend_and_ignores_the_gemini_key`: with `GOOGLE_API_KEY` set in the environment, the Vertex model has `vertexai=True`, the configured project and location, and no API key.
- `test_bedrock_and_vertex_build_without_cloud_credentials`: they build; credentials are the SDK's job (decision 4).
- `test_every_provider_name_has_an_adapter_module`
- `test_unknown_provider_is_rejected`: now with a name that does not exist (`"mistral"`).
- `test_requesting_gemini_loads_no_other_provider_sdk`: subprocess; none of `langchain_nvidia_ai_endpoints`, `langchain_openai`, `langchain_anthropic`, `langchain_aws`, `langchain_azure_ai`, `boto3` in `sys.modules`.

**`tests/test_providers_errors.py`** (errors built by hand, as today)

- OpenAI and Anthropic 429 → `rate_limit`; their 5xx → `transient`; their 401 → `fatal` (built with the SDK classes over a fake `httpx`/`httpx2` response).
- `botocore` `ClientError`: `ThrottlingException` 429 → `rate_limit`, `ServiceUnavailableException` 503 → `transient`, `AccessDeniedException` 403 and `ValidationException` 400 → `fatal`.
- `NoCredentialsError`, `DefaultCredentialsError` → `fatal`; `botocore` `ReadTimeoutError` → `transient`.
- `test_response_attribute_that_is_not_a_dict_is_ignored`: an error with an `httpx` response object (OpenAI style) is not misread as `botocore`.

**`tests/test_providers_wire.py`** (decision 8), parametrized over `openai`, `anthropic`, `azure_foundry`, `bedrock`

- `test_agent_turn_with_tool_call_through_real_sdk`
- `test_rate_limit_from_provider_is_retried_by_the_agent`
- `test_requests_go_to_the_configured_endpoint_or_region` (Azure endpoint URL, Bedrock region, no request to any other host).

**`tests/test_evals_records.py`**

- `test_run_config_records_the_model_id_of_any_provider` (for example `openai`). The existing tests for `nvidia_nim` and `gemini` do not change.

**Existing tests:** all keep passing unchanged except the two in `test_providers.py` named above. In particular, the agent, MCP and eval tests do not change, which is the evidence that adding providers did not touch `tools/` or `agent/`.

**Architecture check:** `uv run lint-imports` with the new and changed contracts; each new one broken on purpose and the output pasted in `04-implementacion.md`.

**Live:** none, by spec (constraint 1: mocks only for these five). As a regression check, `uv run --env-file .env python scripts/ask.py --provider gemini` and `--provider nvidia_nim` with one question each, to show the two live providers still work after the dependency changes (risk 3). Output pasted in `04-implementacion.md`.

## Risks and open questions

### Risks

1. **Mock-only means the real APIs can still differ.** A model ID, a region without that model, a parameter a model rejects: none of this can be seen offline. **Mitigation:** the wire tests use the real SDKs, the guide marks every example as "not tested live", and any call failure is classified and falls back to the next provider instead of breaking the turn.
2. **SDKs read environment variables on their own.** Verified: Vertex takes `GOOGLE_API_KEY` unless told not to; OpenAI/Anthropic read `*_BASE_URL`; `boto3` reads `AWS_PROFILE`; Azure reads three endpoint variables. **Mitigation:** the adapters pass every value explicitly (constructor arguments win, verified for Azure), `google_api_key=None` for Vertex with its test, and tests clear the SDK variables.
3. **`python-dateutil` goes down from 4.0.0 to 2.9.0.post0** (required by `botocore`). Nothing in our code imports it; `pandas` accepts `>=2.8.2`. **Mitigation:** the whole test suite, plus the live regression check with Gemini and NVIDIA. If anything breaks, I stop and report it before pinning or replacing a package.
4. **`langchain-azure-ai` brings many packages** (`langchain`, `azure-search-documents`, `azure-storage-blob`, `azure-ai-projects`, some in beta: `azure-ai-contentsafety` 1.1.0b1). Only `langchain_azure_ai.chat_models` is imported, and lazily. Accepted; recorded in `04-implementacion.md`. The lighter alternative is `ChatOpenAI` with `base_url` pointing to Foundry's `/openai/v1` endpoint, which I discard because the spec names `langchain_azure_ai` and it is the official Azure integration.
5. **New SDKs change fast** (`anthropic` 2.x moved to `httpx2`; Azure deprecated its inference class this year). `uv.lock` pins exact versions; the wire tests would detect a behavior change when updating.
6. **Wire tests depend on each provider's JSON format.** If a fake response is wrong, the test would test our fake, not the SDK. **Mitigation:** each fake response is copied from the provider's official API reference (link in a comment), and each test asserts on what the SDK *parsed*, not on our own fake.

### Questions for the coordinator

1. **Vertex AI through `langchain-google-genai` (`vertexai=True`) instead of `langchain-google-vertexai`?** The spec lists `langchain_google_vertexai` among the confined libraries, but it cannot be installed with our Gemini SDK (`google-genai` <2 vs ≥3.3) and `ChatVertexAI` is deprecated. **I recommend yes:** it is LangChain's current path for Vertex, it is the real Vertex AI backend (project, IAM, regional endpoint), and it adds no dependency. The alternative (downgrading the Gemini SDK) changes the provider phase 4 evaluated. If the coordinator says no, I stop: there is no third option that keeps Gemini as evaluated.
2. **New Claude models reject `temperature != 1`** (`langchain-anthropic` raises `ValueError` for `claude-fable-5*`, `claude-sonnet-5-5*`, `claude-mythos-5-2*`), and our shared `LLM_TEMPERATURE` is 0. **I recommend:** keep one shared temperature (the evaluation protocol depends on it), document the restriction in the guide with a model family that accepts it as the example, and add a test that this `ValueError` is classified `fatal` (the agent falls back instead of crashing). **Alternative:** an optional `ANTHROPIC_TEMPERATURE` that overrides `LLM_TEMPERATURE` for Anthropic only (one field and one line), which I see as YAGNI until someone runs Claude live.
3. **Are the wire-level tests (decision 8) in scope?** The spec asks for "tests with mocks"; the adapter-argument tests alone would meet the letter. **I recommend yes:** they are the only offline proof that each SDK really handles our tools and errors, and they cost one test file with no new dependency. Without them, the README row "tested with mocks" would only mean "we checked the constructor arguments".

## Out of scope

- Calling any of the five new providers live, and evaluating them with `run_evals.py` (no free tier; spec constraint 1). `docs/EVALS.md` and the default-provider decision do not change.
- Changing `DEFAULT_PROVIDER`, `FALLBACK_PROVIDER`, the system prompt, the retry policy or the agent.
- Entra ID / `DefaultAzureCredential`, AWS credential fields in `Settings`, OpenAI-compatible `base_url` options, Azure OpenAI (the older `AzureChatOpenAI`), and providers beyond the seven in the spec.
- Optional extras for the SDKs and Docker image size (phase 7, if needed).
- Issue **#6** (`search_similar_listings` "CX-5" ↔ "CX-30 2.5") and issue **#7** (MCP server startup time, planned for phase 7). Both stay open.
- FastAPI, Streamlit, Docker and the final README with diagram and GIF (phase 7).
