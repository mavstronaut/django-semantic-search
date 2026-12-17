import pytest

from search.extract import ExtractionError
from search.ingest import DuplicateDocument, guess_title, ingest_bytes
from search.models import Document

from .conftest import minimal_pdf


@pytest.mark.django_db
def test_ingest_creates_document_and_embedded_chunks():
    document = ingest_bytes(b"# Wood Shop\n\nWear eye protection. Clean the table saw.", "wood.md")
    assert document.title == "Wood Shop"
    assert document.content_type == "md"
    chunk = document.chunks.get()
    assert "eye protection" in chunk.text
    assert len(chunk.embedding) == 384


@pytest.mark.django_db
def test_ingest_pdf():
    document = ingest_bytes(minimal_pdf("Tool checkout lasts seven days"), "tools.pdf")
    assert document.page_count == 1
    assert document.chunks.get().page_number == 1


@pytest.mark.django_db
def test_same_bytes_twice_is_a_duplicate():
    first = ingest_bytes(b"Some text.", "a.txt")
    with pytest.raises(DuplicateDocument) as caught:
        ingest_bytes(b"Some text.", "b.txt")
    assert caught.value.document == first
    assert Document.objects.count() == 1


@pytest.mark.django_db
def test_unreadable_file_leaves_nothing_behind():
    with pytest.raises(ExtractionError):
        ingest_bytes(b"not a pdf", "scan.pdf")
    assert not Document.objects.exists()


def test_guess_title():
    assert guess_title("member_handbook-2026.txt", b"") == "Member handbook 2026"
    assert guess_title("notes.md", b"# Real Title\nbody") == "Real Title"
