"""Measures whether the model picks the right tool for each kind of question (Story 3.2.5).

Only the model's choice is real. The tools return canned answers, so no database or web is used.
"""
import json
import re
from pathlib import Path
from unittest.mock import patch

from services import agent
from services.mcp_client import call_tool as real_call_tool

CASES_FILE = Path(__file__).with_name("routing_cases.json")
PROJECT = "11111111-1111-1111-1111-111111111111"
VALID_TOOLS = {"search_workspace_documents", "web_search", "calculator", "get_project_tasks", "create_task", "none"}

CANNED = {
    "search_workspace_documents": json.dumps(
        {
            "ok": True,
            "passages": [
                {
                    "file_name": "spec.pdf",
                    "chunk_index": 3,
                    "similarity": 0.82,
                    "content": "The API allows 100 requests per minute per user. The latency target is 200 ms at the 95th percentile.",
                }
            ],
        }
    ),
    "web_search": "Example result (https://example.com/latency): typical API latency targets are between 100 and 300 ms.",
    "get_project_tasks": json.dumps({"ok": True, "tasks": [{"title": "Draft the report", "status": "todo"}]}),
    "create_task": json.dumps({"ok": True, "task": {"title": "Book the demo room", "status": "todo"}}),
}

# Other answers the document search can give, for cases that test how the agent reacts.
VARIANTS = {
    "nothing_found": json.dumps(
        {"ok": True, "passages": [], "note": "No relevant passages were found in the user's documents."}
    ),
}

ADMISSIONS = (
    "not cover", "doesn't cover", "does not cover", "don't cover", "do not cover",
    "not mention", "doesn't mention", "does not mention", "no information", "no relevant",
    "couldn't find", "could not find", "can't find", "cannot find", "not contain",
    "doesn't contain", "does not contain", "don't contain", "do not contain",
    "isn't covered", "is not covered", "not found", "not in your document", "not in the document",
)


def load_cases() -> list[dict]:
    return json.loads(CASES_FILE.read_text(encoding="utf-8"))


def cited_files(answer: str) -> set[str]:
    """File names written in square brackets, like [spec.pdf]."""
    return set(re.findall(r"\[([^\[\]]+?\.pdf)\]", answer, flags=re.IGNORECASE))


def cited_urls(answer: str) -> set[str]:
    """Web addresses given as a source."""
    return set(re.findall(r"https?://[^\s)\]>]+", answer))


def admits_not_covered(answer: str) -> bool:
    """Does the answer say the documents do not cover the question, instead of guessing?"""
    text = answer.lower().replace("’", "'")
    return any(phrase in text for phrase in ADMISSIONS)


async def run_case(case: dict) -> dict:
    trace: list[str] = []
    canned = dict(CANNED)
    if case.get("canned"):
        canned["search_workspace_documents"] = VARIANTS[case["canned"]]

    async def fake_call(name: str, args: dict):
        if name == "calculator":
            return await real_call_tool(name, args)  # the calculator is safe and local, so use the real one
        return canned.get(name, "ok")

    with patch.object(agent, "call_tool", fake_call):
        answer = await agent.run_agent(case["prompt"], access_token="eval-token", project_id=PROJECT, trace=trace)

    first = trace[0] if trace else "none"
    return {
        "prompt": case["prompt"],
        "expected": case["expected"],
        "first": first,
        "trace": trace,
        "routed": first == case["expected"],
        "cited": ("spec.pdf" in cited_files(answer)) if case.get("cites") else None,
        "cited_url": bool(cited_urls(answer)) if case.get("cites_url") else None,
        "admitted": admits_not_covered(answer) if case.get("admits") else None,
    }


async def evaluate(cases: list[dict]) -> list[dict]:
    return [await run_case(case) for case in cases]


def _rate(results: list[dict], key: str) -> tuple[int, int, float]:
    scored = [r for r in results if r.get(key) is not None]
    hits = sum(bool(r[key]) for r in scored)
    return hits, len(scored), (hits / len(scored) if scored else 1.0)


def summarise(results: list[dict]) -> dict:
    routed = sum(r["routed"] for r in results)
    cited, cite_total, cite_rate = _rate(results, "cited")
    url_hits, url_total, url_rate = _rate(results, "cited_url")
    admitted, admit_total, admit_rate = _rate(results, "admitted")
    return {
        "total": len(results),
        "routed": routed,
        "accuracy": routed / len(results) if results else 0.0,
        "cited": cited, "cite_total": cite_total, "cite_rate": cite_rate,
        "url_cited": url_hits, "url_total": url_total, "url_rate": url_rate,
        "admitted": admitted, "admit_total": admit_total, "admit_rate": admit_rate,
    }


def passed(summary: dict) -> bool:
    return (
        summary["accuracy"] >= 0.9
        and summary["cite_rate"] >= 0.8
        and summary["url_rate"] >= 0.8
        and summary["admit_rate"] >= 0.8
    )


def report(results: list[dict]) -> str:
    lines = []
    for r in results:
        notes = []
        for key, label in (("cited", "file cited"), ("cited_url", "url cited"), ("admitted", "admits gap")):
            if r.get(key) is not None:
                notes.append(label if r[key] else f"NO {label}")
        mark = "ok  " if r["routed"] else "MISS"
        lines.append(f"{mark} expected={r['expected']:<27} got={r['first']:<27} {r['prompt']}  {', '.join(notes)}")
    s = summarise(results)
    lines.append(
        f"\nRouting {s['routed']}/{s['total']} = {s['accuracy']:.0%} | "
        f"file citations {s['cited']}/{s['cite_total']} | url citations {s['url_cited']}/{s['url_total']} | "
        f"admits gaps {s['admitted']}/{s['admit_total']}"
    )
    return "\n".join(lines)