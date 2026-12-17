from langgraph.graph import END, START, StateGraph
from graph.events import emit_status, log_transition
from graph.auditor import auditor_node
from graph.direct import direct_node
from graph.planner import MAX_STEPS, needs_plan, planner_node
from graph.state import AgentState
from graph.synthesizer import synthesizer_node
from graph.worker import worker_node

MAX_ATTEMPTS = 3  # tries per step before the system gives up on it
# The longest honest run: a planner, then for every step (MAX_ATTEMPTS - 1) rejected drafts and one accepted draft, then a synthesizer.
WORST_CASE_NODES = 2 + MAX_STEPS * (2 * (MAX_ATTEMPTS - 1) + 3)
RECURSION_LIMIT = 60  # a hard stop for the whole run, above WORST_CASE_NODES but far below "forever"


# ---- bookkeeping nodes ----
def accept_node(state):
    log_transition("accept", state)
    return {
        "step_results": (state.get("step_results") or []) + [state["draft"]],
        "current_step": state["current_step"] + 1,
        "attempts": 0,
        "draft": None,
        "verdict": None,
        "critique": None,
    }


def give_up_node(state):
    log_transition("give_up", state)
    emit_status("giveup", "A step could not be completed")
    step = state["plan"][state["current_step"]]
    note = f"(Not completed after {state['attempts']} attempts. Step: {step}. Reviewer's last comment: {state['critique']})"
    return {"step_results": (state.get("step_results") or []) + [note]}


# ---- routing decisions ----
def route_entry(state) -> str:
    return "planner" if needs_plan(state["goal"]) else "direct"


def route_after_audit(state) -> str:
    if state["verdict"] == "PASS":
        return "accept"
    return "worker" if state["attempts"] < MAX_ATTEMPTS else "give_up"


def route_after_accept(state) -> str:
    return "worker" if state["current_step"] < len(state["plan"]) else "synthesizer"


def build_graph() -> StateGraph:
    g = StateGraph(AgentState)
    g.add_node("planner", planner_node)
    g.add_node("direct", direct_node)
    g.add_node("worker", worker_node)
    g.add_node("auditor", auditor_node)
    g.add_node("accept", accept_node)
    g.add_node("give_up", give_up_node)
    g.add_node("synthesizer", synthesizer_node)

    g.add_conditional_edges(START, route_entry, {"planner": "planner", "direct": "direct"})
    g.add_edge("planner", "worker")
    g.add_edge("worker", "auditor")
    g.add_conditional_edges("auditor", route_after_audit, {"accept": "accept", "worker": "worker", "give_up": "give_up"})
    g.add_conditional_edges("accept", route_after_accept, {"worker": "worker", "synthesizer": "synthesizer"})
    g.add_edge("give_up", "synthesizer")
    g.add_edge("synthesizer", END)
    g.add_edge("direct", END)
    return g


graph = build_graph().compile()


def initial_state(goal: str) -> dict:
    return {
        "goal": goal,
        "messages": [{"role": "user", "content": goal}],
        "step_results": [],
        "attempts": 0,
    }


def run_config(access_token: str | None, project_id: str | None) -> dict:
    """The settings for one run. The user's identity travels here, never in the state or a prompt."""
    return {
        "recursion_limit": RECURSION_LIMIT,
        "configurable": {"access_token": access_token, "project_id": project_id},
    }


async def run_graph(goal: str, *, access_token: str | None = None, project_id: str | None = None) -> dict:
    """Run the whole job and return the final state. The answer is in result["answer"]."""
    return await graph.ainvoke(initial_state(goal), config=run_config(access_token, project_id))


async def stream_graph(goal: str, *, access_token: str | None = None, project_id: str | None = None):
    """Run the whole job, yielding the status and text events the nodes send while they work."""
    async for event in graph.astream(initial_state(goal), config=run_config(access_token, project_id), stream_mode="custom"):
        yield event