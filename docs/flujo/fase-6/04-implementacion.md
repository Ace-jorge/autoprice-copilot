# Phase 6 — Implementation report

> Author: developer (Claude Code). Date: 2026-11-26.
> Implements `01-plan.md` with the changes of `03-decision.md` (APPROVED WITH CHANGES). Branch `fase-6-providers`, created from `main` after PR #9 was merged (instruction 1).
> Local paths written as `<path-to-repo>`.

## What I did

| Commit | What |
|---|---|
| `docs: add phase 6 plan, review and decision` | `01`, `02` and `03` of this folder, unchanged |
| `build: add OpenAI, Anthropic, Bedrock and Azure AI Foundry SDKs` | Four dependencies in `pyproject.toml` and `uv.lock`. No package for Vertex AI |
| `feat(config): settings for the five new providers` | `ProviderName` with seven names, twelve new settings, `Settings.model_id`, `.env.example` blocks with empty values, timeout comments fixed |
| `feat(providers): OpenAI, Anthropic, Bedrock, Vertex AI and Azure AI Foundry adapters` | Five adapter modules, five lines in `_ADAPTER_MODULES`, the `gemini.py` docstring (R6) |
| `fix(providers): classify botocore errors by their HTTP status` | `providers/errors.py` reads `response["ResponseMetadata"]["HTTPStatusCode"]` step by step |
| `refactor: pick the model ID with Settings.model_id` | `evals/records.py` and `scripts/ask.py` |
| `test(providers): adapters, real SDK classes and error classification offline` | `tests/fakes.py`, `test_config.py`, `test_providers.py`, `test_providers_errors.py` |
| `test(providers): wire-level agent turns with fake HTTP and botocore stubs` | `tests/test_providers_wire.py` |
| `chore(lint): contracts for the new provider SDKs` | Four new contracts and three changed ones in `pyproject.toml` |
| `docs: …` | `docs/PROVIDERS.md`, both READMEs, this report and `docs/explicaciones/fase-6.md` |

**Not changed**, as the plan and the decision say: `tools/`, `agent/`, `wiring.py`, `mcp_server/`, `providers/nvidia_nim.py`, `.github/workflows/ci.yml`, `docs/EVALS.md`, `docs/PROYECTO.md`, `CLAUDE.md`, `.claude/` and `.agents/`. Apart from its docstring, `providers/gemini.py` does not change either.

### The five adapters

Each one has a `PROVIDER` constant, one constant for the SDK's retries and `build_chat_model(settings)`. All of them pass `LLM_TEMPERATURE` and `LLM_TIMEOUT_SECONDS`.

| Module | SDK class | Required settings (else `ProviderNotConfiguredError` at startup) | Single attempt |
|---|---|---|---|
| `openai.py` | `ChatOpenAI` | `OPENAI_API_KEY`, `OPENAI_MODEL_ID` | `max_retries=0` |
| `anthropic.py` | `ChatAnthropic` | `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL_ID` | `max_retries=0` |
| `bedrock.py` | `ChatBedrockConverse` | `BEDROCK_MODEL_ID`, `AWS_REGION` | `max_retries=0` → botocore `total_max_attempts=1` |
| `vertex.py` | `ChatGoogleGenerativeAI(vertexai=True, google_api_key=None)` | `VERTEX_MODEL_ID`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | `max_retries=1` (google-genai counts attempts) |
| `azure_foundry.py` | `AzureAIOpenAIApiChatModel` | `AZURE_FOUNDRY_ENDPOINT`, `AZURE_FOUNDRY_API_KEY`, `AZURE_FOUNDRY_MODEL_ID` | `max_retries=0` |

### How each instruction of `03-decision.md` was applied

1. **Branch.** PR #9 was not merged on the first run of `/fase-implementa`, so I stopped and said so. On the second run it was merged (`c444b2c`), and `fase-6-providers` was created from that `main`. The flow files are committed on this branch.
2. **`"openai"` as an unknown provider (R1).** The three tests now use `"mistral"`:
   - `tests/test_config.py::test_unknown_provider_is_rejected`
   - `tests/test_config.py::test_unknown_fallback_provider_is_rejected`
   - `tests/test_providers.py::test_unknown_provider_is_rejected`
