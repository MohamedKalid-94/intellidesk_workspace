import asyncio
import math
import os

from google.genai import types

from services.llm import _client, _is_transient

EMBED_MODEL = os.environ.get("EMBED_MODEL", "gemini-embedding-001")
EMBED_DIM = int(os.environ.get("EMBED_DIM", "768"))  # must match vector(768) in the documents table
BATCH_SIZE = 100
RETRIES = 2


class EmbeddingError(RuntimeError):
    """The embedding service failed, or returned something unusable."""


def _normalise(vector: list[float]) -> list[float]:
    """Scale to length 1. Gemini does not do this for shortened (768-number) vectors."""
    length = math.sqrt(sum(x * x for x in vector))
    return [x / length for x in vector] if length else vector


async def _embed_batch(batch: list[str], task_type: str):
    last_error: Exception | None = None

    for attempt in range(RETRIES + 1):
        try:
            response = await _client.aio.models.embed_content(
                model=EMBED_MODEL,
                contents=batch,
                config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBED_DIM),
            )
            return response.embeddings or []
        except Exception as exc:
            last_error = exc
            if not _is_transient(exc):
                break
            if attempt < RETRIES:
                await asyncio.sleep(2**attempt)  # 1 second, then 2

    raise EmbeddingError(f"Embedding request failed: {last_error}") from last_error


async def embed(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    """Turn texts into vectors. Use RETRIEVAL_DOCUMENT for stored chunks and RETRIEVAL_QUERY for questions."""
    vectors: list[list[float]] = []

    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        embeddings = await _embed_batch(batch, task_type)

        if len(embeddings) != len(batch):
            raise EmbeddingError("The embedding service returned the wrong number of vectors.")
        for item in embeddings:
            values = list(item.values or [])
            if len(values) != EMBED_DIM:
                raise EmbeddingError(f"Expected {EMBED_DIM} numbers per vector but got {len(values)}.")
            vectors.append(_normalise(values))

    return vectors