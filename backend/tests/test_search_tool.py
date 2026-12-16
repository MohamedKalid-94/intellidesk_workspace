import asyncio
import json

import pytest
from fastmcp import Client

import db
import mcp_server
from mcp_server import mcp
from services.embeddings import EmbeddingError

PROJECT = "11111111-1111-1111-1111-111111111111"


def row(similarity, file_name="spec.pdf", chunk_index=0, content="Some passage."):
    return {"id": 1, "file_name": file_name, "chunk_index": chunk_index, "content": content, "similarity": similarity}


def call(args: dict) -> dict:
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool("search_workspace_documents", args)

    return json.loads(asyncio.run(run()).content[0].text)


@pytest.fixture
def seen(monkeypatch):
    record = {}

    async def fake_embed(texts, task_type="RETRIEVAL_DOCUMENT"):
        record["embedded"] = (texts, task_type)
        return [[0.5] * 768]

    async def fake_match(token, embedding, project_id, top_k):
        record["match"] = {"token": token, "project_id": project_id, "top_k": top_k, "size": len(embedding)}
        return record.get("rows", [])

    monkeypatch.setattr(mcp_server, "embed", fake_embed)
    monkeypatch.setattr(db, "match_documents", fake_match)
    return record


def ask(**overrides):
    args = {"query": "rate limits", "project_id": PROJECT, "access_token": "user-token"} | overrides
    return call(args)


def test_only_relevant_passages_come_back_in_order_and_are_trimmed(seen):
    seen["rows"] = [row(0.912345, content="x" * 2000, chunk_index=3), row(0.6, chunk_index=4), row(0.4, chunk_index=5)]
    result = ask()
    assert result["ok"] is True
    assert [p["chunk_index"] for p in result["passages"]] == [3, 4]
    assert result["passages"][0]["similarity"] == 0.912
    assert result["passages"][0]["file_name"] == "spec.pdf" and len(result["passages"][0]["content"]) == 1200


def test_nothing_relevant_is_a_clear_empty_result(seen):
    seen["rows"] = [row(0.3), row(0.2)]
    result = ask()
    assert result["ok"] is True and result["passages"] == [] and "No relevant passages" in result["note"]


def test_the_question_is_embedded_as_a_query_and_searched_as_the_user(seen):
    ask(query="  what is the rate limit?  ")
    assert seen["embedded"] == (["what is the rate limit?"], "RETRIEVAL_QUERY")
    assert seen["match"] == {"token": "user-token", "project_id": PROJECT, "top_k": 5, "size": 768}


@pytest.mark.parametrize("asked, used", [(50, 10), (0, 1), (-3, 1), (7, 7)])
def test_top_k_is_kept_in_range(seen, asked, used):
    ask(top_k=asked)
    assert seen["match"]["top_k"] == used


def test_a_blank_question_is_refused_before_anything_is_spent(seen):
    result = ask(query="   ")
    assert result["ok"] is False and "embedded" not in seen


def test_a_bad_project_is_refused(seen):
    result = ask(project_id="not-a-uuid")
    assert result == {"ok": False, "error": "There is no valid project selected."}


def test_an_embedding_outage_is_a_friendly_error(seen, monkeypatch):
    async def down(texts, task_type="RETRIEVAL_DOCUMENT"):
        raise EmbeddingError("down")

    monkeypatch.setattr(mcp_server, "embed", down)
    assert ask() == {"ok": False, "error": "Searching the documents is temporarily unavailable."}


def test_a_permission_problem_is_reported_without_details(seen, monkeypatch):
    async def denied(token, embedding, project_id, top_k):
        raise db.DatabaseError("Permission denied")

    monkeypatch.setattr(db, "match_documents", denied)
    assert ask() == {"ok": False, "error": "Permission denied"}