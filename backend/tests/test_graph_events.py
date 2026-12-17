import asyncio
import json

import pytest

from graph import auditor as auditor_module
from graph import planner as planner_module
from graph import synthesizer as synth_module
from graph import worker as worker_module
from graph.auditor import Verdict
from graph.build import stream_graph
from graph.planner import Plan
from services import agent
from services.llm import StructuredOutputError
from tests.fakes import FakeGemini, stream_call, stream_reply

COMPLEX_GOAL = "Summarise my notes and create a task for each difficult topic"
PASS = Verdict(verdict="PASS")
FAIL = Verdict(verdict="FAIL", critique="SECRET CRITIQUE TEXT")
ALLOWED_STATUS_KEYS = {"kind", "action", "label", "name", "steps", "step", "total"}


class Run:
    def __init__(self, steps, verdicts):
        self.steps = steps
        self.verdicts = list(verdicts)
        self.worker_prompts = []

    def next_verdict(self):
        return self.verdicts.pop(0) if len(self.verdicts) > 1 else self.verdicts[0]


def install(monkeypatch, run):
    async def plan(prompt, schema, **kwargs):
        return Plan(steps=run.steps)

    async def work(prompt, **kwargs):
        run.worker_prompts.append(prompt)
        return "SECRET DRAFT TEXT"

    async def judge(prompt, schema, **kwargs):
        return run.next_verdict()

    async def write(prompt, **kwargs):
        yield "FINAL "
        yield "ANSWER"

    monkeypatch.setattr(planner_module, "acomplete_structured", plan)
    monkeypatch.setattr(worker_module, "run_agent", work)
    monkeypatch.setattr(auditor_module, "acomplete_structured", judge)
    monkeypatch.setattr(synth_module, "astream", write)


async def collect(goal, **kwargs):
    return [event async for event in stream_graph(goal, **kwargs)]


def labels(events):
    return [e["label"] for e in events if e["kind"] == "status"]


def text(events):
    return "".join(e["delta"] for e in events if e["kind"] == "text")


async def test_a_two_step_run_announces_every_stage_then_streams_the_answer(monkeypatch):
    install(monkeypatch, Run(["find the notes", "summarise them"], [PASS]))

    events = await collect(COMPLEX_GOAL)

    assert labels(events) == [
        "Planning…", "Plan ready: 2 steps",
        "Working on step 1 of 2", "Checking the work…",
        "Working on step 2 of 2", "Checking the work…",
        "Writing the answer…",
    ]
    assert text(events) == "FINAL ANSWER"
    assert [e["kind"] for e in events][-2:] == ["text", "text"]  # the answer is the last thing to arrive
    plan_event = next(e for e in events if e.get("action") == "plan")
    assert plan_event["steps"] == ["find the notes", "summarise them"]
    worker_event = next(e for e in events if e["label"].startswith("Working on step 2") if e["kind"] == "status")
    assert (worker_event["step"], worker_event["total"]) == (2, 2)


async def test_a_step_that_never_passes_shows_each_retry_and_then_the_give_up(monkeypatch):
    install(monkeypatch, Run(["find the notes", "summarise them", "create the tasks"], [FAIL]))

    events = await collect(COMPLEX_GOAL)

    assert labels(events) == [
        "Planning…", "Plan ready: 3 steps",
        "Working on step 1 of 3", "Checking the work…", "Fixing an issue…",
        "Working on step 1 of 3", "Checking the work…", "Fixing an issue…",
        "Working on step 1 of 3", "Checking the work…", "Fixing an issue…",
        "A step could not be completed", "Writing the answer…",
    ]
    assert text(events) == "FINAL ANSWER"


async def test_nothing_private_is_ever_put_in_a_status_event(monkeypatch):
    run = Run(["find the notes", "summarise them"], [FAIL, PASS])
    install(monkeypatch, run)

    events = await collect(COMPLEX_GOAL, access_token="SECRET-TOKEN-123", project_id="PROJECT-1")

    wire = json.dumps(events)
    for secret in ("SECRET-TOKEN-123", "SECRET DRAFT TEXT", "SECRET CRITIQUE TEXT", "PROJECT-1"):
        assert secret not in wire
    assert all(set(e) <= ALLOWED_STATUS_KEYS for e in events if e["kind"] == "status")


async def test_a_workers_draft_is_never_sent_as_answer_text(monkeypatch):
    install(monkeypatch, Run(["find the notes"], [PASS]))
    events = await collect(COMPLEX_GOAL)
    assert "SECRET DRAFT TEXT" not in text(events)


async def test_a_simple_question_announces_its_tool_and_streams_the_answer(monkeypatch):
    fake = FakeGemini([stream_call("calculator", {"expression": "840 * 15 / 100"}), stream_reply("It is ", "126.")])
    monkeypatch.setattr(agent, "_client", fake)

    events = await collect("What is 15% of 840?")

    assert [e for e in events if e["kind"] == "status"] == [
        {"kind": "status", "action": "tool_call", "label": "Calculating…", "name": "calculator"}
    ]
    assert text(events) == "It is 126."


async def test_a_simple_question_with_no_tool_streams_without_any_status(monkeypatch):
    monkeypatch.setattr(agent, "_client", FakeGemini([stream_reply("Hello", " there")]))
    events = await collect("Hello, how are you today?")
    assert events == [{"kind": "text", "delta": "Hello"}, {"kind": "text", "delta": " there"}]


async def test_a_planner_that_fails_surfaces_after_its_first_announcement(monkeypatch):
    install(monkeypatch, Run(["a"], [PASS]))

    async def broken(prompt, schema, **kwargs):
        raise StructuredOutputError("no plan")

    monkeypatch.setattr(planner_module, "acomplete_structured", broken)
    seen = []
    with pytest.raises(StructuredOutputError):
        async for event in stream_graph(COMPLEX_GOAL):
            seen.append(event)
    assert labels(seen) == ["Planning…"]


async def test_stopping_the_reader_stops_the_work(monkeypatch):
    run = Run(["a"], [PASS])
    install(monkeypatch, run)
    cancelled = asyncio.Event()

    async def slow_plan(prompt, schema, **kwargs):
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    monkeypatch.setattr(planner_module, "acomplete_structured", slow_plan)

    events = stream_graph(COMPLEX_GOAL)
    first = await events.__anext__()
    assert first["label"] == "Planning…"
    await events.aclose()

    await asyncio.wait_for(cancelled.wait(), timeout=2)  # LangGraph cancels the running node a moment later
    assert run.worker_prompts == []