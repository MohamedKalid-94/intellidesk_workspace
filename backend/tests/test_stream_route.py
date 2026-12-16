import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from auth import get_access_token, get_current_user
from main import app
from routers import stream
from routers.stream import ChatMessage, Part, StreamRequest, extract_last_user_text

FIXTURE = Path(__file__).resolve().parents[2] / "frontend" / "utils" / "fixtures" / "stream-sample.sse"
PROJECT = "11111111-1111-1111-1111-111111111111"
URL = "/api/chat/stream"
client = TestClient(app)


def body(text="Hello", **extra):
    return {"messages": [{"role": "user", "parts": [{"type": "text", "text": text}]}], **extra}


def parse(wire: str) -> list:
    """Split the stream the way a browser does: messages end at a blank line, each starts with 'data: '."""
    events = []
    for block in wire.split("\n\n"):
        if block:
            assert block.startswith("data: "), block
            data = block[len("data: "):]
            events.append(data if data == "[DONE]" else json.loads(data))
    return events


@pytest.fixture(autouse=True)
def signed_in():
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "u1", "email": "u@x.com"}
    app.dependency_overrides[get_access_token] = lambda: "user-token"
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def graph(monkeypatch):
    """Replaces the whole agent graph with a script of events, and records how it was called."""
    run = SimpleNamespace(calls={}, events=[], error=None)

    async def fake(goal, access_token=None, project_id=None):
        run.calls.update(goal=goal, access_token=access_token, project_id=project_id)
        for event in run.events:
            yield event
        if run.error:
            raise run.error

    monkeypatch.setattr(stream, "stream_graph", fake)
    return run


STATUS = {"kind": "status", "action": "node", "label": "Planning…"}


def text(delta):
    return {"kind": "text", "delta": delta}


# ---- reading the request ----
def message(role, *parts, content=None):
    return ChatMessage(role=role, parts=[Part(type=t, text=x) for t, x in parts], content=content)


def test_the_text_of_the_last_user_message_is_used():
    request = StreamRequest(messages=[message("user", ("text", "first")), message("assistant", ("text", "reply")), message("user", ("text", "  second  "))])
    assert extract_last_user_text(request) == "second"


def test_pieces_of_text_are_joined_and_other_part_types_are_ignored():
    request = StreamRequest(messages=[message("user", ("text", "Hel"), ("file", "ignored"), ("text", "lo"))])
    assert extract_last_user_text(request) == "Hello"


def test_older_clients_that_send_plain_content_still_work():
    assert extract_last_user_text(StreamRequest(messages=[message("user", content="Hi there")])) == "Hi there"


def test_a_request_with_no_user_message_gives_nothing():
    assert extract_last_user_text(StreamRequest(messages=[message("assistant", ("text", "hi"))])) == ""


# ---- refusing bad requests before streaming starts ----
@pytest.mark.parametrize("payload", [{"messages": []}, {}, body("   "), body("x", projectId="not-a-uuid"), {"messages": [{"role": "assistant", "parts": []}]}])
def test_bad_requests_are_refused_with_422(graph, payload):
    assert client.post(URL, json=payload).status_code == 422 and graph.calls == {}


def test_a_message_that_is_too_long_is_refused(graph):
    assert client.post(URL, json=body("x" * (stream.MAX_GOAL_CHARS + 1))).status_code == 422


def test_no_token_means_401():
    app.dependency_overrides.clear()
    assert client.post(URL, json=body()).status_code == 401


# ---- the wire format ----
def test_the_headers_ask_every_proxy_not_to_hold_the_messages_back(graph):
    response = client.post(URL, json=body())
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache, no-transform"
    assert response.headers["x-accel-buffering"] == "no"
    assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"
    assert "content-encoding" not in response.headers  # compression would make a proxy wait for the whole answer


def test_a_run_becomes_the_documented_sequence_of_messages(graph):
    graph.events = [STATUS, text("Hel"), text("lo")]

    events = parse(client.post(URL, json=body()).text)

    assert [e["type"] if isinstance(e, dict) else e for e in events] == [
        "start", "data-status", "text-start", "text-delta", "text-delta", "data-status", "text-end", "finish", "[DONE]",
    ]
    assert events[1] == {"type": "data-status", "data": {"action": "node", "label": "Planning…"}, "transient": True}
    start, begin, first, second, end = events[0], events[2], events[3], events[4], events[6]
    assert start["messageId"]
    assert begin["id"] == first["id"] == second["id"] == end["id"]
    assert (first["delta"], second["delta"]) == ("Hel", "lo")
    assert events[5] == {"type": "data-status", "data": {"action": "done"}, "transient": True}


