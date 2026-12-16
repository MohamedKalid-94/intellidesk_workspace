import asyncio
import logging

from google.genai import types

from services.events import emit_status, emit_text, tool_label
from services.llm import DEFAULT_MODEL, RETRIES, _client, _is_transient
from services.mcp_client import call_tool, list_tools

logger = logging.getLogger(__name__)

MAX_ROUNDS = 3
NO_ANSWER = "The AI did not return an answer. Please try rephrasing."
LIMIT_REACHED = "I could not finish this within the allowed number of tool calls."

ROUTING_POLICY = """You are IntelliDesk, an assistant for one user's project workspace.

Choose tools like this:
- Questions about the user's own material (their uploaded documents, "my notes", "the spec", "the report") -> search_workspace_documents.
- Questions about the outside world (current events, public facts, prices, weather, anything that changes) -> web_search.
- Arithmetic -> calculator. Never do maths in your head.
- Questions about their tasks, or a request to add one -> get_project_tasks or create_task.
- Greetings and general conversation need no tool.
If a question needs both the user's documents and outside information, search the documents first, then the web.

When you use passages from the user's documents, cite the source file in square brackets right after the claim, like [spec.pdf]. Never invent a source.
If the documents do not contain the answer, say so plainly instead of guessing.
When you use web results, say the information comes from the web and give the source URL in parentheses."""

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


def _parts_of(response) -> list:
    candidate = _first_candidate(response)
    if candidate is None or candidate.content is None:
        return []
    return list(candidate.content.parts or [])


def _is_thought(part) -> bool:
    return bool(getattr(part, "thought", False))  # a model's private reasoning is never shown to anyone


async def _generate(contents, config) -> tuple[list, str]:
    """One model call that waits for the whole reply. Retried when the provider is busy."""
    for attempt in range(RETRIES + 1):
        try:
            response = await _client.aio.models.generate_content(model=DEFAULT_MODEL, contents=contents, config=config)
            return _parts_of(response), response.text or ""
        except Exception as exc:
            if not _is_transient(exc) or attempt >= RETRIES:
                raise RuntimeError(f"LLM request failed: {exc}") from exc
            await asyncio.sleep(2**attempt)
    raise AssertionError("unreachable")


async def _stream(contents, config, on_text) -> tuple[list, str]:
    """One model call that hands each piece of text to `on_text` as it arrives.

    Retried when the provider is busy, but only before any output: once something has arrived
    (text or a tool request) it cannot be taken back, so a later failure is raised.
    """
    for attempt in range(RETRIES + 1):
        parts: list = []
        pieces: list[str] = []
        try:
            stream = await _client.aio.models.generate_content_stream(model=DEFAULT_MODEL, contents=contents, config=config)
            async for chunk in stream:
                for part in _parts_of(chunk):
                    parts.append(part)  # the original parts are kept, so the model's own markers go back to it unchanged
                    if part.text and not part.function_call and not _is_thought(part):
                        pieces.append(part.text)
                        on_text(part.text)
            return parts, "".join(pieces)
        except Exception as exc:
            if parts or not _is_transient(exc) or attempt >= RETRIES:
                raise RuntimeError(f"LLM request failed: {exc}") from exc
            await asyncio.sleep(2**attempt)
    raise AssertionError("unreachable")


async def run_agent(
    prompt: str,
    *,
    access_token: str | None = None,
    project_id: str | None = None,
    max_rounds: int = MAX_ROUNDS,
    trace: list[str] | None = None,
    system_instruction: str | None = None,
    stream_text: bool = False,
) -> str:
    """Let the model answer, using tools when it asks to.

    With stream_text=True every piece of the final answer is also sent to the screen as it is written
    (used for direct chats). Tool names are announced as status labels either way.
    """
    context = {"access_token": access_token, "project_id": project_id}
    tools = {t.name: t for t in await list_tools() if _is_available(t, context)}
    config = types.GenerateContentConfig(
        system_instruction=system_instruction or ROUTING_POLICY,
        tools=[types.Tool(function_declarations=[_declaration(t) for t in tools.values()])],
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]

    def finish(message: str) -> str:
        if stream_text:
            emit_text(message)  # a fallback message was never streamed, so show it now
        return message

    for _ in range(max_rounds):
        if stream_text:
            parts, text = await _stream(contents, config, emit_text)
        else:
            parts, text = await _generate(contents, config)
        calls = [p.function_call for p in parts if p.function_call]

        if not calls:
            return text or finish(NO_ANSWER)

        response_parts = []
        for call in calls:
            if trace is not None:
                trace.append(call.name)  # the order the model asked for tools, used by the routing evaluation
            tool = tools.get(call.name)
            if tool is None:
                logger.warning("The model asked for a tool that does not exist: %s", call.name)
                payload = {"error": f"Unknown tool: {call.name}"}
            elif call.name in CONFIRM_REQUIRED:
                payload = {"error": "This action needs the user's confirmation first. Ask them to confirm."}
            else:
                emit_status("tool_call", tool_label(call.name), name=call.name)  # a fixed label, never the arguments
                try:
                    args = _inject(_schema(tool), dict(call.args or {}), context)
                    payload = {"result": await call_tool(call.name, args)}
                except Exception as exc:
                    message = _scrub(str(exc), context)
                    logger.warning("Tool %s failed: %s", call.name, message)
                    payload = {"error": message}
            response_parts.append(types.Part.from_function_response(name=call.name, response=payload))

        contents.append(types.Content(role="model", parts=parts))
        contents.append(types.Content(role="user", parts=response_parts))

    return finish(LIMIT_REACHED)