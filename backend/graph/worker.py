from services.agent import ROUTING_POLICY, run_agent
from graph.events import emit_status, log_transition
MAX_RESULT_CHARS = 1500  # each earlier result is cut to this, so later steps do not grow without limit

WORKER_RULES = """You are carrying out ONE step of a larger plan. Do only this step, using tools when they help.
Be factual. Cite your sources: passages from the user's documents as [file.pdf], web results by their URL.
Reply with the result of this step only, not a summary of the whole plan."""


def _clip(text: str) -> str:
    return text if len(text) <= MAX_RESULT_CHARS else text[:MAX_RESULT_CHARS] + " ...[shortened]"


def build_worker_prompt(state) -> str:
    plan = state["plan"]
    index = state["current_step"]
    earlier = state.get("step_results") or []

    lines = [
        f"Overall goal: {state['goal']}",
        "",
        f"Step {index + 1} of {len(plan)}: {plan[index]}",
        "",
        "Results of earlier steps:",
    ]
    lines += [f"{n}. {_clip(result)}" for n, result in enumerate(earlier, start=1)] or ["(none yet)"]

    critique = state.get("critique")
    if critique:
        lines += ["", f"A reviewer rejected your previous attempt: {critique}", "Fix that problem in this attempt."]
    return "\n".join(lines)


async def worker_node(state, config):
    log_transition("worker", state)
    step, total = state["current_step"] + 1, len(state["plan"])
    emit_status("node", f"Working on step {step} of {total}", step=step, total=total)
    identity = config.get("configurable", {})  # identity travels in the run config, never in the state or a prompt

    draft = await run_agent(
        build_worker_prompt(state),
        access_token=identity.get("access_token"),
        project_id=identity.get("project_id"),
        system_instruction=f"{ROUTING_POLICY}\n\n{WORKER_RULES}",
        max_rounds=10,
    )
    return {"draft": draft}