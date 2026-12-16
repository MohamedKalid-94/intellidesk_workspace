"""Tests against a REAL server on a real network port, because buffering and disconnects only exist there."""
import asyncio
import importlib.util
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from auth import get_access_token, get_current_user
from main import app
from routers import stream

PACE = 0.25  # seconds between the messages of the slow fake run

spec = importlib.util.spec_from_file_location("measure_stream", Path(__file__).resolve().parents[1] / "scripts" / "measure_stream.py")
measure_stream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure_stream)


@pytest.fixture
def server():
    app.dependency_overrides[get_current_user] = lambda: {"user_id": "u1", "email": "u@x.com"}
    app.dependency_overrides[get_access_token] = lambda: "user-token"
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    instance = uvicorn.Server(config)
    thread = threading.Thread(target=instance.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not instance.started:
        assert time.time() < deadline, "the test server did not start"
        time.sleep(0.02)
    port = instance.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    instance.should_exit = True
    thread.join(timeout=15)
    app.dependency_overrides.clear()


def slow_run(monkeypatch, pieces, cancelled=None):
    async def fake(goal, access_token=None, project_id=None):
        try:
            yield {"kind": "status", "action": "node", "label": "Planning…"}
            for index in range(pieces):
                await asyncio.sleep(PACE)
                yield {"kind": "text", "delta": f"piece{index} "}
        except asyncio.CancelledError:
            if cancelled is not None:
                cancelled.set()
            raise

    monkeypatch.setattr(stream, "stream_graph", fake)


PAYLOAD = {"messages": [{"role": "user", "parts": [{"type": "text", "text": "Count slowly"}]}]}


def test_messages_arrive_one_by_one_as_they_are_made_not_all_at_the_end(server, monkeypatch):
    slow_run(monkeypatch, pieces=6)
    arrivals, word_arrivals = [], []
    started = time.perf_counter()
    with httpx.Client(timeout=20) as client:
        with client.stream("POST", f"{server}/api/chat/stream", json=PAYLOAD) as response:
            for line in response.iter_lines():
                if line.startswith("data: "):
                    arrivals.append(time.perf_counter() - started)
                    if '"text-delta"' in line:
                        word_arrivals.append(arrivals[-1])

    first, last = arrivals[0], arrivals[-1]
    assert first < 0.6                      # the first message does not wait for the run
    assert last - first > PACE * 5          # the rest are spread over the run: a buffering proxy would deliver them together
    gaps = [later - earlier for earlier, later in zip(word_arrivals, word_arrivals[1:])]
    assert len(word_arrivals) == 6 and all(gap > PACE * 0.4 for gap in gaps)  # each piece of text arrives on its own


def test_closing_the_connection_stops_the_work_on_the_server(server, monkeypatch):
    cancelled = threading.Event()
    slow_run(monkeypatch, pieces=200, cancelled=cancelled)  # would run for 50 seconds if nobody stopped it

    with httpx.Client(timeout=20) as client:
        with client.stream("POST", f"{server}/api/chat/stream", json=PAYLOAD) as response:
            for line in response.iter_lines():
                if '"text-delta"' in line:
                    break  # the user pressed Stop

    assert cancelled.wait(timeout=5), "the run kept going after the client disconnected"


def test_the_timing_script_sees_the_first_word_long_before_the_end(server, monkeypatch):
    slow_run(monkeypatch, pieces=6)
    result = measure_stream.measure(server, "user-token", "Count slowly")
    assert result["text_pieces"] == 6
    assert result["first_message_s"] < 0.6
    assert result["first_word_s"] < result["total_s"] - PACE * 3