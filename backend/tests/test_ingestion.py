import pytest

from services.ingestion import IngestionError, extract_text, is_pdf
from tests.pdf_helper import build_pdf


def test_text_and_page_count_come_from_a_real_pdf():
    text, pages = extract_text(build_pdf("Hello IntelliDesk"))
    assert "Hello IntelliDesk" in text and pages == 1


def test_every_page_is_read():
    text, pages = extract_text(build_pdf("First page text", "Second page text"))
    assert pages == 2 and "First page text" in text and "Second page text" in text


def test_is_pdf_checks_the_first_bytes_not_the_name():
    assert is_pdf(build_pdf("x"))
    assert not is_pdf(b"just some text pretending to be a pdf")


def test_garbage_is_rejected_with_a_friendly_error():
    with pytest.raises(IngestionError, match="could not be read"):
        extract_text(b"%PDF-1.4 this is not really a pdf")


def test_a_pdf_with_no_text_is_rejected_as_possibly_scanned():
    with pytest.raises(IngestionError, match="Scanned PDFs"):
        extract_text(build_pdf(""))