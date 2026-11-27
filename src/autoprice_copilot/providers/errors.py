"""What kind of failure a provider call had: worth retrying, or time to use the fallback.

The knowledge of how each SDK reports errors stays in ``providers/``, but this module
imports no SDK: Gemini raises the typed errors of ``langchain_core.exceptions``, and
``ChatNVIDIA`` raises a bare ``Exception`` whose message starts with ``"[<status>] "``
(see ``_common.py`` in ``langchain-nvidia-ai-endpoints``), or a ``requests`` error (an
``OSError``) when the connection drops.
"""

import re
from typing import Literal

from langchain_core.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)

ProviderErrorKind = Literal["rate_limit", "transient", "fatal"]

RATE_LIMIT_STATUS = 429
SERVER_ERROR_STATUSES = range(500, 600)
_STATUS_PREFIX = re.compile(r"^\s*\[(\d{3})\]")
_TRANSIENT_ERROR_TYPES = (ModelAPIError, ModelConnectionError, ModelTimeoutError, OSError)


def classify_provider_error(error: BaseException) -> ProviderErrorKind:
    """``rate_limit`` and ``transient`` are retried; ``fatal`` goes straight to the fallback.

    Anything not recognized (a bad key, an unknown model, a bug) is ``fatal``: retrying
    would only repeat it.
    """
    if isinstance(error, ModelRateLimitError):
        return "rate_limit"
    status = _http_status(error)
    if status == RATE_LIMIT_STATUS:
        return "rate_limit"
    if status in SERVER_ERROR_STATUSES:
        return "transient"
    # ModelAPIError covers Gemini's 5xx (GoogleAPIError); TimeoutError is an OSError.
    if isinstance(error, _TRANSIENT_ERROR_TYPES):
        return "transient"
    return "fatal"


def _http_status(error: BaseException) -> int | None:
    """The status ``ChatNVIDIA`` puts at the start of its error messages, if any."""
    match = _STATUS_PREFIX.match(str(error))
    return int(match.group(1)) if match else None
