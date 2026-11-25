"""The project's tools: one implementation each, shared by every entry point.

``pricing`` and ``listings`` hold the logic and do not depend on LangChain, so the MCP
server can reuse them later. ``langchain_tools`` wraps them for function calling.
"""
