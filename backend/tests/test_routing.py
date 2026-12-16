import asyncio

import pytest

from services import agent
from tests import routing_eval
from tests.fakes import FakeGemini, call_reply, text_reply

DOC_CASE = {"prompt": "What does my spec say about limits?", "expected": "search_workspace_documents", "cites": True}
WEB_CASE = {"prompt": "What is the weather today?", "expected": "web_search", "cites_url": True}
GAP_CASE = {
    "prompt": "What does my document say about coffee?",
    "expected": "search_workspace_documents",
    "canned": "nothing_found",
    "admits": True,
}
NONE_CASE = {"prompt": "Hello!", "expected": "none"}


def run(monkeypatch, case, replies):
    fake = FakeGemini(replies)
    monkeypatch.setattr(agent, "_client", fake)
    return fake, asyncio.run(routing_eval.run_case(case))


def shown_to_model(fake, call_number=1):
    return fake.seen[call_number]["contents"][-1].parts[0].function_response.response["result"]


# ---- the evaluation set itself ----
def test_the_evaluation_set_is_well_formed():
    cases = routing_eval.load_cases()
    assert len(cases) >= 15
    assert len({c["prompt"] for c in cases}) == len(cases)
    assert all(c["expected"] in routing_eval.VALID_TOOLS for c in cases)
    assert all(c.get("canned", "nothing_found") in routing_eval.VARIANTS for c in cases)
    expected = [c["expected"] for c in cases]
    assert expected.count("search_workspace_documents") >= 5 and expected.count("web_search") >= 5
    assert "none" in expected  # the model must also show restraint
    assert sum(bool(c.get("cites_url")) for c in cases) >= 3 and sum(bool(c.get("admits")) for c in cases) >= 1


def test_the_policy_and_the_tools_agree_on_names():
    from services.mcp_client import list_tools

    server_tools = {t.name for t in asyncio.run(list_tools())}
    named_in_policy = {name for name in routing_eval.VALID_TOOLS - {"none"} if name in agent.ROUTING_POLICY}
    assert named_in_policy == routing_eval.VALID_TOOLS - {"none"}
    assert named_in_policy <= server_tools


def test_the_policy_asks_for_both_kinds_of_citation():
    assert "[spec.pdf]" in agent.ROUTING_POLICY and "source URL" in agent.ROUTING_POLICY


# ---- the harness, with a scripted model ----
def test_a_correct_document_answer_is_routed_and_cited(monkeypatch):
    fake, result = run(
        monkeypatch,
        DOC_CASE,
        [call_reply("search_workspace_documents", {"query": "limits"}), text_reply("100 per minute [spec.pdf]")],
    )
    assert result["routed"] is True and result["cited"] is True and result["trace"] == ["search_workspace_documents"]
    assert "spec.pdf" in shown_to_model(fake)  # the model really was shown the canned passages


def test_a_missing_citation_is_noticed(monkeypatch):
    _, result = run(
        monkeypatch,
        DOC_CASE,
        [call_reply("search_workspace_documents", {"query": "limits"}), text_reply("100 per minute")],
    )
    assert result["routed"] is True and result["cited"] is False


def test_a_web_answer_must_give_its_source(monkeypatch):
    fake, good = run(
        monkeypatch,
        WEB_CASE,
        [call_reply("web_search", {"query": "weather"}), text_reply("From the web: sunny (https://example.com/latency).")],
    )
    assert good["routed"] is True and good["cited_url"] is True
    assert "https://example.com/latency" in shown_to_model(fake)  # the search result carries the address
    _, bad = run(monkeypatch, WEB_CASE, [call_reply("web_search", {"query": "weather"}), text_reply("It is sunny.")])
    assert bad["cited_url"] is False


def test_an_honest_gap_is_told_from_a_made_up_answer(monkeypatch):
    fake, honest = run(
        monkeypatch,
        GAP_CASE,
        [call_reply("search_workspace_documents", {"query": "coffee"}), text_reply("Your documents do not cover that.")],
    )
    assert honest["admitted"] is True and "No relevant passages" in shown_to_model(fake)
    _, guess = run(
        monkeypatch,
        GAP_CASE,
        [call_reply("search_workspace_documents", {"query": "coffee"}), text_reply("The coffee budget is 500 a month.")],
    )
    assert guess["admitted"] is False


def test_the_wrong_tool_is_a_miss(monkeypatch):
    _, result = run(monkeypatch, DOC_CASE, [call_reply("web_search", {"query": "limits"}), text_reply("From the web.")])
    assert result["routed"] is False and result["first"] == "web_search"


def test_answering_without_a_tool_counts_as_none(monkeypatch):
    _, result = run(monkeypatch, NONE_CASE, [text_reply("Hi! I'm well.")])
    assert result["routed"] is True and result["first"] == "none" and result["cited"] is None
    _, wrong = run(monkeypatch, WEB_CASE, [text_reply("It is sunny.")])
    assert wrong["routed"] is False


def test_citations_are_read_from_the_right_places():
    assert routing_eval.cited_files("See [spec.pdf] and [Notes.PDF].") == {"spec.pdf", "Notes.PDF"}
    assert routing_eval.cited_files("Reference [1] and (spec.pdf) and spec.pdf") == set()
    assert routing_eval.cited_urls("Source (https://example.com/a). Also http://b.org/x") == {
        "https://example.com/a",
        "http://b.org/x",
    }
    assert routing_eval.cited_urls("no address here") == set()


def test_the_summary_counts_every_score():
    results = [
        {"routed": True, "cited": True, "cited_url": None, "admitted": None},
        {"routed": True, "cited": False, "cited_url": True, "admitted": None},
        {"routed": False, "cited": None, "cited_url": False, "admitted": True},
        {"routed": True, "cited": None, "cited_url": None, "admitted": None},
    ]
    s = routing_eval.summarise(results)
    assert (s["routed"], s["total"], s["accuracy"]) == (3, 4, 0.75)
    assert (s["cited"], s["cite_total"], s["cite_rate"]) == (1, 2, 0.5)
    assert (s["url_cited"], s["url_total"], s["url_rate"]) == (1, 2, 0.5)
    assert (s["admitted"], s["admit_total"], s["admit_rate"]) == (1, 1, 1.0)
    assert routing_eval.passed(s) is False


@pytest.mark.live
def test_the_real_model_routes_well_and_cites_its_sources():
    results = asyncio.run(routing_eval.evaluate(routing_eval.load_cases()))
    print("\n" + routing_eval.report(results))
    assert routing_eval.passed(routing_eval.summarise(results))