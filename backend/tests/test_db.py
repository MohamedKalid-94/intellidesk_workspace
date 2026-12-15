import asyncio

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


def test_insert_task_sends_the_users_token_and_returns_the_new_row(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/rest/v1/tasks"
        assert request.headers["apikey"] == "anon-key"
        assert request.headers["authorization"] == "Bearer user-token"
        assert request.headers["prefer"] == "return=representation"
        assert request.read() == b'{"project_id":"%s","title":"Revise"}' % PROJECT.encode()
        return httpx.Response(201, json=[{"id": "t1", "title": "Revise", "status": "todo"}])

    serve(monkeypatch, handler)
    task = asyncio.run(db.insert_task("user-token", PROJECT, "Revise"))
    assert task["id"] == "t1"


def test_list_tasks_filters_by_project(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/rest/v1/tasks"
        assert request.url.params["project_id"] == f"eq.{PROJECT}"
        assert request.url.params["order"] == "created_at.desc"
        assert request.url.params["limit"] == "50"
        return httpx.Response(200, json=[{"id": "t1"}])

    serve(monkeypatch, handler)
    assert asyncio.run(db.list_tasks("user-token", PROJECT)) == [{"id": "t1"}]


@pytest.mark.parametrize("status", [401, 403])
def test_permission_errors_become_a_friendly_message(monkeypatch, status):
    serve(monkeypatch, lambda request: httpx.Response(status, json={"code": "42501"}))
    with pytest.raises(db.DatabaseError, match="Permission denied") as excinfo:
        asyncio.run(db.insert_task("secret-token", PROJECT, "x"))
    assert "secret-token" not in str(excinfo.value)


def test_other_server_errors_are_reported_without_details(monkeypatch):
    serve(monkeypatch, lambda request: httpx.Response(500, text="internal stack trace"))
    with pytest.raises(db.DatabaseError, match="rejected") as excinfo:
        asyncio.run(db.list_tasks("t", PROJECT))
    assert "stack trace" not in str(excinfo.value)


def test_unreachable_database_is_reported(monkeypatch):
    def handler(request):
        raise httpx.ConnectError("no route")

    serve(monkeypatch, handler)
    with pytest.raises(db.DatabaseError, match="could not be reached"):
        asyncio.run(db.list_tasks("t", PROJECT))