def test_the_text_part_starts_only_when_there_is_text(graph):
    graph.events = [STATUS]
    types_seen = [e["type"] for e in parse(client.post(URL, json=body()).text) if isinstance(e, dict)]
    assert "text-start" not in types_seen and "text-end" not in types_seen and types_seen[-1] == "finish"


def test_status_events_lose_their_internal_kind_marker_and_unknown_kinds_are_ignored(graph):
    graph.events = [{"kind": "status", "action": "plan", "label": "Plan ready: 2 steps", "steps": ["a", "b"]}, {"kind": "mystery", "x": 1}]
    events = [e for e in parse(client.post(URL, json=body()).text) if isinstance(e, dict)]
    assert events[1]["data"] == {"action": "plan", "label": "Plan ready: 2 steps", "steps": ["a", "b"]}
    assert not any("mystery" in json.dumps(e) for e in events)


def test_text_in_any_language_arrives_intact(graph):
    graph.events = [text("வணக்கம் "), text("مرحبا ✓")]
    response = client.post(URL, json=body())
    assert "வணக்கம் " in response.content.decode("utf-8") and "\\u" not in response.text
    assert [e["delta"] for e in parse(response.text) if isinstance(e, dict) and e["type"] == "text-delta"] == ["வணக்கம் ", "مرحبا ✓"]


# ---- what the run is given ----
def test_the_users_token_message_and_project_are_passed_to_the_run(graph):
    client.post(URL, json=body("Summarise my notes", projectId=PROJECT))
    assert graph.calls == {"goal": "Summarise my notes", "access_token": "user-token", "project_id": PROJECT}


def test_the_project_is_optional(graph):
    client.post(URL, json=body())
    assert graph.calls["project_id"] is None


# ---- failures ----
def test_a_failure_mid_run_ends_cleanly_with_a_friendly_message_and_no_details(graph):
    graph.events = [text("Partial ")]
    graph.error = RuntimeError("secret internal detail: postgres password")

    wire = client.post(URL, json=body()).text
    events = parse(wire)

    assert "secret internal detail" not in wire
    error = next(e for e in events if isinstance(e, dict) and e["type"] == "error")
    assert error["errorText"] == stream.FRIENDLY_ERROR
    assert [e["type"] if isinstance(e, dict) else e for e in events][-4:] == ["data-status", "text-end", "finish", "[DONE]"]


def test_a_failure_before_any_text_still_clears_the_status(graph):
    graph.error = RuntimeError("boom")
    events = [e for e in parse(client.post(URL, json=body()).text) if isinstance(e, dict)]
    assert [e["type"] for e in events] == ["start", "error", "data-status", "finish"]
    assert events[2]["data"] == {"action": "done"}


# ---- the contract shared with the browser code ----
def test_the_stream_matches_the_recorded_sample_the_frontend_is_tested_against(graph, monkeypatch):
    ids = iter(["text-id-1", "message-id-1"])  # the text id is made first, then the message id
    monkeypatch.setattr(stream.uuid, "uuid4", lambda: next(ids))
    graph.events = [
        {"kind": "status", "action": "node", "label": "Planning…"},
        {"kind": "status", "action": "plan", "label": "Plan ready: 2 steps", "steps": ["Find the notes", "Summarise them"]},
        {"kind": "status", "action": "node", "label": "Working on step 1 of 2", "step": 1, "total": 2},
        {"kind": "status", "action": "tool_call", "label": "Reading your documents…", "name": "search_workspace_documents"},
        {"kind": "status", "action": "retry", "label": "Fixing an issue…"},
        {"kind": "status", "action": "node", "label": "Writing the answer…"},
        text("The notes "),
        text("say "),
        text("வணக்கம் ✓"),
    ]
    actual = client.post(URL, json=body()).content.decode("utf-8")

    if os.environ.get("UPDATE_FIXTURE"):
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(actual, encoding="utf-8", newline="")
    assert FIXTURE.read_text(encoding="utf-8") == actual