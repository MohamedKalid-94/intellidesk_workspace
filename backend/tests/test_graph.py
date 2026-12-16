import logging
import re
import subprocess
import sys
from pathlib import Path
import os
import pytest
from langgraph.errors import GraphRecursionError

from graph import auditor as auditor_module
from graph import direct as direct_module
from graph import planner as planner_module
from graph import synthesizer as synth_module
from graph import worker as worker_module
from graph.auditor import Verdict
from graph.build import MAX_ATTEMPTS, WORST_CASE_NODES, graph, initial_state, run_graph
from graph.planner import Plan
from services import agent
from services.llm import StructuredOutputError
from tests.fakes import FakeGemini, call_reply, text_reply

BACKEND = Path(__file__).resolve().parents[1]
COMPLEX_GOAL = "Summarise my notes and create a task for each difficult topic"
SIMPLE_GOAL = "What is 15% of 840?"
PROJECT = "11111111-1111-1111-1111-111111111111"
PASS = Verdict(verdict="PASS")
FAIL = Verdict(verdict="FAIL", critique="too vague")


class Run:
    """Stands in for every model call in the graph and remembers what each one was shown."""

    def __init__(self, steps, verdicts):
        self.steps = steps
        self.verdicts = list(verdicts)  # one per audit; the last one repeats if the run needs more
        self.planner_prompts, self.worker_prompts, self.worker_calls = [], [], []
        self.auditor_prompts, self.synth_prompts, self.direct_calls = [], [], []

    def next_verdict(self):
        return self.verdicts.pop(0) if len(self.verdicts) > 1 else self.verdicts[0]


def install(monkeypatch, run):
    async def plan(prompt, schema, **kwargs):
        run.planner_prompts.append(prompt)
        return Plan(steps=run.steps)

    async def work(prompt, **kwargs):
        run.worker_prompts.append(prompt)
        run.worker_calls.append(kwargs)
        return f"result {len(run.worker_prompts)}"

    async def judge(prompt, schema, **kwargs):
        run.auditor_prompts.append(prompt)
        return run.next_verdict()

    async def write(prompt, **kwargs):  # the Synthesizer now streams, so this is an async generator
        run.synth_prompts.append(prompt)
        yield "FINAL "
        yield "ANSWER"

    async def direct(prompt, **kwargs):
        run.direct_calls.append((prompt, kwargs))
        return "DIRECT ANSWER"

    monkeypatch.setattr(planner_module, "acomplete_structured", plan)
    monkeypatch.setattr(worker_module, "run_agent", work)
    monkeypatch.setattr(auditor_module, "acomplete_structured", judge)
    monkeypatch.setattr(direct_module, "run_agent", direct)
    monkeypatch.setattr(synth_module, "astream", write)


def nodes(caplog):
    return [m.group(1) for r in caplog.records if (m := re.match(r"node=(\w+)", r.getMessage()))]


@pytest.fixture(autouse=True)
def graph_logs(caplog):
    caplog.set_level(logging.INFO, logger="intellidesk.graph")


# ---- 4.2.7: the success path ----
async def test_a_three_step_goal_runs_every_step_in_order_and_ends_with_a_written_answer(monkeypatch, caplog):
    run = Run(["find the notes", "summarise them", "create the tasks"], [PASS])
    install(monkeypatch, run)

    result = await run_graph(COMPLEX_GOAL)

    assert result["answer"] == "FINAL ANSWER"
    assert result["step_results"] == ["result 1", "result 2", "result 3"]
    assert result["messages"][-1] == {"role": "assistant", "content": "FINAL ANSWER"}
    assert nodes(caplog) == ["planner"] + ["worker", "auditor", "accept"] * 3 + ["synthesizer"]
    assert "node=worker step=2/3 verdict=- attempts=0" in [r.getMessage() for r in caplog.records]


async def test_each_step_is_given_the_goal_the_step_and_what_came_before(monkeypatch):
    run = Run(["find the notes", "summarise them"], [PASS])
    install(monkeypatch, run)
    await run_graph(COMPLEX_GOAL)
    assert "Step 1 of 2: find the notes" in run.worker_prompts[0] and "(none yet)" in run.worker_prompts[0]
    assert "Step 2 of 2: summarise them" in run.worker_prompts[1] and "1. result 1" in run.worker_prompts[1]


# ---- 4.2.7: the forced-failure path ----
async def test_a_step_that_never_passes_is_retried_with_the_critique_and_then_given_up_safely(monkeypatch, caplog):
    run = Run(["find the notes", "summarise them", "create the tasks"], [FAIL])
    install(monkeypatch, run)

    result = await run_graph(COMPLEX_GOAL)

    assert len(run.worker_prompts) == MAX_ATTEMPTS == 3
    assert "reviewer rejected" not in run.worker_prompts[0]
    assert all("too vague" in prompt and "Fix that problem" in prompt for prompt in run.worker_prompts[1:])
    assert nodes(caplog) == ["planner"] + ["worker", "auditor"] * 3 + ["give_up", "synthesizer"]
    assert result["answer"] == "FINAL ANSWER" and len(result["step_results"]) == 1
    assert "Not completed after 3 attempts" in run.synth_prompts[0]
    assert run.synth_prompts[0].count("(not attempted)") == 2  # the two steps that were never reached


