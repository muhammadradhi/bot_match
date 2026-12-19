"""Aggregate queries and audit storage for administration."""

from __future__ import annotations

from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    AdminAuditLog,
    CampusOutfitVerification,
    Match,
    Profile,
    Report,
    User,
)


class AdministrationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def count_users(self) -> int:
        result = await self._session.execute(select(func.count(User.id)))
        return int(result.scalar_one())

    async def count_users_by_status(self, status: str) -> int:
        result = await self._session.execute(
            select(func.count(User.id)).where(User.account_status == status)
        )
        return int(result.scalar_one())

    async def count_verified_users(self) -> int:
        approved = exists().where(
            CampusOutfitVerification.user_id == User.id,
            CampusOutfitVerification.status == "APPROVED",
        )
        result = await self._session.execute(
            select(func.count(User.id)).where(approved)
        )
        return int(result.scalar_one())

    async def count_pending_verifications(self) -> int:
        result = await self._session.execute(
            select(func.count(CampusOutfitVerification.id)).where(
                CampusOutfitVerification.status == "PENDING_REVIEW"
            )
        )
        return int(result.scalar_one())

    async def count_verifications_by_status(self, status: str) -> int:
        result = await self._session.execute(
            select(func.count(CampusOutfitVerification.id)).where(
                CampusOutfitVerification.status == status
            )
        )
        return int(result.scalar_one())

    async def count_profiles(self) -> int:
        result = await self._session.execute(select(func.count(Profile.id)))
        return int(result.scalar_one())

    async def count_active_matches(self) -> int:
        result = await self._session.execute(
            select(func.count(Match.id)).where(Match.status == "active")
        )
        return int(result.scalar_one())

    async def count_open_reports(self) -> int:
        result = await self._session.execute(
            select(func.count(Report.id)).where(Report.status == "open")
        )
        return int(result.scalar_one())

    async def count_reports_by_status(self, status: str) -> int:
        result = await self._session.execute(
            select(func.count(Report.id)).where(Report.status == status)
        )
        return int(result.scalar_one())

    async def search_users(
        self, query: str, *, numeric: bool, limit: int = 20
    ) -> list[tuple[User, Profile | None]]:
        statement = (
            select(User, Profile)
            .outerjoin(Profile, Profile.user_id == User.id)
            .order_by(User.id.asc())
            .limit(limit)
        )
        if numeric:
            statement = statement.where(User.telegram_id == int(query))
        else:
            escaped = (
                query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            statement = statement.where(
                Profile.name.ilike(f"%{escaped}%", escape="\\")
            )
        result = await self._session.execute(statement)
        return [(row[0], row[1]) for row in result.all()]

    async def add_audit_log(
        self,
        *,
        admin_telegram_id: int,
        action: str,
        target_type: str,
        target_id: int | None,
        details: dict[str, Any],
    ) -> AdminAuditLog:
        log = AdminAuditLog(
            admin_telegram_id=admin_telegram_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
        )
        self._session.add(log)
        await self._session.flush()
        return log

    async def list_audit_logs(
        self, limit: int = 10, offset: int = 0
    ) -> list[AdminAuditLog]:
        result = await self._session.execute(
            select(AdminAuditLog)
            .order_by(AdminAuditLog.created_at.desc(), AdminAuditLog.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_audit_logs(self) -> int:
        result = await self._session.execute(select(func.count(AdminAuditLog.id)))
        return int(result.scalar_one())
