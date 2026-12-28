"""User feedback and contact-admin submissions (separate from user reports)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class UserFeedback(Base):
    __tablename__ = "user_feedbacks"
    __table_args__ = (
        CheckConstraint(
            "category IN ('bug', 'issue', 'suggestion', 'other')",
            name="category_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'reviewed', 'resolved')",
            name="status_valid",
        ),
        CheckConstraint(
            "char_length(message) >= 1 AND char_length(message) <= 2000",
            name="message_length_valid",
        ),
        Index("ix_user_feedbacks_user_id_created_at", "user_id", "created_at"),
        Index("ix_user_feedbacks_status_created_at", "status", "created_at"),
        Index("ix_user_feedbacks_notification_delivered", "notification_delivered"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    notification_delivered: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    notification_error: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reviewed_by_admin_telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
