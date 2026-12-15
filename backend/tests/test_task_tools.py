import asyncio
import json

from fastmcp import Client

import db
from mcp_server import mcp

PROJECT = "11111111-1111-1111-1111-111111111111"


def call(name: str, args: dict) -> dict:
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool(name, args)

    return json.loads(asyncio.run(run()).content[0].text)


def test_blank_title_is_rejected_before_the_database_is_touched(monkeypatch):
    async def must_not_run(*args):
        raise AssertionError("the database should not be called")

    monkeypatch.setattr(db, "insert_task", must_not_run)
    result = call("create_task", {"title": "   ", "project_id": PROJECT, "access_token": "t"})
    assert result["ok"] is False and "title" in result["error"]


def test_bad_project_id_is_rejected():
    result = call("create_task", {"title": "x", "project_id": "not-a-uuid", "access_token": "t"})
    assert result == {"ok": False, "error": "There is no valid project selected."}


def test_title_is_trimmed_and_the_users_token_is_forwarded(monkeypatch):
    seen = {}

    async def fake_insert(token, project_id, title):
        seen.update(token=token, project_id=project_id, title=title)
        return {"id": "task-1", "title": title, "status": "todo"}

    monkeypatch.setattr(db, "insert_task", fake_insert)
    result = call("create_task", {"title": "  Revise chapter 3  ", "project_id": PROJECT, "access_token": "user-token"})

    assert result["ok"] is True and result["task"]["id"] == "task-1"
    assert seen == {"token": "user-token", "project_id": PROJECT, "title": "Revise chapter 3"}


def test_database_errors_become_friendly_results(monkeypatch):
    async def denied(token, project_id, title):
        raise db.DatabaseError("Permission denied")

    monkeypatch.setattr(db, "insert_task", denied)
    result = call("create_task", {"title": "x", "project_id": PROJECT, "access_token": "t"})
    assert result == {"ok": False, "error": "Permission denied"}


def test_get_project_tasks_lists_rows(monkeypatch):
    async def fake_list(token, project_id):
        assert (token, project_id) == ("t", PROJECT)
        return [{"id": "1", "title": "A", "status": "todo"}]

    monkeypatch.setattr(db, "list_tasks", fake_list)
    result = call("get_project_tasks", {"project_id": PROJECT, "access_token": "t"})
    assert result["ok"] is True and result["tasks"][0]["title"] == "A"