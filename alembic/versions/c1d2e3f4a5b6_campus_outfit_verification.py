"""phase 1: Campus Outfit verification replaces legacy KTM

Revision ID: c1d2e3f4a5b6
Revises: b7f3c2a1d4e5
Create Date: 2026-12-19 12:00:00.000000

Creates ``campus_outfit_verifications`` and removes the legacy
``ktm_verifications`` table. No legacy verification status is copied or
promoted: every existing account must complete Campus Outfit verification.

Downgrade recreates an empty ``ktm_verifications`` table (matching the previous
revision) and drops ``campus_outfit_verifications``. Decisions recorded after
this migration are not reversible, and downgrade intentionally does not
backfill KTM rows.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c1d2e3f4a5b6"
down_revision: str | None = "b7f3c2a1d4e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "campus_outfit_verifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="PENDING_REVIEW",
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=128), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by_admin_telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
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
            "status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED')",
            name=op.f("ck_campus_outfit_verifications_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_campus_outfit_verifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campus_outfit_verifications")),
    )
    op.create_index(
        "ix_campus_outfit_verifications_user_submitted",
        "campus_outfit_verifications",
        ["user_id", "submitted_at"],
        unique=False,
    )
    op.create_index(
        "ix_campus_outfit_verifications_status_submitted",
        "campus_outfit_verifications",
        ["status", "submitted_at"],
        unique=False,
    )

    # Legacy KTM evidence and decisions are intentionally discarded. Accounts
    # must re-verify through Campus Outfit; no APPROVED status is promoted.
    op.drop_index(
        "ix_ktm_verifications_status_submitted", table_name="ktm_verifications"
    )
    op.drop_index(
        "ix_ktm_verifications_user_submitted", table_name="ktm_verifications"
    )
    op.drop_table("ktm_verifications")


def downgrade() -> None:
    op.create_table(
        "ktm_verifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="PENDING_REVIEW",
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=128), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by_admin_telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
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
            "status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED')",
            name=op.f("ck_ktm_verifications_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ktm_verifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ktm_verifications")),
    )
    op.create_index(
        "ix_ktm_verifications_user_submitted",
        "ktm_verifications",
        ["user_id", "submitted_at"],
        unique=False,
    )
    op.create_index(
        "ix_ktm_verifications_status_submitted",
        "ktm_verifications",
        ["status", "submitted_at"],
        unique=False,
    )

    op.drop_index(
        "ix_campus_outfit_verifications_status_submitted",
        table_name="campus_outfit_verifications",
    )
    op.drop_index(
        "ix_campus_outfit_verifications_user_submitted",
        table_name="campus_outfit_verifications",
    )
    op.drop_table("campus_outfit_verifications")
