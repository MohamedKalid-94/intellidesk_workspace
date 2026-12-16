import json

import pytest
from pydantic import ValidationError

from graph import planner as planner_module
from graph.planner import MAX_STEP_CHARS, MAX_STEPS, PLANNER_PROMPT, Plan, needs_plan, planner_node
from services import llm
from services.llm import StructuredOutputError
from tests import routing_eval
from tests.fakes import FakeLlm


# ---- 4.1.3: the shape of a plan ----
def test_a_plan_is_trimmed_and_keeps_its_order():
    assert Plan(steps=["  find the notes ", "summarise them"]).steps == ["find the notes", "summarise them"]


@pytest.mark.parametrize(
    "steps",
    [[], ["x"] * (MAX_STEPS + 1), ["fine", "   "], ["x" * (MAX_STEP_CHARS + 1)]],
    ids=["empty", "too many", "blank step", "step too long"],
)
def test_a_bad_plan_is_rejected(steps):
    with pytest.raises(ValidationError):
        Plan(steps=steps)


async def test_the_planner_fills_in_the_state_for_the_first_step(monkeypatch):
    async def fake(prompt, schema, **kwargs):
        return Plan(steps=["find", "summarise"])

    monkeypatch.setattr(planner_module, "acomplete_structured", fake)
    assert await planner_node({"goal": "do the job"}) == {
        "plan": ["find", "summarise"],
        "current_step": 0,
        "step_results": [],
        "draft": None,
        "verdict": None,
        "critique": None,
        "attempts": 0,
    }


async def test_the_planner_gets_the_goal_and_its_rules_and_is_not_creative(monkeypatch):
    seen = {}

    async def fake(prompt, schema, **kwargs):
        seen.update(prompt=prompt, schema=schema, **kwargs)
        return Plan(steps=["one"])

    monkeypatch.setattr(planner_module, "acomplete_structured", fake)
    await planner_node({"goal": "Summarise my notes"})
    assert seen["prompt"] == "Goal: Summarise my notes" and seen["schema"] is Plan
    assert seen["system_instruction"] == PLANNER_PROMPT and seen["temperature"] == 0.0


def test_the_planner_prompt_says_it_only_plans_and_names_every_real_tool():
    assert "You only plan" in PLANNER_PROMPT
    for name in routing_eval.VALID_TOOLS - {"none"}:
        assert name in PLANNER_PROMPT


async def test_unusable_output_is_surfaced_and_never_passed_on(monkeypatch):
    async def broken(prompt, schema, **kwargs):
        raise StructuredOutputError("the model did not return a valid Plan")

    monkeypatch.setattr(planner_module, "acomplete_structured", broken)
    with pytest.raises(StructuredOutputError):
        await planner_node({"goal": "do the job"})


# ---- 4.1.3 end to end: through the real structured-output call, with a scripted model ----
async def test_a_valid_reply_becomes_a_plan(monkeypatch):
    monkeypatch.setattr(llm, "_client", FakeLlm([json.dumps({"steps": ["find the report", "summarise it"]})]))
    assert (await planner_node({"goal": "x"}))["plan"] == ["find the report", "summarise it"]


async def test_a_plan_with_too_many_steps_is_asked_for_again(monkeypatch):
    fake = FakeLlm([json.dumps({"steps": [f"s{i}" for i in range(8)]}), json.dumps({"steps": ["one", "two"]})])
    monkeypatch.setattr(llm, "_client", fake)
    assert (await planner_node({"goal": "x"}))["plan"] == ["one", "two"]
    assert "previous reply was not valid" in fake.calls[1]["contents"]


async def test_two_invalid_replies_in_a_row_give_up(monkeypatch):
    monkeypatch.setattr(llm, "_client", FakeLlm(["not json", json.dumps({"steps": []})]))
    with pytest.raises(StructuredOutputError):
        await planner_node({"goal": "x"})

# ---- 4.1.4: which goals need a plan ----
NEEDS_A_PLAN = [
    "Summarise my notes and create a task for each difficult topic",
    "Read my spec, list the open questions, and add each as a task.",
    "Compare the latency target in our spec with typical industry targets.",
    "First find the report, then summarise it.",
    "Search for the latest Python version and add a task to upgrade.",
    "Extract every deadline from my contract and create a task for each one",
    "Plan my week around the deadlines in my notes.",
    "Please " + "go through the whole document carefully and report back " * 6,
]
CAN_BE_ANSWERED_DIRECTLY = [
    "What does my API spec say about rate limits?",
    "Summarise the PDF I uploaded.",
    "What is 15% of 840?",
    "Add a task called Book the demo room.",
    "Hello, how are you today?",
    "What is the current price of Bitcoin?",
    "Find the part of my notes that covers deployment.",
    "How many tasks are in this project?",
    "Thanks, that was really helpful!",
    "Who won the most recent FIFA World Cup?",
    "Look up the weather in Chennai.",
    "Write a short summary of the report.",
    "Is every task done?",
]


@pytest.mark.parametrize("goal", NEEDS_A_PLAN)
def test_multi_step_goals_get_a_plan(goal):
    assert needs_plan(goal) is True

@pytest.mark.parametrize("goal", CAN_BE_ANSWERED_DIRECTLY)
def test_simple_requests_skip_planning(goal):
    assert needs_plan(goal) is False