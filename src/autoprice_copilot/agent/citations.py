"""Citations for document answers, added by code so they never depend on the LLM.

Only ``search_docs`` results with ``found=True`` contribute sources. The types come
from ``tools.models``: ``agent/`` never imports ``rag/`` directly.
"""

from collections.abc import Sequence
from typing import Protocol

from pydantic import ValidationError

from autoprice_copilot.tools.models import SEARCH_DOCS_TOOL_NAME, DocumentSource, SearchDocsResult

SOURCES_HEADING = "Fuentes:"
SOURCE_FRAGMENT_PREVIEW_CHARS = 200
ELLIPSIS = "…"


class ToolOutput(Protocol):
    """What citations need from a tool call record: which tool ran and its JSON output.

    ``output`` is ``None`` for a call that never ran.
    """

    @property
    def name(self) -> str | None: ...

    @property
    def output(self) -> str | None: ...


def collect_sources(records: Sequence[ToolOutput]) -> list[DocumentSource]:
    """Sources of every successful ``search_docs`` call, without repeats, in order."""
    sources: dict[tuple[str, int], DocumentSource] = {}
    for record in records:
        # Spaces around the name do not stop the call from running, so they must not stop
        # its sources from being cited either.
        if (record.name or "").strip() != SEARCH_DOCS_TOOL_NAME or record.output is None:
            continue
        try:
            result = SearchDocsResult.model_validate_json(record.output)
        except ValidationError:
            continue  # a ToolError: nothing was found, so there is nothing to cite
        for source in result.sources if result.found else []:
            sources.setdefault((source.document_id, source.chunk_index), source)
    return list(sources.values())


def append_sources(answer: str, sources: Sequence[DocumentSource]) -> str:
    """``answer`` followed by a numbered "Fuentes:" block (unchanged if there are none)."""
    if not sources:
        return answer
    lines = [f"{number}. {_describe(source)}" for number, source in enumerate(sources, start=1)]
    return f"{answer.rstrip()}\n\n{SOURCES_HEADING}\n" + "\n".join(lines)


def _describe(source: DocumentSource) -> str:
    section = f', sección "{source.section}"' if source.section else ""
    return f'{source.title} ({source.document_id}){section}: "{_preview(source.text)}"'


def _preview(text: str) -> str:
    """One line (lists and paragraphs flattened), cut to a readable length."""
    flat = " ".join(text.split())
    if len(flat) <= SOURCE_FRAGMENT_PREVIEW_CHARS:
        return flat
    return flat[:SOURCE_FRAGMENT_PREVIEW_CHARS].rstrip() + ELLIPSIS
