"""Live check against the real database, through the same tool functions the agent uses.
Skipped unless the environment variables below are set."""
import asyncio
import json
import os

import pytest
from dotenv import load_dotenv

from services.mcp_client import call_tool

load_dotenv()

pytestmark = pytest.mark.live

NEEDED = ("SUPABASE_URL", "SUPABASE_ANON_KEY", "TEST_TOKEN_A", "TEST_TOKEN_B", "TEST_PROJECT_A")


@pytest.fixture(autouse=True)
def require_environment():
    missing = [name for name in NEEDED if not os.environ.get(name)]
    if missing:
        pytest.skip("set " + ", ".join(missing) + " to run this test")


def tool(name: str, token_name: str, **args) -> dict:
    arguments = {"project_id": os.environ["TEST_PROJECT_A"], "access_token": os.environ[token_name], **args}
    return json.loads(asyncio.run(call_tool(name, arguments)))


def test_user_a_can_create_and_list_tasks_in_their_own_project():
    assert tool("create_task", "TEST_TOKEN_A", title="[test] live check")["ok"] is True
    listed = tool("get_project_tasks", "TEST_TOKEN_A")
    assert listed["ok"] is True and any(t["title"] == "[test] live check" for t in listed["tasks"])


def test_user_b_cannot_create_a_task_in_user_as_project():
    result = tool("create_task", "TEST_TOKEN_B", title="forged task")
    assert result["ok"] is False and "Permission denied" in result["error"]


def test_user_b_sees_no_tasks_in_user_as_project():
    assert tool("get_project_tasks", "TEST_TOKEN_B") == {"ok": True, "tasks": []}