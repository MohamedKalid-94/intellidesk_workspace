import httpx
import pytest
from google.genai import errors

from services import llm


def busy(code=503):
    return errors.ServerError(code, {"error": {"code": code, "message": "busy", "status": "UNAVAILABLE"}})


def refused(code):
    return errors.ClientError(code, {"error": {"code": code, "message": "no", "status": "REFUSED"}})


class Reply:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    def generate_content(self, model, contents, config):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return Reply(item)

    def generate_content_stream(self, model, contents, config):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return iter(item)


class FakeClient:
    def __init__(self, script):
        self.models = FakeModels(script)


@pytest.fixture
def waits(monkeypatch):
    waited = []
    monkeypatch.setattr(llm.time, "sleep", waited.append)
    return waited


def use(monkeypatch, script):
    client = FakeClient(script)
    monkeypatch.setattr(llm, "_client", client)
    return client.models


def test_complete_returns_the_text(monkeypatch, waits):
    models = use(monkeypatch, ["Hi."])
    assert llm.complete("Say hi") == "Hi."
    assert models.calls == 1 and waits == []


def test_a_reply_with_no_text_becomes_an_empty_string(monkeypatch, waits):
    use(monkeypatch, [None])
    assert llm.complete("Say hi") == ""


def test_a_busy_provider_is_retried_with_growing_pauses(monkeypatch, waits):
    models = use(monkeypatch, [busy(), busy(), "Hi."])
    assert llm.complete("Say hi") == "Hi."
    assert models.calls == 3 and waits == [1, 2]


def test_rate_limits_are_retried(monkeypatch, waits):
    models = use(monkeypatch, [refused(429), "Hi."])
    assert llm.complete("Say hi") == "Hi."
    assert models.calls == 2


def test_network_blips_are_retried(monkeypatch, waits):
    models = use(monkeypatch, [httpx.ConnectError("no route"), "Hi."])
    assert llm.complete("Say hi") == "Hi."
    assert models.calls == 2


def test_a_wrong_model_name_fails_at_once_instead_of_waiting(monkeypatch, waits):
    models = use(monkeypatch, [refused(404)])
    with pytest.raises(RuntimeError, match="1 attempt"):
        llm.complete("Say hi")
    assert models.calls == 1 and waits == []


def test_it_gives_up_after_the_retries(monkeypatch, waits):
    models = use(monkeypatch, [busy(), busy(), busy()])
    with pytest.raises(RuntimeError, match="3 attempt"):
        llm.complete("Say hi")
    assert models.calls == 3 and waits == [1, 2]


def test_stream_yields_the_pieces_and_skips_empty_ones(monkeypatch):
    use(monkeypatch, [[Reply("Hel"), Reply(""), Reply(None), Reply("lo")]])
    assert list(llm.stream("Say hello")) == ["Hel", "lo"]


def test_stream_errors_become_runtime_errors(monkeypatch):
    use(monkeypatch, [busy()])
    with pytest.raises(RuntimeError, match="stream failed"):
        list(llm.stream("Say hello"))


@pytest.mark.live
def test_complete_with_the_real_model():
    assert len(llm.complete("Say hi in one word")) > 0