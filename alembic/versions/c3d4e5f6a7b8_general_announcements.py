"""add general announcements tables

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-28 19:00:00.000000

Creates ``general_announcements`` (one row per user-authored text-only
announcement) and ``general_announcement_deliveries`` (per-recipient lifecycle
``pending``/``sent``/``failed``). These tables are independent from
``shutdown_announcements`` and ``broadcast_delivery_status``.

Downgrade drops both tables.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "general_announcements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("request_token", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("total_targets", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("successful", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("admin_telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('pending', 'in_progress', 'completed', 'failed')",
            name=op.f("ck_general_announcements_status_valid"),
        ),
        sa.CheckConstraint(
            "char_length(content) >= 1 AND char_length(content) <= 4096",
            name=op.f("ck_general_announcements_content_length_valid"),
        ),
        sa.CheckConstraint(
            "total_targets >= 0 AND successful >= 0 AND failed >= 0",
            name=op.f("ck_general_announcements_counts_non_negative"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_general_announcements")),
        sa.UniqueConstraint(
            "request_token",
            name=op.f("uq_general_announcements_request_token"),
        ),
    )
    op.create_index(
        "ix_general_announcements_status_created",
        "general_announcements",
        ["status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_general_announcements_created_at",
        "general_announcements",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_general_announcements_admin_telegram_id",
        "general_announcements",
        ["admin_telegram_id"],
        unique=False,
    )

    op.create_table(
        "general_announcement_deliveries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("announcement_id", sa.Integer(), nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("error_reason", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('pending', 'sent', 'failed')",
            name=op.f("ck_general_announcement_deliveries_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["announcement_id"],
            ["general_announcements.id"],
            name=op.f("fk_general_announcement_deliveries_announcement_id_general_announcements"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_general_announcement_deliveries")),
        sa.UniqueConstraint(
            "announcement_id",
            "telegram_id",
            name="uq_general_announcement_deliveries_announcement_telegram",
        ),
    )
    op.create_index(
        "ix_general_announcement_deliveries_announcement_status",
        "general_announcement_deliveries",
        ["announcement_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_general_announcement_deliveries_telegram_id",
        "general_announcement_deliveries",
        ["telegram_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_general_announcement_deliveries_telegram_id",
        table_name="general_announcement_deliveries",
    )
    op.drop_index(
        "ix_general_announcement_deliveries_announcement_status",
        table_name="general_announcement_deliveries",
    )
    op.drop_table("general_announcement_deliveries")
    op.drop_index(
        "ix_general_announcements_admin_telegram_id",
        table_name="general_announcements",
    )
    op.drop_index(
        "ix_general_announcements_created_at",
        table_name="general_announcements",
    )
    op.drop_index(
        "ix_general_announcements_status_created",
        table_name="general_announcements",
    )
    op.drop_table("general_announcements")
