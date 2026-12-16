import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors
from pydantic import BaseModel

from services import llm

BACKEND = Path(__file__).resolve().parents[1]


class Pick(BaseModel):
    answer: int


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


class FakeAioModels:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return Reply(item)


class FakeClient:
    def __init__(self, script):
        self.models = FakeModels(script)
        self.aio = SimpleNamespace(models=FakeAioModels(script))


@pytest.fixture
def waits(monkeypatch):
    waited = []

    async def fake_async_sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(llm.time, "sleep", waited.append)
    monkeypatch.setattr(llm.asyncio, "sleep", fake_async_sleep)
    return waited


def use(monkeypatch, script):
    client = FakeClient(script)
    monkeypatch.setattr(llm, "_client", client)
    return client


# ---- complete() and stream(): the simple blocking calls ----
def test_complete_returns_the_text(monkeypatch, waits):
    client = use(monkeypatch, ["Hi."])
    assert llm.complete("Say hi") == "Hi."
    assert client.models.calls == 1 and waits == []


def test_a_reply_with_no_text_becomes_an_empty_string(monkeypatch, waits):
    use(monkeypatch, [None])
    assert llm.complete("Say hi") == ""


def test_a_busy_provider_is_retried_with_growing_pauses(monkeypatch, waits):
    client = use(monkeypatch, [busy(), busy(), "Hi."])
    assert llm.complete("Say hi") == "Hi."
    assert client.models.calls == 3 and waits == [1, 2]


def test_rate_limits_and_network_blips_are_retried(monkeypatch, waits):
    use(monkeypatch, [refused(429), httpx.ConnectError("no route"), "Hi."])
    assert llm.complete("Say hi") == "Hi."


def test_a_wrong_model_name_fails_at_once_instead_of_waiting(monkeypatch, waits):
    client = use(monkeypatch, [refused(404)])
    with pytest.raises(RuntimeError, match="1 attempt"):
        llm.complete("Say hi")
    assert client.models.calls == 1 and waits == []


def test_it_gives_up_after_the_retries(monkeypatch, waits):
    client = use(monkeypatch, [busy(), busy(), busy()])
    with pytest.raises(RuntimeError, match="3 attempt"):
        llm.complete("Say hi")
    assert client.models.calls == 3 and waits == [1, 2]


def test_stream_yields_the_pieces_and_skips_empty_ones(monkeypatch):
    use(monkeypatch, [[Reply("Hel"), Reply(""), Reply(None), Reply("lo")]])
    assert list(llm.stream("Say hello")) == ["Hel", "lo"]


def test_stream_errors_become_runtime_errors(monkeypatch):
    use(monkeypatch, [busy()])
    with pytest.raises(RuntimeError, match="stream failed"):
        list(llm.stream("Say hello"))


# ---- acomplete(): the same rules, without blocking the server ----
async def test_acomplete_sends_the_instruction_and_temperature(monkeypatch, waits):
    client = use(monkeypatch, ["Hi."])
    assert await llm.acomplete("Say hi", system_instruction="Be brief.", temperature=0.0) == "Hi."
    config = client.aio.models.calls[0]["config"]
    assert config.system_instruction == "Be brief." and config.temperature == 0.0


async def test_acomplete_retries_a_busy_provider(monkeypatch, waits):
    client = use(monkeypatch, [busy(), busy(), "Hi."])
    assert await llm.acomplete("Say hi") == "Hi."
    assert len(client.aio.models.calls) == 3 and waits == [1, 2]


async def test_acomplete_fails_at_once_for_a_wrong_model(monkeypatch, waits):
    client = use(monkeypatch, [refused(404)])
    with pytest.raises(RuntimeError, match="1 attempt"):
        await llm.acomplete("Say hi")
    assert len(client.aio.models.calls) == 1 and waits == []


# ---- acomplete_structured(): answers that must have a shape ----
async def test_a_valid_answer_comes_back_as_the_model_class(monkeypatch, waits):
    client = use(monkeypatch, ['{"answer": 3}'])
    result = await llm.acomplete_structured("Pick a number", Pick)
    assert result == Pick(answer=3)
    config = client.aio.models.calls[0]["config"]
    assert config.response_mime_type == "application/json" and config.response_schema == Pick
    assert config.temperature == 0.0


async def test_an_answer_wrapped_in_a_code_fence_is_still_read(monkeypatch, waits):
    use(monkeypatch, ['```json\n{"answer": 4}\n```'])
    assert (await llm.acomplete_structured("Pick a number", Pick)).answer == 4


async def test_an_invalid_answer_is_asked_for_again_with_the_problem_named(monkeypatch, waits):
    client = use(monkeypatch, ["not json at all", '{"answer": 5}'])
    assert (await llm.acomplete_structured("Pick a number", Pick)).answer == 5
    second_prompt = client.aio.models.calls[1]["contents"]
    assert "previous reply was not valid" in second_prompt and "Pick a number" in second_prompt


async def test_it_gives_up_after_two_invalid_answers(monkeypatch, waits):
    client = use(monkeypatch, ['{"answer": "x"}', '{"nope": 1}'])
    with pytest.raises(llm.StructuredOutputError, match="Pick"):
        await llm.acomplete_structured("Pick a number", Pick)
    assert len(client.aio.models.calls) == 2


# ---- settings ----
def settings_seen_by_a_fresh_program(**env):
    """Read the settings in a separate program, so nothing in this test run is disturbed."""
    code = "from services import llm; print(llm.DEFAULT_TEMPERATURE, llm.DEFAULT_MAX_TOKENS)"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND, capture_output=True, timeout=60, text=True,
        env={**os.environ, "GEMINI_API_KEY": "dummy-for-ci", **env},
    )
    assert result.returncode == 0, result.stderr[-500:]
    return result.stdout.split()


def test_temperature_and_length_come_from_settings():
    assert settings_seen_by_a_fresh_program(LLM_TEMPERATURE="0.2", LLM_MAX_TOKENS="256") == ["0.2", "256"]


def test_the_settings_have_sensible_defaults():
    env = {k: v for k, v in os.environ.items() if k not in ("LLM_TEMPERATURE", "LLM_MAX_TOKENS")}
    result = subprocess.run(
        [sys.executable, "-c", "from services import llm; print(llm.DEFAULT_TEMPERATURE, llm.DEFAULT_MAX_TOKENS)"],
        cwd=BACKEND, capture_output=True, timeout=60, text=True, env={**env, "GEMINI_API_KEY": "dummy-for-ci"},
    )
    assert result.stdout.split() == ["0.7", "1024"]


@pytest.mark.live
def test_complete_with_the_real_model():
    assert len(llm.complete("Say hi in one word")) > 0