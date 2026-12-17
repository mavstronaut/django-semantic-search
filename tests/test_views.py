import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from search.models import Document

from .conftest import minimal_pdf


@pytest.fixture
def client(client):
    client.defaults["HTTP_HOST"] = "localhost"
    return client


@pytest.mark.django_db
def test_home_page_lists_examples(client):
    response = client.get(reverse("search:home"))
    assert response.status_code == 200
    assert b"Form IR-7" in response.content


def test_search_page_shows_results(client, handbook):
    response = client.get(reverse("search:home"), {"q": "rent a locker", "mode": "hybrid"})
    assert response.status_code == 200
    assert response.context["hits"][0].document_title == "Storage Lockers"


def test_search_page_shows_empty_state(client, handbook, settings):
    settings.SEARCH_MIN_SIMILARITY = 0.99
    response = client.get(reverse("search:home"), {"q": "volcano eruption forecast"})
    assert response.context["hits"] == []
    assert b"Nothing in these documents answers that" in response.content


def test_query_is_escaped_in_the_page(client, handbook):
    response = client.get(reverse("search:home"), {"q": "<b>locker</b>"})
    assert b"<b>locker</b>" not in response.content


@pytest.mark.django_db
def test_upload_indexes_the_file_and_redirects_to_it(client):
    upload = SimpleUploadedFile("hours.pdf", minimal_pdf("Open late on Thursdays"))
    response = client.post(reverse("search:upload"), {"file": upload, "title": "Opening hours"})
    document = Document.objects.get()
    assert document.title == "Opening hours"
    assert response.status_code == 302
    assert response.url == document.get_absolute_url()
    page = client.get(response.url)
    assert b"Open late on Thursdays" in page.content


@pytest.mark.django_db
def test_upload_rejects_unsupported_files(client):
    upload = SimpleUploadedFile("deck.pptx", b"whatever")
    response = client.post(reverse("search:upload"), {"file": upload}, follow=True)
    assert not Document.objects.exists()
    assert b"pptx" in response.content


@pytest.mark.django_db
def test_upload_rejects_files_over_the_limit(client, settings):
    settings.UPLOAD_MAX_BYTES = 10
    upload = SimpleUploadedFile("big.txt", b"x" * 11)
    client.post(reverse("search:upload"), {"file": upload})
    assert not Document.objects.exists()


@pytest.mark.django_db
def test_upload_can_be_turned_off(client, settings):
    settings.UPLOADS_ENABLED = False
    upload = SimpleUploadedFile("a.txt", b"hello there")
    assert client.post(reverse("search:upload"), {"file": upload}).status_code == 403


def test_uploading_the_same_file_twice_goes_to_the_existing_document(client, handbook):
    from .conftest import HANDBOOK

    upload = SimpleUploadedFile("again.md", HANDBOOK["laser.md"].encode())
    response = client.post(reverse("search:upload"), {"file": upload})
    assert response.url == handbook["laser.md"].get_absolute_url()
    assert Document.objects.count() == 3


@pytest.mark.django_db
def test_missing_document_is_404(client):
    assert client.get("/documents/12345/").status_code == 404
