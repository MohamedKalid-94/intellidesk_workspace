from graph import worker as worker_module
from graph.worker import MAX_RESULT_CHARS, WORKER_RULES, build_worker_prompt, worker_node
from services.agent import ROUTING_POLICY


def state(**extra):
    base = {
        "goal": "Summarise my notes and create tasks",
        "plan": ["Find the notes", "Summarise them", "Create tasks"],
        "current_step": 1,
        "step_results": ["Notes: topics A and B."],
        "attempts": 0,
        "critique": None,
    }
    return base | extra


def test_the_prompt_names_the_goal_the_step_and_what_came_before():
    prompt = build_worker_prompt(state())
    assert "Overall goal: Summarise my notes and create tasks" in prompt
    assert "Step 2 of 3: Summarise them" in prompt
    assert "1. Notes: topics A and B." in prompt
    assert "reviewer" not in prompt


def test_the_first_step_has_nothing_before_it():
    assert "(none yet)" in build_worker_prompt(state(current_step=0, step_results=[]))


def test_a_rejected_draft_comes_back_with_the_reviewers_reason():
    prompt = build_worker_prompt(state(critique="You did not name the topics.", attempts=1))
    assert "A reviewer rejected your previous attempt: You did not name the topics." in prompt
    assert "Fix that problem" in prompt


def test_long_earlier_results_are_shortened_so_later_steps_stay_small():
    prompt = build_worker_prompt(state(step_results=["x" * 5000]))
    assert "[shortened]" in prompt and len(prompt) < MAX_RESULT_CHARS + 600


async def test_the_worker_runs_the_step_through_the_tool_agent_as_the_user(monkeypatch):
    seen = {}

    async def fake_agent(prompt, **kwargs):
        seen.update(prompt=prompt, **kwargs)
        return "the summary [notes.pdf]"

    monkeypatch.setattr(worker_module, "run_agent", fake_agent)
    config = {"configurable": {"access_token": "SECRET-TOKEN", "project_id": "P1"}}

    result = await worker_node(state(), config)

    assert result == {"draft": "the summary [notes.pdf]"}
    assert seen["access_token"] == "SECRET-TOKEN" and seen["project_id"] == "P1"
    assert "SECRET-TOKEN" not in seen["prompt"] and "SECRET-TOKEN" not in seen["system_instruction"]
    assert ROUTING_POLICY in seen["system_instruction"] and WORKER_RULES in seen["system_instruction"]
    assert "stream_text" not in seen

async def test_the_worker_copes_with_no_identity(monkeypatch):
    seen = {}

    async def fake_agent(prompt, **kwargs):
        seen.update(kwargs)
        return "ok"

    monkeypatch.setattr(worker_module, "run_agent", fake_agent)
    await worker_node(state(), {})
    assert seen["access_token"] is None and seen["project_id"] is None