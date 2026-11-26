"""Check the real MCP server over stdio, the way an MCP client launches it, without any LLM.

Usage: uv run python scripts/check_mcp_server.py
(after scripts/download_data.py, scripts/train_price_model.py and scripts/build_index.py)

It starts ``python -m autoprice_copilot.mcp_server`` from the repository root with the real
listings, price model and document index, lists the tools and calls each one with a fixed
example: a price, a comparison, a covered document question, an uncovered one and an
invalid call. It needs no keys: the subprocess gets only the SDK's short list of safe
variables plus HF_HUB_OFFLINE=1 (the embedding model must already be in the local cache).
"""

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anyio
from mcp import Client, StdioServerParameters
from mcp.types import CallToolResult

from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_TOOL_NAME,
    SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER_ENV = {"HF_HUB_OFFLINE": "1"}
OUTPUT_PREVIEW_CHARS = 600


@dataclass(frozen=True)
class ExampleCall:
    tool: str
    arguments: dict[str, Any]
    expectation: str


EXAMPLE_CALLS = (
    ExampleCall(
        ESTIMATE_PRICE_TOOL_NAME,
        {
            "make": "Toyota",
            "model": "Camry",
            "year": 2018,
            "mileage_km": 80_000,
            "transmission": "automatic",
        },
        "an estimate in USD with the US-proxy data_note",
    ),
    ExampleCall(
        SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
        {"make": "Honda", "model": "Civic", "year": 2019, "transmission": "manual"},
        "listings and their median price",
    ),
    ExampleCall(
        SEARCH_DOCS_TOOL_NAME,
        {"query": "¿Qué debo revisar en el REPUVE antes de comprar un auto usado?"},
        "found=true with sources to cite",
    ),
    ExampleCall(
        SEARCH_DOCS_TOOL_NAME,
        {"query": "¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?"},
        "found=false with the not-found note",
    ),
    ExampleCall(
        SEARCH_SIMILAR_LISTINGS_TOOL_NAME,
        {"make": " ", "model": "Civic", "year": 2019},
        "isError with error_code invalid_input",
    ),
)


async def check_server() -> None:
    """Start the server, list its tools and run every example call, with timings."""
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "autoprice_copilot.mcp_server"],
        cwd=REPO_ROOT,
        env=SERVER_ENV,
    )
    started = time.perf_counter()
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
        print(f"Server ready and tools listed in {time.perf_counter() - started:.1f}s")
        for tool in tools:
            read_only = tool.annotations is not None and tool.annotations.read_only_hint
            print(f"- {tool.name} (read-only: {read_only})")
        for number, example in enumerate(EXAMPLE_CALLS, start=1):
            call_started = time.perf_counter()
            result = await client.call_tool(example.tool, example.arguments)
            _print_call(number, example, result, time.perf_counter() - call_started)


def _print_call(number: int, example: ExampleCall, result: CallToolResult, elapsed: float) -> None:
    arguments = json.dumps(example.arguments, ensure_ascii=False)
    text = "".join(block.text for block in result.content if block.type == "text")
    print(f"\n## {number}. {example.tool}({arguments})")
    print(f"Expected: {example.expectation}")
    print(f"isError={result.is_error}, {elapsed:.2f}s")
    print(text[:OUTPUT_PREVIEW_CHARS])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252.
    anyio.run(check_server)


if __name__ == "__main__":
    main()
