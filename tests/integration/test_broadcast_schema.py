"""Schema and migration consistency tests for broadcast tables."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.core.database import Database
from app.database.models import BroadcastDeliveryStatus, ShutdownAnnouncement
from tests.conftest import ADMIN_TELEGRAM_ID


async def test_broadcast_tables_match_models_and_migration_constraints(
    database: Database,
) -> None:
    async with database.engine.connect() as conn:
        schema = await conn.run_sync(
            lambda sync_conn: {
                "tables": sorted(inspect(sync_conn).get_table_names()),
                "announcement_columns": [
                    column["name"]
                    for column in inspect(sync_conn).get_columns("shutdown_announcements")
                ],
                "delivery_columns": [
                    column["name"]
                    for column in inspect(sync_conn).get_columns("broadcast_delivery_status")
                ],
                "delivery_uniques": [
                    constraint["column_names"]
                    for constraint in inspect(sync_conn).get_unique_constraints(
                        "broadcast_delivery_status"
                    )
                ],
                "delivery_fks": inspect(sync_conn).get_foreign_keys("broadcast_delivery_status"),
                "announcement_indexes": {
                    index["name"]
                    for index in inspect(sync_conn).get_indexes("shutdown_announcements")
                },
                "delivery_indexes": {
                    index["name"]
                    for index in inspect(sync_conn).get_indexes("broadcast_delivery_status")
                },
            }
        )

    assert schema["announcement_columns"] == [
        column.name for column in ShutdownAnnouncement.__table__.columns
    ]
    assert schema["delivery_columns"] == [
        column.name for column in BroadcastDeliveryStatus.__table__.columns
    ]
    assert ["announcement_id", "telegram_id", "delivery_type"] in schema["delivery_uniques"]
    assert any(
        fk["constrained_columns"] == ["announcement_id"]
        and fk["referred_table"] == "shutdown_announcements"
        and fk["referred_columns"] == ["id"]
        and fk.get("options", {}).get("ondelete") == "CASCADE"
        for fk in schema["delivery_fks"]
    )
    assert schema["announcement_indexes"] == {
        "ix_shutdown_announcements_recovery_status",
        "ix_shutdown_announcements_status_created",
        "ix_shutdown_announcements_admin_telegram_id",
    }
    assert schema["delivery_indexes"] == {
        "ix_broadcast_delivery_status_announcement_type_status",
        "ix_broadcast_delivery_status_telegram_id",
        "uq_broadcast_delivery_status_announcement_telegram_type",
    }

    broadcast_tables = {
        name for name in schema["tables"] if "broadcast" in name or "shutdown" in name
    }
    assert broadcast_tables == {
        "shutdown_announcements",
        "broadcast_delivery_status",
    }
    assert not any(
        "recipient" in name or "contact" in name
        for name in schema["tables"]
        if "broadcast" in name or "shutdown" in name
    )


async def test_duplicate_delivery_row_is_rejected_and_cascade_deletes(
    database: Database,
) -> None:
    async with database.session_factory() as session:
        announcement = ShutdownAnnouncement(
            announcement_type="maintenance",
            title="Title",
            content="Content",
            status="completed",
            admin_telegram_id=ADMIN_TELEGRAM_ID,
        )
        session.add(announcement)
        await session.flush()
        first = BroadcastDeliveryStatus(
            announcement_id=announcement.id,
            telegram_id=12345,
            delivery_type="initial",
            status="sent",
            sent_at=datetime.now(UTC),
        )
        session.add(first)
        await session.commit()
        announcement_id = announcement.id

    async with database.session_factory() as session:
        duplicate = BroadcastDeliveryStatus(
            announcement_id=announcement_id,
            telegram_id=12345,
            delivery_type="initial",
            status="failed",
        )
        session.add(duplicate)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

    async with database.session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(BroadcastDeliveryStatus).where(
                        BroadcastDeliveryStatus.announcement_id == announcement_id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
        announcement = await session.get(ShutdownAnnouncement, announcement_id)
        assert announcement is not None
        await session.delete(announcement)
        await session.commit()

    async with database.session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(BroadcastDeliveryStatus).where(
                        BroadcastDeliveryStatus.announcement_id == announcement_id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert rows == []
