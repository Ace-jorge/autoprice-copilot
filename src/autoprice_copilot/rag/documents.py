"""Read the Markdown documents and split them into fragments ("chunks").

Format of each document: the first line is ``# Title``, sections start with ``## ``, and
an optional footer after the last ``---`` line is not indexed (the same disclaimer in
every file would only add noise to the embeddings).
"""

import textwrap
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from autoprice_copilot.schema import NonEmptyStr

TITLE_PREFIX = "# "
SECTION_PREFIX = "## "
FOOTER_SEPARATOR = "---"
PARAGRAPH_SEPARATOR = "\n\n"


class DocumentsNotFoundError(RuntimeError):
    """Raised when the documents folder is missing or has no Markdown files."""


class DocumentFormatError(ValueError):
    """Raised when a document does not start with a ``# Title`` line."""


class DocumentChunk(BaseModel):
    """One fragment of a document, ready to be embedded and stored."""

    model_config = ConfigDict(frozen=True)

    document_id: NonEmptyStr
    title: NonEmptyStr
    section: str
    chunk_index: int = Field(ge=0)
    text: NonEmptyStr

    @property
    def chunk_id(self) -> str:
        """Stable id in the index, so rebuilding it gives the same ids."""
        return f"{self.document_id}:{self.chunk_index}"

    @property
    def text_to_embed(self) -> str:
        """Title and section go in front, so a fragment keeps what it is about."""
        heading = f"{self.title} — {self.section}" if self.section else self.title
        return f"{heading}: {self.text}"


def load_chunks(docs_dir: Path, max_chars: int) -> list[DocumentChunk]:
    """Split every ``*.md`` file in ``docs_dir`` (sorted by name) into chunks."""
    paths = sorted(docs_dir.glob("*.md")) if docs_dir.is_dir() else []
    if not paths:
        raise DocumentsNotFoundError(f"No Markdown documents found in {docs_dir}.")
    chunks: list[DocumentChunk] = []
    for path in paths:
        chunks.extend(split_document(path.name, path.read_text(encoding="utf-8"), max_chars))
    return chunks


def split_document(file_name: str, markdown: str, max_chars: int) -> list[DocumentChunk]:
    """Split one document by sections, packing whole paragraphs up to ``max_chars``."""
    title, body = _split_title(file_name, _without_footer(markdown.splitlines()))
    document_id = Path(file_name).stem
    chunks: list[DocumentChunk] = []
    for section, paragraphs in _sections(body):
        for text in _pack(paragraphs, max_chars):
            chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    title=title,
                    section=section,
                    chunk_index=len(chunks),
                    text=text,
                )
            )
    return chunks


def _without_footer(lines: list[str]) -> list[str]:
    separators = [index for index, line in enumerate(lines) if line.strip() == FOOTER_SEPARATOR]
    return lines[: separators[-1]] if separators else lines


def _split_title(file_name: str, lines: list[str]) -> tuple[str, list[str]]:
    first = next((index for index, line in enumerate(lines) if line.strip()), None)
    title = lines[first].removeprefix(TITLE_PREFIX).strip() if first is not None else ""
    if first is None or not lines[first].startswith(TITLE_PREFIX) or not title:
        raise DocumentFormatError(f"{file_name} must start with a '{TITLE_PREFIX}Title' line.")
    return title, lines[first + 1 :]


def _sections(lines: list[str]) -> Iterator[tuple[str, list[str]]]:
    """Yield ``(section, paragraphs)``; text before the first ``## `` has section ``""``."""
    section, paragraphs, block = "", [], []
    for line in [*lines, ""]:
        if line.startswith(SECTION_PREFIX) or not line.strip():
            if block:
                paragraphs.append("\n".join(block))
                block = []
            if line.startswith(SECTION_PREFIX):
                if paragraphs:
                    yield section, paragraphs
                section, paragraphs = line.removeprefix(SECTION_PREFIX).strip(), []
        else:
            block.append(line.rstrip())
    if paragraphs:
        yield section, paragraphs


def _pack(paragraphs: list[str], max_chars: int) -> list[str]:
    """Join consecutive paragraphs while they fit; cut longer ones at spaces."""
    pieces = [piece for paragraph in paragraphs for piece in _fit(paragraph, max_chars)]
    packed: list[str] = []
    for piece in pieces:
        candidate = f"{packed[-1]}{PARAGRAPH_SEPARATOR}{piece}" if packed else piece
        if packed and len(candidate) <= max_chars:
            packed[-1] = candidate
        else:
            packed.append(piece)
    return packed


def _fit(paragraph: str, max_chars: int) -> list[str]:
    if len(paragraph) <= max_chars:
        return [paragraph]
    return textwrap.wrap(paragraph, width=max_chars, break_on_hyphens=False)
