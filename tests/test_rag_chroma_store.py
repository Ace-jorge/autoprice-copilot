"""Tests for the Chroma index: real Chroma in ``tmp_path``, fake embeddings, no network."""

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import chromadb
import pytest
from chromadb.config import Settings as ChromaSettings
from fakes import FailingEmbedder, FakeEmbedder

from autoprice_copilot.rag.base import Retriever, RetrieverNotAvailableError
from autoprice_copilot.rag.chroma_store import (
    COLLECTION_NAME,
    MODEL_ID_KEY,
    MODEL_REVISION_KEY,
    ChromaRetriever,
    build_index,
)
from autoprice_copilot.rag.documents import DocumentChunk

MODEL_ID = "fake-embedder"
REVISION = "rev-1"


def _chunk(document_id: str, index: int, section: str, text: str) -> DocumentChunk:
    return DocumentChunk(
        document_id=document_id,
        title=f"Título de {document_id}",
        section=section,
        chunk_index=index,
        text=text,
    )


CHUNKS = [
    _chunk("repuve", 0, "", "El registro vehicular muestra si hay reporte de robo."),
    _chunk("repuve", 1, "Número de serie", "Compara el número de serie del tablero y la factura."),
    _chunk("llantas", 0, "Desgaste", "Desgaste en las orillas indica poca presión de aire."),
    _chunk("transmision", 0, "CVT", "La CVT usa poleas y una banda en lugar de velocidades."),
]


def _build(chroma_dir: Path, embedder: FakeEmbedder | None = None) -> FakeEmbedder:
    embedder = embedder or FakeEmbedder()
    build_index(CHUNKS, embedder, chroma_dir, MODEL_ID, REVISION)
    return embedder


def _retriever(chroma_dir: Path, top_k: int = 3, **overrides: str) -> ChromaRetriever:
    return ChromaRetriever(
        chroma_dir,
        FakeEmbedder(),
        overrides.get("model_id", MODEL_ID),
        overrides.get("revision", REVISION),
        top_k=top_k,
    )


def test_search_returns_most_similar_chunk_first_with_citation_metadata(tmp_path: Path) -> None:
    _build(tmp_path)
    retriever = _retriever(tmp_path)

    results = retriever.search("poleas banda velocidades CVT")

    best = results[0]
    assert isinstance(retriever, Retriever)
    assert (best.document_id, best.section, best.chunk_index) == ("transmision", "CVT", 0)
    assert best.title == "Título de transmision"
    assert best.text == "La CVT usa poleas y una banda en lugar de velocidades."


def test_search_returns_at_most_top_k_sorted_by_score_within_cosine_range(tmp_path: Path) -> None:
    _build(tmp_path)

    results = _retriever(tmp_path, top_k=2).search("número de serie del tablero")

    scores = [chunk.score for chunk in results]
    assert len(results) == 2
    assert scores == sorted(scores, reverse=True)
    assert all(-1.0 <= score <= 1.0 for score in scores)


def test_top_k_larger_than_index_returns_every_chunk(tmp_path: Path) -> None:
    _build(tmp_path)

    results = _retriever(tmp_path, top_k=20).search("robo")

    assert len(results) == len(CHUNKS)


def test_empty_section_round_trips_through_chroma(tmp_path: Path) -> None:
    _build(tmp_path)

    results = _retriever(tmp_path, top_k=20).search("registro vehicular reporte de robo")

    intro = next(
        chunk for chunk in results if chunk.chunk_index == 0 and chunk.document_id == "repuve"
    )
    assert intro.section == ""


def test_rebuilding_the_index_does_not_duplicate_chunks(tmp_path: Path) -> None:
    _build(tmp_path)
    _build(tmp_path)

    results = _retriever(tmp_path, top_k=20).search("robo")

    assert len(results) == len(CHUNKS)


