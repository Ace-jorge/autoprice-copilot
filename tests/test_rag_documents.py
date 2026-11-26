"""Tests for reading and chunking the RAG documents."""

from pathlib import Path

import pytest

from autoprice_copilot.rag.documents import (
    DocumentFormatError,
    DocumentsNotFoundError,
    load_chunks,
    split_document,
)

REPO_DOCS_DIR = Path(__file__).resolve().parents[1] / "data_docs"
OWN_WORK_NOTE = "Documento de elaboración propia con fines de demostración."
MIN_REPO_DOCUMENTS = 20

DOCUMENT = """# Consulta en el REPUVE

El REPUVE es un registro público.

## Qué revisar

Que no tenga reporte de robo.

Que el número de serie coincida.

## Dónde está el número

En el tablero.

---

Documento de elaboración propia con fines de demostración.
"""


def test_load_chunks_uses_heading_as_title_and_file_name_as_document_id(tmp_path: Path) -> None:
    (tmp_path / "repuve-consulta.md").write_text(DOCUMENT, encoding="utf-8")

    chunks = load_chunks(tmp_path, max_chars=1000)

    assert {chunk.document_id for chunk in chunks} == {"repuve-consulta"}
    assert {chunk.title for chunk in chunks} == {"Consulta en el REPUVE"}


def test_each_section_starts_a_new_chunk_and_intro_has_empty_section() -> None:
    chunks = split_document("repuve-consulta.md", DOCUMENT, max_chars=1000)

    assert [chunk.section for chunk in chunks] == ["", "Qué revisar", "Dónde está el número"]
    assert chunks[0].text == "El REPUVE es un registro público."
    assert chunks[1].text == "Que no tenga reporte de robo.\n\nQue el número de serie coincida."


def test_footer_after_last_separator_is_not_indexed() -> None:
    chunks = split_document("repuve-consulta.md", DOCUMENT, max_chars=1000)

    assert all("elaboración propia" not in chunk.text for chunk in chunks)
    assert chunks[-1].text == "En el tablero."


def test_paragraphs_are_packed_up_to_max_chars_and_never_exceed_it() -> None:
    paragraph = "Palabra " * 9  # 72 characters once stripped
    document = "# Título\n\n## Sección\n\n" + "\n\n".join([paragraph.strip()] * 5)

    chunks = split_document("doc.md", document, max_chars=200)

    assert len(chunks) == 3  # 2 + 2 + 1 paragraphs
    assert all(len(chunk.text) <= 200 for chunk in chunks)


def test_paragraph_longer_than_max_chars_is_cut_at_spaces_without_losing_text() -> None:
    words = [f"palabra{number}" for number in range(100)]
    document = "# Título\n\n" + " ".join(words)

    chunks = split_document("doc.md", document, max_chars=200)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 200 for chunk in chunks)
    assert " ".join(chunk.text for chunk in chunks).split() == words


def test_chunk_ids_are_stable_and_text_to_embed_carries_title_and_section() -> None:
    first = split_document("repuve-consulta.md", DOCUMENT, max_chars=1000)
    second = split_document("repuve-consulta.md", DOCUMENT, max_chars=1000)

    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
    assert first[1].chunk_id == "repuve-consulta:1"
    assert first[1].text_to_embed.startswith("Consulta en el REPUVE — Qué revisar: ")
    assert first[0].text_to_embed.startswith("Consulta en el REPUVE: ")


def test_windows_line_endings_are_read_the_same() -> None:
    unix = split_document("doc.md", DOCUMENT, max_chars=1000)
    windows = split_document("doc.md", DOCUMENT.replace("\n", "\r\n"), max_chars=1000)

    assert windows == unix


def test_load_chunks_reads_files_in_name_order(tmp_path: Path) -> None:
    for name in ("b.md", "a.md", "c.md"):
        (tmp_path / name).write_text(f"# {name}\n\nTexto.", encoding="utf-8")

    chunks = load_chunks(tmp_path, max_chars=1000)

    assert [chunk.document_id for chunk in chunks] == ["a", "b", "c"]


def test_document_without_title_is_rejected_naming_the_file() -> None:
    with pytest.raises(DocumentFormatError, match="sin-titulo.md"):
        split_document("sin-titulo.md", "Texto sin título.\n\n## Sección\n\nMás.", 1000)


def test_empty_title_is_rejected_naming_the_file() -> None:
    with pytest.raises(DocumentFormatError, match="titulo-vacio.md"):
        split_document("titulo-vacio.md", "#   \n\nTexto.", 1000)


@pytest.mark.parametrize("create_dir", [True, False], ids=["empty-dir", "missing-dir"])
def test_missing_or_empty_folder_raises_documents_not_found(
    tmp_path: Path, create_dir: bool
) -> None:
    docs_dir = tmp_path / "docs"
    if create_dir:
        docs_dir.mkdir()

    with pytest.raises(DocumentsNotFoundError):
        load_chunks(docs_dir, max_chars=1000)


def test_repository_documents_are_valid_and_carry_the_own_work_note() -> None:
    paths = sorted(REPO_DOCS_DIR.glob("*.md"))

    chunks = load_chunks(REPO_DOCS_DIR, max_chars=1000)

    assert len(paths) >= MIN_REPO_DOCUMENTS
    assert all(OWN_WORK_NOTE in path.read_text(encoding="utf-8") for path in paths)
    assert {chunk.document_id for chunk in chunks} == {path.stem for path in paths}
    assert all(chunk.text.strip() and len(chunk.text) <= 1000 for chunk in chunks)
    assert all("elaboración propia" not in chunk.text for chunk in chunks)
