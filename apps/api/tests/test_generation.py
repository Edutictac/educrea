"""The generation cycle by itself: whatever interrupts it, the reservation is settled at once."""
import asyncio
import json
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.models import AiUsage, User
from educrea_api.services.ai import generation
from educrea_api.services.ai.providers import registry
from educrea_api.services.ai.providers.base import ProviderChunk, ProviderError
from educrea_api.services.ai.schemas import GenerateInput, SectionsInput
from educrea_api.services.ai.situation import SituationWriter
from test_ai import setup_user
from test_sections import situation


class Endless:
    async def stream(self, *_):
        while True:
            yield ProviderChunk(text="x")


class Failing:
    def __init__(self, error):
        self.error = error

    async def stream(self, *_):
        yield ProviderChunk(text="{", usage={"input_tokens": 3, "output_tokens": 4})
        raise self.error


def usage(db):
    return [(row.status, row.actual_tokens) for row in db.scalars(select(AiUsage))]


async def first_token(events):
    async for name, _ in events:
        if name == "token":
            return


def test_closing_a_stream_settles_its_reservation_immediately(client):
    _, project_id = setup_user(client)

    async def close():
        with Session(engine) as db:
            user_id = db.scalar(select(User.id))
            data = GenerateInput(instruction="Crea una actividad", model="gemini-test-free")
            job = await generation.prepare(db, UUID(project_id), user_id, data)
            events = generation.proposal_events(db, UUID(project_id), user_id, job, Endless())
            await first_token(events)
            assert usage(db) == [("reserved", None)]
            await events.aclose()
            assert [status for status, _ in usage(db)] == ["failed"]
    asyncio.run(close())


def test_closing_a_situation_settles_its_reservation_immediately(client):
    _, base = situation(client, content="")

    async def close():
        with Session(engine) as db:
            writer = SituationWriter(db, UUID(base.rsplit("/", 1)[1]), db.scalar(select(User.id)), SectionsInput(), Endless())
            events = writer.events()
            await first_token(events)
            await events.aclose()
            assert [status for status, _ in usage(db)] == ["failed"]
    asyncio.run(close())


@pytest.mark.parametrize("error, unusable", [(ProviderError("cortada", truncated=True), True), (ProviderError("caída", 503), False),
                                             (HTTPException(502, "no válida"), True), (HTTPException(422, "ruta"), False)])
def test_a_failed_call_tells_what_arrived_and_counts_what_was_spent(client, error, unusable):
    setup_user(client)

    async def run():
        with Session(engine) as db:
            events = generation.call(db, db.scalar(select(User.id)), generation.Target("gemini", "m", "k"), Failing(error), "p",
                                     lambda text, usage: text)
            with pytest.raises(generation.CallFailed) as caught:
                await generation.answer(events)
            assert caught.value.error is error and caught.value.text == "{" and caught.value.unusable is unusable
            assert usage(db) == [("failed", 7)]
    asyncio.run(run())


def test_the_streamed_error_does_not_reveal_more_than_the_web_needs(client, monkeypatch):
    headers, project_id = setup_user(client)
    monkeypatch.setattr(registry, "next_free", lambda *_args, **_kwargs: None)
    from educrea_api.main import app
    from educrea_api.services.ai.providers.gemini import get_gemini_provider
    app.dependency_overrides[get_gemini_provider] = lambda: Failing(ProviderError("cuota", 429))
    text = client.post(f"/api/projects/{project_id}/ai/proposals/stream", headers=headers,
                       json={"instruction": "Crea una actividad", "model": "gemini-test-free"}).text
    data = json.loads(text.rsplit("data: ", 1)[1])
    assert data == {"status_code": 429, "message": "cuota", "code": "provider_quota", "provider": "gemini", "explicit": True}
