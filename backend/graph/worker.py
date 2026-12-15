import asyncio

from langchain_core.runnables import RunnableConfig

from services.agent import run_agent


def worker_node(state, config: RunnableConfig):
    step = state["plan"][state["current_step"]]
    prompt = step

    audit = state.get("last_audit")
    if state.get("retry_count", 0) > 0 and audit:
        prompt += (
            f"\n\nA reviewer rejected your previous attempt: {audit['critique']}\n"
            "Fix that problem in this attempt."
        )

    # Identity travels in the run config, never in the state or in any prompt.
    identity = config.get("configurable", {})
    result = asyncio.run(
        run_agent(
            prompt,
            access_token=identity.get("access_token"),
            project_id=identity.get("project_id"),
        )
    )
    return {"last_result": result}