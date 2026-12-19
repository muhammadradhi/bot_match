"""phase 3: love note on likes and automatic contact reveal

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-19 17:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "likes",
        sa.Column("note", sa.String(length=200), nullable=True),
    )
    op.create_check_constraint(
        "like_note_length",
        "likes",
        "note IS NULL OR (char_length(note) BETWEEN 1 AND 200)",
    )
    op.drop_column("matches", "user_one_share_consent")
    op.drop_column("matches", "user_two_share_consent")


def downgrade() -> None:
    op.add_column(
        "matches",
        sa.Column(
            "user_one_share_consent",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "matches",
        sa.Column(
            "user_two_share_consent",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.drop_constraint("like_note_length", "likes", type_="check")
    op.drop_column("likes", "note")
