"""Add user_llm_keys, user_llm_preferences and llm_usage

Revision ID: 6b_add_llm_keys_prefs_usage
Revises: 6a_add_a2a_tables
Create Date: 2026-12-01

All schema changes for bring-your-own-LLM keys live in this one migration.
Dialect-agnostic (sa.inspect, no information_schema) and idempotent.
Hot-query indexes: llm_usage(user_id, created_at), llm_usage(analysis_id),
user_llm_keys(user_id).
"""
from alembic import op
import sqlalchemy as sa


revision: str = "6b_add_llm_keys_prefs_usage"
down_revision: str | None = "6a_add_a2a_tables"
branch_labels: str | None = None
depends_on: str | None = None


def _has_table(conn, name: str) -> bool:
    return sa.inspect(conn).has_table(name)


def upgrade() -> None:
    conn = op.get_bind()

    if not _has_table(conn, "user_llm_keys"):
        op.create_table(
            "user_llm_keys",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
            sa.Column("provider", sa.String(32), nullable=False),
            sa.Column("label", sa.String(128), nullable=True),
            sa.Column("encrypted_key", sa.Text(), nullable=False),
            sa.Column("key_hint", sa.String(8), nullable=True),
            sa.Column("base_url", sa.String(512), nullable=True),
            sa.Column("models_json", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(16), nullable=False, server_default="active"),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_user_llm_keys_user_id", "user_llm_keys", ["user_id"])

    if not _has_table(conn, "user_llm_preferences"):
        op.create_table(
            "user_llm_preferences",
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("cost_mode", sa.String(16), nullable=False, server_default="auto"),
            sa.Column("monthly_budget_usd", sa.Float(), nullable=True),
            sa.Column("byok_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        )

    if not _has_table(conn, "llm_usage"):
        op.create_table(
            "llm_usage",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("user_id", sa.Uuid(), sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=True),
            sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True),
            sa.Column("provider", sa.String(32), nullable=False),
            sa.Column("model", sa.String(128), nullable=False),
            sa.Column("tier", sa.String(16), nullable=False),
            sa.Column("task", sa.String(48), nullable=False),
            sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("est_cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("heavy_cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("byok", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("ok", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_llm_usage_user_id_created_at", "llm_usage", ["user_id", "created_at"])
        op.create_index("ix_llm_usage_analysis_id", "llm_usage", ["analysis_id"])


def downgrade() -> None:
    conn = op.get_bind()
    for table in ("llm_usage", "user_llm_preferences", "user_llm_keys"):
        if _has_table(conn, table):
            op.drop_table(table)