3. **Timeout for every SDK (R2).**
   - The installed `langchain-aws` 1.10.0 takes `timeout=` and `max_retries=` and merges both into **one** `botocore.config.Config` (`connect_timeout`, `read_timeout`, `retries`; method `_get_effective_config`). So `bedrock.py` passes `timeout=settings.llm_timeout_seconds` and does not import `botocore`.
   - `test_bedrock_client_makes_a_single_attempt_with_the_timeout_in_the_region` checks on the real client: `total_max_attempts == 1`, `connect_timeout == read_timeout == 15.0` and the region.
   - The comments in `config.py` and `.env.example` now say that every SDK gets the timeout except `ChatNVIDIA`.
4. **Safe `botocore` reading (R3a).** `_botocore_status` checks `isinstance` at each step: `response` is a `dict`, `ResponseMetadata` is a `dict`, `HTTPStatusCode` is an `int`. `test_unexpected_response_shapes_never_break_the_classifier` covers six shapes, all `fatal` and none raising:
   - no `ResponseMetadata`;
   - metadata that is not a dict;
   - a status given as text;
   - no status;
   - an `httpx.Response` object (OpenAI style);
   - `None`.
5. **Error cases (R3b, R3c).**
   - With the real `ChatOpenAI` and `ChatAnthropic` classes over a fake `httpx` / `httpx2` transport, the current rules already classify everything correctly: 400/401/404 → `fatal`, 429 → `rate_limit`, 500 and 529 → `transient`, connection and read-timeout errors → `transient`.
   - **No rule was added for R3c.** Anthropic's 529 arrives as `AnthropicOverloadedError`, a `ModelAPIError`, so it is `transient`. The 4xx errors are `ModelInvalidRequestError` / `ModelAuthenticationError` / `ModelNotFoundError`, not `ModelAPIError`, so they are `fatal`.
6. **No network while building real SDK classes (constraint 4).**
   - `tests/fakes.py` has `block_network(monkeypatch)`. It makes `socket.socket.connect`, `socket.socket.connect_ex` and `socket.getaddrinfo` raise `NetworkBlockedError`.
   - It also has `isolate_provider_sdks(monkeypatch, aws_credentials=True)`, which:
     - clears the settings and SDK variables;
     - sets `AWS_EC2_METADATA_DISABLED=true` and `NO_GCE_CHECK=True`;
     - sets dummy static AWS keys (except in `test_bedrock_and_vertex_build_without_cloud_credentials`);
     - points `AWS_CONFIG_FILE` and `AWS_SHARED_CREDENTIALS_FILE` to a file that does not exist;
     - blocks the network.
   - It is used by every real-SDK test in `test_providers.py`, by all of `test_providers_errors.py` (autouse) and by all of `test_providers_wire.py` (autouse).
   - `test_network_guard_refuses_connections_and_dns_lookups` proves that the guard works. Result with the socket blocked: `84 passed` for the three provider test files (see "Test results").
