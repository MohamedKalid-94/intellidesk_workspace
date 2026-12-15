import asyncio

import pytest

from services import agent
from tests.fakes import FakeGemini, blocked_reply, call_reply, empty_reply, text_reply


def run(monkeypatch, replies, prompt="do it", **kwargs):
    fake = FakeGemini(replies)
    monkeypatch.setattr(agent, "_client", fake)
    return fake, asyncio.run(agent.run_agent(prompt, **kwargs))


def tool_result(fake, call_number):
    return fake.seen[call_number]["contents"][-1].parts[0].function_response.response


def test_a_question_that_needs_no_tool_is_answered_directly(monkeypatch):
    fake, answer = run(monkeypatch, [text_reply("Paris.")])
    assert answer == "Paris." and len(fake.seen) == 1


def test_the_model_is_told_which_tools_exist(monkeypatch):
    fake, _ = run(monkeypatch, [text_reply("hi")])
    names = {d.name for d in fake.seen[0]["config"].tools[0].function_declarations}
    assert {"calculator", "web_search"} <= names


def test_a_tool_call_is_run_and_its_result_goes_back_to_the_model(monkeypatch):
    fake, answer = run(
        monkeypatch,
        [call_reply("calculator", {"expression": "840 * 15 / 100"}), text_reply("It is 126.")],
    )
    assert answer == "It is 126."
    assert tool_result(fake, 1) == {"result": "126.0"}


def test_a_failing_tool_reports_the_error_instead_of_crashing(monkeypatch):
    fake, answer = run(monkeypatch, [call_reply("calculator", {"expression": "1 / 0"}), text_reply("Cannot divide by zero.")])
    assert answer == "Cannot divide by zero."
    assert "division by zero" in tool_result(fake, 1)["error"]


def test_an_unsafe_expression_is_refused_and_nothing_runs(monkeypatch):
    fake, _ = run(
        monkeypatch,
        [call_reply("calculator", {"expression": "__import__('os').system('echo hi')"}), text_reply("No.")],
    )
    assert "error" in tool_result(fake, 1)


def test_a_tool_the_model_invents_is_refused(monkeypatch):
    fake, _ = run(monkeypatch, [call_reply("delete_everything", {}), text_reply("ok")])
    assert tool_result(fake, 1) == {"error": "Unknown tool: delete_everything"}


def test_the_loop_stops_after_the_round_limit(monkeypatch):
    replies = [call_reply("calculator", {"expression": "1 + 1"}) for _ in range(5)]
    fake, answer = run(monkeypatch, replies, max_rounds=2)
    assert answer.startswith("I could not finish") and len(fake.seen) == 2


@pytest.mark.parametrize("reply", [empty_reply(), blocked_reply()])
def test_a_missing_or_blocked_answer_gets_a_polite_message(monkeypatch, reply):
    _, answer = run(monkeypatch, [reply])
    assert answer == agent.NO_ANSWER


@pytest.mark.live
def test_the_real_model_uses_the_calculator_for_maths():
    assert "126" in asyncio.run(agent.run_agent("What is 15% of 840?"))