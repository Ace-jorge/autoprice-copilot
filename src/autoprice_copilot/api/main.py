"""Composition for uvicorn: ``uvicorn --factory autoprice_copilot.api.main:build_app``.

The only API module that imports ``wiring``. Settings are read when the server starts, and
startup errors (a missing key, dataset, model or index) are not caught: their message
already names what to do.
"""

import logging

from fastapi import FastAPI

from autoprice_copilot.api.app import create_app
from autoprice_copilot.config import Settings
from autoprice_copilot.wiring import build_agent

LOG_FORMAT = "%(levelname)s %(name)s: %(message)s"


def build_app() -> FastAPI:
    """The API over the agent that ``DEFAULT_PROVIDER`` and ``FALLBACK_PROVIDER`` name."""
    # WARNING, as in the MCP server: at INFO the SDKs log every HTTP request they make.
    logging.basicConfig(level=logging.WARNING, format=LOG_FORMAT)
    return create_app(lambda: build_agent(Settings()))
