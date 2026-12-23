from sqlalchemy import create_engine, inspect, text


def test_migration_drops_sandbox_topups_and_keeps_accounts(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from educrea_api import config
    from educrea_api.config import Settings

    url = "sqlite:///" + str(tmp_path / "billing.db")
    monkeypatch.setattr(config, "get_settings", lambda: Settings(database_url=url))
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "0023_project_tags")
    engine = create_engine(url)
    row = {"id": "1" * 32, "now": "2026-01-01 00:00:00"}
    with engine.begin() as db:
        db.execute(text("INSERT INTO users (id, email, password_hash, created_at) VALUES (:id, 'a@example.org', 'x', :now)"), row)
        db.execute(text("INSERT INTO billing_test_topups (id, user_id, request_id, return_base, state, created_at) "
                        "VALUES (:id, :id, :id, 'x', 'paid', :now)"), row)
        db.execute(text("INSERT INTO billing_test_entries (id, user_id, topup_id, amount_microeur, created_at) "
                        "VALUES (:id, :id, :id, 10000000, :now)"), row)
    tables = lambda: {name for name in inspect(engine).get_table_names() if name.startswith("billing")}  # noqa: E731
    command.upgrade(cfg, "0024_drop_test_billing")
    assert tables() == set()
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM users")) == 1
    command.downgrade(cfg, "0023_project_tags")
    assert tables() == {"billing_test_topups", "billing_test_entries"}
    command.upgrade(cfg, "head")
    engine.dispose()
