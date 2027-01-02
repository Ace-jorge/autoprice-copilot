# LLM providers: configuration guide

AutoPrice Copilot can use seven LLM providers through the same function, `get_chat_model(provider, settings)` (`src/autoprice_copilot/providers/`). The provider is a setting, so changing it needs no code change:

- `DEFAULT_PROVIDER` answers first, and `FALLBACK_PROVIDER` takes over if it fails (or `none`).
- `scripts/ask.py --provider <name>` uses only that provider, without fallback.

**No key is needed to run the tests.** `uv run pytest` builds every adapter offline, with fake values and the network blocked.

## What was tested, and how

| Provider (`<name>`) | How it was tested |
|---|---|
| NVIDIA NIM (`nvidia_nim`) | **Live** (free endpoint), plus offline tests |
| Google Gemini (`gemini`) | **Live** (free tier), plus offline tests |
| OpenAI (`openai`) | **Mocks with wire tests**: the real SDK against a fake HTTP server, through a full agent turn. Plus one **manual live check** by the project owner, only with `gpt-6-luna` (see [OpenAI](#openai-openai--mocks-plus-a-manual-live-check)) |
| Anthropic Claude (`anthropic`) | **Mocks with wire tests**. Never called live |
| Amazon Bedrock (`bedrock`) | **Mocks with wire tests** (botocore's `Stubber` instead of AWS). Never called live |
| Azure AI Foundry (`azure_foundry`) | **Mocks with wire tests**. Never called live |
| Google Vertex AI (`vertex`) | **Mocks, adapter tests only, no wire test.** Never called live |

What the offline tests prove for the five paid providers:

- **The adapter builds the SDK class with our settings.** That covers the model, key, region, project or endpoint, the temperature (and OpenAI's reasoning effort) and the timeout, and that the SDK makes a single attempt so the agent's own retries count every rate limit.
- **The SDK's errors are classified correctly.** A 429 is retried, a 5xx or a timeout is retried, and a 4xx or missing credentials go to the fallback.
- **The wire tests (all but Vertex) run one agent turn through the real SDK.** The SDK sends our three tool schemas, parses the provider's own tool-call format, sends the tool result back in that format, and reports a 429 that the agent retries.

What they cannot prove: that a given model ID exists, is enabled for your account or region, or accepts every parameter. Apart from the manual OpenAI check, none of these providers was run against a real account, because none of the five has a free tier without a payment method.

Vertex AI has no wire test because its HTTP layer is the same SDK as Gemini (which is tested live) behind Google Cloud authentication, and the SDK has no supported offline hook for it.

## Before you start

1. Copy `.env.example` to `.env` (UTF-8 **without BOM**). `.env` is in `.gitignore`; never commit it.
2. Run everything with `uv run --env-file .env ...`. The variables then exist only for that process.
3. Try a provider alone first:

   ```powershell
   uv run --env-file .env python scripts/ask.py --provider <name> "¿Cuánto vale un Toyota Camry 2018 automático con 80,000 km?"
   ```

4. Only then set it as `DEFAULT_PROVIDER` or `FALLBACK_PROVIDER`. `FALLBACK_PROVIDER` must be different from `DEFAULT_PROVIDER`.

Settings shared by every provider: `LLM_TEMPERATURE` (0 by default, the evaluation protocol), `LLM_TIMEOUT_SECONDS` (every SDK except `ChatNVIDIA`, which has no timeout), and `LLM_MAX_ATTEMPTS` / `LLM_RETRY_INITIAL_SECONDS` / `LLM_RETRY_MAX_SECONDS` (the agent's retries).

**Example model IDs.** The model IDs below were checked in each provider's official documentation on **2026-11-26** and were **not tested live**, except `gpt-6-luna`. Model lists change every few months, so check the linked page first. Where no ID could be confirmed, none is given.

## NVIDIA NIM (`nvidia_nim`) — live

```dotenv
NVIDIA_API_KEY=
NVIDIA_MODEL_ID=nvidia/nemotron-3.5-lightning-30b-a3b
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_ENABLE_THINKING=false
```

- Account: [build.nvidia.com](https://build.nvidia.com), free, no payment method. Pick a model with a "Free Endpoint" and tool calling.
- SDK: `ChatNVIDIA` (`langchain-nvidia-ai-endpoints`).
- As a fallback, it gets a history with tool calls made by another provider, and the SDK does not send those. The adapter converts them in a copy of the history (`StandardToolCallsChatNVIDIA`), and does the same with NVIDIA's own calls when they are malformed, because the API rejects them. Only `invoke` is covered, not streaming or async calls.

## Google Gemini (`gemini`) — live

```dotenv
GOOGLE_API_KEY=
GEMINI_MODEL_ID=gemini-3.5-flash-lite
```

- Account: [Google AI Studio](https://aistudio.google.com), in a Google project **without billing**, so a mistake cannot cost money. On the free tier Google may use prompts to improve its products.
- SDK: `ChatGoogleGenerativeAI` (`langchain-google-genai`) on the Gemini Developer API.
- **Do not export `GOOGLE_GENAI_USE_VERTEXAI`.** If it is `true` in the environment, the Google SDK sends Gemini calls to Vertex AI (a billed endpoint). This app picks the backend with `DEFAULT_PROVIDER` / `--provider` (`gemini` or `vertex`), never with that variable.

## OpenAI (`openai`) — mocks, plus a manual live check

```dotenv
OPENAI_API_KEY=
OPENAI_MODEL_ID=
OPENAI_REASONING_EFFORT=
```

- Account: [platform.openai.com](https://platform.openai.com). Paid (prepaid credits); there is no free API tier.
- Model: any model with function calling from [the models page](https://developers.openai.com/api/docs/models). Example: `gpt-6-luna`, the page's cost-optimized model, which lists "Functions" among its tools (checked 2026-11-26). **Use it with `OPENAI_REASONING_EFFORT=none`.**
- SDK: `ChatOpenAI` (`langchain-openai`). The SDK picks the API: the Responses API for `gpt-6*` models when the request has tools, which is always the case in the agent, and Chat Completions for most other models.
- **Temperature restriction.** OpenAI does not accept `temperature` while a model reasons ([deployment checklist](https://developers.openai.com/api/docs/guides/deployment-checklist), read 2026-12-31), so `OPENAI_REASONING_EFFORT` decides whether `LLM_TEMPERATURE` is sent:

  | `OPENAI_REASONING_EFFORT` | Effort sent | `LLM_TEMPERATURE` sent |
  |---|---|---|
  | `none` | `none`: the model does not reason | Yes |
  | `minimal`, `low`, `medium`, `high`, `xhigh`, `max` | That value | No |
  | Empty (default), `gpt-6*` model | Nothing: the model uses its own default | No |
  | Empty (default), any other model | Nothing | Yes, but `langchain-openai` drops it for `gpt-5*` models |

  - **Empty with `gpt-6-luna` works, but it reasons** (`medium` is its default): slower, with billed reasoning tokens, and `LLM_TEMPERATURE` has no effect.
  - **`none` is not the default because some models reject it with a 400**, for example GPT-6 Astra. Check the values your model accepts in the [reasoning guide](https://developers.openai.com/api/docs/guides/reasoning#reasoning-effort) (read 2026-12-31) and on its model page.
  - If a model that is not `gpt-6*` rejects `temperature`, set an effort it supports: the temperature is then not sent.
  - A value the model does not accept is a 400, which the agent treats as fatal and answers with the fallback. A value outside the table stops the app at startup.
  - Known limitation: [Microsoft's page about these models on Azure](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/reasoning) (read 2026-12-31) says that `gpt-5.6-terra` and `gpt-5.6-luna` reject tools on Chat Completions with an effort other than `none`. The SDK uses Chat Completions for those names, so leave the variable empty with them. Not checked against OpenAI's own API.
- **What ran live.** One combination, called by hand by the project owner on 2026-12-31 (UTC): `gpt-6-luna`, effort `none`, temperature 0. It used a temporary change equivalent to the current code, not the merged code. Every other model and effort, and the empty default, rest only on OpenAI's documentation and the offline tests.

## Anthropic Claude (`anthropic`) — mocks only

```dotenv
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL_ID=
```

- Account: [platform.claude.com](https://platform.claude.com). Paid API; there is no free API tier.
- **Keep `ANTHROPIC_API_KEY` in `.env` only. Never export it in the shell where Claude Code runs:** Claude Code uses that variable if it finds it, and bills that key instead of your subscription. `uv run --env-file .env` sets it only for the app's process.
- Model: see [the models overview](https://platform.claude.com/docs/en/about-claude/models/overview). Every current model supports tool use. Example: `claude-haiku-5-5` (checked 2026-11-26, not tested live).
- SDK: `ChatAnthropic` (`langchain-anthropic`), Messages API.
- **Temperature restriction.** `langchain-anthropic` rejects any temperature other than 1 for `claude-fable-5*`, `claude-sonnet-5-5*` and `claude-mythos-5-2*`, and our `LLM_TEMPERATURE` is 0.
  - The error (`ValueError`) happens when the model is **called**, not when the app starts. The agent treats it as fatal and answers with the fallback; a test locks this behavior.
  - With one of those models and no fallback, every turn fails, so use a model outside that list, such as the example above. The library does not reject temperature 0 for that model; the API itself was not tested.

## Amazon Bedrock (`bedrock`) — mocks only

```dotenv
BEDROCK_MODEL_ID=
AWS_REGION=
```

- Account: an AWS account with Bedrock model access enabled for that model **in that region** (Bedrock console, "Model access"). Paid.
- **Credentials are not in these settings.** boto3 finds them in the standard AWS chain: `AWS_PROFILE` (recommended, after `aws configure sso` or `aws configure`), `AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY`, an IAM role, or a Bedrock API key in `AWS_BEARER_TOKEN_BEDROCK`. Prefer short-lived credentials (SSO) to long-lived keys in `.env`.
- Missing credentials are detected on the **first call** (`NoCredentialsError`), not at startup: the agent treats it as fatal and answers with the fallback. A missing `BEDROCK_MODEL_ID` or `AWS_REGION` stops the app at startup.
- Model: one that supports the Converse API **and** tool use, from the table in [Supported models and model features](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-supported-models-features.html). Many models need an inference profile ID (for example, with a `us.` or `global.` prefix) instead of the base model ID; see [inference profiles](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-profiles-support.html). No example ID is given: none could be confirmed for tool use on 2026-11-26. List what your account can use with `aws bedrock list-foundation-models` and `aws bedrock list-inference-profiles`.
- SDK: `ChatBedrockConverse` (`langchain-aws`). `LLM_TIMEOUT_SECONDS` becomes botocore's connect and read timeouts, and retries are set to a single attempt.
- Known limitation: a "cannot reach the endpoint" error (`EndpointConnectionError`, wrong region or no network) is not retried; the agent goes to the fallback.

## Google Vertex AI (`vertex`) — mocks only, no wire test

```dotenv
VERTEX_MODEL_ID=
GOOGLE_CLOUD_PROJECT=
GOOGLE_CLOUD_LOCATION=
```

- Account: a Google Cloud project with billing and the Vertex AI API enabled. Paid.
- **Credentials are not in these settings.** They come from Application Default Credentials: `gcloud auth application-default login` on your machine, or `GOOGLE_APPLICATION_CREDENTIALS` pointing to a service-account file outside the repo. Missing credentials are detected on the **first call** (`DefaultCredentialsError`) and the agent answers with the fallback.
- **Do not export `GOOGLE_GENAI_USE_VERTEXAI`, even if Google's documentation suggests it.** The app picks Vertex with `DEFAULT_PROVIDER` / `--provider vertex`, and that variable would also send `gemini` calls to the billed Vertex endpoint.
- **The Gemini key is never sent to Vertex.** The adapter passes `google_api_key=None` explicitly, because the SDK would otherwise take `GOOGLE_API_KEY` from the environment.
- Location: `global` works for almost all Gemini models on Vertex AI and reduces 429 errors; a regional location (for example `us-central1`) is needed only for data residency. A model that is not available in the location gives a 404. See [model endpoint locations](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/locations).
- Model: a Gemini model from that locations page. No example ID is given: the documentation snapshots available on 2026-11-26 disagreed on the current list.
- **Why `langchain-google-genai` and not `langchain-google-vertexai`.** The adapter uses `ChatGoogleGenerativeAI(vertexai=True, project, location)`, the same class as Gemini on its Vertex AI backend (project, IAM, regional endpoint). LangChain's `ChatVertexAI` is deprecated since `langchain-google-vertexai` 3.2.0. That package also cannot be installed next to our Gemini SDK: it needs `google-genai<2`, and `langchain-google-genai` 4.x needs `google-genai>=3.3`.

## Azure AI Foundry (`azure_foundry`) — mocks only

```dotenv
AZURE_FOUNDRY_ENDPOINT=https://<your-resource>.services.ai.azure.com/openai/v1
AZURE_FOUNDRY_API_KEY=
AZURE_FOUNDRY_MODEL_ID=<your-deployment-name>
```

- Account: an Azure subscription with a Foundry resource and a **deployed** model that supports tool calling. Paid.
- **`AZURE_FOUNDRY_ENDPOINT` includes `/openai/v1`.** The SDK appends only `/chat/completions`: with the value above, the wire test sees requests to `https://<your-resource>.services.ai.azure.com/openai/v1/chat/completions`. Microsoft also accepts the `https://<your-resource>.openai.azure.com/openai/v1` form. The v1 API takes no `api-version`.
- `AZURE_FOUNDRY_MODEL_ID` is the **deployment name** you chose in Foundry, not the model's catalog name.
- SDK: `AzureAIOpenAIApiChatModel` (`langchain-azure-ai`), a `ChatOpenAI` subclass for Foundry's OpenAI-compatible v1 API. The older `AzureAIChatCompletionsModel` (Azure AI Inference) is deprecated.
- The adapter passes the endpoint and key explicitly, and those win over the `AZURE_AI_PROJECT_ENDPOINT`, `AZURE_AI_OPENAI_ENDPOINT` and `AZURE_OPENAI_*` variables the SDK would otherwise read.
- For production, Entra ID (`DefaultAzureCredential`) with a project endpoint is safer than an API key. It is not implemented here.
