"""Reply keyboard builders for the Admin Bot."""

from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from app.core.constants import (
    ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL,
    ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL,
    ADMIN_ANNOUNCEMENT_CANCEL_LABEL,
    ADMIN_ANNOUNCEMENT_CREATE_LABEL,
    ADMIN_ANNOUNCEMENT_EDIT_LABEL,
    ADMIN_ANNOUNCEMENT_HISTORY_LABEL,
    ADMIN_ANNOUNCEMENT_SEND_LABEL,
    ADMIN_BACK_TO_MENU_LABEL,
    ADMIN_FEEDBACK_MARK_RESOLVED_LABEL,
    ADMIN_FEEDBACK_MARK_REVIEWED_LABEL,
    ADMIN_MENU_ACTIVITY_LABEL,
    ADMIN_MENU_ANNOUNCEMENT_LABEL,
    ADMIN_MENU_DASHBOARD_LABEL,
    ADMIN_MENU_FEEDBACK_LABEL,
    ADMIN_MENU_LOGOUT_LABEL,
    ADMIN_MENU_REPORTS_LABEL,
    ADMIN_MENU_SHUTDOWN_LABEL,
    ADMIN_MENU_USERS_LABEL,
    ADMIN_MENU_VERIFICATION_LABEL,
    ADMIN_NEXT_LABEL,
    ADMIN_PREV_LABEL,
    ADMIN_REFRESH_LABEL,
    ADMIN_REPORT_BAN_LABEL,
    ADMIN_REPORT_DISMISS_LABEL,
    ADMIN_REPORT_SUSPEND_LABEL,
    ADMIN_SEARCH_AGAIN_LABEL,
    ADMIN_SEARCH_USER_LABEL,
    ADMIN_USER_RESTORE_LABEL,
    ADMIN_VERIFICATION_APPROVE_LABEL,
    ADMIN_VERIFICATION_BACK_LABEL,
    ADMIN_VERIFICATION_REJECT_LABEL,
    FEEDBACK_STATUS_LABELS,
    LOGIN_ADMIN_LABEL,
    LOGIN_CANCEL_LABEL,
    REPORT_STATUS_LABELS,
    SHUTDOWN_CONFIRM_LABEL,
    SHUTDOWN_TYPE_LABELS,
    WIZARD_CANCEL_LABEL,
)
from app.modules.administration.schemas import AdminUserSummary
from app.modules.feedback.schemas import FeedbackView
from app.modules.moderation.schemas import ReportView
from app.modules.verification.schemas import PendingCampusOutfitReview


def admin_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=ADMIN_MENU_VERIFICATION_LABEL),
                KeyboardButton(text=ADMIN_MENU_REPORTS_LABEL),
            ],
            [
                KeyboardButton(text=ADMIN_MENU_USERS_LABEL),
                KeyboardButton(text=ADMIN_MENU_DASHBOARD_LABEL),
            ],
            [
                KeyboardButton(text=ADMIN_MENU_ANNOUNCEMENT_LABEL),
                KeyboardButton(text=ADMIN_MENU_SHUTDOWN_LABEL),
            ],
            [
                KeyboardButton(text=ADMIN_MENU_FEEDBACK_LABEL),
                KeyboardButton(text=ADMIN_MENU_ACTIVITY_LABEL),
            ],
            [KeyboardButton(text=ADMIN_MENU_LOGOUT_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih fitur admin",
    )


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return admin_reply_keyboard()


def login_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=LOGIN_ADMIN_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tekan Login Admin untuk masuk",
    )


def login_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=LOGIN_CANCEL_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Kirim password atau tekan Batal Login",
    )


def cancel_keyboard(callback_data: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=WIZARD_CANCEL_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tekan Batal untuk membatalkan",
    )


def _numbered_rows(count: int) -> list[list[KeyboardButton]]:
    numbers = [str(index) for index in range(1, count + 1)]
    return [
        [KeyboardButton(text=number) for number in numbers[index : index + 2]]
        for index in range(0, len(numbers), 2)
    ]


