from graph.events import log_transition
from services.llm import acomplete

SYNTH_SYSTEM = """You write the final answer for the user from the results of a multi-step job.
- Use only the information in the results. Do not invent anything.
- Keep citations exactly as written, such as [spec.pdf] and web addresses.
- If a step is marked as not completed or not attempted, say so plainly and explain what is missing.
- Be clear and well organised. Do not mention plans, steps or reviewers unless something could not be completed."""

NOT_ATTEMPTED = "(not attempted)"


def build_synthesis_prompt(state) -> str:
    results = state.get("step_results") or []
    lines = [f"The user asked: {state['goal']}", "", "Results:"]
    for index, step in enumerate(state["plan"]):
        lines.append(f"Step {index + 1} ({step}): {results[index] if index < len(results) else NOT_ATTEMPTED}")
    return "\n".join(lines)


async def synthesizer_node(state):
    log_transition("synthesizer", state)
    answer = await acomplete(build_synthesis_prompt(state), system_instruction=SYNTH_SYSTEM, temperature=0.2)
    answer = answer.strip() or "\n\n".join(state.get("step_results") or [])  # never return an empty answer
    return {"answer": answer, "messages": state.get("messages", []) + [{"role": "assistant", "content": answer}]}