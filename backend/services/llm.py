import asyncio
import os
import time

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

load_dotenv()

DEFAULT_MODEL = os.environ.get("LLM_MODEL", "gemini-3.5-flash-lite")
DEFAULT_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.7"))
DEFAULT_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "1024"))
RETRIES = 2

_client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


class StructuredOutputError(RuntimeError):
    """The model kept returning output that does not match the required shape."""


def _is_transient(exc: Exception) -> bool:
    """Worth retrying: the provider is busy or the network blipped. A wrong model name or key is not."""
    if isinstance(exc, errors.ServerError):
        return True
    if isinstance(exc, errors.ClientError):
        return exc.code == 429
    return isinstance(exc, httpx.TransportError)


# ---- simple, blocking calls (used by the plain chat route) ----
def complete(
    prompt: str,
    model: str = DEFAULT_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
    retries: int = RETRIES,
) -> str:
    last_error: Exception | None = None
    attempts_made = 0

    for attempt in range(retries + 1):
        attempts_made = attempt + 1
        try:
            response = _client.models.generate_content(
                model=model,
                contents=prompt,
                config={"temperature": temperature, "max_output_tokens": DEFAULT_MAX_TOKENS},
            )
            return response.text or ""
        except Exception as exc:
            last_error = exc
            if not _is_transient(exc):
                break
            if attempt < retries:
                time.sleep(2**attempt)  # 1 second, then 2

    raise RuntimeError(f"LLM request failed after {attempts_made} attempt(s): {last_error}") from last_error


def stream(prompt: str, model: str = DEFAULT_MODEL, temperature: float = DEFAULT_TEMPERATURE):
    try:
        response = _client.models.generate_content_stream(
            model=model,
            contents=prompt,
            config={"temperature": temperature, "max_output_tokens": DEFAULT_MAX_TOKENS},
        )
        for chunk in response:
            if chunk.text:
                yield chunk.text
    except Exception as exc:
        raise RuntimeError(f"LLM stream failed: {exc}") from exc


# ---- async calls (used by the agent graph, so one slow answer never blocks other users) ----
def _config(temperature: float, system_instruction: str | None = None, schema: type[BaseModel] | None = None):
    kwargs = {"temperature": temperature, "max_output_tokens": DEFAULT_MAX_TOKENS}
    if system_instruction:
        kwargs["system_instruction"] = system_instruction
    if schema is not None:
        kwargs["response_mime_type"] = "application/json"
        kwargs["response_schema"] = schema
    return types.GenerateContentConfig(**kwargs)


async def acomplete(
    prompt: str,
    *,
    system_instruction: str | None = None,
    model: str = DEFAULT_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
    schema: type[BaseModel] | None = None,
    retries: int = RETRIES,
) -> str:
    config = _config(temperature, system_instruction, schema)
    last_error: Exception | None = None
    attempts_made = 0

    for attempt in range(retries + 1):
        attempts_made = attempt + 1
        try:
            response = await _client.aio.models.generate_content(model=model, contents=prompt, config=config)
            return response.text or ""
        except Exception as exc:
            last_error = exc
            if not _is_transient(exc):
                break
            if attempt < retries:
                await asyncio.sleep(2**attempt)

    raise RuntimeError(f"LLM request failed after {attempts_made} attempt(s): {last_error}") from last_error

async def astream(
    prompt: str,
    *,
    system_instruction: str | None = None,
    model: str = DEFAULT_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
    retries: int = RETRIES,
):
    """Yield the answer in small pieces while the model is still writing it.

    A busy provider is retried, but only before the first piece: once text has been
    shown to the user it cannot be taken back, so a later failure is raised instead.
    """
    config = _config(temperature, system_instruction)

    for attempt in range(retries + 1):
        started = False
        try:
            stream = await _client.aio.models.generate_content_stream(model=model, contents=prompt, config=config)
            async for chunk in stream:
                if chunk.text:
                    started = True
                    yield chunk.text
            return
        except Exception as exc:
            if started or not _is_transient(exc) or attempt >= retries:
                raise RuntimeError(f"LLM stream failed: {exc}") from exc
            await asyncio.sleep(2**attempt)
            
def _json_text(raw: str) -> str:
    """Tolerate a reply wrapped in a code fence or with a sentence around the JSON."""
    start, end = raw.find("{"), raw.rfind("}")
    return raw[start : end + 1] if start != -1 and end > start else raw


def _problem(exc: ValidationError) -> str:
    first = exc.errors()[0]
    where = ".".join(str(part) for part in first["loc"]) or "reply"
    return f"{where}: {first['msg']}"


async def acomplete_structured(
    prompt: str,
    schema: type[BaseModel],
    *,
    system_instruction: str | None = None,
    temperature: float = 0.0,
    attempts: int = 2,
) -> BaseModel:
    """Ask for JSON in the shape of `schema`, validate it, and ask once more if it is invalid."""
    last_problem = ""

    for attempt in range(attempts):
        text = prompt
        if attempt > 0:
            text += (
                f"\n\nYour previous reply was not valid ({last_problem}). "
                "Reply again with JSON that matches the required schema exactly."
            )
        raw = await acomplete(text, system_instruction=system_instruction, temperature=temperature, schema=schema)
        try:
            return schema.model_validate_json(_json_text(raw))
        except ValidationError as exc:
            last_problem = _problem(exc)

    raise StructuredOutputError(
        f"The model did not return valid {schema.__name__} output after {attempts} attempts: {last_problem}"
    )