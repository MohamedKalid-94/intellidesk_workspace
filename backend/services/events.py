"""Small messages the running graph sends to the screen, on a channel separate from the answer text.

Every label is a fixed string chosen here. Nothing a user, a document or a model wrote is ever put in a label,
so a status line can never leak private content or the model's reasoning.
"""
from langgraph.config import get_stream_writer

TOOL_LABELS = {
    "web_search": "Searching the web…",
    "search_workspace_documents": "Reading your documents…",
    "calculator": "Calculating…",
    "create_task": "Creating a task…",
    "get_project_tasks": "Checking your tasks…",
}
GENERIC_TOOL_LABEL = "Using a tool…"


def tool_label(name: str) -> str:
    return TOOL_LABELS.get(name, GENERIC_TOOL_LABEL)


def _write(event: dict) -> None:
    try:
        writer = get_stream_writer()
    except RuntimeError:
        return  # not inside a graph run (a script, a test, or the plain chat route): nobody is listening
    writer(event)


def emit_status(action: str, label: str, **extra) -> None:
    """Tell the screen what is happening now, for example emit_status("node", "Planning…")."""
    _write({"kind": "status", "action": action, "label": label, **extra})


def emit_text(delta: str) -> None:
    """Send the next piece of the final answer."""
    if delta:
        _write({"kind": "text", "delta": delta})