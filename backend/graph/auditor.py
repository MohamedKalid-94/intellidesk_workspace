from typing import Literal
from graph.events import emit_status, log_transition
from pydantic import BaseModel
from services.llm import StructuredOutputError, acomplete_structured

AUDITOR_PROMPT = """You are a strict reviewer. You are given ONE step of a plan and the result produced for it.
Decide whether the result completes THAT step correctly, completely and without inventing facts.
If it is acceptable, reply PASS.
Otherwise reply FAIL and, in critique, say exactly what is wrong or missing in one or two sentences.
Do not rewrite the result. Do not judge any other step."""

DEFAULT_CRITIQUE = "The reviewer rejected this draft without saying why. Make it more complete, specific and accurate."


class Verdict(BaseModel):
    verdict: Literal["PASS", "FAIL"]
    critique: str = ""


async def auditor_node(state):
    """Judges one draft. It has no tools: it can only read the step and the draft."""
    log_transition("auditor", state)
    emit_status("node", "Checking the work…")
    step = state["plan"][state["current_step"]]

    try:
        verdict = await acomplete_structured(
            f"Step: {step}\n\nResult:\n{state['draft']}",
            Verdict,
            system_instruction=AUDITOR_PROMPT,
            temperature=0.0,
        )
    except StructuredOutputError:
        # A reviewer we cannot read must never count as an approval.
        verdict = Verdict(verdict="FAIL", critique=DEFAULT_CRITIQUE)

    if verdict.verdict == "PASS":
        return {"verdict": "PASS", "critique": None}
    emit_status("retry", "Fixing an issue…")  # the critique itself is not shown: it may quote private content
    return {
        "verdict": "FAIL",
        "critique": verdict.critique.strip() or DEFAULT_CRITIQUE,  # a FAIL must always say why
        "attempts": state.get("attempts", 0) + 1,
    }