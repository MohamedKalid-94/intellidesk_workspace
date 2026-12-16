import asyncio
import math
from types import SimpleNamespace

import pytest
from google.genai import errors

from services import embeddings


def busy():
    return errors.ServerError(503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})


def refused(code):
    return errors.ClientError(code, {"error": {"code": code, "message": "no", "status": "REFUSED"}})


class FakeAioModels:
    """Each embedding is [3, 4, 0, 0, ...], whose length is 5, so normalised it starts 0.6, 0.8."""

    def __init__(self, script=(), size=768, drop_last=False):
        self.script = list(script)
        self.size, self.drop_last = size, drop_last
        self.calls = []

    async def embed_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": list(contents), "config": config})
        if self.script:
            item = self.script.pop(0)
            if isinstance(item, Exception):
                raise item
        count = len(contents) - (1 if self.drop_last else 0)
        values = [3.0, 4.0] + [0.0] * (self.size - 2)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=list(values)) for _ in range(count)])


def use(monkeypatch, **kwargs):
    models = FakeAioModels(**kwargs)
    monkeypatch.setattr(embeddings, "_client", SimpleNamespace(aio=SimpleNamespace(models=models)))
    return models


@pytest.fixture
def waits(monkeypatch):
    waited = []

    async def fake_sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr(embeddings.asyncio, "sleep", fake_sleep)
    return waited


def test_texts_are_embedded_in_batches(monkeypatch, waits):
    models = use(monkeypatch)
    monkeypatch.setattr(embeddings, "BATCH_SIZE", 2)
    vectors = asyncio.run(embeddings.embed(["a", "b", "c", "d", "e"]))
    assert len(vectors) == 5 and len(vectors[0]) == 768
    assert [len(c["contents"]) for c in models.calls] == [2, 2, 1]


def test_vectors_are_scaled_to_length_one(monkeypatch, waits):
    use(monkeypatch)
    [vector] = asyncio.run(embeddings.embed(["a"]))
    assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0)
    assert vector[:2] == pytest.approx([0.6, 0.8])


def test_the_model_task_type_and_size_are_passed_on(monkeypatch, waits):
    models = use(monkeypatch)
    asyncio.run(embeddings.embed(["a question"], task_type="RETRIEVAL_QUERY"))
    call = models.calls[0]
    assert call["model"] == embeddings.EMBED_MODEL
    assert call["config"].task_type == "RETRIEVAL_QUERY"
    assert call["config"].output_dimensionality == embeddings.EMBED_DIM == 768


def test_nothing_to_embed_makes_no_call(monkeypatch, waits):
    models = use(monkeypatch)
    assert asyncio.run(embeddings.embed([])) == []
    assert models.calls == []


def test_the_wrong_vector_size_is_an_error(monkeypatch, waits):
    use(monkeypatch, size=3072)
    with pytest.raises(embeddings.EmbeddingError, match="768"):
        asyncio.run(embeddings.embed(["a"]))


def test_a_missing_vector_is_an_error(monkeypatch, waits):
    use(monkeypatch, drop_last=True)
    with pytest.raises(embeddings.EmbeddingError, match="wrong number"):
        asyncio.run(embeddings.embed(["a", "b"]))


def test_a_busy_service_is_retried_with_growing_pauses(monkeypatch, waits):
    models = use(monkeypatch, script=[busy(), busy()])
    assert len(asyncio.run(embeddings.embed(["a"]))) == 1
    assert len(models.calls) == 3 and waits == [1, 2]


def test_a_wrong_model_name_fails_at_once(monkeypatch, waits):
    models = use(monkeypatch, script=[refused(404)])
    with pytest.raises(embeddings.EmbeddingError):
        asyncio.run(embeddings.embed(["a"]))
    assert len(models.calls) == 1 and waits == []


def test_it_gives_up_after_the_retries(monkeypatch, waits):
    models = use(monkeypatch, script=[busy(), busy(), busy()])
    with pytest.raises(embeddings.EmbeddingError):
        asyncio.run(embeddings.embed(["a"]))
    assert len(models.calls) == 3 and waits == [1, 2]