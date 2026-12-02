"""Align schema with models: workspace_quotas table, NOT NULL on A2A JSON columns.

Revision ID: 6c_align_schema_with_models
Revises: 6b_add_llm_keys_prefs_usage

Separate, small migration so it can be applied or rolled back independently of
the A2A (6a) and LLM keys/usage (6b) migrations. Idempotent and dialect-agnostic.

- Creates ``workspace_quotas`` (present in models.py, never migrated).
- Backfills NULLs and sets NOT NULL on the A2A JSON columns that the models
  declare as required. Downgrade relaxes the constraints again and drops the
  quotas table.
- Deliberately does NOT drop the legacy ``audit_events`` / ``finding_versions``
  tables or the ``share_links`` token unique constraint (data-bearing / harmless).
"""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6c_align_schema_with_models"
down_revision: str | None = "6b_add_llm_keys_prefs_usage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, column, JSON literal used to backfill NULLs)
_JSON_COLUMNS = [
    ("agent_sessions", "base_scores", "{}"),
    ("agent_sessions", "score_deltas", "{}"),
    ("agent_sessions", "final_scores", "{}"),
    ("agent_sessions", "state", "{}"),
    ("agent_messages", "node_ids", "[]"),
    ("agent_questions", "node_ids", "[]"),
    ("agent_facts", "node_ids", "[]"),
]


def _has_table(insp: sa.Inspector, name: str) -> bool:
    return insp.has_table(name)


def _column_nullable(insp: sa.Inspector, table: str, column: str) -> bool | None:
    for col in insp.get_columns(table):
        if col["name"] == column:
            return bool(col["nullable"])
    return None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not _has_table(insp, "workspace_quotas"):
        op.create_table(
            "workspace_quotas",
            sa.Column(
                "workspace_id",
                sa.Uuid(as_uuid=False),
                sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("max_analyses", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("current_analyses", sa.Integer(), nullable=False, server_default="0"),
        )

    for table, column, literal in _JSON_COLUMNS:
        if not _has_table(insp, table):
            continue
        if _column_nullable(insp, table, column) is not True:
            continue  # already NOT NULL (or column missing)
        # literal is a fixed constant from _JSON_COLUMNS (never user input)
        op.execute(sa.text(f"UPDATE {table} SET {column} = '{literal}' WHERE {column} IS NULL"))
        with op.batch_alter_table(table) as batch:
            batch.alter_column(column, existing_type=sa.JSON(), nullable=False)


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for table, column, _ in reversed(_JSON_COLUMNS):
        if not _has_table(insp, table):
            continue
        if _column_nullable(insp, table, column) is not False:
            continue
        with op.batch_alter_table(table) as batch:
            batch.alter_column(column, existing_type=sa.JSON(), nullable=True)

    if _has_table(insp, "workspace_quotas"):
        op.drop_table("workspace_quotas")
