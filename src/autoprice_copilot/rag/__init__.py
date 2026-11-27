"""Retrieval over the project's documents (RAG).

``base`` is the port the tools depend on. ``documents`` (chunking), ``embeddings``
(sentence-transformers) and ``chroma_store`` (ChromaDB) are adapters; only ``wiring``
and the scripts import them. Nothing is re-exported here on purpose.
"""
