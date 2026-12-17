from services.llm import astream
from graph.events import emit_status, emit_text, log_transition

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
    emit_status("node", "Writing the answer…")

    pieces: list[str] = []
    async for piece in astream(build_synthesis_prompt(state), system_instruction=SYNTH_SYSTEM, temperature=0.2):
        pieces.append(piece)
        emit_text(piece)  # each piece reaches the screen as the model writes it

    answer = "".join(pieces).strip()
    if not answer:
        answer = "\n\n".join(state.get("step_results") or [])  # never return an empty answer
        emit_text(answer)
    return {"answer": answer, "messages": state.get("messages", []) + [{"role": "assistant", "content": answer}]}