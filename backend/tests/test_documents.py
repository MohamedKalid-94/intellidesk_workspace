import pytest
from fastapi.testclient import TestClient

import db
from auth import get_access_token, get_current_user
from main import app
from routers import documents
from tests.pdf_helper import build_pdf

PROJECT = "11111111-1111-1111-1111-111111111111"
URL = "/api/documents"
client = TestClient(app)


@pytest.fixture(autouse=True)
def signed_in():
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "u1", "email": "u@x.com"}
    app.dependency_overrides[get_access_token] = lambda: "user-token"
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def stored(monkeypatch):
    saved = {}

    async def fake_embed(chunks, task_type="RETRIEVAL_DOCUMENT"):
        saved["task_type"] = task_type
        return [[0.0] * 768 for _ in chunks]

    async def fake_replace(token, project_id, file_name, rows):
        saved.update(token=token, project_id=project_id, file_name=file_name, rows=rows)

    monkeypatch.setattr(documents, "embed", fake_embed)
    monkeypatch.setattr(db, "replace_document", fake_replace)
    return saved


def upload(data: bytes, name="notes.pdf", project=PROJECT):
    form = {"project_id": project} if project else {}
    return client.post(URL, files={"file": (name, data, "application/pdf")}, data=form)


def test_upload_stores_chunks_for_the_signed_in_user(stored):
    response = upload(build_pdf("Light and Reflection"))
    assert response.status_code == 201
    assert response.json() == {"file_name": "notes.pdf", "pages": 1, "chunks": 1}
    assert stored["token"] == "user-token" and stored["project_id"] == PROJECT
    assert stored["task_type"] == "RETRIEVAL_DOCUMENT"
    row = stored["rows"][0]
    assert row["chunk_index"] == 0 and row["file_name"] == "notes.pdf" and "Reflection" in row["content"]
    assert len(row["embedding"]) == 768 and row["embedding_model"] == documents.EMBED_MODEL


def test_the_page_count_is_reported(stored):
    assert upload(build_pdf("Page one", "Page two")).json()["pages"] == 2


def test_a_renamed_text_file_is_rejected_by_content(stored):
    assert upload(b"hello, I am not a pdf", "fake.pdf").status_code == 415


def test_oversized_files_are_rejected(stored):
    assert upload(b"%PDF-" + b"0" * (documents.MAX_BYTES + 1)).status_code == 413


def test_a_broken_pdf_is_a_friendly_422(stored):
    response = upload(b"%PDF-1.4 this is not really a pdf")
    assert response.status_code == 422 and "could not be read" in response.json()["detail"]


def test_a_pdf_with_no_text_is_a_friendly_422(stored):
    assert upload(build_pdf("")).status_code == 422


def test_a_document_with_too_many_chunks_is_refused_before_embedding(stored, monkeypatch):
    monkeypatch.setattr(documents, "MAX_CHUNKS", 1)
    monkeypatch.setattr(documents, "chunk_text", lambda text: ["a", "b"])
    assert upload(build_pdf("hi")).status_code == 413
    assert "task_type" not in stored  # nothing was embedded, so no quota was spent


def test_file_names_are_cleaned(stored):
    upload(build_pdf("hi"), "..\\..\\evil name<>.pdf")
    assert stored["file_name"] == "evil name__.pdf"


def test_a_project_id_is_required(stored):
    assert upload(build_pdf("hi"), project=None).status_code == 422


def test_database_refusal_becomes_403(monkeypatch):
    async def fake_embed(chunks, task_type="RETRIEVAL_DOCUMENT"):
        return [[0.0] * 768 for _ in chunks]

    async def denied(*args, **kwargs):
        raise db.DatabaseError("Permission denied")

    monkeypatch.setattr(documents, "embed", fake_embed)
    monkeypatch.setattr(db, "replace_document", denied)
    assert upload(build_pdf("hi")).status_code == 403


def test_embedding_outage_becomes_503(monkeypatch):
    async def down(chunks, task_type="RETRIEVAL_DOCUMENT"):
        raise documents.EmbeddingError("down")

    monkeypatch.setattr(documents, "embed", down)
    assert upload(build_pdf("hi")).status_code == 503


def test_no_token_means_401():
    app.dependency_overrides.clear()
    assert upload(build_pdf("hi")).status_code == 401


def test_the_browsers_preflight_for_an_upload_is_allowed():
    response = client.options(
        URL,
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"