def test_embedder_gets_titled_texts_when_indexing_and_the_query_when_searching(
    tmp_path: Path,
) -> None:
    indexing_embedder = _build(tmp_path)
    search_embedder = FakeEmbedder()
    retriever = ChromaRetriever(tmp_path, search_embedder, MODEL_ID, REVISION, top_k=1)

    retriever.search("presión de aire")

    assert indexing_embedder.documents == [chunk.text_to_embed for chunk in CHUNKS]
    assert search_embedder.queries == ["presión de aire"]


def test_failing_embedder_keeps_the_previous_index_usable(tmp_path: Path) -> None:
    _build(tmp_path)

    with pytest.raises(RuntimeError, match="embedding model failed"):
        build_index(CHUNKS[:1], FailingEmbedder(), tmp_path, MODEL_ID, REVISION)

    assert len(_retriever(tmp_path, top_k=20).search("robo")) == len(CHUNKS)


def test_missing_folder_raises_without_creating_it(tmp_path: Path) -> None:
    chroma_dir = tmp_path / "chroma"

    with pytest.raises(RetrieverNotAvailableError, match="scripts/build_index.py"):
        _retriever(chroma_dir)

    assert not chroma_dir.exists()


def test_folder_without_index_raises_not_available(tmp_path: Path) -> None:
    with pytest.raises(RetrieverNotAvailableError, match="scripts/build_index.py"):
        _retriever(tmp_path)


@pytest.mark.parametrize(
    "overrides",
    [{"model_id": "another-model"}, {"revision": "rev-2"}],
    ids=["other-model", "other-revision"],
)
def test_index_built_with_another_model_raises_not_available(
    tmp_path: Path, overrides: dict[str, str]
) -> None:
    _build(tmp_path)

    with pytest.raises(RetrieverNotAvailableError, match="built with"):
        _retriever(tmp_path, **overrides)


def test_empty_index_raises_not_available_instead_of_returning_nothing(tmp_path: Path) -> None:
    client = chromadb.PersistentClient(
        path=tmp_path, settings=ChromaSettings(anonymized_telemetry=False)
    )
    client.create_collection(
        COLLECTION_NAME,
        metadata={MODEL_ID_KEY: MODEL_ID, MODEL_REVISION_KEY: REVISION},
        embedding_function=None,
    )

    with pytest.raises(RetrieverNotAvailableError, match="empty"):
        _retriever(tmp_path)


class FixedVectorEmbedder:
    """Unit vectors chosen by hand, so the expected cosine scores are exact."""

    DOCUMENT_VECTORS = {"same": [1.0, 0.0], "orthogonal": [0.0, 1.0], "opposite": [-1.0, 0.0]}

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.DOCUMENT_VECTORS[text.rsplit(": ", 1)[1]] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


def test_scores_are_cosine_similarity_not_another_distance(tmp_path: Path) -> None:
    # The calibrated RAG_MIN_SCORE only means something if score == cosine similarity.
    # With L2 on unit vectors the order would not change, so only exact scores catch it.
    chunks = [_chunk(name, 0, "", name) for name in FixedVectorEmbedder.DOCUMENT_VECTORS]
    embedder = FixedVectorEmbedder()
    build_index(chunks, embedder, tmp_path, MODEL_ID, REVISION)
    retriever = ChromaRetriever(tmp_path, embedder, MODEL_ID, REVISION, top_k=3)

    scores = {chunk.document_id: chunk.score for chunk in retriever.search("consulta")}

    assert scores["same"] == pytest.approx(1.0, abs=1e-6)
    assert scores["orthogonal"] == pytest.approx(0.0, abs=1e-6)
    assert scores["opposite"] == pytest.approx(-1.0, abs=1e-6)


def test_building_with_no_chunks_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no chunks"):
        build_index([], FakeEmbedder(), tmp_path, MODEL_ID, REVISION)


def test_importing_rag_port_and_chroma_store_does_not_load_torch() -> None:
    code = (
        "import sys\n"
        "import autoprice_copilot.rag.base, autoprice_copilot.rag.chroma_store\n"
        "loaded = [name for name in ('torch', 'sentence_transformers') if name in sys.modules]\n"
        "print(','.join(loaded))\n"
    )

    output = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout

    assert output.strip() == ""
