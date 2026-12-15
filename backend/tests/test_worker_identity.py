from langgraph.graph import END, START, StateGraph

from graph import worker as worker_module
from graph.state import AgentState


def _graph():
    g = StateGraph(AgentState)
    g.add_node("worker", worker_module.worker_node)
    g.add_edge(START, "worker")
    g.add_edge("worker", END)
    return g.compile()


def _state(**extra):
    base = {
        "messages": [{"role": "user", "content": "add a task"}],
        "plan": ["Create a task called Revise chapter 3"],
        "current_step": 0,
        "user_id": "",
        "project_id": "",
        "last_result": None,
        "last_audit": None,
        "retry_count": 0,
        "results": [],
    }
    return {**base, **extra}


def test_identity_reaches_the_agent_through_config_and_never_enters_state(monkeypatch):
    captured = {}

    async def fake_agent(prompt, *, access_token=None, project_id=None, **kwargs):
        captured.update(prompt=prompt, token=access_token, project=project_id)
        return "done"

    monkeypatch.setattr(worker_module, "run_agent", fake_agent)
    result = _graph().invoke(
        _state(),
        config={"configurable": {"access_token": "REAL_TOKEN", "project_id": "P1"}},
    )

    assert captured["token"] == "REAL_TOKEN" and captured["project"] == "P1"
    assert "REAL_TOKEN" not in captured["prompt"]
    assert "REAL_TOKEN" not in str(result)  # not in the state the graph returns


def test_a_retry_includes_the_auditors_critique(monkeypatch):
    captured = {}

    async def fake_agent(prompt, **kwargs):
        captured["prompt"] = prompt
        return "done"

    monkeypatch.setattr(worker_module, "run_agent", fake_agent)
    _graph().invoke(_state(retry_count=1, last_audit={"verdict": "FAIL", "critique": "the title was too vague"}))
    assert "the title was too vague" in captured["prompt"]