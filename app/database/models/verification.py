"""Manual Campus Outfit verification records.

Only the minimum review metadata is stored. The outfit evidence itself lives in
private temporary storage and is removed after a decision or expiry.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class CampusOutfitVerification(Base):
    __tablename__ = "campus_outfit_verifications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED')",
            name="status_valid",
        ),
        Index(
            "ix_campus_outfit_verifications_user_submitted",
            "user_id",
            "submitted_at",
        ),
        Index(
            "ix_campus_outfit_verifications_status_submitted",
            "status",
            "submitted_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="PENDING_REVIEW", server_default="PENDING_REVIEW"
    )
    # Reference to a file in private, app-controlled temporary storage. The
    # Telegram file_id is never persisted. Cleared once evidence is deleted.
    storage_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by_admin_telegram_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
