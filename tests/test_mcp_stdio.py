"""End-to-end over stdio: the server runs as a subprocess, as a real MCP client launches it.

Checks the transport on Windows and Linux (CI), that nothing but the protocol reaches
stdout, and that accents travel intact whatever the console encoding is.
"""

import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters
from mcp_stdio_server import ACCENTED_SECTION

from autoprice_copilot.tools.models import SEARCH_DOCS_TOOL_NAME

pytestmark = pytest.mark.anyio

TESTS_DIR = Path(__file__).parent
ACCENTED_QUERY = "¿Qué reviso en el REPUVE?"


async def test_server_answers_over_stdio_subprocess() -> None:
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(TESTS_DIR / "mcp_stdio_server.py")],
        cwd=TESTS_DIR.parent,
        # Merged over the SDK's short list of safe variables: no keys reach the server.
        env={"HF_HUB_OFFLINE": "1"},
    )

    async with Client(server) as client:
        tools = await client.list_tools()
        result = await client.call_tool(SEARCH_DOCS_TOOL_NAME, {"query": ACCENTED_QUERY})

    assert SEARCH_DOCS_TOOL_NAME in {tool.name for tool in tools.tools}
    assert result.is_error is False
    assert result.structured_content is not None
    source = result.structured_content["sources"][0]
    assert source["text"] == ACCENTED_QUERY  # client -> server
    assert source["section"] == ACCENTED_SECTION  # server -> client
    assert ACCENTED_SECTION in result.content[0].text
