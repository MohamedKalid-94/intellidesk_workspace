import json

import pytest

from graph import auditor as auditor_module
from graph.auditor import AUDITOR_PROMPT, DEFAULT_CRITIQUE, Verdict, auditor_node
from services import llm
from services.llm import StructuredOutputError
from tests.fakes import FakeLlm


def state(**extra):
    base = {
        "goal": "SECRET GOAL TEXT",
        "plan": ["Find the notes", "Summarise them"],
        "current_step": 1,
        "step_results": ["EARLIER RESULT"],
        "draft": "The summary.",
        "attempts": 0,
    }
    return base | extra


def verdict_is(monkeypatch, verdict):
    seen = {}

    async def fake(prompt, schema, **kwargs):
        seen.update(prompt=prompt, schema=schema, **kwargs)
        if isinstance(verdict, Exception):
            raise verdict
        return verdict

    monkeypatch.setattr(auditor_module, "acomplete_structured", fake)
    return seen


async def test_a_pass_clears_the_critique_and_costs_no_attempt(monkeypatch):
    verdict_is(monkeypatch, Verdict(verdict="PASS"))
    assert await auditor_node(state(attempts=1, critique="old")) == {"verdict": "PASS", "critique": None}


async def test_a_fail_records_the_reason_and_uses_up_an_attempt(monkeypatch):
    verdict_is(monkeypatch, Verdict(verdict="FAIL", critique="  It never names the topics. "))
    assert await auditor_node(state(attempts=1)) == {
        "verdict": "FAIL",
        "critique": "It never names the topics.",
        "attempts": 2,
    }


@pytest.mark.parametrize("blank", ["", "   "])
async def test_a_fail_always_says_why_even_if_the_model_does_not(monkeypatch, blank):
    verdict_is(monkeypatch, Verdict(verdict="FAIL", critique=blank))
    result = await auditor_node(state())
    assert result["verdict"] == "FAIL" and result["critique"] == DEFAULT_CRITIQUE


async def test_the_auditor_reads_only_the_step_and_the_draft(monkeypatch):
    seen = verdict_is(monkeypatch, Verdict(verdict="PASS"))
    await auditor_node(state())
    assert "Summarise them" in seen["prompt"] and "The summary." in seen["prompt"]
    assert "SECRET GOAL TEXT" not in seen["prompt"] and "EARLIER RESULT" not in seen["prompt"]
    assert seen["schema"] is Verdict and seen["system_instruction"] == AUDITOR_PROMPT and seen["temperature"] == 0.0


async def test_a_reviewer_we_cannot_read_never_counts_as_an_approval(monkeypatch):
    verdict_is(monkeypatch, StructuredOutputError("unreadable"))
    result = await auditor_node(state())
    assert result == {"verdict": "FAIL", "critique": DEFAULT_CRITIQUE, "attempts": 1}


async def test_a_provider_outage_is_not_hidden_as_a_verdict(monkeypatch):
    verdict_is(monkeypatch, RuntimeError("provider down"))
    with pytest.raises(RuntimeError, match="provider down"):
        await auditor_node(state())


def test_the_auditor_has_no_way_to_use_tools():
    assert not hasattr(auditor_module, "run_agent") and not hasattr(auditor_module, "call_tool")


async def test_a_fail_with_no_critique_field_at_all_still_gets_one(monkeypatch):
    monkeypatch.setattr(llm, "_client", FakeLlm([json.dumps({"verdict": "FAIL"})]))
    result = await auditor_node(state())
    assert result["verdict"] == "FAIL" and result["critique"] == DEFAULT_CRITIQUE