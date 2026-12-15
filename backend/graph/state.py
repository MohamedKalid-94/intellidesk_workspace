from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    messages: list
    plan: list
    current_step: int
    user_id: str
    project_id: str
    last_result: Any
    last_audit: Any
    retry_count: int
    results: list
