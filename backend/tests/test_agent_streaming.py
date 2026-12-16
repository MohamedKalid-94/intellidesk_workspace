from types import SimpleNamespace

import pytest
from google.genai import errors
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from services import agent
from tests.fakes import FakeGemini, blocked_reply, stream_call, stream_reply, stream_thought, text_reply


def busy():
    return errors.ServerError(503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})


def refused(code):
    return errors.ClientError(code, {"error": {"code": code, "message": "no", "status": "REFUSED"}})


@pytest.fixture
def screen(monkeypatch):
    """Collects everything the agent sends to the screen."""
    seen = SimpleNamespace(text=[], status=[])
    monkeypatch.setattr(agent, "emit_text", seen.text.append)
    monkeypatch.setattr(agent, "emit_status", lambda action, label, **extra: seen.status.append((action, label, extra)))
    return seen


@pytest.fixture
def waits(monkeypatch):
    waited = []

    async def fake_sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(agent.asyncio, "sleep", fake_sleep)
    return waited


async def run(monkeypatch, replies, **kwargs):
    fake = FakeGemini(replies)
    monkeypatch.setattr(agent, "_client", fake)
    return fake, await agent.run_agent("do it", **kwargs)


async def test_a_direct_answer_is_streamed_piece_by_piece(monkeypatch, screen):
    _, answer = await run(monkeypatch, [stream_reply("Hel", "lo ", "there")], stream_text=True)
    assert screen.text == ["Hel", "lo ", "there"] and answer == "Hello there"


async def test_without_streaming_nothing_is_sent_to_the_screen(monkeypatch, screen):
    _, answer = await run(monkeypatch, [text_reply("Hello")])
    assert screen.text == [] and answer == "Hello"


async def test_a_tool_round_is_announced_and_the_answer_after_it_is_streamed(monkeypatch, screen):
    fake, answer = await run(
        monkeypatch,
        [stream_call("calculator", {"expression": "840 * 15 / 100"}), stream_reply("It is ", "126.")],
        stream_text=True,
    )
    assert answer == "It is 126." and screen.text == ["It is ", "126."]
    assert screen.status == [("tool_call", "Calculating…", {"name": "calculator"})]
    history = fake.seen[1]["contents"]
    assert history[-2].parts[0].function_call.name == "calculator"  # the model's own request goes back to it
    assert history[-1].parts[0].function_response.response == {"result": "126.0"}


async def test_the_status_never_contains_what_the_model_sent_to_the_tool(monkeypatch, screen):
    await run(
        monkeypatch,
        [stream_call("calculator", {"expression": "840 * 15 / 100"}), stream_reply("done")],
        stream_text=True,
    )
    assert "840" not in str(screen.status)


async def test_a_unknown_tool_shows_no_status(monkeypatch, screen):
    await run(monkeypatch, [stream_call("delete_everything", {}), stream_reply("ok")], stream_text=True)
    assert screen.status == []


async def test_the_models_private_reasoning_is_never_shown_or_returned(monkeypatch, screen):
    _, answer = await run(monkeypatch, [[*stream_thought("secret reasoning"), *stream_reply("Final")]], stream_text=True)
    assert screen.text == ["Final"] and answer == "Final"


async def test_text_the_model_writes_before_asking_for_a_tool_is_shown_too(monkeypatch, screen):
    _, answer = await run(
        monkeypatch,
        [[*stream_reply("Let me check. "), *stream_call("calculator", {"expression": "1 + 1"})], stream_reply("It is 2.")],
        stream_text=True,
    )
    assert screen.text == ["Let me check. ", "It is 2."] and answer == "It is 2."


async def test_an_empty_stream_shows_the_fallback_message(monkeypatch, screen):
    _, answer = await run(monkeypatch, [[]], stream_text=True)
    assert answer == agent.NO_ANSWER and screen.text == [agent.NO_ANSWER]


async def test_a_blocked_reply_without_streaming_returns_the_fallback_quietly(monkeypatch, screen):
    _, answer = await run(monkeypatch, [blocked_reply()])
    assert answer == agent.NO_ANSWER and screen.text == []


async def test_the_round_limit_message_is_shown_when_streaming(monkeypatch, screen):
    replies = [stream_call("calculator", {"expression": "1 + 1"}), stream_call("calculator", {"expression": "1 + 1"})]
    _, answer = await run(monkeypatch, replies, stream_text=True, max_rounds=2)
    assert answer == agent.LIMIT_REACHED and screen.text == [agent.LIMIT_REACHED]


# ---- a busy provider: retried, but never after something was shown ----
async def test_a_busy_provider_is_retried_when_streaming(monkeypatch, screen, waits):
    fake, answer = await run(monkeypatch, [busy(), stream_reply("ok")], stream_text=True)
    assert answer == "ok" and len(fake.seen) == 2 and waits == [1]


async def test_a_busy_provider_is_retried_when_not_streaming(monkeypatch, screen, waits):
    fake, answer = await run(monkeypatch, [busy(), busy(), text_reply("ok")])
    assert answer == "ok" and len(fake.seen) == 3 and waits == [1, 2]


async def test_a_wrong_model_name_fails_at_once(monkeypatch, screen, waits):
    monkeypatch.setattr(agent, "_client", FakeGemini([refused(404)]))
    with pytest.raises(RuntimeError, match="LLM request failed"):
        await agent.run_agent("do it", stream_text=True)
    assert waits == []


async def test_a_failure_after_text_was_shown_is_raised_not_retried(monkeypatch, screen, waits):
    fake = FakeGemini([[*stream_reply("Hel"), busy()]])
    monkeypatch.setattr(agent, "_client", fake)
    with pytest.raises(RuntimeError, match="LLM request failed"):
        await agent.run_agent("do it", stream_text=True)
    assert screen.text == ["Hel"] and len(fake.seen) == 1 and waits == []


# ---- the events really travel through LangGraph's own stream ----
class OneNodeState(TypedDict, total=False):
    answer: str


async def test_the_announcements_and_text_reach_a_graph_stream(monkeypatch):
    monkeypatch.setattr(
        agent,
        "_client",
        FakeGemini([stream_call("calculator", {"expression": "840 * 15 / 100"}), stream_reply("It is ", "126.")]),
    )

    async def node(state):
        return {"answer": await agent.run_agent("What is 15% of 840?", stream_text=True)}

    builder = StateGraph(OneNodeState)
    builder.add_node("only", node)
    builder.add_edge(START, "only")
    builder.add_edge("only", END)

    events = [event async for event in builder.compile().astream({}, stream_mode="custom")]

    assert events == [
        {"kind": "status", "action": "tool_call", "label": "Calculating…", "name": "calculator"},
        {"kind": "text", "delta": "It is "},
        {"kind": "text", "delta": "126."},
    ]