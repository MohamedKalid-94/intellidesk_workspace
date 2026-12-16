"""Measure how long the first words take to appear (workbook exercise 5.1.a).

Run from the backend folder:
  python scripts/measure_stream.py https://your-backend.onrender.com "$TOKEN" "Count to 20 slowly"
It prints the time to the first message, the time to the first word, and the total time, for the streaming
route, and the total time for the plain chat route. The words arrive early with streaming. The total is about the same.
"""
import json
import sys
import time

import httpx


def measure(base_url: str, token: str, message: str, project_id: str | None = None, timeout: float = 120.0) -> dict:
    """Time the streaming route: when the first message and the first word arrive, and when it ends."""
    payload = {"messages": [{"role": "user", "parts": [{"type": "text", "text": message}]}]}
    if project_id:
        payload["projectId"] = project_id

    started = time.perf_counter()
    first_message = first_word = None
    pieces = 0
    with httpx.Client(timeout=timeout) as client:
        with client.stream("POST", f"{base_url}/api/chat/stream", json=payload, headers={"Authorization": f"Bearer {token}"}) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                elapsed = time.perf_counter() - started
                data = line[len("data: "):]
                if data == "[DONE]":
                    break
                if first_message is None:
                    first_message = elapsed
                if json.loads(data).get("type") == "text-delta":
                    pieces += 1
                    if first_word is None:
                        first_word = elapsed
    return {
        "first_message_s": first_message,
        "first_word_s": first_word,
        "total_s": time.perf_counter() - started,
        "text_pieces": pieces,
    }


def measure_plain(base_url: str, token: str, message: str, timeout: float = 120.0) -> float:
    """Time the plain chat route, which sends nothing until the whole answer is ready."""
    started = time.perf_counter()
    response = httpx.post(f"{base_url}/api/chat", json={"message": message}, headers={"Authorization": f"Bearer {token}"}, timeout=timeout)
    response.raise_for_status()
    return time.perf_counter() - started


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    base, token, text = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
    streamed = measure(base, token, text)
    print(f"Streaming:  first message {streamed['first_message_s']:.2f}s | first word {streamed['first_word_s'] or float('nan'):.2f}s"
          f" | total {streamed['total_s']:.2f}s | {streamed['text_pieces']} pieces of text")
    print(f"Plain chat: nothing until {measure_plain(base, token, text):.2f}s")