7. **SDK variables cleared (R4).** `SDK_ENV_VARS` in `tests/fakes.py` has every variable in the instruction, plus `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`, `ANTHROPIC_AUTH_TOKEN`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_CONFIG_FILE`, `AWS_SHARED_CREDENTIALS_FILE`, `AZURE_OPENAI_API_VERSION` and `AZURE_OPENAI_DEPLOYMENT_NAME`. `docs/PROVIDERS.md` warns, under Gemini, not to export `GOOGLE_GENAI_USE_VERTEXAI`.
8. **`gemini.py` docstring (R6).** Line 3 now says the module shares `langchain_google_genai` with `vertex.py`. Nothing else changed.
9. **Anthropic temperature (question 2, R5).** Checked in the installed `langchain-anthropic` 1.7.13: `ChatAnthropic(model="claude-sonnet-5-5", temperature=0)` builds without error, and the `ValueError` ("`temperature` is not supported for claude-sonnet-5-5 at non-default values.") is raised **at call time**, when the request payload is built, with **0 HTTP requests**. So:
   - `test_anthropic_temperature_restriction_fails_at_call_time_and_falls_back` builds the real model through `get_chat_model`, calls `invoke_with_fallback` with a fake fallback, and checks the attempts: `[("anthropic", "error", "fatal"), ("gemini", "ok", None)]`.
   - `docs/PROVIDERS.md` describes it that way.
   - The example Claude model is `claude-haiku-5-5`, which is not on the library's restricted list.
   - `wiring.py` was not touched.
10. **`Settings.model_id` (O4).** For an unknown provider it raises `ValueError("Unsupported provider: 'mistral'")`, and `test_model_id_of_an_unknown_provider_is_rejected` covers it.
11. **Wire tests, minimal.** `tests/test_providers_wire.py` has **two** tests, parametrized over `openai`, `anthropic`, `azure_foundry` and `bedrock`, so 8 cases.
    - The endpoint and region checks are assertions inside the tool-turn test, not a third test.
    - Each fake format has a comment with the link to the official API reference.
    - The assertions are on what the SDK parsed (`answer.tool_calls`), on what it sent (tool names in request 1, the tool result for the same call id in request 2) and on the URLs it called.
12. **Lazy-import test (O2).** `test_requesting_gemini_loads_no_other_provider_sdk` checks that none of the ten modules of the instruction is in `sys.modules` after requesting `gemini` in a subprocess.
13. **Configuration guide.** `docs/PROVIDERS.md` covers every point of instruction 13:
    - the first table (live / wire tests / adapter tests only);
    - the exact `AZURE_FOUNDRY_ENDPOINT` shape, taken from the URL the wire test sees: `…/openai/v1` + `/chat/completions`;
    - dated example IDs, marked "not tested live";
    - that no key is needed to run the tests;
    - the warning about `ANTHROPIC_API_KEY` and Claude Code;
    - why Vertex uses `langchain-google-genai`.
14. **`.env.example`.** New blocks with empty values, and the timeout comment fixed.
15. **README.** Both READMEs have a short "LLM providers" section with the same table as `docs/PROVIDERS.md` and two new rows in "Tested live vs. with mocks". For Vertex they say "adapter tests only, no wire test".
16. **Contracts.** See "Architecture check" below.
17. **Dependencies and regression.** See "Dependencies" and "Live regression check" below.
18. **Before the PR.** All four checks are green (below). The agent, MCP and eval tests did not change, except one **new** test added to `test_evals_records.py`. `git diff main --stat` on `src/autoprice_copilot/tools`, `agent`, `wiring.py` and `mcp_server` is empty.

### Example model IDs in `docs/PROVIDERS.md`

Checked on 2026-11-26 in the official pages:

- **OpenAI:** `gpt-6-luna`, the cost-optimized model on developers.openai.com/api/docs/models, with "Functions" among its tools.
- **Anthropic:** `claude-haiku-5-5`, from platform.claude.com's models overview. The page says "All current models support … tool use".
- **Bedrock and Vertex AI:** no example ID. I could not confirm a specific model with tool use in the current documentation, and the Vertex snapshots I found disagreed. The guide says so and gives the commands and pages to find one.

## What changed compared to the plan and why

1. **The network guard is a function in `tests/fakes.py`, not a pytest fixture.** A fixture defined in `fakes.py` would have to be imported into each test module just to be found by name, and ruff flags that import as unused. `isolate_provider_sdks` / `block_network` are plain functions, and each test module wraps them in its own small fixture. The behavior is what instruction 6 asks for.
2. **The guard also blocks DNS (`getaddrinfo`) and the developer's `~/.aws` files.** A DNS lookup is network access too. Reading the developer's own AWS profiles would make the "without credentials" test depend on the machine.
3. **The Anthropic temperature test is in `test_providers.py`, not in the wire file.** Instruction 11 limits the wire file to two tests, and this check needs no fake server: the error happens before any HTTP request.
4. **`test_missing_key_or_model_id_names_the_variable_to_set` was renamed** to `test_missing_setting_names_the_variable_to_set`, because it now also covers region, project, location and endpoint. Its four original cases are unchanged.
5. **The README intro line** ("Work in progress … Today it has …") also mentions the five mock-only providers, so the first paragraph does not contradict the new section.

Nothing else differs from the plan and the decision.

## Dependencies (instruction 17)

| Package | Version |
|---|---|
| `langchain-openai` | 1.8.5 (brings `openai` 3.60.0, `tiktoken` 0.14.0, `jiter` 0.19.0) |
| `langchain-anthropic` | 1.7.13 (brings `anthropic` 2.14.0, `docstring-parser` 0.18.0; `httpx2` 2.16.2 was already in the lock) |
| `langchain-aws` | 1.10.0 (brings `boto3` / `botocore` 1.44.12, `s3transfer` 0.19.3, `jmespath` 1.1.0) |
| `langchain-azure-ai` | 1.4.1 (brings `langchain` 1.5.2, `azure-core` 1.41.0, `azure-identity` 1.27.0, `azure-ai-projects` 2.11.0, `azure-search-documents` 12.1.0, `azure-storage-blob` 12.31.1, `msal` 1.39.0, `msal-extensions` 1.3.1, `isodate` 0.7.2) |

- **One existing version changed:** `python-dateutil` **4.0.0 → 2.9.0.post0**, because `botocore` requires `python-dateutil<3.0.0`. Nothing in `src/` imports it, and `pandas` accepts `>=2.8.2`. The whole test suite passed right after `uv add` (388 passed, before any phase 6 code), and the live check below passed.
- **Beta packages brought by `langchain-azure-ai`:** `azure-ai-contentsafety` 1.1.0b1 and `azure-ai-contentunderstanding` 1.2.0b3. They are never imported: the adapter imports only `langchain_azure_ai.chat_models`, and only when `azure_foundry` is requested.
- **Size:** the new packages take about **115 MB** in `.venv` (`anthropic` 35 MB, `botocore` 27 MB, `azure` 22 MB, `openai` 19 MB). `.venv` went from about 1.4 GB to 1.5 GB; `torch` is still most of it.
- `uv lock --check` passes; CI keeps using `uv sync --locked`.

## Live regression check (instruction 17)

`.env` was not read or shown; it was only passed to `uv run --env-file`. One question per live provider, `HF_HUB_OFFLINE=1`.

```text
> uv run --env-file .env python scripts/ask.py --provider gemini "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
Agent ready in 6.8s
Providers, in order: gemini (gemini-3.5-flash-lite)
- attempt gemini: ok
- attempt gemini: ok
- tool estimate_price({"make": "Toyota", "mileage_km": 80000, "model": "Camry", "fuel_type": null, "transmission": "automatic", "year": 2018})
  -> {"estimated_price":30136.367233582307,"min_price":17806.09763893398,"max_price":50726.10699967892,"currency":"USD",...}
