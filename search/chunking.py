"""Split page text into overlapping, roughly paragraph-sized chunks.

Embedding a whole page (or a whole document) blurs many topics into one
vector, so a specific question matches it only weakly. Smaller chunks keep
each vector about one thing. Chunks never cross a page boundary, so every
result can point at an exact page.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from .extract import Page

# A sentence ends at . ! or ? followed by whitespace, or at a line break.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass(frozen=True)
class TextChunk:
    index: int
    page_number: int
    text: str

    @property
    def word_count(self) -> int:
        return len(self.text.split())


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text) if part.strip()]


def _split_long(sentence: str, max_words: int) -> list[str]:
    words = sentence.split()
    return [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]


def _units(text: str, max_words: int) -> list[str]:
    units: list[str] = []
    for sentence in split_sentences(text):
        if len(sentence.split()) > max_words:
            units.extend(_split_long(sentence, max_words))
        else:
            units.append(sentence)
    return units


def chunk_pages(
    pages: Iterable[Page], *, max_words: int = 120, overlap_words: int = 30
) -> list[TextChunk]:
    """Group sentences into chunks of at most ``max_words`` words.

    Each new chunk starts with the last whole sentences of the previous one,
    up to ``overlap_words`` words, so context isn't cut mid-thought.
    """
    if max_words < 1:
        raise ValueError("max_words must be at least 1")
    if not 0 <= overlap_words < max_words:
        raise ValueError("overlap_words must be between 0 and max_words - 1")

    chunks: list[TextChunk] = []
    for page in pages:
        current: list[str] = []
        current_words = 0
        fresh = 0  # sentences in `current` not already emitted in a previous chunk

        for unit in _units(page.text, max_words):
            size = len(unit.split())
            if current and current_words + size > max_words:
                chunks.append(TextChunk(len(chunks), page.number, " ".join(current)))
                # Carry trailing sentences forward as overlap.
                carried: list[str] = []
                carried_words = 0
                for sentence in reversed(current):
                    words = len(sentence.split())
                    if (
                        carried_words + words > overlap_words
                        or carried_words + words + size > max_words
                    ):
                        break
                    carried.insert(0, sentence)
                    carried_words += words
                current, current_words, fresh = carried, carried_words, 0
            current.append(unit)
            current_words += size
            fresh += 1

        if current and fresh:
            chunks.append(TextChunk(len(chunks), page.number, " ".join(current)))
    return chunks
