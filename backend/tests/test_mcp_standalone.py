import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_the_tool_server_starts_on_its_own_and_stops_when_its_input_closes():
    env = {**os.environ, "GEMINI_API_KEY": os.environ.get("GEMINI_API_KEY", "dummy-for-ci")}
    result = subprocess.run(
        [sys.executable, "mcp_server.py"], cwd=BACKEND, input=b"", capture_output=True, timeout=60, env=env
    )
    assert result.returncode == 0, result.stderr.decode()[-500:]