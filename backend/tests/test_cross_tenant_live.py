"""Live check against the real database. Skipped unless the environment variables below are set."""
import asyncio
import os

import pytest
from dotenv import load_dotenv

import db

load_dotenv()

pytestmark = pytest.mark.live

NEEDED = ("SUPABASE_URL", "SUPABASE_ANON_KEY", "TEST_TOKEN_A", "TEST_TOKEN_B", "TEST_PROJECT_A")


@pytest.fixture(autouse=True)
def require_environment():
    missing = [name for name in NEEDED if not os.environ.get(name)]
    if missing:
        pytest.skip("set " + ", ".join(missing) + " to run this test")


def test_user_a_can_use_their_own_project():
    task = asyncio.run(db.insert_task(os.environ["TEST_TOKEN_A"], os.environ["TEST_PROJECT_A"], "[test] live check"))
    assert task["title"] == "[test] live check"


def test_user_b_cannot_write_into_user_as_project():
    with pytest.raises(db.DatabaseError):
        asyncio.run(db.insert_task(os.environ["TEST_TOKEN_B"], os.environ["TEST_PROJECT_A"], "forged task"))


def test_user_b_cannot_read_user_as_tasks():
    assert asyncio.run(db.list_tasks(os.environ["TEST_TOKEN_B"], os.environ["TEST_PROJECT_A"])) == []