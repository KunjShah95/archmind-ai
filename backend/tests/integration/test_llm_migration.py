"""Migrations 6b (LLM keys/usage) and 6c (schema alignment): single head, round trips on SQLite."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parents[2]
REV = "6b_add_llm_keys_prefs_usage"
HEAD = "6c_align_schema_with_models"


def _cfg() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def test_single_head():
    script = ScriptDirectory.from_config(_cfg())
    assert script.get_heads() == [HEAD]
    assert script.get_revision(HEAD).down_revision == REV
    assert script.get_revision(REV).down_revision == "6a_add_a2a_tables"


def test_upgrade_downgrade_upgrade_sqlite(tmp_path, monkeypatch):
    from app.config import get_settings
    url = f"sqlite:///{tmp_path / 'm.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        engine = sa.create_engine(url)
        # Earlier migrations are Postgres-only; start from the schema they produce
        # (parent tables) and stamp the previous revision.
        with engine.begin() as c:
            c.execute(sa.text("CREATE TABLE profiles (id CHAR(32) PRIMARY KEY)"))
            c.execute(sa.text("CREATE TABLE analyses (id CHAR(32) PRIMARY KEY)"))
        cfg = _cfg()
        command.stamp(cfg, "6a_add_a2a_tables")

        def check(present: bool):
            insp = sa.inspect(engine)
            for t in ("user_llm_keys", "user_llm_preferences", "llm_usage"):
                assert insp.has_table(t) is present
            if present:
                cols = {c["name"] for c in insp.get_columns("llm_usage")}
                assert {"user_id", "analysis_id", "provider", "model", "tier", "task", "tokens_in",
                        "tokens_out", "est_cost_usd", "byok", "latency_ms", "ok", "created_at"} <= cols
                kcols = {c["name"] for c in insp.get_columns("user_llm_keys")}
                assert {"encrypted_key", "key_hint", "base_url", "models_json", "status", "last_used_at"} <= kcols
                pcols = {c["name"] for c in insp.get_columns("user_llm_preferences")}
                assert {"user_id", "cost_mode", "monthly_budget_usd", "byok_only"} <= pcols
                usage_idx = {tuple(i["column_names"]) for i in insp.get_indexes("llm_usage")}
                assert ("user_id", "created_at") in usage_idx and ("analysis_id",) in usage_idx
                assert ("user_id",) in {tuple(i["column_names"]) for i in insp.get_indexes("user_llm_keys")}

        command.upgrade(cfg, REV)
        check(True)
        command.upgrade(cfg, REV)  # idempotent re-run
        command.downgrade(cfg, "6a_add_a2a_tables")
        check(False)
        command.upgrade(cfg, REV)
        check(True)
        engine.dispose()
    finally:
        get_settings.cache_clear()


def test_6c_backfills_nulls_and_round_trips_sqlite(tmp_path, monkeypatch):
    """6c creates workspace_quotas and makes the A2A JSON columns NOT NULL (backfilling NULLs)."""
    from app.config import get_settings
    url = f"sqlite:///{tmp_path / 'c.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        engine = sa.create_engine(url)
        with engine.begin() as c:
            for t in ("profiles", "analyses", "workspaces"):
                c.execute(sa.text(f"CREATE TABLE {t} (id CHAR(32) PRIMARY KEY)"))
        cfg = _cfg()
        command.stamp(cfg, "5b_fix_audit_logs_metadata")
        command.upgrade(cfg, "6a_add_a2a_tables")

        with engine.begin() as c:  # a legacy row created while the columns were nullable
            c.execute(sa.text("INSERT INTO analyses (id) VALUES ('a1')"))
            c.execute(sa.text(
                "INSERT INTO agent_sessions (id, analysis_id, status, rounds, created_at, updated_at) "
                "VALUES ('s1', 'a1', 'complete', 3, '2026-01-01', '2026-01-01')"))
            c.execute(sa.text(
                "INSERT INTO agent_messages (id, session_id, seq, round, sender, recipient, type, content, created_at) "
                "VALUES ('m1', 's1', 1, 1, 'security', 'all', 'claim', 'x', '2026-01-01')"))

        def nullable(table, col):
            return {c["name"]: c["nullable"] for c in sa.inspect(engine).get_columns(table)}[col]

        assert nullable("agent_sessions", "base_scores") is True
        command.upgrade(cfg, "head")
        insp = sa.inspect(engine)
        assert insp.has_table("workspace_quotas")
        for table, col in [("agent_sessions", "base_scores"), ("agent_sessions", "state"),
                           ("agent_messages", "node_ids")]:
            assert nullable(table, col) is False
        with engine.connect() as c:
            assert c.execute(sa.text("SELECT base_scores FROM agent_sessions")).scalar() in ("{}", {})
            assert c.execute(sa.text("SELECT node_ids FROM agent_messages")).scalar() in ("[]", [])

        command.upgrade(cfg, "head")  # idempotent
        command.downgrade(cfg, REV)
        assert not sa.inspect(engine).has_table("workspace_quotas")
        assert nullable("agent_sessions", "base_scores") is True
        command.upgrade(cfg, "head")
        assert sa.inspect(engine).has_table("workspace_quotas")
        engine.dispose()
    finally:
        get_settings.cache_clear()
