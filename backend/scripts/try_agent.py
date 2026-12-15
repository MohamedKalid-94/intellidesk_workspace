"""Manual check for Story 2.3. This is not a test and it is not part of the app.

Needs two values in your environment or in backend/.env:
  TEST_ACCESS_TOKEN  the access token of a signed-in user (valid for about an hour)
  TEST_PROJECT_ID    the id of a project that user owns

Run from the backend folder:  python scripts/try_agent.py "Add a task called Revise chapter 3"
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

import db  # noqa: E402
from services.agent import run_agent  # noqa: E402

TOKEN = os.environ["TEST_ACCESS_TOKEN"]
PROJECT = os.environ["TEST_PROJECT_ID"]


async def main() -> None:
    prompt = " ".join(sys.argv[1:]) or "Add a task called Revise chapter 3, then tell me what tasks I have."
    print(await run_agent(prompt, access_token=TOKEN, project_id=PROJECT))

    print("\nTasks stored for this project:")
    for task in await db.list_tasks(TOKEN, PROJECT):
        print(f"- [{task['status']}] {task['title']}")


if __name__ == "__main__":
    asyncio.run(main())