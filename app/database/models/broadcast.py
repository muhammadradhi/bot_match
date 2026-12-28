"""Shutdown announcement and broadcast delivery status models.

Broadcast lifecycle records are stored here. Recipient data is never
duplicated: ``broadcast_delivery_status`` only references
``users.telegram_id`` and records per-recipient delivery outcome metadata
(status, error reason, timestamp) tied to a specific announcement.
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


class ShutdownAnnouncement(Base):
    """One row per shutdown announcement operation."""

    __tablename__ = "shutdown_announcements"
    __table_args__ = (
        CheckConstraint(
            "announcement_type IN ('maintenance', 'offline_mode', 'recovery')",
            name="announcement_type_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'failed')",
            name="status_valid",
        ),
        CheckConstraint(
            "recovery_status IN ('none', 'pending', 'in_progress', 'completed', 'failed')",
            name="recovery_status_valid",
        ),
        Index(
            "ix_shutdown_announcements_recovery_status",
            "recovery_status",
        ),
        Index(
            "ix_shutdown_announcements_status_created",
            "status",
            "created_at",
        ),
        Index(
            "ix_shutdown_announcements_admin_telegram_id",
            "admin_telegram_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    announcement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    total_targets: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    successful: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recovery_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="none",
        server_default="none",
    )
    recovery_total: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    recovery_successful: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    recovery_failed: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    recovery_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    recovery_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    admin_telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class BroadcastDeliveryStatus(Base):
    """Per-recipient delivery outcome for a shutdown announcement.

    ``telegram_id`` references ``users.telegram_id`` (unique) but no foreign
    key is declared so that historical delivery records are preserved when an
    account is deleted and recreated.
    """

    __tablename__ = "broadcast_delivery_status"
    __table_args__ = (
        CheckConstraint(
            "delivery_type IN ('initial', 'recovery')",
            name="delivery_type_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed')",
            name="status_valid",
        ),
        UniqueConstraint(
            "announcement_id",
            "telegram_id",
            "delivery_type",
            name="uq_broadcast_delivery_status_announcement_telegram_type",
        ),
        Index(
            "ix_broadcast_delivery_status_announcement_type_status",
            "announcement_id",
            "delivery_type",
            "status",
        ),
        Index(
            "ix_broadcast_delivery_status_telegram_id",
            "telegram_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    announcement_id: Mapped[int] = mapped_column(
        ForeignKey("shutdown_announcements.id", ondelete="CASCADE"),
        nullable=False,
    )
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    delivery_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
