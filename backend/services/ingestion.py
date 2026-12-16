from io import BytesIO
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

MAX_PAGES = 100
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

class IngestionError(Exception):
    """A problem with the uploaded file that is safe to show to the user."""

def chunk_text(text: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    return [chunk.strip() for chunk in splitter.split_text(text) if chunk.strip()]

def is_pdf(data: bytes) -> bool:
    """Check the file's first bytes, not its name or the type the browser claims."""
    return data[:5] == b"%PDF-"

def extract_text(data: bytes) -> tuple[str, int]:
    """Return the text of a PDF and its page count."""
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise IngestionError("This PDF is password-protected.")
        page_count = len(reader.pages)
        if page_count > MAX_PAGES:
            raise IngestionError(f"This PDF has more than {MAX_PAGES} pages.")
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError("This file could not be read as a PDF.") from exc

    text = "\n\n".join(page for page in pages if page)
    if not text:
        raise IngestionError("No readable text found. Scanned PDFs need OCR, which is not supported.")
    return text, page_count