from pydantic import BaseModel, Field, field_validator
import re
from graph.events import emit_status, log_transition
from services.llm import acomplete_structured

MAX_STEPS = 6
MAX_STEP_CHARS = 300

PLANNER_PROMPT = """You are the planning part of an assistant for one user's project workspace.
Break the user's goal into 1 to 6 short, concrete, ordered steps. Each step must be something one worker can do in a single go.
You only plan. You never carry out a step and you never answer the goal yourself.

The worker can use these tools:
- search_workspace_documents: search the user's own uploaded documents
- web_search: look things up on the web
- calculator: do arithmetic
- get_project_tasks: list the tasks in the user's project
- create_task: add a task to the user's project

Make each step say what to do and, when it matters, which tool to use. Later steps may use the results of earlier steps.
Use as few steps as the goal needs."""

# ---- 4.1.4: decide whether a goal needs a plan at all ----
_ACTIONS = re.compile(
    r"\b(read|list|find|search|summari[sz]e|compare|create|add|write|draft|extract|collect|check|calculate|review|analy[sz]e)\b"
)
_ALL = re.compile(r"\b(each|every)\b")
_SEQUENCE = (" then ", "after that", "afterwards", "finally", "step by step", "for each", "for every", "compare", "plan my")
LONG_GOAL = 220


def needs_plan(goal: str) -> bool:
    """A quick check with no model call. Simple requests skip planning and go straight to the tool agent."""
    text = f" {goal.lower().strip()} "
    if len(goal) > LONG_GOAL:
        return True
    if any(marker in text for marker in _SEQUENCE):
        return True
    signals = len(set(_ACTIONS.findall(text))) + (1 if _ALL.search(text) else 0)
    return signals >= 2

class Plan(BaseModel):
    steps: list[str] = Field(min_length=1, max_length=MAX_STEPS)

    @field_validator("steps")
    @classmethod
    def clean(cls, steps: list[str]) -> list[str]:
        cleaned = [step.strip() for step in steps]
        if any(not step for step in cleaned):
            raise ValueError("a step is blank")
        if any(len(step) > MAX_STEP_CHARS for step in cleaned):
            raise ValueError(f"a step is longer than {MAX_STEP_CHARS} characters")
        return cleaned


async def planner_node(state):
    log_transition("planner", state)
    emit_status("node", "Planning…")
    plan = await acomplete_structured(
        f"Goal: {state['goal']}",
        Plan,
        system_instruction=PLANNER_PROMPT,
        temperature=0.0,
    )
    count = len(plan.steps)
    emit_status("plan", f"Plan ready: {count} step{'s' if count != 1 else ''}", steps=plan.steps)
    return {
        "plan": plan.steps,
        "current_step": 0,
        "step_results": [],
        "draft": None,
        "verdict": None,
        "critique": None,
        "attempts": 0,
    }