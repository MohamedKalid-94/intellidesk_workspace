"""Measures whether the model picks the right tool for each kind of question (Story 3.2.5).

Only the model's choice is real. The tools return canned answers, so no database or web is used.
"""
import json
import re
import time
from pathlib import Path
from unittest.mock import patch

from services import agent
from services.mcp_client import call_tool as real_call_tool

CASES_FILE = Path(__file__).with_name("routing_cases.json")
PROJECT = "11111111-1111-1111-1111-111111111111"
VALID_TOOLS = {"search_workspace_documents", "web_search", "calculator", "get_project_tasks", "create_task", "none"}

MIN_GAP = 4.5  # seconds between model requests: the free tier allows 15 per minute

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
                },
                {
                    "file_name": "spec.pdf",
                    "chunk_index": 7,
                    "similarity": 0.78,
                    "content": "Ownership: the billing module is owned by the Payments team. Deployment happens every Tuesday. The report concluded that customer churn fell by 12% after the onboarding redesign.",
                },
            ],
        }
    ),
    "web_search": "Example result: typical API latency targets are between 100 and 300 ms (source: example.com).",
    "get_project_tasks": json.dumps({"ok": True, "tasks": [{"title": "Draft the report", "status": "todo"}]}),
    "create_task": json.dumps({"ok": True, "task": {"title": "Book the demo room", "status": "todo"}}),
}


def load_cases() -> list[dict]:
    return json.loads(CASES_FILE.read_text(encoding="utf-8"))


def cited_files(answer: str) -> set[str]:
    """File names written in square brackets, like [spec.pdf]."""
    return set(re.findall(r"\[([^\[\]]+?\.pdf)\]", answer, flags=re.IGNORECASE))


def _paced(real):
    """Wrap the model call so requests are at least MIN_GAP seconds apart."""
    last = [0.0]

    def wrapper(*args, **kwargs):
        wait = MIN_GAP - (time.monotonic() - last[0])
        if wait > 0:
            time.sleep(wait)
        last[0] = time.monotonic()
        return real(*args, **kwargs)

    return wrapper


async def _canned_call(name: str, args: dict):
    if name == "calculator":
        return await real_call_tool(name, args)  # the calculator is safe and local, so use the real one
    return CANNED.get(name, "ok")


async def run_case(case: dict) -> dict:
    trace: list[str] = []
    with patch.object(agent, "call_tool", _canned_call):
        answer = await agent.run_agent(case["prompt"], access_token="eval-token", project_id=PROJECT, trace=trace)

    first = trace[0] if trace else "none"
    result = {
        "prompt": case["prompt"],
        "expected": case["expected"],
        "first": first,
        "trace": trace,
        "routed": first == case["expected"],
        "cited": None,
    }
    if case.get("cites"):
        result["cited"] = "spec.pdf" in cited_files(answer)
    return result


async def evaluate(cases: list[dict]) -> list[dict]:
    with patch.object(agent, "_generate_with_retry", _paced(agent._generate_with_retry)):
        return [await run_case(case) for case in cases]


def summarise(results: list[dict]) -> dict:
    routed = sum(r["routed"] for r in results)
    cite_cases = [r for r in results if r["cited"] is not None]
    cited = sum(r["cited"] for r in cite_cases)
    return {
        "total": len(results),
        "routed": routed,
        "accuracy": routed / len(results) if results else 0.0,
        "cite_total": len(cite_cases),
        "cited": cited,
        "cite_rate": cited / len(cite_cases) if cite_cases else 1.0,
    }


def report(results: list[dict]) -> str:
    lines = []
    for r in results:
        mark = "ok  " if r["routed"] else "MISS"
        cite = "" if r["cited"] is None else ("  cited" if r["cited"] else "  NOT CITED")
        lines.append(f"{mark} expected={r['expected']:<27} got={r['first']:<27} {r['prompt']}{cite}")
    s = summarise(results)
    lines.append(
        f"\nRouting: {s['routed']}/{s['total']} = {s['accuracy']:.0%}   "
        f"Citations: {s['cited']}/{s['cite_total']} = {s['cite_rate']:.0%}"
    )
    return "\n".join(lines)