"""Manual check for Story 4.1: see the plan the Planner makes for real goals.

Needs GEMINI_API_KEY in backend/.env. Run from the backend folder:  python scripts/try_planner.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from graph.planner import needs_plan, planner_node  # noqa: E402

GOALS = [
    "Read my spec, list the open questions, and add each as a task.",
    "Compare the latency target in our spec with typical industry targets.",
    "What does my spec say about rate limits?",
    "What is 15% of 840?",
]


async def main() -> None:
    for goal in GOALS:
        print(f"\nGoal: {goal}")
        if not needs_plan(goal):
            print("  -> simple request: skips planning and goes straight to the tool agent")
            continue
        state = await planner_node({"goal": goal})
        for number, step in enumerate(state["plan"], start=1):
            print(f"  {number}. {step}")


if __name__ == "__main__":
    asyncio.run(main())