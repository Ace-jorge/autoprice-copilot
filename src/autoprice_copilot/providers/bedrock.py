"""Amazon Bedrock adapter (Converse API, mock-only in this project: see docs/PROVIDERS.md).

The only module that imports ``langchain_aws``. Credentials are not settings of ours: boto3
finds them in the standard AWS chain (``AWS_PROFILE``, access keys, SSO, an IAM role or
``AWS_BEARER_TOKEN_BEDROCK``), so missing credentials show up on the first call.
"""

from langchain_aws import ChatBedrockConverse

from autoprice_copilot.config import Settings
from autoprice_copilot.providers.factory import required_setting

PROVIDER = "bedrock"
# The agent retries and counts every throttling error itself (agent/resilience.py).
# langchain-aws turns 0 retries into botocore's retries={"total_max_attempts": 1}.
SDK_MAX_RETRIES = 0


def build_chat_model(settings: Settings) -> ChatBedrockConverse:
    """Build ``ChatBedrockConverse`` with the model, region, temperature and timeout."""
    model_id = required_setting(settings.bedrock_model_id, "BEDROCK_MODEL_ID", PROVIDER)
    region = required_setting(settings.aws_region, "AWS_REGION", PROVIDER)
    # langchain-aws puts the timeout (connect and read) and the retries in one botocore Config.
    return ChatBedrockConverse(
        model=model_id,
        region_name=region,
        temperature=settings.llm_temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=SDK_MAX_RETRIES,
    )
