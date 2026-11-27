"""Tests for the ``search_docs`` tool logic, with fake retrievers."""

from fakes import FailingRetriever, FakeRetriever, retrieved_chunk

from autoprice_copilot.tools.docs import NOT_FOUND_NOTE, search_docs
from autoprice_copilot.tools.models import SearchDocsInput, SearchDocsResult, ToolError

MIN_SCORE = 0.8


def test_search_docs_returns_only_chunks_at_or_above_min_score() -> None:
    above = retrieved_chunk(0.9, chunk_index=1)
    at_threshold = retrieved_chunk(MIN_SCORE, chunk_index=2)
    below = retrieved_chunk(0.79, chunk_index=3)
    retriever = FakeRetriever([above, at_threshold, below])

    result = search_docs(retriever, SearchDocsInput(query="REPUVE"), MIN_SCORE)

    assert isinstance(result, SearchDocsResult)
    assert result.found is True
    assert result.sources == [above, at_threshold]
    assert result.note is None


def test_search_docs_says_not_found_when_no_chunk_passes_threshold() -> None:
    retriever = FakeRetriever([retrieved_chunk(0.5), retrieved_chunk(0.79)])

    result = search_docs(retriever, SearchDocsInput(query="Countach"), MIN_SCORE)

    assert isinstance(result, SearchDocsResult)
    assert result.found is False
    assert result.sources == []
    assert result.note == NOT_FOUND_NOTE


def test_search_docs_says_not_found_when_retriever_returns_nothing() -> None:
    result = search_docs(FakeRetriever([]), SearchDocsInput(query="algo"), MIN_SCORE)

    assert isinstance(result, SearchDocsResult)
    assert result.found is False


def test_unavailable_index_becomes_structured_error() -> None:
    result = search_docs(FailingRetriever(), SearchDocsInput(query="REPUVE"), MIN_SCORE)

    assert isinstance(result, ToolError)
    assert result.error_code == "docs_unavailable"
    assert "Rebuild" in result.message


def test_query_reaches_the_retriever_unchanged() -> None:
    retriever = FakeRetriever([])

    search_docs(retriever, SearchDocsInput(query="¿Qué reviso en el REPUVE?"), MIN_SCORE)

    assert retriever.queries == ["¿Qué reviso en el REPUVE?"]
