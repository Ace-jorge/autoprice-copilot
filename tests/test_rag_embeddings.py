"""Tests for the sentence-transformers adapter, with the library class replaced by a fake."""

from typing import Any

import numpy as np
import pytest

from autoprice_copilot.rag import embeddings
from autoprice_copilot.rag.embeddings import SentenceTransformerEmbedder

MODEL_ID = "intfloat/multilingual-e5-small"
REVISION = "test-revision"


class RecordingSentenceTransformer:
    """Records how it was built and what it encoded; never downloads anything."""

    instances: list["RecordingSentenceTransformer"] = []

    def __init__(self, model_name_or_path: str, **kwargs: Any) -> None:
        self.model_name_or_path = model_name_or_path
        self.kwargs = kwargs
        self.encoded: list[tuple[list[str], dict[str, Any]]] = []
        RecordingSentenceTransformer.instances.append(self)

    def encode(self, texts: list[str], **kwargs: Any) -> np.ndarray:
        self.encoded.append((texts, kwargs))
        return np.ones((len(texts), 3), dtype=np.float32)


@pytest.fixture
def embedder(monkeypatch: pytest.MonkeyPatch) -> SentenceTransformerEmbedder:
    RecordingSentenceTransformer.instances = []
    monkeypatch.setattr(embeddings, "SentenceTransformer", RecordingSentenceTransformer)
    return SentenceTransformerEmbedder(MODEL_ID, REVISION, "query: ", "passage: ")


def _model() -> RecordingSentenceTransformer:
    return RecordingSentenceTransformer.instances[-1]


def test_model_is_loaded_with_configured_id_and_revision(
    embedder: SentenceTransformerEmbedder,
) -> None:
    assert _model().model_name_or_path == MODEL_ID
    assert _model().kwargs == {"revision": REVISION}


def test_embed_query_adds_query_prefix_and_normalizes(
    embedder: SentenceTransformerEmbedder,
) -> None:
    vector = embedder.embed_query("¿Qué reviso?")

    texts, kwargs = _model().encoded[-1]
    assert texts == ["query: ¿Qué reviso?"]
    assert kwargs["normalize_embeddings"] is True
    assert vector == [1.0, 1.0, 1.0]


def test_embed_documents_adds_document_prefix_and_normalizes(
    embedder: SentenceTransformerEmbedder,
) -> None:
    vectors = embedder.embed_documents(["uno", "dos"])

    texts, kwargs = _model().encoded[-1]
    assert texts == ["passage: uno", "passage: dos"]
    assert kwargs["normalize_embeddings"] is True
    assert len(vectors) == 2


def test_vectors_are_plain_python_floats(embedder: SentenceTransformerEmbedder) -> None:
    vectors = embedder.embed_documents(["uno"])

    assert type(vectors) is list
    assert type(vectors[0]) is list
    assert type(vectors[0][0]) is float
