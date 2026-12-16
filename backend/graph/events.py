import logging

logger = logging.getLogger("intellidesk.graph")


def log_transition(node: str, state: dict) -> None:
    """One log line per node: which node, which step, the verdict and the attempts used.

    It never logs the goal text, the results or anything about the user.
    """
    plan = state.get("plan") or []
    step = f"{min(state.get('current_step', 0) + 1, len(plan))}/{len(plan)}" if plan else "-"
    logger.info(
        "node=%s step=%s verdict=%s attempts=%s",
        node,
        step,
        state.get("verdict") or "-",
        state.get("attempts", 0),
    )