"""Add agent-to-agent / agent-to-client tables

Revision ID: 6a_add_a2a_tables
Revises: 5b_fix_audit_logs_metadata
Create Date: 2026-12-01

Creates agent_sessions, agent_messages, agent_questions and agent_facts.
Dialect-agnostic (uses sa.inspect rather than information_schema) so it runs on
both SQLite and PostgreSQL, and is idempotent when a table already exists.
"""
from alembic import op
import sqlalchemy as sa


revision: str = "6a_add_a2a_tables"
down_revision: str | None = "5b_fix_audit_logs_metadata"
branch_labels: str | None = None
depends_on: str | None = None


def _has_table(conn, name: str) -> bool:
    return sa.inspect(conn).has_table(name)


def upgrade() -> None:
    conn = op.get_bind()

    if not _has_table(conn, "agent_sessions"):
        op.create_table(
            "agent_sessions",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="running"),
            sa.Column("rounds", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("topic", sa.Text(), nullable=True),
            sa.Column("base_scores", sa.JSON(), nullable=True),
            sa.Column("score_deltas", sa.JSON(), nullable=True),
            sa.Column("final_scores", sa.JSON(), nullable=True),
            sa.Column("verdict", sa.JSON(), nullable=True),
            sa.Column("state", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_agent_sessions_analysis_id", "agent_sessions", ["analysis_id"])
        op.create_index("ix_agent_sessions_created_at", "agent_sessions", ["created_at"])

    if not _has_table(conn, "agent_messages"):
        op.create_table(
            "agent_messages",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("session_id", sa.Uuid(), sa.ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("seq", sa.Integer(), nullable=False),
            sa.Column("round", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("sender", sa.String(32), nullable=False),
            sa.Column("recipient", sa.String(32), nullable=False, server_default="all"),
            sa.Column("type", sa.String(32), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("node_ids", sa.JSON(), nullable=True),
            sa.Column("score_delta", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("session_id", "seq", name="uq_agent_message_seq"),
        )
        op.create_index("ix_agent_messages_session_id", "agent_messages", ["session_id"])

    if not _has_table(conn, "agent_questions"):
        op.create_table(
            "agent_questions",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("session_id", sa.Uuid(), sa.ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("key", sa.String(128), nullable=False),
            sa.Column("agent", sa.String(32), nullable=False),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("node_ids", sa.JSON(), nullable=True),
            sa.Column("answered", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("answer", sa.Text(), nullable=True),
            sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_agent_questions_session_id", "agent_questions", ["session_id"])

    if not _has_table(conn, "agent_facts"):
        op.create_table(
            "agent_facts",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("analysis_id", sa.Uuid(), sa.ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False),
            sa.Column("session_id", sa.Uuid(), nullable=True),
            sa.Column("key", sa.String(128), nullable=False),
            sa.Column("agent", sa.String(32), nullable=False),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("answer", sa.Text(), nullable=False),
            sa.Column("node_ids", sa.JSON(), nullable=True),
            sa.Column("sentiment", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("analysis_id", "key", name="uq_agent_fact_key"),
        )
        op.create_index("ix_agent_facts_analysis_id", "agent_facts", ["analysis_id"])


def downgrade() -> None:
    conn = op.get_bind()
    for table in ("agent_facts", "agent_questions", "agent_messages", "agent_sessions"):
        if _has_table(conn, table):
            op.drop_table(table)
