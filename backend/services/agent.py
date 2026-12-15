from google.genai import types

from services.llm import DEFAULT_MODEL, generate_content_with_retry
from services.mcp_client import call_tool, list_tools

MAX_ROUNDS = 3
NO_ANSWER = "The AI did not return an answer. Please try rephrasing."

# Arguments only the host may fill in. The model never sees them and cannot set them.
HIDDEN_ARGS = ("access_token", "project_id")

# Tool names that must not run until the user has confirmed (see 2.3.5). Empty for now.
CONFIRM_REQUIRED: set[str] = set()


def _schema(tool) -> dict:
    """A tool's JSON schema. Newer MCP versions renamed inputSchema to input_schema."""
    return getattr(tool, "input_schema", None) or tool.inputSchema


def _hidden_params(tool) -> list[str]:
    properties = _schema(tool).get("properties", {})
    return [name for name in HIDDEN_ARGS if name in properties]


def _is_available(tool, context: dict) -> bool:
    """Offer a tool only if the host can supply every hidden argument it needs."""
    return all(context.get(name) for name in _hidden_params(tool))


def _visible_schema(schema: dict) -> dict:
    """The schema the model gets to see: hidden arguments removed."""
    properties = {k: v for k, v in schema.get("properties", {}).items() if k not in HIDDEN_ARGS}
    required = [r for r in schema.get("required", []) if r not in HIDDEN_ARGS]
    return {**schema, "properties": properties, "required": required}


def _inject(schema: dict, model_args: dict, context: dict) -> dict:
    """Keep only the arguments the model is allowed to choose, then add the real hidden values."""
    allowed = set(schema.get("properties", {})) - set(HIDDEN_ARGS)
    args = {k: v for k, v in model_args.items() if k in allowed}
    for name in HIDDEN_ARGS:
        if name in schema.get("properties", {}):
            args[name] = context[name]
    return args


def _declaration(tool) -> types.FunctionDeclaration:
    visible = _visible_schema(_schema(tool))
    kwargs = {"name": tool.name, "description": tool.description or ""}
    if visible["properties"]:  # a tool with no visible arguments must not declare parameters
        kwargs["parameters_json_schema"] = visible
    return types.FunctionDeclaration(**kwargs)


def _scrub(text: str, context: dict) -> str:
    """Make sure an error message can never carry the user's token back to the model."""
    token = context.get("access_token")
    return text.replace(token, "[redacted]") if token else text


def _first_candidate(response):
    candidates = getattr(response, "candidates", None) or []
    return candidates[0] if candidates else None


async def run_agent(
    prompt: str,
    *,
    access_token: str | None = None,
    project_id: str | None = None,
    max_rounds: int = MAX_ROUNDS,
) -> str:
    context = {"access_token": access_token, "project_id": project_id}
    tools = {t.name: t for t in await list_tools() if _is_available(t, context)}
    config = types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=[_declaration(t) for t in tools.values()])]
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]

    for _ in range(max_rounds):
        response = generate_content_with_retry(
            model=DEFAULT_MODEL,
            contents=contents,
            config=config,
            )
        candidate = _first_candidate(response)
        parts = (candidate.content.parts or []) if candidate is not None and candidate.content is not None else []
        calls = [p.function_call for p in parts if p.function_call]

        if not calls:
            return response.text or NO_ANSWER

        response_parts = []
        for call in calls:
            tool = tools.get(call.name)
            if tool is None:
                payload = {"error": f"Unknown tool: {call.name}"}
            elif call.name in CONFIRM_REQUIRED:
                payload = {"error": "This action needs the user's confirmation first. Ask them to confirm."}
            else:
                try:
                    args = _inject(_schema(tool), dict(call.args or {}), context)
                    payload = {"result": await call_tool(call.name, args)}
                except Exception as exc:
                    payload = {"error": _scrub(str(exc), context)}
            response_parts.append(types.Part.from_function_response(name=call.name, response=payload))

        contents.append(candidate.content)
        contents.append(types.Content(role="user", parts=response_parts))

    return "I could not finish this within the allowed number of tool calls."