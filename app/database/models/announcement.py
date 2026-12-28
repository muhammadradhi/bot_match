"""General announcement and per-recipient delivery models.

General announcements are separate from shutdown announcements: they have
their own identity, lifecycle, and delivery table so neither feature can
interfere with the other. Recipient data is referenced logically by
``users.telegram_id`` (no foreign key) to preserve delivery history after an
account is deleted or recreated.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class GeneralAnnouncement(Base):
    """One row per general (user-authored, text-only) announcement broadcast."""

    __tablename__ = "general_announcements"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'failed')",
            name="status_valid",
        ),
        CheckConstraint(
            "char_length(content) >= 1 AND char_length(content) <= 4096",
            name="content_length_valid",
        ),
        CheckConstraint(
            "total_targets >= 0 AND successful >= 0 AND failed >= 0",
            name="counts_non_negative",
        ),
        Index("ix_general_announcements_status_created", "status", "created_at"),
        Index("ix_general_announcements_created_at", "created_at"),
        Index("ix_general_announcements_admin_telegram_id", "admin_telegram_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    request_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    total_targets: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    successful: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    admin_telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class GeneralAnnouncementDelivery(Base):
    """Per-recipient delivery outcome for one general announcement."""

    __tablename__ = "general_announcement_deliveries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed')",
            name="status_valid",
        ),
        UniqueConstraint(
            "announcement_id",
            "telegram_id",
            name="uq_general_announcement_deliveries_announcement_telegram",
        ),
        Index(
            "ix_general_announcement_deliveries_announcement_status",
            "announcement_id",
            "status",
        ),
        Index("ix_general_announcement_deliveries_telegram_id", "telegram_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    announcement_id: Mapped[int] = mapped_column(
        ForeignKey("general_announcements.id", ondelete="CASCADE"),
        nullable=False,
    )
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
