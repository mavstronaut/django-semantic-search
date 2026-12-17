import asyncio
import time

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.http import require_POST

from .embeddings import embed_query
from .extract import ExtractionError
from .forms import SearchForm, UploadForm
from .ingest import DuplicateDocument, ingest_bytes
from .models import Document
from .retrieval import search

EXAMPLE_QUERIES = [
    "can i stop paying while i'm away for the summer",
    "is there a sliding scale for people short on cash",
    "Form IR-7",
    "where do oily rags go",
    "my print turned into spaghetti",
]


def _documents() -> list[Document]:
    return list(Document.objects.annotate(chunk_count=Count("chunks")))


async def search_view(request: HttpRequest) -> HttpResponse:
    """Search page. Async so the CPU-bound query embedding runs off the event loop."""
    form = SearchForm(request.GET or None)
    query, mode = "", "hybrid"
    if form.is_valid():
        query, mode = form.cleaned_data["q"], form.cleaned_data["mode"]

    hits, elapsed_ms = [], None
    if query:
        started = time.perf_counter()
        vector = await asyncio.to_thread(embed_query, query) if mode != "keyword" else None
        hits = await sync_to_async(search)(query, mode=mode, query_vector=vector)
        elapsed_ms = round((time.perf_counter() - started) * 1000)

    context = {
        "form": form,
        "query": query,
        "mode": mode,
        "hits": hits,
        "elapsed_ms": elapsed_ms,
        "documents": await sync_to_async(_documents)(),
        "upload_form": UploadForm() if settings.UPLOADS_ENABLED else None,
        "examples": EXAMPLE_QUERIES,
    }
    return TemplateResponse(request, "search/search.html", context)


@require_POST
def upload_view(request: HttpRequest) -> HttpResponse:
    if not settings.UPLOADS_ENABLED:
        raise PermissionDenied("Uploads are turned off on this server.")
    form = UploadForm(request.POST, request.FILES)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("search:home")

    upload = form.cleaned_data["file"]
    try:
        document = ingest_bytes(upload.read(), upload.name, title=form.cleaned_data["title"])
    except DuplicateDocument as exc:
        messages.info(request, str(exc))
        return redirect(exc.document)
    except ExtractionError as exc:
        messages.error(request, str(exc))
        return redirect("search:home")

    chunk_count = document.chunks.count()
    messages.success(request, f"Indexed '{document.title}' as {chunk_count} searchable chunks.")
    return redirect(document)


def document_view(request: HttpRequest, pk: int) -> HttpResponse:
    document = get_object_or_404(Document, pk=pk)
    chunks = document.chunks.only("index", "page_number", "text")
    return TemplateResponse(
        request, "search/document.html", {"document": document, "chunks": chunks}
    )
