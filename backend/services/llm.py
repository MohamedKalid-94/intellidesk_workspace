
import os
import time

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors

load_dotenv()

DEFAULT_MODEL = os.environ.get("LLM_MODEL", "gemini-3.5-flash-lite")
DEFAULT_TEMPERATURE = 0.7
DEFAULT_MAX_TOKENS = 1024

_client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def _is_transient(exc: Exception) -> bool:
    """Check whether an error is temporary and worth retrying."""

    if isinstance(exc, errors.ServerError):
        return True

    if isinstance(exc, errors.ClientError):
        return exc.code == 429

    return isinstance(exc, httpx.TransportError)


def generate_content_with_retry(
    *,
    model: str,
    contents,
    config,
    retries: int = 2,
):
    """Generate content with retries for temporary provider/network failures."""

    last_error: Exception | None = None
    attempts_made = 0

    for attempt in range(retries + 1):
        attempts_made = attempt + 1

        try:
            return _client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )

        except Exception as exc:
            last_error = exc

            if not _is_transient(exc):
                break

            if attempt < retries:
                time.sleep(2**attempt)

    raise RuntimeError(
        f"LLM request failed after {attempts_made} attempt(s): {last_error}"
    ) from last_error


def complete(
    prompt: str,
    model: str = DEFAULT_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
    retries: int = 2,
) -> str:
    """Generate a normal text response with retry support."""

    response = generate_content_with_retry(
        model=model,
        contents=prompt,
        config={
            "temperature": temperature,
            "max_output_tokens": DEFAULT_MAX_TOKENS,
        },
        retries=retries,
    )

    return response.text or ""


def stream(
    prompt: str,
    model: str = DEFAULT_MODEL,
    temperature: float = DEFAULT_TEMPERATURE,
):
    """Stream generated text from the LLM."""

    try:
        response = _client.models.generate_content_stream(
            model=model,
            contents=prompt,
            config={
                "temperature": temperature,
                "max_output_tokens": DEFAULT_MAX_TOKENS,
            },
        )

        for chunk in response:
            if chunk.text:
                yield chunk.text

    except Exception as exc:
        raise RuntimeError(f"LLM stream failed: {exc}") from exc
