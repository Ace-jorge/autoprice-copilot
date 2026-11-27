"""A test-only MCP server over stdio: the real ``create_server`` with test doubles.

``tests/test_mcp_stdio.py`` launches it as a subprocess. It is not a test module (no
``test_`` prefix); running it as a script puts ``tests/`` on ``sys.path`` for ``fakes``.
"""

from fakes import FakePriceModel, retrieved_chunk

from autoprice_copilot.mcp_server.server import create_server
from autoprice_copilot.rag.base import RetrievedChunk
from autoprice_copilot.tools.toolbox import Toolbox

ACCENTED_SECTION = "Qué revisar: número de serie, años y señales de robo"


class EchoRetriever:
    """Returns one fragment whose text is the query it received, to check it arrived intact."""

    def search(self, query: str) -> list[RetrievedChunk]:
        return [retrieved_chunk(0.9, section=ACCENTED_SECTION, text=query)]


def main() -> None:
    toolbox = Toolbox(
        price_model=FakePriceModel(),
        listings=[],
        similar_listings_limit=3,
        similar_listings_year_window=2,
        retriever=EchoRetriever(),
        docs_min_score=0.8,
    )
    create_server(toolbox).run("stdio")


if __name__ == "__main__":
    main()
