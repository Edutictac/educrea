from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.config import get_settings
from educrea_api.models import Project, ProjectFile, SessionToken, User
from educrea_api.models.entities import utcnow
from educrea_api.services import guest_workspace


def visitor(client: TestClient) -> dict:
    client.cookies.clear()
    return {"X-CSRF-Token": client.post("/api/auth/guest").json()["csrf_token"]}


def test_visitors_have_a_project_limit_and_accounts_do_not(client: TestClient, monkeypatch):
    monkeypatch.setattr(get_settings(), "guest_max_projects", 2)
    headers = visitor(client)
    first = client.post("/api/projects", headers=headers, json={"title": "Uno"}).json()
    assert client.post(f"/api/projects/{first['id']}/duplicate", headers=headers).status_code == 201
    blocked = client.post("/api/projects", headers=headers, json={"title": "Tres"})
    assert blocked.status_code == 409 and "hasta 2 proyectos" in blocked.json()["detail"]
    assert client.post(f"/api/projects/{first['id']}/duplicate", headers=headers).status_code == 409
    client.delete(f"/api/projects/{first['id']}", headers=headers)
    assert client.post("/api/projects", headers=headers, json={"title": "Tres"}).status_code == 201

    client.cookies.clear()
    account = client.post("/api/auth/register", json={"email": "teacher@example.org", "password": "una clave muy larga"})
    headers = {"X-CSRF-Token": account.json()["csrf_token"]}
    for title in ("Uno", "Dos", "Tres"):
        assert client.post("/api/projects", headers=headers, json={"title": title}).status_code == 201


def test_cleanup_only_counts_unless_applied_and_spares_who_can_return(client: TestClient):
    old = utcnow() - timedelta(days=60)
    with Session(engine) as db:
        def add(name, *, guest=True, session=None, edited=old):
            user = User(email=f"{name}@example.org", password_hash="x", is_guest=guest, created_at=old)
            db.add(user)
            db.flush()
            project = Project(owner_id=user.id, slug="p", title=name, created_at=old, updated_at=edited)
            db.add(project)
            db.flush()
            db.add(ProjectFile(project_id=project.id, path="index.html", content="x"))
            if session is not None:
                db.add(SessionToken(token_hash=name, csrf_hash="x", user_id=user.id, expires_at=utcnow() + session))
        add("gone", session=timedelta(days=-40))
        add("closed")
        add("recent", session=timedelta(days=-5))
        add("active", session=timedelta(days=5))
        add("editing", edited=utcnow())
        add("teacher", guest=False, session=timedelta(days=-40))
        db.commit()

        expected = {"guests": 2, "projects": 2, "expired_sessions": 2}
        assert guest_workspace.clean(db, 30) == {**expected, "applied": False}
        assert db.scalar(select(func.count(User.id))) == 6
        assert guest_workspace.clean(db, 30, apply=True) == {**expected, "applied": True}
        assert set(db.scalars(select(Project.title))) == {"recent", "active", "editing", "teacher"}
        assert db.scalar(select(func.count(ProjectFile.id))) == 4
        assert set(db.scalars(select(SessionToken.token_hash))) == {"recent", "active"}
        with pytest.raises(ValueError):
            guest_workspace.clean(db, 0, apply=True)
