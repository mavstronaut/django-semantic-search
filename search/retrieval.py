"""Search: keyword (Postgres full-text), semantic (pgvector) and hybrid.

Hybrid search runs both and merges the two ranked lists with Reciprocal Rank
Fusion (RRF): each chunk scores ``1 / (60 + rank)`` in every list it appears
in. RRF only needs ranks, so it combines a cosine similarity and a ``ts_rank``
without trying to put them on one scale.

Keyword search catches exact tokens an embedding model blurs (form numbers,
names, codes). Semantic search catches questions phrased in different words
than the document. Hybrid aims to get both.

Whether to answer at all is decided once, on the best candidates: the search
returns results only if the top semantic match clears ``min_similarity`` or
any keyword match clears ``min_keyword_rank`` (keyword-only mode returns any
match). Gating each candidate
separately throws away good second and third results, and a question the
documents don't answer should return nothing rather than the least-bad chunk.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from django.conf import settings
from django.contrib.postgres.search import SearchHeadline, SearchQuery, SearchRank
from django.db.models import F, QuerySet
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe
from pgvector.django import CosineDistance

from .embeddings import embed_query
from .models import Chunk

Mode = Literal["hybrid", "semantic", "keyword"]
MODES: tuple[Mode, ...] = ("hybrid", "semantic", "keyword")

RRF_K = 60
CANDIDATES_PER_RETRIEVER = 40

# ts_headline marks matches with these; they're swapped for <mark> after the
# text is HTML-escaped, so document text can never inject markup.
_START, _STOP = "\x02", "\x03"


@dataclass
class SearchHit:
    chunk_id: int
    document_id: int
    document_title: str
    page_number: int
    text: str
    score: float
    similarity: float | None = None
    keyword_match: bool = False
    semantic_match: bool = False
    snippet: SafeString = field(default_factory=lambda: mark_safe(""))

    @property
    def similarity_percent(self) -> int | None:
        return None if self.similarity is None else round(self.similarity * 100)


def _chunks(document_ids: Iterable[int] | None) -> QuerySet[Chunk]:
    queryset = Chunk.objects.all()
    if document_ids is not None:
        queryset = queryset.filter(document_id__in=list(document_ids))
    return queryset


# Floor for semantic results below the top one, relative to the threshold, so
# the list doesn't trail off into unrelated chunks once the search does answer.
SECONDARY_SIMILARITY_MARGIN = 0.10

_WORD = re.compile(r"[\w]+", re.UNICODE)


def _text_query(query: str) -> SearchQuery | None:
    """Match chunks containing any of the query's words; ``ts_rank`` rewards more.

    Requiring every word (the usual web-search AND) misses most questions,
    because people ask with words the document doesn't use. Joining the words
    with OR and letting the rank sort it out works far better here.
    """
    words = _WORD.findall(query.lower())
    if not words:
        return None
    return SearchQuery(" or ".join(words), config="english", search_type="websearch")


def semantic_candidates(
    vector: np.ndarray,
    *,
    limit: int = CANDIDATES_PER_RETRIEVER,
    min_similarity: float = 0.0,
    document_ids: Iterable[int] | None = None,
) -> list[tuple[int, float]]:
    """Nearest chunks by cosine similarity, best first: ``[(chunk_id, similarity)]``.

    The HNSW index makes this approximate, which is fine at this scale.
    """
    rows = (
        _chunks(document_ids)
        .annotate(distance=CosineDistance("embedding", vector))
        .order_by("distance", "id")
        .values_list("id", "distance")[:limit]
    )
    return [
        (chunk_id, 1.0 - distance)
        for chunk_id, distance in rows
        if 1.0 - distance >= min_similarity
    ]


def keyword_candidates(
    query: str,
    *,
    limit: int = CANDIDATES_PER_RETRIEVER,
    document_ids: Iterable[int] | None = None,
) -> list[tuple[int, float]]:
    """Chunks matching the query's words (stemmed, stop words removed), best first."""
    text_query = _text_query(query)
    if text_query is None:
        return []
    rows = (
        _chunks(document_ids)
        .filter(search_vector=text_query)
        .annotate(rank=SearchRank(F("search_vector"), text_query))
        .order_by("-rank", "id")
        .values_list("id", "rank")[:limit]
    )
    return list(rows)


