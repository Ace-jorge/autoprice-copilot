"""Tests for the citations the agent appends to document answers."""

from fakes import retrieved_chunk

from autoprice_copilot.agent.citations import (
    ELLIPSIS,
    SOURCE_FRAGMENT_PREVIEW_CHARS,
    SOURCES_HEADING,
    append_sources,
    collect_sources,
)
from autoprice_copilot.agent.copilot import ToolCallRecord
from autoprice_copilot.tools.models import (
    ESTIMATE_PRICE_TOOL_NAME,
    SEARCH_DOCS_TOOL_NAME,
    SearchDocsResult,
    ToolError,
)


def _docs_record(result: SearchDocsResult | ToolError) -> ToolCallRecord:
    return ToolCallRecord(
        name=SEARCH_DOCS_TOOL_NAME, arguments={"query": "q"}, output=result.model_dump_json()
    )


def test_found_sources_are_listed_with_title_document_section_and_fragment() -> None:
    source = retrieved_chunk(0.9)
    records = [_docs_record(SearchDocsResult(found=True, sources=[source]))]

    answer = append_sources("Revisa el reporte de robo.", collect_sources(records))

    assert answer == (
        "Revisa el reporte de robo.\n\n"
        f"{SOURCES_HEADING}\n"
        '1. Consulta en el REPUVE (repuve-consulta), sección "Qué revisar": '
        '"Que el auto no tenga reporte de robo."'
    )


def test_same_fragment_from_two_calls_is_cited_once_in_order_of_appearance() -> None:
    first = retrieved_chunk(0.9, chunk_index=1)
    second = retrieved_chunk(0.85, document_id="llantas", chunk_index=0)
    records = [
        _docs_record(SearchDocsResult(found=True, sources=[first, second])),
        _docs_record(SearchDocsResult(found=True, sources=[retrieved_chunk(0.95, chunk_index=1)])),
    ]

    sources = collect_sources(records)

    assert [(source.document_id, source.chunk_index) for source in sources] == [
        ("repuve-consulta", 1),
        ("llantas", 0),
    ]


def test_two_fragments_of_the_same_section_are_both_cited() -> None:
    records = [
        _docs_record(
            SearchDocsResult(
                found=True,
                sources=[retrieved_chunk(0.9, chunk_index=1), retrieved_chunk(0.9, chunk_index=2)],
            )
        )
    ]

    assert len(collect_sources(records)) == 2


def test_not_found_error_and_other_tools_add_no_sources() -> None:
    records = [
        _docs_record(SearchDocsResult(found=False, sources=[], note="nada")),
        _docs_record(ToolError(error_code="docs_unavailable", message="no index")),
        ToolCallRecord(name=ESTIMATE_PRICE_TOOL_NAME, arguments={}, output='{"found": true}'),
    ]

    sources = collect_sources(records)

    assert sources == []
    assert append_sources("No tengo información.", sources) == "No tengo información."


def test_empty_section_is_omitted_from_the_citation() -> None:
    source = retrieved_chunk(0.9, section="")

    answer = append_sources("Respuesta.", [source])

    assert "sección" not in answer
    assert '1. Consulta en el REPUVE (repuve-consulta): "' in answer


def test_fragment_preview_is_one_line_and_cut_to_a_readable_length() -> None:
    text = "- Primer punto.\n- Segundo punto.\n\n" + "palabra " * 100
    source = retrieved_chunk(0.9, text=text)

    citation = append_sources("Respuesta.", [source]).splitlines()[-1]

    assert '"- Primer punto. - Segundo punto. palabra' in citation
    assert citation.endswith(f'{ELLIPSIS}"')
    fragment = citation.split(': "', 1)[1]
    assert len(fragment) <= SOURCE_FRAGMENT_PREVIEW_CHARS + len(ELLIPSIS) + 1
