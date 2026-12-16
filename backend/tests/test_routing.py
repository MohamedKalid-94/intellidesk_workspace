import asyncio

import pytest

from services import agent
from tests import routing_eval
from tests.fakes import FakeGemini, call_reply, text_reply

DOC_CASE = {"prompt": "What does my spec say about limits?", "expected": "search_workspace_documents", "cites": True}
WEB_CASE = {"prompt": "What is the weather today?", "expected": "web_search"}
NONE_CASE = {"prompt": "Hello!", "expected": "none"}


def run(monkeypatch, case, replies):
    fake = FakeGemini(replies)
    monkeypatch.setattr(agent, "_client", fake)
    return fake, asyncio.run(routing_eval.run_case(case))


# ---- the evaluation set itself ----
def test_the_evaluation_set_is_well_formed():
    cases = routing_eval.load_cases()
    assert len(cases) >= 15
    assert len({c["prompt"] for c in cases}) == len(cases)
    assert all(c["expected"] in routing_eval.VALID_TOOLS for c in cases)
    assert all(c.get("then", "web_search") in routing_eval.VALID_TOOLS for c in cases)
    expected = [c["expected"] for c in cases]
    assert expected.count("search_workspace_documents") >= 5 and expected.count("web_search") >= 5
    assert "none" in expected  # the model must also show restraint


def test_the_policy_and_the_tools_agree_on_names():
    from services.mcp_client import list_tools

    server_tools = {t.name for t in asyncio.run(list_tools())}
    named_in_policy = {name for name in routing_eval.VALID_TOOLS - {"none"} if name in agent.ROUTING_POLICY}
    assert named_in_policy == routing_eval.VALID_TOOLS - {"none"}
    assert named_in_policy <= server_tools


# ---- the harness, with a scripted model ----
def test_a_correct_document_answer_is_routed_and_cited(monkeypatch):
    fake, result = run(
        monkeypatch,
        DOC_CASE,
        [call_reply("search_workspace_documents", {"query": "limits"}), text_reply("100 per minute [spec.pdf]")],
    )
    assert result["routed"] is True and result["cited"] is True and result["trace"] == ["search_workspace_documents"]
    # the model really was shown the canned passages
    shown = fake.seen[1]["contents"][-1].parts[0].function_response.response["result"]
    assert "spec.pdf" in shown


def test_a_missing_citation_is_noticed(monkeypatch):
    _, result = run(
        monkeypatch,
        DOC_CASE,
        [call_reply("search_workspace_documents", {"query": "limits"}), text_reply("100 per minute")],
    )
    assert result["routed"] is True and result["cited"] is False


def test_the_wrong_tool_is_a_miss(monkeypatch):
    _, result = run(monkeypatch, DOC_CASE, [call_reply("web_search", {"query": "limits"}), text_reply("From the web.")])
    assert result["routed"] is False and result["first"] == "web_search"


def test_answering_without_a_tool_counts_as_none(monkeypatch):
    _, result = run(monkeypatch, NONE_CASE, [text_reply("Hi! I'm well.")])
    assert result["routed"] is True and result["first"] == "none" and result["cited"] is None
    _, wrong = run(monkeypatch, WEB_CASE, [text_reply("It is sunny.")])
    assert wrong["routed"] is False


def test_citations_are_read_from_square_brackets_only():
    assert routing_eval.cited_files("See [spec.pdf] and [Notes.PDF].") == {"spec.pdf", "Notes.PDF"}
    assert routing_eval.cited_files("Reference [1] and (spec.pdf) and spec.pdf") == set()


def test_the_summary_counts_both_scores():
    results = [
        {"routed": True, "cited": True},
        {"routed": True, "cited": False},
        {"routed": False, "cited": None},
        {"routed": True, "cited": None},
    ]
    s = routing_eval.summarise(results)
    assert (s["routed"], s["total"], s["accuracy"]) == (3, 4, 0.75)
    assert (s["cited"], s["cite_total"], s["cite_rate"]) == (1, 2, 0.5)


@pytest.mark.live
def test_the_real_model_routes_at_least_90_percent_correctly():
    results = asyncio.run(routing_eval.evaluate(routing_eval.load_cases()))
    print("\n" + routing_eval.report(results))
    summary = routing_eval.summarise(results)
    assert summary["accuracy"] >= 0.9
    assert summary["cite_rate"] >= 0.8