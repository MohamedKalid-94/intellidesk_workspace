from fastmcp import Client

from mcp_server import mcp


async def list_tools():
    async with Client(mcp) as client:
        return await client.list_tools()


async def call_tool(name: str, arguments: dict) -> str | None:
    async with Client(mcp) as client:
        result = await client.call_tool(name, arguments)
        return result.content[0].text if result.content else None