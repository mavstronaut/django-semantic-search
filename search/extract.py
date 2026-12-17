"""Turn uploaded bytes into plain text, one entry per page."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import PurePath

from pypdf import PdfReader
from pypdf.errors import PdfReadError

SUPPORTED_EXTENSIONS = {".pdf": "pdf", ".txt": "txt", ".md": "md"}

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
_EMPHASIS = re.compile(r"(\*\*|__)(.+?)\1")
_SPACES = re.compile(r"[ \t\f\v]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")


class ExtractionError(ValueError):
    """The file can't be turned into searchable text."""


@dataclass(frozen=True)
class Page:
    number: int
    text: str


def content_type_for(filename: str) -> str:
    extension = PurePath(filename).suffix.lower()
    try:
        return SUPPORTED_EXTENSIONS[extension]
    except KeyError:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ExtractionError(
            f"Unsupported file type '{extension or filename}'. Use {allowed}."
        ) from None


def normalize_whitespace(text: str) -> str:
    """Collapse runs of spaces but keep paragraph breaks, which chunking uses."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", text).strip()


def _markdown_to_text(text: str) -> str:
    text = _HEADING.sub("", text)
    return _EMPHASIS.sub(r"\2", text)


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ExtractionError("Text files must be UTF-8 encoded.") from None


def _pdf_pages(data: bytes) -> list[Page]:
    if not data.startswith(b"%PDF-"):
        raise ExtractionError("This file doesn't look like a PDF.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("Password-protected PDFs aren't supported.")
        return [
            Page(number=index, text=normalize_whitespace(page.extract_text() or ""))
            for index, page in enumerate(reader.pages, start=1)
        ]
    except PdfReadError as exc:
        raise ExtractionError(f"Couldn't read this PDF ({exc}).") from exc


def extract_pages(filename: str, data: bytes) -> list[Page]:
    """Return the non-empty pages of a .pdf, .txt or .md file.

    Text and Markdown files count as a single page. Markdown headings and bold
    markers are removed so snippets read as plain prose.
    """
    kind = content_type_for(filename)
    if kind == "pdf":
        pages = _pdf_pages(data)
    else:
        text = _decode(data)
        if kind == "md":
            text = _markdown_to_text(text)
        pages = [Page(number=1, text=normalize_whitespace(text))]

    pages = [page for page in pages if page.text]
    if not pages:
        raise ExtractionError("No readable text found. Scanned PDFs need OCR first.")
    return pages
