"""Knowledge-base ingestion: PDF + Markdown -> clean -> chunk -> embed -> Chroma.

Run as a script to (re)build the vector store:

    python ingest.py

Drop Dutch government PDFs or extra .md files into ../data and re-run. Existing
collection is replaced so re-indexing is idempotent.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from config import get_settings
from retrieval import build_embeddings, build_vectorstore


def clean_text(text: str) -> str:
    """Normalise whitespace and strip artefacts so chunks embed cleanly.

    Collapses repeated blank lines, de-hyphenates words split across line breaks
    (common in PDF extraction), and trims trailing spaces.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # de-hyphenate line-wrapped words
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def load_markdown(path: Path) -> str:
    """Read a markdown file as UTF-8 text."""
    return path.read_text(encoding="utf-8")


def load_pdf(path: Path) -> str:
    """Extract text from a PDF, page by page, skipping unreadable pages."""
    reader = PdfReader(str(path))
    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception as exc:  # one bad page shouldn't kill the whole file
            print(f"  ! skipped a page in {path.name}: {exc}")
    return "\n\n".join(pages)


def _topic_from_name(stem: str) -> str:
    """Derive a coarse topic tag from a filename like 'finance_taxes_30_ruling'."""
    return stem.split("_", 1)[0]


def load_documents(data_dir: Path) -> list[Document]:
    """Load every .md and .pdf under data_dir into cleaned LangChain Documents."""
    docs: list[Document] = []
    files = sorted([*data_dir.glob("*.md"), *data_dir.glob("*.pdf")])
    if not files:
        raise FileNotFoundError(f"No .md or .pdf files found in {data_dir}")

    for path in files:
        if path.name == "KNOWLEDGE_BASE_STRUCTURE.md":
            continue  # internal doc, not knowledge content
        raw = load_pdf(path) if path.suffix == ".pdf" else load_markdown(path)
        cleaned = clean_text(raw)
        if not cleaned:
            print(f"  ! {path.name} produced no text, skipping")
            continue
        docs.append(
            Document(
                page_content=cleaned,
                metadata={"source": path.name, "topic": _topic_from_name(path.stem)},
            )
        )
        print(f"  loaded {path.name} ({len(cleaned):,} chars)")
    return docs


def chunk_documents(docs: list[Document]) -> list[Document]:
    """Split documents into overlapping chunks that respect markdown structure."""
    settings = get_settings()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n## ", "\n### ", "\n\n", "\n", " ", ""],
    )
    return splitter.split_documents(docs)


def load_one(path: Path) -> Document | None:
    """Load and clean a single .md/.pdf file into a Document, or None if empty."""
    raw = load_pdf(path) if path.suffix == ".pdf" else load_markdown(path)
    cleaned = clean_text(raw)
    if not cleaned:
        return None
    return Document(
        page_content=cleaned,
        metadata={"source": path.name, "topic": _topic_from_name(path.stem)},
    )


def index_file(path: Path) -> int:
    """Add (or replace) one file's chunks in the existing collection, in place.

    Unlike ``ingest`` this never deletes and rebuilds the store, so it is safe to
    call from the running API: it appends to the live Chroma collection rather
    than pulling the database file out from under an open handle (which manifests
    as a "readonly database" error). Any prior chunks from the same source are
    removed first so re-uploads do not duplicate. Returns the new total count.
    """
    settings = get_settings()
    doc = load_one(path)
    if doc is None:
        raise ValueError(f"{path.name} produced no extractable text")
    chunks = chunk_documents([doc])
    embeddings = build_embeddings(settings)
    vectorstore = build_vectorstore(settings, embeddings)
    try:
        vectorstore.delete(where={"source": path.name})
    except Exception:  # nothing to delete on a first upload
        pass
    vectorstore.add_documents(chunks)
    return vectorstore._collection.count()


def ingest() -> int:
    """Full pipeline. Returns the number of chunks indexed."""
    settings = get_settings()
    print(f"Ingesting knowledge base from {settings.data_dir}")

    docs = load_documents(settings.data_dir)
    chunks = chunk_documents(docs)
    print(f"Split {len(docs)} documents into {len(chunks)} chunks")

    # Rebuild from scratch so re-runs don't duplicate vectors.
    if settings.chroma_dir.exists():
        shutil.rmtree(settings.chroma_dir)

    embeddings = build_embeddings(settings)
    vectorstore = build_vectorstore(settings, embeddings)
    vectorstore.add_documents(chunks)
    print(f"Indexed {len(chunks)} chunks into '{settings.collection_name}'")
    return len(chunks)


if __name__ == "__main__":
    try:
        ingest()
    except Exception as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        sys.exit(1)
