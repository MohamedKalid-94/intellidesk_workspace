"""Run the routing evaluation against the real model and print a readable report.

Needs GEMINI_API_KEY in backend/.env. Only the model's tool choice is real: the tools return canned answers.
Run from the backend folder:  python scripts/run_routing_eval.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import routing_eval  # noqa: E402


async def main() -> int:
    results = await routing_eval.evaluate(routing_eval.load_cases())
    print(routing_eval.report(results))
    summary = routing_eval.summarise(results)
    return 0 if summary["accuracy"] >= 0.9 and summary["cite_rate"] >= 0.8 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))