Answer (1.8s, provider=gemini, rounds=1, status=answered):
El Toyota Camry 2018 automático con 80,000 km tiene un precio estimado de **30,136.37 USD**, con un rango justo que va desde los **17,806.10 USD** hasta los **50,726.11 USD**. ...
```

```text
> uv run --env-file .env python scripts/ask.py --provider nvidia_nim "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?"
  -> {"found":true,"sources":[{"document_id":"repuve-consulta","title":"Consulta en el REPUVE",...
Answer (3.2s, provider=nvidia_nim, rounds=1, status=answered):
**Qué revisar en el REPUVE antes de comprar un auto usado** ...
Fuentes:
1. Consulta en el REPUVE (repuve-consulta): "El REPUVE es el Registro Público Vehicular. ..."
...
- source repuve-consulta:0 (score 0.912)
```

Both providers answered with the right tool, Gemini kept the USD currency, and NVIDIA NIM's answer kept the citations added by code. `scripts/ask.py` printed the model ID through the new `Settings.model_id`. The dependency change broke nothing.

## Architecture check (instruction 16)

`uv run lint-imports`: **26 kept, 0 broken** (22 before this phase + 4 new).

Each new contract and the changed Gemini contract were broken on purpose at the same time, with these temporary lines, and then restored:

- `import langchain_openai` in `providers/anthropic.py`;
- `import anthropic` and `import botocore` in `agent/resilience.py`;
- `import azure.core` in `tools/models.py`;
- `import langchain_google_genai` in `providers/bedrock.py`;
- `import langchain_aws` in `providers/vertex.py`.

```text
Contracts: 21 kept, 5 broken.

langchain_google_genai is imported directly only by the Gemini and Vertex AI adapters
autoprice_copilot.providers.bedrock is not allowed to import langchain_google_genai:
-   autoprice_copilot.providers.bedrock -> langchain_google_genai (l.32)

langchain_openai and openai are imported directly only by the OpenAI adapter
autoprice_copilot.providers.anthropic is not allowed to import langchain_openai:
-   autoprice_copilot.providers.anthropic -> langchain_openai (l.34)

langchain_anthropic and anthropic are imported directly only by the Anthropic adapter
autoprice_copilot.agent is not allowed to import anthropic:
-   autoprice_copilot.agent.resilience -> anthropic (l.138)

langchain_aws, boto3 and botocore are imported directly only by the Bedrock adapter
autoprice_copilot.agent is not allowed to import botocore:
-   autoprice_copilot.agent.resilience -> botocore (l.139)
autoprice_copilot.providers.vertex is not allowed to import langchain_aws:
-   autoprice_copilot.providers.vertex -> langchain_aws (l.38)

langchain_azure_ai and azure are imported directly only by the Azure AI Foundry adapter
autoprice_copilot.tools is not allowed to import azure:
-   autoprice_copilot.tools.models -> azure (l.141)
```

After restoring: `Contracts: 26 kept, 0 broken.`

## The new tests can fail (checked by breaking the code)

Each change was temporary and restored afterwards:

| Temporary break | Test that failed |
|---|---|
| `SDK_MAX_RETRIES = 2` in `providers/openai.py` (the SDK retries the 429 by itself) | `test_rate_limit_from_provider_is_retried_by_the_agent[openai]`: `assert [('openai', 'ok', None)] == [('openai', 'error', 'rate_limit'), ('openai', 'ok', None)]` |
| `region_name="eu-west-1"` in `providers/bedrock.py` | `test_agent_turn_with_tool_call_through_real_sdk[bedrock]`: extra item `'https://bedrock-runtime.eu-west-1.amazonaws.com'` |
| `_http_status` without the botocore rule | `test_rate_limit_from_provider_is_retried_by_the_agent[bedrock]`: the answer was "Ahora no puedo conectarme con el modelo de lenguaje…" (the 429 was treated as fatal) |

## How to run it (Windows / PowerShell)

```powershell
cd <path-to-repo>
uv sync
$env:HF_HUB_OFFLINE = "1"
uv run pytest
uv run pytest tests/test_providers.py tests/test_providers_errors.py tests/test_providers_wire.py
uv run ruff check .
uv run ruff format --check .
uv run lint-imports
```

No key is needed for any of the commands above. To try a provider live (only the two free ones were tried), fill in `.env` following `docs/PROVIDERS.md` and run:

```powershell
uv run --env-file .env python scripts/ask.py --provider gemini "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
uv run --env-file .env python scripts/ask.py --provider <openai|anthropic|bedrock|vertex|azure_foundry> "<question>"
```

## Test results

| Check | Result |
|---|---|
| `HF_HUB_OFFLINE=1 uv run pytest` | **475 passed** in 66.0 s (388 before this phase) |
| The three provider test files, network blocked | **84 passed** in 25.3 s |
| `uv run ruff check .` | **All checks passed!** |
| `uv run ruff format --check .` | **88 files already formatted** |
| `uv run lint-imports` | **26 kept, 0 broken** |

Collected test cases by file (`main` → this branch; +87 in total):

- `test_providers.py`: 12 → 37. The five new builders, four real-SDK checks, the Vertex key test, "build without cloud credentials", the network guard, the Anthropic temperature test, adapter parity, and 12 more cases in the missing-setting test.
- `test_providers_errors.py`: 15 → 39.
- `test_providers_wire.py`: 0 → 8.
- `test_config.py`: 20 → 49.
- `test_evals_records.py`: 8 → 9.

## Risks and open questions

- **Nothing was called live for the five new providers**, by spec. The wire tests use the real SDKs, but a model ID, a region or an account permission can still fail on a real call. In that case the agent classifies the error and answers with the fallback.
- **`docs/PROYECTO.md` still names `langchain_google_vertexai`** in the list of confined libraries. The coordinator said the user decides whether to update it; I did not edit it.
- Issues **#6** and **#7** were not touched and stay open.

## Corrections (round 1)

`06-veredicto.md` (round 1) gave **APPROVED WITH CHANGES** with six instructions. Everything was applied in tests and docs; `src/` did not change.

| Instruction | Change |
|---|---|
| 1. R1 | `tests/test_providers_wire.py`: the module-level `SETTINGS = Settings(...)` is now a plain `CONFIGURED: dict[str, Any]` with the same values. `serve()` builds `Settings(**CONFIGURED)`, so it runs after the autouse `isolated_sdks` fixture has cleared the shell. |
| 2. R2 | `tests/test_providers.py`: `test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry` now has `@pytest.mark.usefixtures("isolated_sdks")`. |
| 3. O2 | `test_requesting_gemini_loads_no_other_provider_sdk` passes `env=` to `subprocess.run`: a copy of `os.environ` without the names in `SETTINGS_ENV_VARS` and `SDK_ENV_VARS`. The inline script is unchanged. |
| 4. R3 | `docs/PROVIDERS.md`, "Google Vertex AI": one sentence saying not to export `GOOGLE_GENAI_USE_VERTEXAI` even if Google's documentation suggests it, because the app picks Vertex with `DEFAULT_PROVIDER` / `--provider vertex` and the variable would also send `gemini` calls to the billed Vertex endpoint. |
| 5. Report | This section. |
| 6. Nothing else | O1 was not applied. No other file changed. |

**Real-SDK tests in `tests/test_providers.py` (instruction 2).** Every test that builds a real SDK class (not `RecordingChatModel`) now runs with the guard:

| Test | Guard |
|---|---|
| `test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry` | `isolated_sdks` (added in this round) |
| `test_network_guard_refuses_connections_and_dns_lookups` | `isolated_sdks` |
| `test_openai_and_azure_sdks_make_a_single_attempt_with_the_timeout` | `isolated_sdks` |
| `test_anthropic_sdk_makes_a_single_attempt_with_the_timeout` | `isolated_sdks` |
| `test_bedrock_client_makes_a_single_attempt_with_the_timeout_in_the_region` | `isolated_sdks` |
| `test_vertex_uses_the_vertex_backend_and_ignores_the_gemini_key` | `isolated_sdks` (requested as an argument) |
| `test_bedrock_and_vertex_build_without_cloud_credentials` | `isolate_provider_sdks(monkeypatch, aws_credentials=False)` |
| `test_anthropic_temperature_restriction_fails_at_call_time_and_falls_back` | `isolated_sdks` |

The other tests build no real SDK class. The builder tests, `test_nemotron_reasoning_is_turned_on_by_setting`, `test_gemini_timeout_comes_from_settings` and `test_empty_environment_variables_count_as_missing` use `fake_sdks` (`RecordingChatModel`). `test_missing_setting_names_the_variable_to_set` and `test_unknown_provider_is_rejected` fail in `required_setting` or the factory before any SDK constructor runs. `test_every_provider_name_has_an_adapter_module` builds nothing. `test_requesting_gemini_loads_no_other_provider_sdk` builds Gemini in a child process, which is now isolated by `env=` (instruction 3).

**Output of instruction 1** (Git Bash, the shell variable set only for that command):

```text
$ LLM_TEMPERATURE=99 HF_HUB_OFFLINE=1 uv run pytest tests/test_providers_wire.py
...
============================= 8 passed in 10.81s ==============================
```

**Output of instruction 3** (with `GOOGLE_GENAI_USE_VERTEXAI=true` for that command; the R2 test included):

```text
$ GOOGLE_GENAI_USE_VERTEXAI=true HF_HUB_OFFLINE=1 uv run pytest "tests/test_providers.py::test_requesting_gemini_loads_no_other_provider_sdk" "tests/test_providers.py::test_gemini_sdk_makes_a_single_attempt_so_the_agent_counts_every_retry"
...
============================= 2 passed in 10.91s ==============================
```

The same checks in PowerShell:

```powershell
cd <path-to-repo>
$env:HF_HUB_OFFLINE = "1"
$env:LLM_TEMPERATURE = "99"; uv run pytest tests/test_providers_wire.py; Remove-Item Env:LLM_TEMPERATURE
$env:GOOGLE_GENAI_USE_VERTEXAI = "true"; uv run pytest "tests/test_providers.py::test_requesting_gemini_loads_no_other_provider_sdk"; Remove-Item Env:GOOGLE_GENAI_USE_VERTEXAI
```

**Results after the corrections:**

| Check | Result |
|---|---|
| `HF_HUB_OFFLINE=1 uv run pytest` | **475 passed** in 49.07 s |
| `uv run ruff check .` | **All checks passed!** |
| `uv run ruff format --check .` | **88 files already formatted** |
| `uv run lint-imports` | **26 kept, 0 broken** |
