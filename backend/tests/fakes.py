"""Stand-ins for Gemini, so agent tests run instantly, free, and without a network."""
from types import SimpleNamespace

from google.genai import types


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


class FakeGemini:
    """Plays back a script of replies and records what it was shown."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []
        self.models = self

    def generate_content(self, model, contents, config):
        self.seen.append({"contents": list(contents), "config": config})
        return self.replies.pop(0)