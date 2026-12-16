import asyncio
import json
import logging
import uuid
from contextlib import aclosing
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from auth import get_access_token, get_current_user
from graph.build import stream_graph

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(get_current_user)])

MAX_GOAL_CHARS = 4000
FRIENDLY_ERROR = "Something went wrong while writing the answer. Please try again."

# These headers ask every server and proxy in between NOT to hold the messages back.
STREAM_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
    "x-vercel-ai-ui-message-stream": "v1",  # tells the Vercel AI SDK (useChat) which protocol this is
}


# ---- the request: the shape the Vercel AI SDK sends, so useChat or our own client can call this ----
class Part(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: str
    text: str = ""


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    role: str
    parts: list[Part] = []
    content: str | None = None  # older clients send plain text here instead of parts


class StreamRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    messages: list[ChatMessage] = Field(min_length=1)
    project_id: UUID | None = Field(default=None, alias="projectId")


def extract_last_user_text(body: StreamRequest) -> str:
    """The text of the most recent message from the user."""
    for message in reversed(body.messages):
        if message.role == "user":
            text = "".join(part.text for part in message.parts if part.type == "text") or (message.content or "")
            return text.strip()
    return ""


# ---- the response: Server-Sent Events, following the AI SDK "UI message stream" protocol ----
def sse(event: dict) -> str:
    """One message on the wire: 'data: <json>' and a blank line to mark where it ends."""
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


async def event_stream(goal: str, access_token: str, project_id: str | None):
    text_id = str(uuid.uuid4())
    text_started = False
    yield sse({"type": "start", "messageId": str(uuid.uuid4())})

    try:
        async with aclosing(stream_graph(goal, access_token=access_token, project_id=project_id)) as events:
            async for event in events:
                kind = event.get("kind")
                if kind == "status":
                    data = {key: value for key, value in event.items() if key != "kind"}
                    yield sse({"type": "data-status", "data": data, "transient": True})  # shown, never saved
                elif kind == "text":
                    if not text_started:
                        text_started = True
                        yield sse({"type": "text-start", "id": text_id})
                    yield sse({"type": "text-delta", "id": text_id, "delta": event["delta"]})
    except asyncio.CancelledError:
        logger.info("The client went away, so the run was stopped.")
        raise  # let the server finish cancelling the work
    except Exception:
        logger.exception("The streamed run failed")
        yield sse({"type": "error", "errorText": FRIENDLY_ERROR})  # never the real exception text

    yield sse({"type": "data-status", "data": {"action": "done"}, "transient": True})
    if text_started:
        yield sse({"type": "text-end", "id": text_id})
    yield sse({"type": "finish"})
    yield "data: [DONE]\n\n"


@router.post("/api/chat/stream")
async def chat_stream(body: StreamRequest, token: str = Depends(get_access_token)):
    goal = extract_last_user_text(body)
    if not goal:
        raise HTTPException(status_code=422, detail="Please type a message.")
    if len(goal) > MAX_GOAL_CHARS:
        raise HTTPException(status_code=422, detail=f"Please keep your message under {MAX_GOAL_CHARS} characters.")

    project_id = str(body.project_id) if body.project_id else None
    return StreamingResponse(
        event_stream(goal, token, project_id),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )