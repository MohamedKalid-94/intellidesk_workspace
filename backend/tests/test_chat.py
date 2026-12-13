import pytest
from fastapi.testclient import TestClient

from auth import get_current_user
from main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def signed_in():
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "test-user", "email": "t@example.com"}
    yield
    app.dependency_overrides.clear()


def test_chat_returns_reply(monkeypatch):
    monkeypatch.setattr("routers.chat.complete", lambda prompt: "Hi.")
    response = client.post("/api/chat", json={"message": "Say hi"})
    assert response.status_code == 200
    assert response.json() == {"reply": "Hi."}


def test_chat_rejects_blank_message():
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422


def test_chat_rejects_missing_message():
    assert client.post("/api/chat", json={}).status_code == 422


def test_chat_returns_503_when_llm_fails(monkeypatch):
    def boom(prompt):
        raise RuntimeError("provider down")

    monkeypatch.setattr("routers.chat.complete", boom)
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 503