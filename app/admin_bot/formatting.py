"""Shared formatting helpers for the Admin Bot."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from html import escape
from typing import Any

_ACTION_LABELS = {
    "campus_outfit.approve": "Setujui Campus Outfit",
    "campus_outfit.reject": "Tolak Campus Outfit",
    "report.dismiss": "Tolak Laporan",
    "report.suspend": "Suspend via Laporan",
    "report.ban": "Ban via Laporan",
    "user.suspend": "Suspend Pengguna",
    "user.ban": "Ban Pengguna",
    "user.restore": "Pulihkan Pengguna",
    "feedback.reviewed": "Tandai Feedback Reviewed",
    "feedback.resolved": "Tandai Feedback Resolved",
}


def safe(value: object) -> str:
    return escape(str(value), quote=False)


_WIB = timezone(timedelta(hours=7))
_MONTHS_ID = (
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
)


def format_datetime(value: datetime | None) -> str:
    if value is None:
        return "-"
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def format_datetime_wib(value: datetime | None) -> str:
    if value is None:
        return "-"
    local = value.astimezone(_WIB)
    return f"{local.day} {_MONTHS_ID[local.month - 1]} {local.year}, {local.strftime('%H:%M')} WIB"


def action_label(action: str) -> str:
    return _ACTION_LABELS.get(action, action)


def verification_detail_text(detail: Any) -> str:
    from app.core.constants import VERIFICATION_STATUS_LABELS

    status_label = VERIFICATION_STATUS_LABELS.get(detail.status, detail.status)
    lines = [
        f"<b>Pengajuan Campus Outfit #{detail.verification_id}</b>",
        "",
        f"Telegram ID: {detail.telegram_id}",
        f"Status saat ini: <b>{safe(status_label)}</b>",
        f"Waktu pengajuan: {format_datetime(detail.submitted_at)}",
    ]
    if detail.decided_at is not None:
        lines.append(f"Waktu keputusan: {format_datetime(detail.decided_at)}")
    if detail.reviewed_by_admin_telegram_id is not None:
        lines.append(f"Ditinjau oleh admin: {detail.reviewed_by_admin_telegram_id}")
    if detail.rejection_reason:
        lines.append(f"Alasan penolakan: {safe(detail.rejection_reason)}")
    lines.extend(
        [
            "",
            "Bukti foto: "
            + ("tersedia untuk ditinjau." if detail.has_evidence else "tidak tersedia."),
            "",
            "Syarat: seragam merah/putih Telkom University, pose peace, tulisan "
            "Telkom University terlihat. Wajah boleh terlihat atau ditutup. "
            "Pemeriksaan dilakukan manual.",
        ]
    )
    return "\n".join(lines)
