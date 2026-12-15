import asyncio

from services.mcp_client import call_tool, list_tools


def test_the_server_offers_its_tools():
    names = {tool.name for tool in asyncio.run(list_tools())}
    assert {"calculator", "web_search"} <= names


def test_a_tool_can_be_called_by_name():
    assert asyncio.run(call_tool("calculator", {"expression": "2 + 2"})) == "4.0"


def test_many_calls_at_once_do_not_interfere():
    async def many():
        return await asyncio.gather(*[call_tool("calculator", {"expression": f"{i} + 1"}) for i in range(25)])

    assert asyncio.run(many()) == [f"{i + 1}.0" for i in range(25)]