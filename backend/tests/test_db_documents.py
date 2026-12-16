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

def test_match_documents_calls_the_database_function(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url.path == "/rest/v1/rpc/match_documents"
        assert request.headers["apikey"] == "anon-key"
        assert request.headers["authorization"] == "Bearer user-token"
        assert json.loads(request.content) == {
            "query_embedding": [0.1, 0.2],
            "match_count": 5,
            "filter_project": PROJECT,
        }
        return httpx.Response(200, json=[{"file_name": "a.pdf", "similarity": 0.9}])

    serve(monkeypatch, handler)
    rows = asyncio.run(db.match_documents("user-token", [0.1, 0.2], PROJECT, 5))
    assert rows == [{"file_name": "a.pdf", "similarity": 0.9}]


@pytest.mark.parametrize("status", [401, 403])
def test_permission_problems_are_friendly_and_never_show_the_token(monkeypatch, status):
    serve(monkeypatch, lambda request: httpx.Response(status, json={"code": "42501"}))
    with pytest.raises(db.DatabaseError, match="Permission denied") as excinfo:
        asyncio.run(db.match_documents("secret-token", [0.1], PROJECT, 3))
    assert "secret-token" not in str(excinfo.value)