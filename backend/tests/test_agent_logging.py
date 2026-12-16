import asyncio
import logging

from services import agent
from tests.fakes import FakeGemini, call_reply, text_reply

PROJECT = "11111111-1111-1111-1111-111111111111"


def run(monkeypatch, replies, **kwargs):
    monkeypatch.setattr(agent, "_client", FakeGemini(replies))
    return asyncio.run(agent.run_agent("do it", **kwargs))


def test_a_failing_tool_is_logged_without_the_token(monkeypatch, caplog):
    async def boom(name, args):
        raise RuntimeError("failed with REAL_TOKEN inside")

    monkeypatch.setattr(agent, "call_tool", boom)
    with caplog.at_level(logging.WARNING, logger="services.agent"):
        run(
            monkeypatch,
            [call_reply("create_task", {"title": "x"}), text_reply("sorry")],
            access_token="REAL_TOKEN",
            project_id=PROJECT,
        )
    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "Tool create_task failed" in logged and "[redacted]" in logged and "REAL_TOKEN" not in logged


def test_a_tool_the_model_invents_is_logged(monkeypatch, caplog):
    with caplog.at_level(logging.WARNING, logger="services.agent"):
        run(monkeypatch, [call_reply("delete_everything", {}), text_reply("ok")])
    assert "delete_everything" in " ".join(record.getMessage() for record in caplog.records)


def test_a_replacement_instruction_is_used_instead_of_the_default(monkeypatch):
    fake = FakeGemini([text_reply("hi")])
    monkeypatch.setattr(agent, "_client", fake)
    asyncio.run(agent.run_agent("do it", system_instruction="Custom rules."))
    assert fake.seen[0]["config"].system_instruction == "Custom rules."