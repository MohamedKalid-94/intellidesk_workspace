import asyncio

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from mcp_server import mcp


def calculate(expression: str) -> str:
    async def run():
        async with Client(mcp) as client:
            return await client.call_tool("calculator", {"expression": expression})

    return asyncio.run(run()).content[0].text


@pytest.mark.parametrize(
    "expression, expected",
    [
        ("840 * 15 / 100", "126.0"),
        ("2 + 3 * 4", "14.0"),
        ("(2 + 3) * 4", "20.0"),
        ("-5 + 2", "-3.0"),
        ("2 ** 10", "1024.0"),
        ("7 / 2", "3.5"),
    ],
)
def test_it_does_arithmetic(expression, expected):
    assert calculate(expression) == expected


@pytest.mark.parametrize(
    "unsafe",
    [
        "__import__('os').system('echo hi')",
        "open('secrets.txt')",
        "'a' * 3",
        "[1, 2, 3]",
        "x + 1",
        "(lambda: 1)()",
        "9 ** 9 ** 9",
        "1 +",
        "2" * 101,
    ],
)
def test_anything_that_is_not_plain_arithmetic_is_refused(unsafe):
    with pytest.raises(ToolError):
        calculate(unsafe)


def test_dividing_by_zero_is_an_error_not_a_crash():
    with pytest.raises(ToolError, match="division by zero"):
        calculate("1 / 0")