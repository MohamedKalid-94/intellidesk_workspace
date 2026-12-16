import asyncio
import json

import httpx
import pytest

import db

BASE = "https://example.supabase.co"
PROJECT = "11111111-1111-1111-1111-111111111111"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", BASE)
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-key")


def serve(monkeypatch, handler):
    """Make db.py talk to a fake server instead of the internet."""
    real = httpx.AsyncClient
    monkeypatch.setattr(
        db.httpx, "AsyncClient", lambda *a, **kw: real(*a, transport=httpx.MockTransport(handler), **kw)
    )


def test_replace_document_removes_the_old_upload_then_stores_new_chunks_in_batches(monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        seen.append((request.method, request.url.path, dict(request.url.params), len(body) if body else 0))
        assert request.headers["authorization"] == "Bearer user-token"
        return httpx.Response(204 if request.method == "DELETE" else 201)

    serve(monkeypatch, handler)
    asyncio.run(db.replace_document("user-token", PROJECT, "a.pdf", [{"chunk_index": i} for i in range(120)]))

    assert seen[0][:3] == ("DELETE", "/rest/v1/documents", {"project_id": f"eq.{PROJECT}", "file_name": "eq.a.pdf"})
    assert [(m, size) for m, _, _, size in seen[1:]] == [("POST", 50), ("POST", 50), ("POST", 20)]


def test_a_refused_insert_stops_the_remaining_batches(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.method)
        return httpx.Response(204) if request.method == "DELETE" else httpx.Response(403)

    serve(monkeypatch, handler)
    with pytest.raises(db.DatabaseError):
        asyncio.run(db.replace_document("t", PROJECT, "a.pdf", [{"i": i} for i in range(120)]))
    assert calls == ["DELETE", "POST"]