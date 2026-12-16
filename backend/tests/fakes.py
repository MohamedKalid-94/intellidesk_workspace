"""Stand-ins for Gemini, so agent tests run instantly, free, and without a network."""
import asyncio
from types import SimpleNamespace

from google.genai import types

_yield_control = asyncio.sleep  # the real one, captured before any test replaces asyncio.sleep


def call_reply(name, args):
    part = types.Part(function_call=types.FunctionCall(name=name, args=args))
    content = types.Content(role="model", parts=[part])
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], text=None)


def text_reply(text):
    content = types.Content(role="model", parts=[types.Part.from_text(text=text)])
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], text=text)


def empty_reply():
    return SimpleNamespace(candidates=[], text=None)


def blocked_reply():
    return SimpleNamespace(candidates=[SimpleNamespace(content=None)], text=None)


# ---- replies that arrive in pieces, for the streaming code ----
def _chunk(*parts):
    content = types.Content(role="model", parts=list(parts))
    text = "".join(p.text for p in parts if p.text and not p.function_call and not getattr(p, "thought", False))
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], text=text or None)


def stream_reply(*pieces):
    """An answer that arrives as several pieces of text."""
    return [_chunk(types.Part.from_text(text=piece)) for piece in pieces]


def stream_call(name, args):
    """A request to use a tool, arriving as one piece."""
    return [_chunk(types.Part(function_call=types.FunctionCall(name=name, args=args)))]


def stream_thought(text):
    """A piece holding the model's private reasoning, which must never reach the screen."""
    return [_chunk(types.Part(text=text, thought=True))]


class FakeGemini:
    """Plays back a script of replies and records what it was shown. Works for both ways of calling the async client.

    A script item is a reply object, a list of pieces (for streaming), or an Exception to raise.
    A list may itself contain an Exception, which is raised part-way through the stream.
    """

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []
        self.aio = SimpleNamespace(
            models=SimpleNamespace(generate_content=self._generate, generate_content_stream=self._stream)
        )

    async def _generate(self, model, contents, config):
        self.seen.append({"contents": list(contents), "config": config})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def _stream(self, model, contents, config):
        self.seen.append({"contents": list(contents), "config": config})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        pieces = item if isinstance(item, list) else [item]

        async def generate():
            for piece in pieces:
                if isinstance(piece, Exception):
                    raise piece
                await _yield_control(0)
                yield piece

        return generate()


class FakeLlm:
    """Stands in for the async Gemini client when the code under test calls llm.acomplete or llm.astream.

    A script item is the text to return, an Exception to raise, or (for streaming) a list of pieces.
    """

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.aio = SimpleNamespace(
            models=SimpleNamespace(generate_content=self._generate, generate_content_stream=self._stream)
        )

    async def _generate(self, model, contents, config):
        self.calls.append({"contents": contents, "config": config})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(text=item)

    async def _stream(self, model, contents, config):
        self.calls.append({"contents": contents, "config": config})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        pieces = item if isinstance(item, list) else [item]

        async def generate():
            for piece in pieces:
                if isinstance(piece, Exception):
                    raise piece
                await _yield_control(0)
                yield SimpleNamespace(text=piece)

        return generate()