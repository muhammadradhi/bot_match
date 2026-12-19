"""phase 1: one open report per reporter/reported pair

Revision ID: d4e5f6a7b8c9
Revises: c1d2e3f4a5b6
Create Date: 2026-12-19 14:00:00.000000

Adds a PostgreSQL partial unique index so a reporter can have at most one open
report per reported user. Existing duplicate open reports are preserved:
the earliest open report per pair stays open and later duplicates are marked
``dismissed`` with a review timestamp before the index is created.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d4e5f6a7b8c9"
down_revision: str | None = "c1d2e3f4a5b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            WITH ranked AS (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY reporter_id, reported_user_id
                           ORDER BY created_at ASC, id ASC
                       ) AS rn
                FROM reports
                WHERE status = 'open'
            )
            UPDATE reports
            SET status = 'dismissed',
                reviewed_at = COALESCE(reviewed_at, now())
            FROM ranked
            WHERE reports.id = ranked.id AND ranked.rn > 1
            """
        )
    )
    op.create_index(
        "uq_reports_open_reporter_reported",
        "reports",
        ["reporter_id", "reported_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )


def downgrade() -> None:
    op.drop_index("uq_reports_open_reporter_reported", table_name="reports")
