"""add user_feedbacks table for Hubungi Admin feature

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-28 16:00:00.000000

Creates ``user_feedbacks`` table to persist bug reports, usage issues,
suggestions, and general questions sent via Public Bot menu 8 ("Hubungi Admin"),
separate from user-to-user moderation ``reports``.

Downgrade drops ``user_feedbacks``.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_feedbacks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "notification_delivered",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        sa.Column("notification_error", sa.String(length=128), nullable=True),
        sa.Column("reviewed_by_admin_telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('bug', 'issue', 'suggestion', 'other')",
            name=op.f("ck_user_feedbacks_category_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'reviewed', 'resolved')",
            name=op.f("ck_user_feedbacks_status_valid"),
        ),
        sa.CheckConstraint(
            "char_length(message) >= 1 AND char_length(message) <= 2000",
            name=op.f("ck_user_feedbacks_message_length_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_feedbacks_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_feedbacks")),
    )
    op.create_index(
        "ix_user_feedbacks_user_id_created_at",
        "user_feedbacks",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_user_feedbacks_status_created_at",
        "user_feedbacks",
        ["status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_user_feedbacks_notification_delivered",
        "user_feedbacks",
        ["notification_delivered"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_user_feedbacks_notification_delivered",
        table_name="user_feedbacks",
    )
    op.drop_index(
        "ix_user_feedbacks_status_created_at",
        table_name="user_feedbacks",
    )
    op.drop_index(
        "ix_user_feedbacks_user_id_created_at",
        table_name="user_feedbacks",
    )
    op.drop_table("user_feedbacks")
