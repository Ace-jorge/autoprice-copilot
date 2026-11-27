"""The document index on ChromaDB: build it and search it. The only module that imports chromadb.

Chroma never computes embeddings here: vectors come from the injected ``Embedder``, so
Chroma never downloads its own (English-only) model. Telemetry is off.
"""

import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chromadb
from chromadb.api import ClientAPI
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError

from autoprice_copilot.rag.base import Embedder, RetrievedChunk, RetrieverNotAvailableError
from autoprice_copilot.rag.documents import DocumentChunk

logger = logging.getLogger(__name__)

COLLECTION_NAME = "car_docs"
BUILD_INDEX_COMMAND = "uv run python scripts/build_index.py"
MODEL_ID_KEY = "embedding_model_id"
MODEL_REVISION_KEY = "embedding_model_revision"
# Normalized vectors + cosine distance: score = 1 - distance, between -1 and 1.
COSINE_CONFIGURATION: dict[str, Any] = {"hnsw": {"space": "cosine"}}


def build_index(
    chunks: Sequence[DocumentChunk],
    embedder: Embedder,
    chroma_dir: Path,
    embedding_model_id: str,
    embedding_model_revision: str,
) -> None:
    """Replace the index in ``chroma_dir`` with ``chunks``, tagged with the embedding model.

    Embeddings are computed before the old index is deleted, so a failing model leaves
    the previous index usable.
    """
    if not chunks:
        raise ValueError("There are no chunks to index.")
    vectors = embedder.embed_documents([chunk.text_to_embed for chunk in chunks])
    client = _client(chroma_dir)
    if COLLECTION_NAME in {collection.name for collection in client.list_collections()}:
        client.delete_collection(COLLECTION_NAME)
    collection = client.create_collection(
        COLLECTION_NAME,
        configuration=COSINE_CONFIGURATION,
        metadata={MODEL_ID_KEY: embedding_model_id, MODEL_REVISION_KEY: embedding_model_revision},
        embedding_function=None,
    )
    collection.add(
        ids=[chunk.chunk_id for chunk in chunks],
        embeddings=vectors,
        documents=[chunk.text for chunk in chunks],
        metadatas=[_metadata(chunk) for chunk in chunks],
    )
    logger.info("Indexed %d chunks in %s", len(chunks), chroma_dir)


class ChromaRetriever:
    """``Retriever`` over the Chroma index built by ``build_index``."""

    def __init__(
        self,
        chroma_dir: Path,
        embedder: Embedder,
        embedding_model_id: str,
        embedding_model_revision: str,
        top_k: int,
    ) -> None:
        # PersistentClient would create an empty index as a side effect: check first.
        if not chroma_dir.exists():
            raise _not_available(f"There is no document index in {chroma_dir}.")
        try:
            collection = _client(chroma_dir).get_collection(
                COLLECTION_NAME, embedding_function=None
            )
        except NotFoundError as error:
            raise _not_available(f"The document index in {chroma_dir} is missing.") from error
        _check_model(collection.metadata or {}, embedding_model_id, embedding_model_revision)
        self._collection = collection
        self._embedder = embedder
        self._top_k = top_k
        self._count()

    def search(self, query: str) -> list[RetrievedChunk]:
        """The ``top_k`` fragments most similar to ``query``, highest score first."""
        result = self._collection.query(
            query_embeddings=[self._embedder.embed_query(query)],
            n_results=min(self._top_k, self._count()),
            include=["documents", "metadatas", "distances"],
        )
        documents = (result["documents"] or [[]])[0]
        metadatas = (result["metadatas"] or [[]])[0]
        distances = (result["distances"] or [[]])[0]
        chunks = [
            _to_chunk(text, metadata, distance)
            for text, metadata, distance in zip(documents, metadatas, distances, strict=True)
        ]
        return sorted(chunks, key=lambda chunk: chunk.score, reverse=True)

    def _count(self) -> int:
        """An empty index is a broken index: it must not look like "nothing relevant"."""
        count = self._collection.count()
        if count == 0:
            raise _not_available("The document index is empty.")
        return count


def _client(chroma_dir: Path) -> ClientAPI:
    return chromadb.PersistentClient(
        path=chroma_dir, settings=ChromaSettings(anonymized_telemetry=False)
    )


def _metadata(chunk: DocumentChunk) -> dict[str, str | int]:
    return {
        "document_id": chunk.document_id,
        "title": chunk.title,
        "section": chunk.section,
        "chunk_index": chunk.chunk_index,
    }


def _to_chunk(text: str, metadata: Mapping[str, Any], distance: float) -> RetrievedChunk:
    # float32 rounding can push 1 - distance slightly outside [-1, 1].
    score = max(-1.0, min(1.0, 1.0 - distance))
    return RetrievedChunk(
        document_id=metadata["document_id"],
        title=metadata["title"],
        section=metadata["section"],
        chunk_index=metadata["chunk_index"],
        text=text,
        score=score,
    )


def _check_model(metadata: Mapping[str, Any], model_id: str, revision: str) -> None:
    """Scores from another model would be meaningless against the calibrated threshold."""
    built_with = (metadata.get(MODEL_ID_KEY), metadata.get(MODEL_REVISION_KEY))
    if built_with != (model_id, revision):
        raise _not_available(
            f"The document index was built with {built_with[0]!r} at revision "
            f"{built_with[1]!r}, but the configuration uses {model_id!r} at {revision!r}."
        )


def _not_available(reason: str) -> RetrieverNotAvailableError:
    return RetrieverNotAvailableError(f"{reason} Rebuild it with: {BUILD_INDEX_COMMAND}")
