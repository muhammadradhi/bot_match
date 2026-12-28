"""phase 3: shutdown announcement and automatic recovery broadcast

Revision ID: a1b2c3d4e5f6
Revises: f6a7b8c9d0e1
Create Date: 2026-12-28 06:00:00.000000

Creates ``shutdown_announcements`` (one row per shutdown announcement
operation) and ``broadcast_delivery_status`` (per-recipient delivery outcome
for the announcement lifecycle).

No recipient/contact data is duplicated: ``broadcast_delivery_status`` only
references ``users.telegram_id`` and stores delivery outcome metadata (status,
error reason, timestamp) tied to a specific announcement.

Downgrade drops both tables.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shutdown_announcements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("announcement_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("total_targets", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("successful", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "recovery_status",
            sa.String(length=32),
            server_default="none",
            nullable=False,
        ),
        sa.Column("recovery_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "recovery_successful",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "recovery_failed",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("recovery_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recovery_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("admin_telegram_id", sa.BigInteger(), nullable=False),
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
            "announcement_type IN ('maintenance', 'offline_mode', 'recovery')",
            name=op.f("ck_shutdown_announcements_announcement_type_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'failed')",
            name=op.f("ck_shutdown_announcements_status_valid"),
        ),
        sa.CheckConstraint(
            "recovery_status IN ('none', 'pending', 'in_progress', 'completed', 'failed')",
            name=op.f("ck_shutdown_announcements_recovery_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shutdown_announcements")),
    )
    op.create_index(
        "ix_shutdown_announcements_recovery_status",
        "shutdown_announcements",
        ["recovery_status"],
        unique=False,
    )
    op.create_index(
        "ix_shutdown_announcements_status_created",
        "shutdown_announcements",
        ["status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_shutdown_announcements_admin_telegram_id",
        "shutdown_announcements",
        ["admin_telegram_id"],
        unique=False,
    )

    op.create_table(
        "broadcast_delivery_status",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("announcement_id", sa.Integer(), nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "delivery_type",
            sa.String(length=16),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "delivery_type IN ('initial', 'recovery')",
            name=op.f("ck_broadcast_delivery_status_delivery_type_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed')",
            name=op.f("ck_broadcast_delivery_status_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["announcement_id"],
            ["shutdown_announcements.id"],
            name=op.f("fk_broadcast_delivery_status_announcement_id_shutdown_announcements"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "id", name=op.f("pk_broadcast_delivery_status")
        ),
        sa.UniqueConstraint(
            "announcement_id",
            "telegram_id",
            "delivery_type",
            name=op.f("uq_broadcast_delivery_status_announcement_telegram_type"),
        ),
    )
    op.create_index(
        "ix_broadcast_delivery_status_announcement_type_status",
        "broadcast_delivery_status",
        ["announcement_id", "delivery_type", "status"],
        unique=False,
    )
    op.create_index(
        "ix_broadcast_delivery_status_telegram_id",
        "broadcast_delivery_status",
        ["telegram_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_broadcast_delivery_status_telegram_id",
        table_name="broadcast_delivery_status",
    )
    op.drop_index(
        "ix_broadcast_delivery_status_announcement_type_status",
        table_name="broadcast_delivery_status",
    )
    op.drop_table("broadcast_delivery_status")
    op.drop_index(
        "ix_shutdown_announcements_admin_telegram_id",
        table_name="shutdown_announcements",
    )
    op.drop_index(
        "ix_shutdown_announcements_status_created",
        table_name="shutdown_announcements",
    )
    op.drop_index(
        "ix_shutdown_announcements_recovery_status",
        table_name="shutdown_announcements",
    )
    op.drop_table("shutdown_announcements")
