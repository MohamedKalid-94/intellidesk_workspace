from google.genai import types

from services.llm import DEFAULT_MODEL, _client
from services.mcp_client import call_tool, list_tools

MAX_ROUNDS = 3
NO_ANSWER = "The AI did not return an answer. Please try rephrasing."


def _schema(tool) -> dict:
    """A tool's JSON schema. Newer MCP versions renamed inputSchema to input_schema."""
    return getattr(tool, "input_schema", None) or tool.inputSchema


def _declaration(tool) -> types.FunctionDeclaration:
    return types.FunctionDeclaration(
        name=tool.name,
        description=tool.description or "",
        parameters_json_schema=_schema(tool),
    )


def _first_candidate(response):
    candidates = getattr(response, "candidates", None) or []
    return candidates[0] if candidates else None


async def run_agent(prompt: str, max_rounds: int = MAX_ROUNDS) -> str:
    tools = {t.name: t for t in await list_tools()}
    config = types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=[_declaration(t) for t in tools.values()])]
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]

    for _ in range(max_rounds):
        response = _client.models.generate_content(model=DEFAULT_MODEL, contents=contents, config=config)
        candidate = _first_candidate(response)
        parts = (candidate.content.parts or []) if candidate is not None and candidate.content is not None else []
        calls = [p.function_call for p in parts if p.function_call]

        if not calls:
            return response.text or NO_ANSWER

        response_parts = []
        for call in calls:
            if call.name not in tools:
                payload = {"error": f"Unknown tool: {call.name}"}
            else:
                try:
                    payload = {"result": await call_tool(call.name, dict(call.args or {}))}
                except Exception as exc:
                    payload = {"error": str(exc)}
            response_parts.append(types.Part.from_function_response(name=call.name, response=payload))

        contents.append(candidate.content)
        contents.append(types.Content(role="user", parts=response_parts))

    return "I could not finish this within the allowed number of tool calls."