import asyncio

import db
from services import agent
from tests.fakes import FakeGemini, call_reply, text_reply

PROJECT = "11111111-1111-1111-1111-111111111111"


def declared(fake):
    return {d.name: d for d in fake.seen[0]["config"].tools[0].function_declarations}


def function_response(fake, call_number):
    return fake.seen[call_number]["contents"][-1].parts[0].function_response.response


def run(monkeypatch, replies, **kwargs):
    fake = FakeGemini(replies)
    monkeypatch.setattr(agent, "_client", fake)
    return fake, asyncio.run(agent.run_agent("do it", **kwargs))


def test_model_is_shown_the_project_tools_without_any_identity_arguments(monkeypatch):
    fake, _ = run(monkeypatch, [text_reply("hi")], access_token="REAL_TOKEN", project_id=PROJECT)
    tools = declared(fake)
    assert {"calculator", "web_search", "create_task", "get_project_tasks", "search_workspace_documents"} <= set(tools)
    assert set(tools["create_task"].parameters_json_schema["properties"]) == {"title"}
    assert set(tools["search_workspace_documents"].parameters_json_schema["properties"]) == {"query", "top_k"}
    assert tools["get_project_tasks"].parameters_json_schema is None


def test_project_tools_are_not_offered_without_a_project(monkeypatch):
    fake, _ = run(monkeypatch, [text_reply("hi")], access_token="REAL_TOKEN", project_id=None)
    tools = declared(fake)
    assert not {"create_task", "get_project_tasks", "search_workspace_documents"} & set(tools)
    assert {"calculator", "web_search"} <= set(tools)


def test_the_model_receives_the_routing_policy(monkeypatch):
    fake, _ = run(monkeypatch, [text_reply("hi")])
    assert fake.seen[0]["config"].system_instruction == agent.ROUTING_POLICY
    assert "[spec.pdf]" in agent.ROUTING_POLICY  # the citation style is shown by example


def test_identity_chosen_by_the_model_is_replaced_by_the_hosts(monkeypatch):
    saved = {}

    async def fake_insert(token, project_id, title):
        saved.update(token=token, project_id=project_id, title=title)
        return {"id": "t1", "title": title, "status": "todo"}

    monkeypatch.setattr(db, "insert_task", fake_insert)
    forged = {"title": "Revise chapter 3", "project_id": "ATTACKER", "access_token": "FORGED", "user_id": "ALICE"}
    fake, answer = run(
        monkeypatch,
        [call_reply("create_task", forged), text_reply("Added it.")],
        access_token="REAL_TOKEN",
        project_id=PROJECT,
    )

    assert answer == "Added it."
    assert saved == {"token": "REAL_TOKEN", "project_id": PROJECT, "title": "Revise chapter 3"}
    assert "REAL_TOKEN" not in str(function_response(fake, 1))


def test_document_search_is_run_as_the_user_in_the_open_project(monkeypatch):
    seen = {}

    async def fake_embed(texts, task_type="RETRIEVAL_DOCUMENT"):
        return [[0.1] * 768]

    async def fake_match(token, embedding, project_id, top_k):
        seen.update(token=token, project_id=project_id, top_k=top_k)
        return [{"file_name": "spec.pdf", "chunk_index": 0, "content": "100 per minute", "similarity": 0.9}]

    import mcp_server

    monkeypatch.setattr(mcp_server, "embed", fake_embed)
    monkeypatch.setattr(db, "match_documents", fake_match)
    forged = {"query": "rate limit", "project_id": "SOMEONE-ELSES", "access_token": "FORGED"}
    fake, _ = run(
        monkeypatch,
        [call_reply("search_workspace_documents", forged), text_reply("100 per minute [spec.pdf]")],
        access_token="REAL_TOKEN",
        project_id=PROJECT,
    )
    assert seen == {"token": "REAL_TOKEN", "project_id": PROJECT, "top_k": 5}
    assert "spec.pdf" in function_response(fake, 1)["result"]


def test_tool_errors_are_sent_back_without_the_token(monkeypatch):
    async def boom(name, args):
        raise RuntimeError("failed with REAL_TOKEN inside")

    monkeypatch.setattr(agent, "call_tool", boom)
    fake, _ = run(
        monkeypatch,
        [call_reply("create_task", {"title": "x"}), text_reply("sorry")],
        access_token="REAL_TOKEN",
        project_id=PROJECT,
    )
    error = function_response(fake, 1)["error"]
    assert "REAL_TOKEN" not in error and "[redacted]" in error


def test_a_tool_the_model_invents_is_refused(monkeypatch):
    fake, _ = run(monkeypatch, [call_reply("delete_everything", {}), text_reply("ok")])
    assert function_response(fake, 1) == {"error": "Unknown tool: delete_everything"}


def test_the_loop_stops_after_the_round_limit(monkeypatch):
    replies = [call_reply("calculator", {"expression": "1 + 1"}) for _ in range(5)]
    fake, answer = run(monkeypatch, replies, max_rounds=2)
    assert answer.startswith("I could not finish")
    assert len(fake.seen) == 2


def test_the_trace_lists_the_tools_in_the_order_they_were_asked_for(monkeypatch):
    trace = []
    replies = [
        call_reply("calculator", {"expression": "1 + 1"}),
        call_reply("calculator", {"expression": "2 + 2"}),
        text_reply("done"),
    ]
    run(monkeypatch, replies, trace=trace)
    assert trace == ["calculator", "calculator"]


def test_a_tool_that_needs_confirmation_is_not_run(monkeypatch):
    ran = []

    async def spy(name, args):
        ran.append(name)
        return "this should never be returned"

    monkeypatch.setattr(agent, "CONFIRM_REQUIRED", {"calculator"})
    monkeypatch.setattr(agent, "call_tool", spy)
    fake, _ = run(monkeypatch, [call_reply("calculator", {"expression": "1 + 1"}), text_reply("ask first")])

    assert ran == []
    assert "needs the user's confirmation" in function_response(fake, 1)["error"]