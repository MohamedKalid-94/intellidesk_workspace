import pytest

from services.ingestion import IngestionError, chunk_text, extract_text, is_pdf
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

def test_chunks_respect_the_size_limit_and_overlap():
    text = " ".join(f"Sentence number {i:04d} talks about reflection." for i in range(200))
    chunks = chunk_text(text)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
    assert chunks[0][-40:] in chunks[1]  # the end of one chunk is repeated at the start of the next

def test_empty_text_gives_no_chunks():
    assert chunk_text("   \n\n  ") == []

def test_a_long_pdf_becomes_several_overlapping_chunks():
    text, _ = extract_text(build_pdf(" ".join(f"word{i:04d}" for i in range(600))))
    chunks = chunk_text(text)
    assert len(chunks) >= 4 and all(len(c) <= 1000 for c in chunks)
    assert chunks[1][:20] in chunks[0]  # the start of each chunk repeats the end of the one before