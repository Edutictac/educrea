import json

from sqlalchemy import create_engine, text


def start(client, title="Ficha imprimible"):
    csrf = client.post("/api/auth/register", json={"email": "list@example.org", "password": "a-long-test-password"}).json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf}
    project = client.post("/api/projects", headers=headers, json={"title": title}).json()
    return headers, project, f"/api/projects/{project['id']}"


def brief(**data):
    return json.dumps({"title": "Ficha imprimible", "template": "ficha", "kind": "ficha", **data})


def save(client, headers, base, file, content):
    response = client.put(f"{base}/files/{file['id']}", headers=headers,
                          json={"content": content, "expected_version": file["version"]})
    assert response.status_code == 200, response.text
    return response.json()


def listed(client):
    return client.get("/api/projects").json()[0]


def test_a_name_changed_in_the_brief_reaches_the_list(client):
    headers, _, base = start(client)
    file = client.post(f"{base}/files", headers=headers, json={"path": "activity.json", "content": brief()}).json()
    file = save(client, headers, base, file, brief(title="  El ciclo del agua "))
    assert listed(client)["title"] == "El ciclo del agua"
    assert listed(client)["kind"] == "ficha"
    # Broken or empty titles never rename it.
    for content in ("{", "[]", brief(title=""), brief(title=3)):
        file = save(client, headers, base, file, content)
        assert listed(client)["title"] == "El ciclo del agua"
    first = client.get(f"{base}/history", params={"path": "activity.json"}).json()[-1]
    assert client.post(f"{base}/history/{first['id']}/restore", headers=headers).status_code == 200
    assert listed(client)["title"] == "Ficha imprimible"


def test_renaming_the_project_renames_its_brief(client):
    headers, _, base = start(client)
    file = client.post(f"{base}/files", headers=headers, json={"path": "activity.json", "content": brief(level="primaria")}).json()
    assert client.patch(base, headers=headers, json={"title": "Volcanes"}).json()["title"] == "Volcanes"
    file = client.get(f"{base}/files/{file['id']}").json()
    assert json.loads(file["content"]) == {"title": "Volcanes", "template": "ficha", "kind": "ficha", "level": "primaria"}
    assert file["version"] == 2


def test_a_copy_keeps_its_own_name_tags_and_kind(client):
    headers, _, base = start(client)
    client.post(f"{base}/files", headers=headers, json={"path": "activity.json", "content": brief()})
    client.patch(base, headers=headers, json={"tags": ["4t"]})
    copy = client.post(f"{base}/duplicate", headers=headers).json()
    assert (copy["title"], copy["tags"], copy["kind"]) == ("Ficha imprimible (copia)", ["4t"], "ficha")
    new = f"/api/projects/{copy['id']}"
    file = next(item for item in client.get(f"{new}/files").json() if item["path"] == "activity.json")
    save(client, headers, new, file, brief(level="secundaria"))  # another setting: the name does not change
    assert client.get(new).json()["title"] == "Ficha imprimible (copia)"


def test_tags_are_cleaned_limited_and_do_not_count_as_an_edit(client):
    headers, project, base = start(client)
    before = client.get(base).json()["updated_at"]
    tagged = client.patch(base, headers=headers, json={"tags": [" 4t  Primària ", "4T PRIMÀRIA", "", "Mates, repàs"]}).json()
    assert tagged["tags"] == ["4t Primària", "Mates repàs"]
    assert tagged["updated_at"] == before
    assert listed(client)["tags"] == tagged["tags"]
    assert client.patch(base, headers=headers, json={"tags": ["x" * 31]}).status_code == 422
    assert client.patch(base, headers=headers, json={"tags": [str(n) for n in range(11)]}).status_code == 422
    assert client.patch(base, headers=headers, json={"description": "Nova"}).json()["updated_at"] > before
    assert client.patch(base, headers=headers, json={"tags": []}).json()["tags"] == []


def test_migration_adds_tags_and_repairs_only_forgotten_names(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from educrea_api import config
    from educrea_api.config import Settings

    url = "sqlite:///" + str(tmp_path / "tags.db")
    monkeypatch.setattr(config, "get_settings", lambda: Settings(database_url=url))
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "0022_video_limits")
    engine = create_engine(url)
    cases = {"1": ("Ficha imprimible", "Ficha imprimible", "El agua"), "2": ("El agua (copia)", "El agua", "El agua"),
             "3": ("Renombrado", "Ficha imprimible", "El agua"), "4": ("Igual", "Igual", "Igual")}
    now = "2026-01-01 00:00:00"
    with engine.begin() as db:
        db.execute(text("INSERT INTO users (id, email, password_hash, created_at) VALUES (:id, 'a@example.org', 'x', :now)"),
                   {"id": "0" * 32, "now": now})
        for key, (title, first, current) in cases.items():
            row = {"id": key * 32, "user": "0" * 32, "title": title, "now": now, "slug": key,
                   "first": json.dumps({"title": first}), "current": json.dumps({"title": current})}
            db.execute(text("INSERT INTO projects (id, owner_id, slug, title, description, created_at, updated_at) "
                            "VALUES (:id, :user, :slug, :title, '', :now, :now)"), row)
            db.execute(text("INSERT INTO project_files (id, project_id, path, content, version, updated_at) "
                            "VALUES (:id, :id, 'activity.json', :current, 2, :now)"), row)
            db.execute(text("INSERT INTO file_versions (id, project_id, path, version, content, source, created_at) "
                            "VALUES (:id, :id, 'activity.json', 1, :first, 'manual', :now)"), row)
    command.upgrade(cfg, "0023_project_tags")
    with engine.connect() as db:
        rows = db.execute(text("SELECT title, tags, updated_at FROM projects ORDER BY slug")).all()
    assert [row[0] for row in rows] == ["El agua", "El agua (copia)", "Renombrado", "Igual"]
    assert all(row[1] == "[]" and str(row[2]).startswith("2026-01-01") for row in rows)
    command.downgrade(cfg, "0022_video_limits")
    command.upgrade(cfg, "0023_project_tags")
    engine.dispose()
