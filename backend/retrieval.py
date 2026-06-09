"""Vector-store construction and retrieval helpers.

Kept separate from ingestion and the agent so both can share one definition of how
embeddings and the Chroma collection are built (single source of truth).
"""

from __future__ import annotations

from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings

from config import Settings


def build_embeddings(settings: Settings) -> OpenAIEmbeddings:
    """Create the embedding client (always OpenAI; OpenRouter has no embeddings)."""
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY required for embeddings (RAG).")
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )


def build_vectorstore(settings: Settings, embeddings: OpenAIEmbeddings) -> Chroma:
    """Open (or create) the persistent Chroma collection."""
    return Chroma(
        collection_name=settings.collection_name,
        embedding_function=embeddings,
        persist_directory=str(settings.chroma_dir),
    )


class Retriever:
    """Thin wrapper exposing similarity search with metadata-friendly output."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._store = build_vectorstore(settings, build_embeddings(settings))

    def count(self) -> int:
        """Number of chunks currently indexed."""
        return self._store._collection.count()

    def search(self, query: str) -> list[dict]:
        """Return the top-k relevant chunks as plain dicts (content + metadata)."""
        results = self._store.similarity_search(query, k=self._settings.retrieval_k)
        return [
            {
                "content": doc.page_content,
                "source": doc.metadata.get("source", "unknown"),
                "topic": doc.metadata.get("topic", "unknown"),
            }
            for doc in results
        ]
