"""phase 1: KTM verification, discovery filters, contact consent, optional description

Revision ID: b7f3c2a1d4e5
Revises: 833bf355bc3a
Create Date: 2026-12-19 00:00:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b7f3c2a1d4e5"
down_revision: str | None = "833bf355bc3a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("telegram_username", sa.String(length=32), nullable=True),
    )
    op.alter_column(
        "profiles",
        "description",
        existing_type=sa.String(length=500),
        nullable=True,
    )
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

    # Transition policy: accounts that were already verified through the legacy
    # email OTP mechanism keep an APPROVED status record. Accounts that were
    # never verified are not promoted and must submit a KTM.
    op.execute(
        """
        INSERT INTO ktm_verifications (
            user_id, status, consent_at, submitted_at, decided_at,
            reviewed_by_admin_telegram_id, rejection_reason, created_at, updated_at
        )
        SELECT id, 'APPROVED', NULL, created_at, now(), NULL, NULL, now(), now()
        FROM users
        WHERE email_verified = true
        """
    )

    op.create_table(
        "discovery_filters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "faculties",
            postgresql.ARRAY(sa.String(length=120)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
        sa.Column(
            "academic_years",
            postgresql.ARRAY(sa.Integer()),
            server_default=sa.text("'{}'::integer[]"),
            nullable=False,
        ),
        sa.Column(
            "genders",
            postgresql.ARRAY(sa.String(length=1)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
        sa.Column(
            "preferences",
            postgresql.ARRAY(sa.String(length=20)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_discovery_filters_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discovery_filters")),
        sa.UniqueConstraint("user_id", name=op.f("uq_discovery_filters_user_id")),
    )

    # OTP records are no longer needed by any feature.
    op.drop_table("email_verifications")


def downgrade() -> None:
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("otp_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_email_verifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_verifications")),
    )
    op.create_index(
        "ix_email_verifications_email",
        "email_verifications",
        ["email"],
        unique=False,
    )
    op.create_index(
        "ix_email_verifications_user_created",
        "email_verifications",
        ["user_id", "created_at"],
        unique=False,
    )

    op.execute(
        """
        UPDATE users
        SET email_verified = EXISTS (
            SELECT 1 FROM ktm_verifications
            WHERE ktm_verifications.user_id = users.id
              AND ktm_verifications.status = 'APPROVED'
        )
        """
    )

    op.drop_table("discovery_filters")
    op.drop_index(
        "ix_ktm_verifications_status_submitted", table_name="ktm_verifications"
    )
    op.drop_index(
        "ix_ktm_verifications_user_submitted", table_name="ktm_verifications"
    )
    op.drop_table("ktm_verifications")

    op.drop_column("matches", "user_two_share_consent")
    op.drop_column("matches", "user_one_share_consent")

    op.execute("UPDATE profiles SET description = '' WHERE description IS NULL")
    op.alter_column(
        "profiles",
        "description",
        existing_type=sa.String(length=500),
        nullable=False,
    )
    op.drop_column("users", "telegram_username")
