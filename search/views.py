import asyncio
from typing import Any
import numpy as np
import spacy
from django.http import HttpRequest, HttpResponse
from django.template.loader import render_to_string
from asgiref.sync import sync_to_async
from .models import DocumentChunk

# Word vectors for similarity only need tokenization, not the tagger/parser/
# ner/lemmatizer stages, so disable them to make each nlp() call much cheaper.
nlp = spacy.load("en_core_web_md", exclude=["tagger", "parser", "ner", "lemmatizer", "attribute_ruler"])

# Per-process cache of chunk_id -> (content, vector), so unchanged chunks
# don't get re-embedded on every single search request.
_vector_cache: dict[int, tuple[str, Any]] = {}

def _cosine_similarity(a: Any, b: Any) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0

@sync_to_async
def get_all_chunks_from_db() -> list[dict[str, Any]]:
    # Simple, highly-optimized relational fetch
    queryset = DocumentChunk.objects.select_related('document').all()
    return [
        {
            "id": getattr(chunk, "pk"),
            "parent_title": chunk.document.title,
            "page_number": chunk.page_number,
            "content": chunk.content
        }
        for chunk in queryset
    ]

def calculate_semantic_scores(query_text: str, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Runs exclusively in a separate, isolated background system thread pool."""
    query_vector = nlp(query_text).vector
    ranked_results: list[dict[str, Any]] = []

    # Only embed chunks that are new or whose content changed since last time.
    stale = [c for c in chunks if _vector_cache.get(c["id"], (None, None))[0] != c["content"]]
    for chunk_item, doc in zip(stale, nlp.pipe(c["content"] for c in stale)):
        _vector_cache[chunk_item["id"]] = (chunk_item["content"], doc.vector)

    for chunk_item in chunks:
        _, chunk_vector = _vector_cache[chunk_item["id"]]
        similarity_score = _cosine_similarity(query_vector, chunk_vector)

        # Only retain matches showing solid conceptual relationship values
        if similarity_score > 0.20:
            chunk_item["similarity_percentage"] = round(similarity_score * 100, 1)
            ranked_results.append(chunk_item)

    ranked_results.sort(key=lambda x: x["similarity_percentage"], reverse=True)
    return ranked_results

async def document_search_view(request: HttpRequest) -> HttpResponse:
    query: str = request.GET.get('q', '')
    ranked_results: list[dict[str, Any]] = []

    if query:
        # 1. Non-blocking asynchronous Database I/O
        all_chunks = await get_all_chunks_from_db()
        
        # 2. CPU-heavy computing offloaded to background threads via asyncio.to_thread
        ranked_results = await asyncio.to_thread(calculate_semantic_scores, query, all_chunks)

    context: dict[str, Any] = {
        "query": query,
        "database_results": ranked_results
    }
    
    html_content = render_to_string("search/search.html", context, request=request)
    return HttpResponse(html_content)