"""The HTTP entry layer: a FastAPI app that serves the agent at ``POST /chat``.

Run it with ``uvicorn --factory autoprice_copilot.api.main:build_app``. The agent is built
once at startup; each request is one turn of the session named by its ``session_id``.
"""