async def test_a_step_that_passes_on_the_third_try_is_accepted_and_the_next_step_starts_fresh(monkeypatch):
    run = Run(["find the notes", "summarise them"], [FAIL, FAIL, PASS, PASS])
    install(monkeypatch, run)

    result = await run_graph(COMPLEX_GOAL)

    assert len(run.worker_prompts) == 4 and result["step_results"] == ["result 3", "result 4"]
    assert "reviewer rejected" in run.worker_prompts[2]
    assert "reviewer rejected" not in run.worker_prompts[3]  # a new step does not inherit the old critique


# ---- 4.1.4: simple goals skip the plan ----
async def test_a_simple_goal_goes_straight_to_the_tool_agent(monkeypatch, caplog):
    run = Run(["a"], [PASS])
    install(monkeypatch, run)

    result = await run_graph(SIMPLE_GOAL, access_token="TOKEN", project_id=PROJECT)

    assert result["answer"] == "DIRECT ANSWER"
    assert result["messages"][-1] == {"role": "assistant", "content": "DIRECT ANSWER"}
    assert nodes(caplog) == ["direct"]
    assert run.planner_prompts == [] and run.worker_prompts == [] and run.auditor_prompts == []
    prompt, kwargs = run.direct_calls[0]
    assert prompt == SIMPLE_GOAL and kwargs == {"access_token": "TOKEN", "project_id": PROJECT, "stream_text": True}


# ---- identity ----
async def test_the_users_identity_reaches_the_tools_but_never_a_prompt_the_state_or_a_log(monkeypatch, caplog):
    run = Run(["find the notes", "summarise them"], [PASS])
    install(monkeypatch, run)

    result = await run_graph(COMPLEX_GOAL, access_token="SECRET-TOKEN-123", project_id=PROJECT)

    assert all(call["access_token"] == "SECRET-TOKEN-123" and call["project_id"] == PROJECT for call in run.worker_calls)
    everything_the_models_saw = " ".join(
        run.planner_prompts + run.worker_prompts + run.auditor_prompts + run.synth_prompts
        + [call["system_instruction"] for call in run.worker_calls]
    )
    assert "SECRET-TOKEN-123" not in everything_the_models_saw
    assert "SECRET-TOKEN-123" not in str(result)
    assert "SECRET-TOKEN-123" not in caplog.text


# ---- failures are surfaced, not hidden ----
async def test_a_planner_that_cannot_produce_a_plan_stops_the_run(monkeypatch):
    run = Run(["a"], [PASS])
    install(monkeypatch, run)

    async def broken(prompt, schema, **kwargs):
        raise StructuredOutputError("no valid plan")

    monkeypatch.setattr(planner_module, "acomplete_structured", broken)
    with pytest.raises(StructuredOutputError):
        await run_graph(COMPLEX_GOAL)
    assert run.worker_prompts == []


# ---- the safety limits ----
async def test_the_longest_honest_run_fits_under_the_limit_and_the_limit_really_stops_a_runaway(monkeypatch, caplog):
    six_steps = [f"step {i}" for i in range(6)]
    script = [FAIL, FAIL, PASS] * 6  # every step is rejected twice, then accepted
    run = Run(six_steps, script)
    install(monkeypatch, run)

    result = await run_graph(COMPLEX_GOAL)

    assert len(result["step_results"]) == 6 and len(run.worker_prompts) == 18
    assert len(nodes(caplog)) == WORST_CASE_NODES  # the constant in the code is exactly the real worst case

    install(monkeypatch, Run(six_steps, script))
    with pytest.raises(GraphRecursionError):
        await graph.ainvoke(initial_state(COMPLEX_GOAL), config={"recursion_limit": WORST_CASE_NODES - 4, "configurable": {}})


# ---- 4.2.1: the Worker really uses the tool agent ----
async def test_the_worker_runs_its_step_through_the_real_tool_agent(monkeypatch):
    fake = FakeGemini([call_reply("calculator", {"expression": "840 * 15 / 100"}), text_reply("It is 126.")])
    monkeypatch.setattr(agent, "_client", fake)
    run = Run(["Calculate 15% of 840"], [PASS])
    install(monkeypatch, run)
    monkeypatch.setattr(worker_module, "run_agent", agent.run_agent)  # use the real tool agent for the Worker

    result = await run_graph("Calculate 15% of 840, then say the answer in words")

    assert result["step_results"] == ["It is 126."]
    assert fake.seen[1]["contents"][-1].parts[0].function_response.response == {"result": "126.0"}
    system = fake.seen[0]["config"].system_instruction
    assert agent.ROUTING_POLICY in system and "ONE step" in system


# ---- 4.2.6: the design is always visible ----
def test_the_graph_can_be_drawn_with_every_node():
    diagram = graph.get_graph().draw_mermaid()
    for name in ("planner", "direct", "worker", "auditor", "accept", "give_up", "synthesizer"):
        assert name in diagram


def test_the_diagram_script_writes_a_markdown_file(tmp_path):
    out = tmp_path / "agent-graph.md"
    env = {**os.environ, "GEMINI_API_KEY": "dummy-for-ci"}
    result = subprocess.run(
        [sys.executable, str(BACKEND / "scripts" / "render_graph.py"), "--out", str(out)],
        cwd=BACKEND, capture_output=True, timeout=120, env=env,
    )
    assert result.returncode == 0, result.stderr.decode()[-500:]
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Agent graph") and "```mermaid" in text and "synthesizer" in text