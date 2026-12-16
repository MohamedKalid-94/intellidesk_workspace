"""Manual check for Story 4.2: run the whole agent graph for real and watch it work.

Needs GEMINI_API_KEY in backend/.env, and for goals that use your data also:
  TEST_ACCESS_TOKEN  a signed-in user's access token (valid for about an hour)
  TEST_PROJECT_ID    the id of a project that user owns

Run from the backend folder:
  python scripts/try_graph.py "Read my spec, list the open questions, and add each as a task."
  python scripts/try_graph.py --always-fail "Summarise my notes and list the main topics."
--always-fail makes the reviewer reject every draft, to show the retry limit stopping the run safely.
"""
import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from graph import auditor  # noqa: E402
from graph.auditor import Verdict  # noqa: E402
from graph.build import run_graph  # noqa: E402


async def always_fail(prompt, schema, **kwargs):
    return Verdict(verdict="FAIL", critique="This is a demonstration: the reviewer rejects every draft.")


async def main() -> None:
    args = sys.argv[1:]
    if args and args[0] == "--always-fail":
        auditor.acomplete_structured = always_fail
        args = args[1:]
    goal = " ".join(args) or "Summarise my notes and list the main topics."

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    result = await run_graph(
        goal,
        access_token=os.environ.get("TEST_ACCESS_TOKEN"),
        project_id=os.environ.get("TEST_PROJECT_ID"),
    )
    print("\n=== Answer ===")
    print(result["answer"])


if __name__ == "__main__":
    asyncio.run(main())