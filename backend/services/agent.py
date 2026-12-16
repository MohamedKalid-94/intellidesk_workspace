
from google.genai import types

from services.llm import (
    DEFAULT_MODEL,
    _client,
    generate_content_with_retry,
)
from services.mcp_client import call_tool, list_tools

MAX_ROUNDS = 3
NO_ANSWER = "The AI did not return an answer. Please try rephrasing."

ROUTING_POLICY = """You are IntelliDesk, an assistant for one user's project workspace.

Choose tools like this:
- Questions about the user's own material (their uploaded documents, "my notes", "the spec", "the report") -> search_workspace_documents.
- Questions about the outside world (current events, public facts, prices, weather, anything that changes) -> web_search.
- Arithmetic -> calculator. Never do maths in your head.
- Questions about their tasks, or a request to add one -> get_project_tasks or create_task.
- Greetings and general conversation need no tool.
If a question needs both the user's documents and outside information, search the documents first, then the web."""

# Arguments only the host may fill in.
# The model never sees them and cannot set them.
HIDDEN_ARGS = ("access_token", "project_id")

# Tools requiring confirmation before execution.
CONFIRM_REQUIRED: set[str] = set()


def _schema(tool) -> dict:
    """Get the tool's JSON schema."""
    return (
        getattr(tool, "input_schema", None)
        or tool.inputSchema
    )


def _hidden_params(tool) -> list[str]:
    properties = _schema(tool).get("properties", {})
    return [
        name
        for name in HIDDEN_ARGS
        if name in properties
    ]


def _is_available(tool, context: dict) -> bool:
    """Offer a tool only if the host can supply every hidden argument."""
    return all(
        context.get(name)
        for name in _hidden_params(tool)
    )


def _visible_schema(schema: dict) -> dict:
    """Remove host-controlled arguments from the model schema."""

    properties = {
        key: value
        for key, value in schema.get("properties", {}).items()
        if key not in HIDDEN_ARGS
    }

    required = [
        name
        for name in schema.get("required", [])
        if name not in HIDDEN_ARGS
    ]

    return {
        **schema,
        "properties": properties,
        "required": required,
    }


def _inject(
    schema: dict,
    model_args: dict,
    context: dict,
) -> dict:
    """Keep model-selected arguments and inject trusted host values."""

    allowed = (
        set(schema.get("properties", {}))
        - set(HIDDEN_ARGS)
    )

    args = {
        key: value
        for key, value in model_args.items()
        if key in allowed
    }

    for name in HIDDEN_ARGS:
        if name in schema.get("properties", {}):
            args[name] = context[name]

    return args


def _declaration(tool) -> types.FunctionDeclaration:
    """Create a Gemini function declaration."""

    visible = _visible_schema(_schema(tool))

    kwargs = {
        "name": tool.name,
        "description": tool.description or "",
    }

    if visible["properties"]:
        kwargs["parameters_json_schema"] = visible

    return types.FunctionDeclaration(**kwargs)


def _scrub(text: str, context: dict) -> str:
    """Prevent access tokens from appearing in error messages."""

    token = context.get("access_token")

    return (
        text.replace(token, "[redacted]")
        if token
        else text
    )


def _first_candidate(response):
    candidates = getattr(response, "candidates", None) or []

    return candidates[0] if candidates else None


def _generate_with_retry(
    *,
    model: str,
    contents,
    config,
    retries: int = 2,
):
    """
    Generate Gemini content with retries.

    Uses the agent-level _client so existing tests can mock it.
    """

    import time
    import httpx
    from google.genai import errors

    last_error = None

    for attempt in range(retries + 1):
        try:
            return _client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )

        except Exception as exc:
            last_error = exc

            transient = (
                isinstance(exc, errors.ServerError)
                or (
                    isinstance(exc, errors.ClientError)
                    and exc.code == 429
                )
                or isinstance(exc, httpx.TransportError)
            )

            if not transient:
                break

            if attempt < retries:
                time.sleep(2 ** attempt)

    raise RuntimeError(
        f"LLM request failed after {retries + 1} attempt(s): "
        f"{last_error}"
    ) from last_error


async def run_agent(
    prompt: str,
    *,
    access_token: str | None = None,
    project_id: str | None = None,
    max_rounds: int = MAX_ROUNDS,
) -> str:

    context = {
        "access_token": access_token,
        "project_id": project_id,
    }

    tools = {
        tool.name: tool
        for tool in await list_tools()
        if _is_available(tool, context)
    }

    config = types.GenerateContentConfig(
        system_instruction=ROUTING_POLICY,
        tools=[types.Tool(function_declarations=[_declaration(t) for t in tools.values()])],
        )

    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(text=prompt)
            ],
        )
    ]

    for _ in range(max_rounds):

        response = _generate_with_retry(
            model=DEFAULT_MODEL,
            contents=contents,
            config=config,
        )

        candidate = _first_candidate(response)

        parts = (
            candidate.content.parts or []
            if candidate is not None
            and candidate.content is not None
            else []
        )

        calls = [
            part.function_call
            for part in parts
            if part.function_call
        ]

        if not calls:
            return response.text or NO_ANSWER

        response_parts = []

        for call in calls:

            tool = tools.get(call.name)

            if tool is None:

                payload = {
                    "error": f"Unknown tool: {call.name}"
                }

            elif call.name in CONFIRM_REQUIRED:

                payload = {
                    "error": (
                        "This action needs the user's "
                        "confirmation first. Ask them to confirm."
                    )
                }

            else:

                try:
                    args = _inject(
                        _schema(tool),
                        dict(call.args or {}),
                        context,
                    )

                    result = await call_tool(
                        call.name,
                        args,
                    )

                    payload = {
                        "result": result
                    }

                except Exception as exc:

                    payload = {
                        "error": _scrub(
                            str(exc),
                            context,
                        )
                    }

            response_parts.append(
                types.Part.from_function_response(
                    name=call.name,
                    response=payload,
                )
            )

        contents.append(candidate.content)

        contents.append(
            types.Content(
                role="user",
                parts=response_parts,
            )
        )

    return (
        "I could not finish this within "
        "the allowed number of tool calls."
    )
