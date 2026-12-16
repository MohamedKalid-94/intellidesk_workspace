import pytest
from google.genai import errors

from services import llm
from tests.fakes import FakeLlm


def busy():
    return errors.ServerError(503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})


def refused(code):
    return errors.ClientError(code, {"error": {"code": code, "message": "no", "status": "REFUSED"}})


@pytest.fixture
def waits(monkeypatch):
    waited = []

    async def fake_sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(llm.asyncio, "sleep", fake_sleep)
    return waited


def use(monkeypatch, script):
    fake = FakeLlm(script)
    monkeypatch.setattr(llm, "_client", fake)
    return fake


async def collect(pieces):
    return [piece async for piece in pieces]


async def test_the_pieces_arrive_in_order_and_empty_ones_are_skipped(monkeypatch, waits):
    use(monkeypatch, [["Hel", "", "lo"]])
    assert await collect(llm.astream("Say hello")) == ["Hel", "lo"]


async def test_the_instruction_and_temperature_are_sent(monkeypatch, waits):
    fake = use(monkeypatch, [["ok"]])
    await collect(llm.astream("Say hi", system_instruction="Be brief.", temperature=0.2))
    config = fake.calls[0]["config"]
    assert config.system_instruction == "Be brief." and config.temperature == 0.2


async def test_a_busy_provider_is_retried_before_anything_is_shown(monkeypatch, waits):
    fake = use(monkeypatch, [busy(), ["ok"]])
    assert await collect(llm.astream("Say hi")) == ["ok"]
    assert len(fake.calls) == 2 and waits == [1]


async def test_a_failure_after_text_was_shown_is_raised_and_never_retried(monkeypatch, waits):
    fake = use(monkeypatch, [["Hel", busy()]])
    shown = []
    with pytest.raises(RuntimeError, match="stream failed"):
        async for piece in llm.astream("Say hi"):
            shown.append(piece)
    assert shown == ["Hel"] and len(fake.calls) == 1 and waits == []


async def test_a_wrong_model_name_fails_at_once(monkeypatch, waits):
    fake = use(monkeypatch, [refused(404)])
    with pytest.raises(RuntimeError, match="stream failed"):
        await collect(llm.astream("Say hi"))
    assert len(fake.calls) == 1 and waits == []


async def test_it_gives_up_after_the_retries(monkeypatch, waits):
    fake = use(monkeypatch, [busy(), busy(), busy()])
    with pytest.raises(RuntimeError, match="stream failed"):
        await collect(llm.astream("Say hi"))
    assert len(fake.calls) == 3 and waits == [1, 2]


async def test_the_reader_can_stop_early_without_an_error(monkeypatch, waits):
    use(monkeypatch, [["one", "two", "three"]])
    pieces = llm.astream("Count")
    assert await pieces.__anext__() == "one"
    await pieces.aclose()