def _with_paging(rows: list[list[KeyboardButton]], *, has_prev: bool, has_next: bool) -> None:
    nav: list[KeyboardButton] = []
    if has_prev:
        nav.append(KeyboardButton(text=ADMIN_PREV_LABEL))
    if has_next:
        nav.append(KeyboardButton(text=ADMIN_NEXT_LABEL))
    if nav:
        rows.append(nav)


def verification_list_keyboard(
    items: list[PendingCampusOutfitReview],
    *,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> ReplyKeyboardMarkup:
    rows = _numbered_rows(len(items))
    _with_paging(rows, has_prev=has_prev, has_next=has_next)
    rows.append([KeyboardButton(text=ADMIN_REFRESH_LABEL)])
    rows.append([KeyboardButton(text=ADMIN_BACK_TO_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor pengajuan",
    )


def verification_detail_keyboard(verification_id: int, *, page: int) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=ADMIN_VERIFICATION_APPROVE_LABEL),
                KeyboardButton(text=ADMIN_VERIFICATION_REJECT_LABEL),
            ],
            [KeyboardButton(text=ADMIN_VERIFICATION_BACK_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih keputusan verifikasi",
    )


def report_list_keyboard(
    reports: list[ReportView],
    *,
    status: str,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> ReplyKeyboardMarkup:
    rows = _numbered_rows(len(reports))
    _with_paging(rows, has_prev=has_prev, has_next=has_next)
    rows.append(
        [
            KeyboardButton(text=REPORT_STATUS_LABELS["open"]),
            KeyboardButton(text=REPORT_STATUS_LABELS["actioned"]),
            KeyboardButton(text=REPORT_STATUS_LABELS["dismissed"]),
        ]
    )
    rows.append([KeyboardButton(text=ADMIN_BACK_TO_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor laporan",
    )


def report_detail_keyboard(report_id: int, *, status: str, page: int) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if status == "open":
        rows.append(
            [
                KeyboardButton(text=ADMIN_REPORT_SUSPEND_LABEL),
                KeyboardButton(text=ADMIN_REPORT_BAN_LABEL),
                KeyboardButton(text=ADMIN_REPORT_DISMISS_LABEL),
            ]
        )
    rows.append([KeyboardButton(text="Kembali ke Daftar")])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih tindakan laporan",
    )


def report_confirm_keyboard(
    action: str, *, status: str, page: int, report_id: int
) -> ReplyKeyboardMarkup:
    label = "Suspend" if action == "suspend" else "Ban"
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=f"Ya, {label}"),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder=f"Konfirmasi {label}",
    )


def user_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ADMIN_SEARCH_USER_LABEL)],
            [KeyboardButton(text=ADMIN_BACK_TO_MENU_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih menu pengguna",
    )


def user_results_keyboard(users: list[AdminUserSummary]) -> ReplyKeyboardMarkup:
    rows = _numbered_rows(len(users))
    rows.append([KeyboardButton(text=ADMIN_SEARCH_AGAIN_LABEL)])
    rows.append([KeyboardButton(text=ADMIN_BACK_TO_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor pengguna",
    )


def user_detail_keyboard(
    telegram_id: int, *, account_status: str, is_self: bool
) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if not is_self:
        actions: list[KeyboardButton] = []
        if account_status == "active":
            actions.append(KeyboardButton(text=ADMIN_REPORT_SUSPEND_LABEL))
            actions.append(KeyboardButton(text=ADMIN_REPORT_BAN_LABEL))
        elif account_status == "suspended":
            actions.append(KeyboardButton(text=ADMIN_REPORT_BAN_LABEL))
            actions.append(KeyboardButton(text=ADMIN_USER_RESTORE_LABEL))
        elif account_status == "banned":
            actions.append(KeyboardButton(text=ADMIN_USER_RESTORE_LABEL))
        if actions:
            rows.append(actions)
    rows.append([KeyboardButton(text=ADMIN_SEARCH_USER_LABEL)])
    rows.append([KeyboardButton(text=ADMIN_BACK_TO_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih tindakan pengguna",
    )


def user_confirm_keyboard(action: str, telegram_id: int) -> ReplyKeyboardMarkup:
    labels = {"suspend": "Suspend", "ban": "Ban", "restore": "Pulihkan"}
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=f"Ya, {labels.get(action, action)}"),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Konfirmasi tindakan pengguna",
    )


def activity_list_keyboard(*, page: int, has_prev: bool, has_next: bool) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    _with_paging(rows, has_prev=has_prev, has_next=has_next)
    rows.append([KeyboardButton(text=ADMIN_BACK_TO_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Navigasi aktivitas admin",
    )


def shutdown_type_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=SHUTDOWN_TYPE_LABELS["maintenance"]),
                KeyboardButton(text=SHUTDOWN_TYPE_LABELS["offline_mode"]),
            ],
            [KeyboardButton(text=WIZARD_CANCEL_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih jenis pengumuman shutdown",
    )


def shutdown_confirm_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=SHUTDOWN_CONFIRM_LABEL),
                KeyboardButton(text=WIZARD_CANCEL_LABEL),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Konfirmasi kirim pengumuman",
    )


def feedback_list_keyboard(
    items: list[FeedbackView],
    *,
    has_prev: bool,
    has_next: bool,
) -> ReplyKeyboardMarkup:
    rows = _numbered_rows(len(items))
    _with_paging(rows, has_prev=has_prev, has_next=has_next)
    rows.append(
        [
            KeyboardButton(text=FEEDBACK_STATUS_LABELS["pending"]),
            KeyboardButton(text=FEEDBACK_STATUS_LABELS["reviewed"]),
            KeyboardButton(text=FEEDBACK_STATUS_LABELS["resolved"]),
        ]
    )
    rows.append([KeyboardButton(text=ADMIN_REFRESH_LABEL)])
    rows.append([KeyboardButton(text=ADMIN_BACK_TO_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor feedback",
    )


def feedback_detail_keyboard(*, status: str) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if status == "pending":
        rows.append(
            [
                KeyboardButton(text=ADMIN_FEEDBACK_MARK_REVIEWED_LABEL),
                KeyboardButton(text=ADMIN_FEEDBACK_MARK_RESOLVED_LABEL),
            ]
        )
    elif status == "reviewed":
        rows.append([KeyboardButton(text=ADMIN_FEEDBACK_MARK_RESOLVED_LABEL)])
    rows.append([KeyboardButton(text="Kembali ke Daftar")])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih tindakan feedback",
    )


def announcement_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_CREATE_LABEL)],
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_HISTORY_LABEL)],
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih menu pengumuman",
    )


def announcement_input_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=WIZARD_CANCEL_LABEL)],
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Kirim teks pengumuman",
    )


def announcement_preview_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=ADMIN_ANNOUNCEMENT_SEND_LABEL),
                KeyboardButton(text=ADMIN_ANNOUNCEMENT_EDIT_LABEL),
            ],
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_CANCEL_LABEL)],
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Konfirmasi pengumuman",
    )


def announcement_history_keyboard(
    items_count: int,
    *,
    has_prev: bool,
    has_next: bool,
) -> ReplyKeyboardMarkup:
    rows = _numbered_rows(items_count)
    _with_paging(rows, has_prev=has_prev, has_next=has_next)
    rows.append([KeyboardButton(text=ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL)])
    rows.append([KeyboardButton(text=ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL)])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih nomor pengumuman",
    )


def announcement_detail_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_BACK_PENGUMUMAN_LABEL)],
            [KeyboardButton(text=ADMIN_ANNOUNCEMENT_BACK_MENU_LABEL)],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Navigasi detail pengumuman",
    )
