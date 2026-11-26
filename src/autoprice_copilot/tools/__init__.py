"""The project's tools: one implementation each, shared by every entry point.

``pricing``, ``listings`` and ``docs`` hold the logic and do not depend on LangChain.
``Toolbox`` gathers their dependencies once; ``langchain_tools`` wraps it for function
calling and ``mcp_server`` exposes it over MCP.
"""
