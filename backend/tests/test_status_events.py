from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from services import events


class State(TypedDict, total=False):
    done: bool


def one_node_graph(node):
    builder = StateGraph(State)
    builder.add_node("only", node)
    builder.add_edge(START, "only")
    builder.add_edge("only", END)
    return builder.compile()


def test_every_tool_has_a_fixed_friendly_label():
    assert set(events.TOOL_LABELS) == {
        "web_search", "search_workspace_documents", "calculator", "create_task", "get_project_tasks",
    }
    assert all(label.endswith("…") for label in events.TOOL_LABELS.values())
    assert events.tool_label("web_search") == "Searching the web…"


def test_an_unknown_tool_name_is_never_echoed_into_a_label():
    assert events.tool_label("<script>alert(1)</script>") == events.GENERIC_TOOL_LABEL


def test_sending_outside_a_graph_run_does_nothing_and_does_not_fail():
    events.emit_status("node", "Planning…")
    events.emit_text("hello")


async def test_status_and_text_reach_the_graph_stream_in_order():
    async def node(state):
        events.emit_status("node", "Planning…")
        events.emit_status("plan", "Plan ready: 2 steps", steps=["a", "b"])
        events.emit_text("Hel")
        events.emit_text("lo")
        return {"done": True}

    got = [event async for event in one_node_graph(node).astream({}, stream_mode="custom")]

    assert got == [
        {"kind": "status", "action": "node", "label": "Planning…"},
        {"kind": "status", "action": "plan", "label": "Plan ready: 2 steps", "steps": ["a", "b"]},
        {"kind": "text", "delta": "Hel"},
        {"kind": "text", "delta": "lo"},
    ]


async def test_an_empty_piece_of_text_is_not_sent():
    async def node(state):
        events.emit_text("")
        events.emit_text("x")
        return {"done": True}

    got = [event async for event in one_node_graph(node).astream({}, stream_mode="custom")]
    assert got == [{"kind": "text", "delta": "x"}]


async def test_a_run_that_nobody_is_listening_to_still_works():
    async def node(state):
        events.emit_status("node", "Planning…")
        events.emit_text("hello")
        return {"done": True}

    assert await one_node_graph(node).ainvoke({}) == {"done": True}