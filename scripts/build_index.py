"""Build the document index: read DOCS_DIR, chunk, embed locally and store in CHROMA_DIR.

Usage: uv run python scripts/build_index.py
The first run downloads the embedding model to the Hugging Face cache (outside the repo).
Running it again replaces the index; it never adds duplicates.
"""

import logging
import time

from autoprice_copilot.config import Settings
from autoprice_copilot.rag.chroma_store import build_index
from autoprice_copilot.rag.documents import load_chunks
from autoprice_copilot.wiring import build_embedder

logger = logging.getLogger("build_index")


def main() -> None:
    """Chunk every document, embed the chunks and replace the Chroma index."""
    # Root at WARNING hides the HTTP request log of the model download; ours stays at INFO.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    for name in ("build_index", "autoprice_copilot"):
        logging.getLogger(name).setLevel(logging.INFO)
    settings = Settings()
    chunks = load_chunks(settings.docs_dir, settings.rag_chunk_max_chars)
    documents = {chunk.document_id for chunk in chunks}
    logger.info(
        "Read %d documents from %s: %d chunks", len(documents), settings.docs_dir, len(chunks)
    )

    started = time.perf_counter()
    embedder = build_embedder(settings)
    logger.info(
        "Embedding model %s@%s loaded in %.1fs",
        settings.embedding_model_id,
        settings.embedding_model_revision[:8],
        time.perf_counter() - started,
    )
    started = time.perf_counter()
    build_index(
        chunks,
        embedder,
        settings.chroma_dir,
        settings.embedding_model_id,
        settings.embedding_model_revision,
    )
    logger.info("Index written to %s in %.1fs", settings.chroma_dir, time.perf_counter() - started)


if __name__ == "__main__":
    main()
