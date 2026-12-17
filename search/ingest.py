"""Ingestion pipeline: bytes -> pages -> chunks -> embeddings -> Postgres."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path, PurePath

from django.conf import settings
from django.db import transaction

from .chunking import chunk_pages
from .embeddings import Embedder, get_embedder
from .extract import ExtractionError, content_type_for, extract_pages
from .models import Chunk, Document

logger = logging.getLogger(__name__)


class DuplicateDocument(Exception):
    def __init__(self, document: Document) -> None:
        super().__init__(f"'{document.title}' is already indexed.")
        self.document = document


def guess_title(filename: str, data: bytes) -> str:
    """Use a Markdown file's first heading, otherwise the file name."""
    if PurePath(filename).suffix.lower() == ".md":
        first_line = data[:500].decode("utf-8", errors="ignore").lstrip("\ufeff").split("\n", 1)[0]
        if first_line.startswith("# "):
            return first_line[2:].strip()
    stem = PurePath(filename).stem.replace("_", " ").replace("-", " ").strip()
    return stem[:1].upper() + stem[1:] if stem else "Untitled document"


def ingest_bytes(
    data: bytes,
    filename: str,
    *,
    title: str | None = None,
    embedder: Embedder | None = None,
) -> Document:
    """Index one file and return its new ``Document``.

    Raises ``ExtractionError`` for unreadable files and ``DuplicateDocument``
    when the exact same bytes were indexed before.
    """
    digest = hashlib.sha256(data).hexdigest()
    existing = Document.objects.filter(sha256=digest).first()
    if existing is not None:
        raise DuplicateDocument(existing)

    content_type = content_type_for(filename)
    pages = extract_pages(filename, data)
    chunks = chunk_pages(
        pages,
        max_words=settings.CHUNK_MAX_WORDS,
        overlap_words=settings.CHUNK_OVERLAP_WORDS,
    )
    if not chunks:
        raise ExtractionError("No readable text found.")

    title = (title or "").strip() or guess_title(filename, data)
    embedder = embedder or get_embedder()
    # The title goes into each chunk's embedding (not its stored text), so a
    # chunk deep inside "Laser Cutter Safety" still knows what it's about.
    vectors = embedder.embed_passages([f"{title}\n{chunk.text}" for chunk in chunks])

    with transaction.atomic():
        document = Document.objects.create(
            title=title[:255],
            source_name=PurePath(filename).name[:255],
            content_type=content_type,
            sha256=digest,
            page_count=max(page.number for page in pages),
            embedding_model=embedder.name,
        )
        Chunk.objects.bulk_create(
            Chunk(
                document=document,
                index=chunk.index,
                page_number=chunk.page_number,
                text=chunk.text,
                embedding=vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        )

    logger.info("Indexed %r: %d pages, %d chunks", title, len(pages), len(chunks))
    return document


def ingest_path(path: Path, *, title: str | None = None) -> Document:
    return ingest_bytes(path.read_bytes(), path.name, title=title)