def reciprocal_rank_fusion(
    *rankings: Sequence[tuple[int, float]], k: int = RRF_K
) -> dict[int, float]:
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, (chunk_id, _) in enumerate(ranking, start=1):
            scores[chunk_id] += 1.0 / (k + rank)
    return dict(scores)


def _snippet(headline: str) -> SafeString:
    return mark_safe(escape(headline).replace(_START, "<mark>").replace(_STOP, "</mark>"))


def search(
    query: str,
    *,
    mode: Mode = "hybrid",
    limit: int | None = None,
    min_similarity: float | None = None,
    min_keyword_rank: float | None = None,
    query_vector: np.ndarray | None = None,
    document_ids: Iterable[int] | None = None,
    per_document: int = 1,
) -> list[SearchHit]:
    """Return the best chunks for ``query``, at most ``per_document`` per document.

    Returns nothing when neither retriever is confident (see the module docstring).
    """
    query = query.strip()
    if not query:
        return []
    if mode not in MODES:
        raise ValueError(f"Unknown search mode {mode!r}")
    limit = limit or settings.SEARCH_RESULTS
    min_similarity = settings.SEARCH_MIN_SIMILARITY if min_similarity is None else min_similarity
    min_keyword_rank = (
        settings.SEARCH_MIN_KEYWORD_RANK if min_keyword_rank is None else min_keyword_rank
    )
    document_ids = None if document_ids is None else list(document_ids)

    semantic: list[tuple[int, float]] = []
    keyword: list[tuple[int, float]] = []
    vector: np.ndarray | None = None
    if mode in ("hybrid", "semantic"):
        vector = embed_query(query) if query_vector is None else query_vector
        semantic = semantic_candidates(
            vector,
            min_similarity=min_similarity - SECONDARY_SIMILARITY_MARGIN,
            document_ids=document_ids,
        )
    if mode == "keyword":
        # Keyword-only search has no similarity to judge by: any match counts.
        keyword = keyword_candidates(query, document_ids=document_ids)
    elif mode == "hybrid":
        # Only strong keyword matches join the fusion. A question that shares a
        # word or two with a chunk ("allowed", "home") is noise that pushes the
        # right semantic match down; a form number or a product name is signal.
        keyword = [
            (chunk_id, rank)
            for chunk_id, rank in keyword_candidates(query, document_ids=document_ids)
            if rank >= min_keyword_rank
        ]

    semantic_confident = bool(semantic) and semantic[0][1] >= min_similarity
    if not (semantic_confident or keyword):
        return []

    scores = reciprocal_rank_fusion(semantic, keyword)
    semantic_ids = {chunk_id for chunk_id, _ in semantic}
    keyword_ids = {chunk_id for chunk_id, _ in keyword}

    rows = Chunk.objects.filter(id__in=scores).select_related("document")
    text_query = _text_query(query)
    if text_query is not None:
        rows = rows.annotate(
            headline=SearchHeadline(
                "text",
                text_query,
                config="english",
                start_sel=_START,
                stop_sel=_STOP,
                max_words=40,
                min_words=20,
                max_fragments=2,
                fragment_delimiter=" … ",
            )
        )
    if vector is not None:
        rows = rows.annotate(distance=CosineDistance("embedding", vector))

    hits: list[SearchHit] = []
    taken: dict[int, int] = defaultdict(int)
    for chunk in sorted(rows, key=lambda row: (-scores[row.id], row.id)):
        if taken[chunk.document_id] >= per_document:
            continue
        taken[chunk.document_id] += 1
        distance = getattr(chunk, "distance", None)
        hits.append(
            SearchHit(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_title=chunk.document.title,
                page_number=chunk.page_number,
                text=chunk.text,
                score=scores[chunk.id],
                similarity=None if distance is None else 1.0 - distance,
                keyword_match=chunk.id in keyword_ids,
                semantic_match=chunk.id in semantic_ids,
                snippet=_snippet(getattr(chunk, "headline", None) or chunk.text[:300]),
            )
        )
        if len(hits) == limit:
            break
    return hits
