"""The ``search_docs`` tool. Depends only on the ``Retriever`` port.

The "I don't know" policy lives here, not in the retriever: fragments below
``min_score`` are dropped, and if none is left the LLM is told to say so.
"""

from autoprice_copilot.rag.base import Retriever, RetrieverNotAvailableError
from autoprice_copilot.tools.models import SearchDocsInput, SearchDocsResult, ToolError

NOT_FOUND_NOTE = (
    "No relevant documents were found. Tell the user you have no information about this "
    "in your documents. Do not answer from your own knowledge and do not invent specifications."
)


def search_docs(
    retriever: Retriever, request: SearchDocsInput, min_score: float
) -> SearchDocsResult | ToolError:
    """Fragments with ``score >= min_score``, or ``found=False`` when none qualifies."""
    try:
        chunks = retriever.search(request.query)
    except RetrieverNotAvailableError as error:
        return ToolError(error_code="docs_unavailable", message=str(error))
    relevant = [chunk for chunk in chunks if chunk.score >= min_score]
    if not relevant:
        return SearchDocsResult(found=False, sources=[], note=NOT_FOUND_NOTE)
    return SearchDocsResult(found=True, sources=relevant)
