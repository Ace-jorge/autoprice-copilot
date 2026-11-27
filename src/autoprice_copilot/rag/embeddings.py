"""Local embeddings with sentence-transformers. The only module that imports it.

The model runs on this machine: no API key, no cost. The first time, it is downloaded
to the Hugging Face cache (outside the repository) at the pinned revision.
"""

from collections.abc import Sequence

from sentence_transformers import SentenceTransformer


class SentenceTransformerEmbedder:
    """``Embedder`` over a sentence-transformers model, with e5-style prefixes."""

    def __init__(
        self, model_id: str, revision: str, query_prefix: str, document_prefix: str
    ) -> None:
        self._model = SentenceTransformer(model_id, revision=revision)
        self._query_prefix = query_prefix
        self._document_prefix = document_prefix

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Vectors for index fragments, each with the document prefix."""
        return self._encode([f"{self._document_prefix}{text}" for text in texts])

    def embed_query(self, text: str) -> list[float]:
        """Vector for a query, with the query prefix."""
        return self._encode([f"{self._query_prefix}{text}"])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        # Normalized vectors make cosine similarity a plain dot product in Chroma.
        vectors = self._model.encode(
            texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
        )
        return vectors.tolist()  # plain floats: no numpy types leak out of the adapter
