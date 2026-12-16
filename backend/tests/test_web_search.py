import asyncio

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

import mcp_server
from mcp_server import mcp


class FakeTavily:
    def __init__(self, results):
        self.results, self.seen = results, {}

    def search(self, query, max_results):
        self.seen = {"query": query, "max_results": max_results}
        return {"results": self.results}


def search(query: str) -> str:
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool("web_search", {"query": query})

    return asyncio.run(run()).content[0].text


def test_results_carry_their_source_address_and_are_capped(monkeypatch):
    fake = FakeTavily(
        [
            {"title": "Python 3.14", "url": "https://python.org/3.14", "content": "x" * 800},
            {"title": "Release notes", "url": "https://example.com/notes", "content": "short"},
        ]
    )
    monkeypatch.setattr(mcp_server, "_tavily", lambda: fake)

    text = search("latest python")

    assert fake.seen == {"query": "latest python", "max_results": 3}
    assert text.startswith("Python 3.14 (https://python.org/3.14): " + "x" * 500) and "x" * 501 not in text
    assert "Release notes (https://example.com/notes): short" in text


def test_no_results_gives_a_clear_message(monkeypatch):
    monkeypatch.setattr(mcp_server, "_tavily", lambda: FakeTavily([]))
    assert search("nothing here") == "No results found."


def test_a_missing_api_key_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(ToolError, match="not set up"):
        search("anything")