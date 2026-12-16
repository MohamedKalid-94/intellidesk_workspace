from typing import TypedDict


class AgentState(TypedDict, total=False):
    goal: str  # what the user asked for
    messages: list[dict]  # the conversation: the goal, then the final answer
    plan: list[str]  # the Planner's ordered steps
    current_step: int  # which step is being worked on (0 is the first)
    step_results: list[str]  # accepted results, in step order (a failed step holds an honest note)
    draft: str | None  # the Worker's latest attempt at the current step
    verdict: str | None  # the Auditor's last verdict: "PASS" or "FAIL"
    critique: str | None  # why the Auditor rejected the last draft
    attempts: int  # failed attempts so far on the current step
    answer: str | None  # the final answer for the user