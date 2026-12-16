from graph.events import log_transition
from services.agent import run_agent


async def direct_node(state, config):
    """Simple requests skip the plan: the tool agent answers them straight away."""
    log_transition("direct", state)
    identity = config.get("configurable", {})
    answer = await run_agent(
        state["goal"],
        access_token=identity.get("access_token"),
        project_id=identity.get("project_id"),
    )
    return {"answer": answer, "messages": state.get("messages", []) + [{"role": "assistant", "content": answer}]}