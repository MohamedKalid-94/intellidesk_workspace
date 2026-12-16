
import pytest
from fastapi.testclient import TestClient

from auth import get_current_user
from main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def authenticated_test_user():
    """Mock authentication for chat unit tests."""
    previous = app.dependency_overrides.get(get_current_user)

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "test-user",
        "email": "test@example.com",
    }

    yield

    if previous is None:
        app.dependency_overrides.pop(get_current_user, None)
    else:
        app.dependency_overrides[get_current_user] = previous


def test_chat_returns_reply(monkeypatch):
    monkeypatch.setattr("routers.chat.complete", lambda prompt: "Hi.")
    response = client.post("/api/chat", json={"message": "Say hi"})

    assert response.status_code == 200
    assert response.json() == {"reply": "Hi."}


def test_chat_rejects_blank_message():
    response = client.post("/api/chat", json={"message": "   "})
    assert response.status_code == 422


def test_chat_rejects_missing_message():
    response = client.post("/api/chat", json={})
    assert response.status_code == 422


def test_chat_returns_503_when_llm_fails(monkeypatch):
    def boom(prompt):
        raise RuntimeError("provider down")

    monkeypatch.setattr("routers.chat.complete", boom)

    response = client.post("/api/chat", json={"message": "hi"})
    assert response.status_code == 503


def test_chat_returns_502_when_the_reply_is_empty(monkeypatch):
    monkeypatch.setattr("routers.chat.complete", lambda prompt: "")

    response = client.post("/api/chat", json={"message": "hi"})
    assert response.status_code == 502
