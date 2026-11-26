"""The retriever port: the contract every document retriever follows.

``Embedder`` is internal to ``rag/``: it lets the Chroma adapter be tested with fake
embeddings, and keeps importing this module free of ``torch``. The tools never see it.
"""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from autoprice_copilot.schema import NonEmptyStr


class RetrieverNotAvailableError(RuntimeError):
    """Raised when the index is missing, empty or was built with another embedding model."""


class RetrievedChunk(BaseModel):
    """A document fragment found for a query, with what is needed to cite it."""

    model_config = ConfigDict(frozen=True)

    document_id: NonEmptyStr
    title: NonEmptyStr
    section: str
    chunk_index: int = Field(ge=0)
    text: NonEmptyStr
    score: float = Field(ge=-1.0, le=1.0, description="Cosine similarity; higher is better.")


@runtime_checkable
class Retriever(Protocol):
    """Finds the document fragments most similar to a query.

    Returns at most the ``top_k`` it was built with, highest score first. A missing,
    empty or mismatched index raises ``RetrieverNotAvailableError``; it is never hidden
    behind an empty list, which would look like an ordinary "nothing relevant".
    """

    def search(self, query: str) -> list[RetrievedChunk]:
        """Return the fragments most similar to ``query``."""
        ...


class Embedder(Protocol):
    """Turns texts into normalized vectors. Queries and documents may be encoded differently."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Vectors for the fragments that are stored in the index."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Vector for a search query."""
        ...
