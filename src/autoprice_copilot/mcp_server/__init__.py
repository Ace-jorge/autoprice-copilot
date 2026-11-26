"""An MCP server that exposes the project's tools to any MCP client (Claude Code, an IDE...).

It speaks stdio: the client launches ``python -m autoprice_copilot.mcp_server`` as a
subprocess. It needs no LLM keys, because the client brings its own LLM.
"""
