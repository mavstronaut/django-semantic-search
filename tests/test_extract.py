import pytest

from search.extract import ExtractionError, content_type_for, extract_pages

from .conftest import minimal_pdf


def test_pdf_text_is_extracted_per_page():
    pages = extract_pages("notice.pdf", minimal_pdf("Lockers are cleared on Fridays"))
    assert [page.number for page in pages] == [1]
    assert "Lockers are cleared on Fridays" in pages[0].text


def test_markdown_formatting_is_stripped():
    pages = extract_pages("doc.md", b"# Title\n\nSome **bold** text.")
    assert "**" not in pages[0].text
    assert "#" not in pages[0].text
    assert "bold" in pages[0].text


def test_a_file_named_pdf_that_is_not_a_pdf_is_rejected():
    with pytest.raises(ExtractionError):
        extract_pages("fake.pdf", b"just some text")


def test_unsupported_extension_is_rejected():
    with pytest.raises(ExtractionError):
        content_type_for("slides.pptx")


def test_text_that_is_not_utf8_is_rejected():
    with pytest.raises(ExtractionError):
        extract_pages("notes.txt", "café".encode("utf-16"))


def test_empty_file_is_rejected():
    with pytest.raises(ExtractionError, match="No readable text"):
        extract_pages("empty.txt", b"   \n  ")
