"""Lists, prompts and budgets must not load what they do not show."""
import json
import threading
from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.main import app
from educrea_api.models import AiUsage, User
from educrea_api.services import sources
from educrea_api.services.ai import included
from educrea_api.services.ai.providers.gemini import get_gemini_provider
from test_ai import StubGemini, setup_user
from test_assets import PNG, upload as upload_image
from test_audios import upload as upload_audio
from test_sources import CURRICULUM, upload as upload_source


@pytest.fixture
def statements():
    seen = []

    def record(_connection, _cursor, statement, *_rest):
        seen.append(statement)
    event.listen(engine, "before_cursor_execute", record)
    yield seen
    event.remove(engine, "before_cursor_execute", record)


def test_lists_and_prompts_do_not_read_images_or_audio(client: TestClient, statements):
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    assert upload_image(client, base, headers, PNG, filename="trompeta.png").status_code == 201
    assert upload_audio(client, base, headers).status_code == 201
    statements.clear()
    assert len(client.get(f"{base}/assets").json()) == 1 and len(client.get(f"{base}/audios").json()) == 1
    draft = {"summary": "x", "changes": [{"path": "index.html", "content": "<p>Hola</p>"}]}
    app.dependency_overrides[get_gemini_provider] = lambda: StubGemini(json.dumps(draft))
    assert client.post(f"{base}/ai/proposals", headers=headers, json={
        "instruction": "Crea una página", "model": "gemini-test-free", "automatic": True}).status_code == 201
    reads = [text for text in statements if text.startswith("SELECT")]
    assert any("project_assets" in text for text in reads) and any("project_audios" in text for text in reads)
    assert not [text for text in reads if "project_assets.data" in text or "project_audios.data" in text]


def test_the_list_of_proposals_leaves_the_contents_to_the_detail(client: TestClient):
    headers, project_id = setup_user(client)
    route = f"/api/projects/{project_id}/ai/proposals"
    draft = {"summary": "x", "changes": [{"path": "index.html", "content": "<p>Hola</p>"}]}
    app.dependency_overrides[get_gemini_provider] = lambda: StubGemini(json.dumps(draft))
    created = client.post(route, headers=headers, json={"instruction": "Crea una página", "model": "gemini-test-free"})
    assert created.status_code == 201, created.text
    listed = client.get(route).json()
    assert listed[0]["changes"] == [{"path": "index.html", "base_version": 0}]
    detail = client.get(f"{route}/{listed[0]['id']}").json()
    assert detail["changes"][0]["after_content"] == "<p>Hola</p>"


def test_sources_are_searched_outside_the_event_loop(client: TestClient, monkeypatch):
    headers, project_id = setup_user(client)
    base = f"/api/projects/{project_id}"
    source = upload_source(client, headers, base, "curriculo.md", CURRICULUM.encode()).json()
    used = {}
    original = sources.retrieve

    def spy(*args, **kwargs):
        used["search"] = threading.get_ident()
        return original(*args, **kwargs)

    class Loop(StubGemini):
        async def generate(self, *args):
            used["loop"] = threading.get_ident()
            return await super().generate(*args)
    monkeypatch.setattr(sources, "retrieve", spy)
    draft = {"summary": "x", "changes": [{"path": "index.html", "content": "<p>Hola</p>"}]}
    app.dependency_overrides[get_gemini_provider] = lambda: Loop(json.dumps(draft))
    response = client.post(f"{base}/ai/proposals", headers=headers, json={
        "instruction": "Resume las notas musicales del pentagrama", "model": "gemini-test-free",
        "source_ids": [source["id"]]})
    assert {"search", "loop"} <= used.keys(), response.text
    assert used["search"] != used["loop"]


def test_an_answer_without_quotes_does_not_read_the_sources_again(client: TestClient, statements):
    headers, project_id = setup_user(client)
    source = upload_source(client, headers, f"/api/projects/{project_id}", "curriculo.md", CURRICULUM.encode()).json()
    statements.clear()
    with Session(engine) as db:
        ids = UUID(project_id), [UUID(source["id"])]
        assert sources.verify_quotes(db, *ids, []) == [] and not statements
        assert [row["verified"] for row in sources.verify_quotes(db, *ids, ["esto no aparece en el currículo"])] == [False]


def test_budgets_are_added_up_by_the_database(client: TestClient):
    now = included.now_utc()
    with Session(engine) as db:
        mine, other = User(email="a@example.org", password_hash="x"), User(email="b@example.org", password_hash="x")
        db.add_all([mine, other])
        db.flush()

        def add(user, reserved, actual, *, mode="included", provider="gemini", age=0):
            db.add(AiUsage(user_id=user.id, provider=provider, model="m", mode=mode, reserved_tokens=0, status="completed",
                           reserved_cost_microusd=reserved, actual_cost_microusd=actual, reserved_credits=reserved,
                           actual_credits=actual, created_at=now - timedelta(days=age)))
        assert included.total_cost(db, now - timedelta(days=1)) == 0
        add(mine, 100, 7)        # settled: what it really cost
        add(mine, 50, None)      # still running: what it reserved
        add(mine, 30, 0)         # failed for free
        add(other, 1000, 500, provider="azure")
        add(mine, 9000, 9000, mode="paid")
        add(mine, 9000, 9000, age=3)
        start = now - timedelta(days=1)
        # Pending changes count too, although nothing has been flushed.
        assert included.total_cost(db, start) == 557
        assert included.total_cost(db, start, provider="azure") == 500
        assert included.quota_used(db, mine.id, start, now + timedelta(days=1)) == 57
        assert isinstance(included.total_cost(db, start), int)
