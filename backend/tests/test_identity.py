import asyncio

from services.agent import HIDDEN_ARGS, _declaration, _inject, _is_available, _schema, _scrub, _visible_schema
from services.mcp_client import list_tools

CONTEXT = {"access_token": "REAL_TOKEN", "project_id": "REAL_PROJECT"}
NOTHING = {"access_token": None, "project_id": None}


def _tools():
    return {t.name: t for t in asyncio.run(list_tools())}


def test_the_model_never_sees_hidden_arguments():
    for tool in _tools().values():
        visible = _visible_schema(_schema(tool))
        assert not set(visible["properties"]) & set(HIDDEN_ARGS)
        assert not set(visible["required"]) & set(HIDDEN_ARGS)


def test_create_task_shows_only_the_title():
    visible = _visible_schema(_schema(_tools()["create_task"]))
    assert set(visible["properties"]) == {"title"} and visible["required"] == ["title"]


def test_document_search_shows_only_the_question_and_how_many_passages():
    visible = _visible_schema(_schema(_tools()["search_workspace_documents"]))
    assert set(visible["properties"]) == {"query", "top_k"} and visible["required"] == ["query"]


def test_project_tools_are_offered_only_with_a_project_and_a_token():
    tools = _tools()
    for name in ("create_task", "get_project_tasks", "search_workspace_documents"):
        assert not _is_available(tools[name], NOTHING)
        assert not _is_available(tools[name], {"access_token": "t", "project_id": None})
        assert not _is_available(tools[name], {"access_token": None, "project_id": "p"})
        assert _is_available(tools[name], CONTEXT)
    assert _is_available(tools["calculator"], NOTHING)  # tools without hidden arguments are always on


def test_host_overrides_identity_chosen_by_the_model_and_drops_unknown_fields():
    schema = _schema(_tools()["search_workspace_documents"])
    forged = {"query": "x", "top_k": 3, "project_id": "ATTACKER_PROJECT", "access_token": "FORGED", "user_id": "ALICE"}
    assert _inject(schema, forged, CONTEXT) == {
        "query": "x",
        "top_k": 3,
        "project_id": "REAL_PROJECT",
        "access_token": "REAL_TOKEN",
    }


def test_a_tool_with_no_visible_arguments_declares_no_parameters():
    assert _declaration(_tools()["get_project_tasks"]).parameters_json_schema is None


def test_tokens_are_scrubbed_from_error_text():
    assert "REAL_TOKEN" not in _scrub("bad input REAL_TOKEN here", CONTEXT)
    assert _scrub("no token here", NOTHING) == "no token here"