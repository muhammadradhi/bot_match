"""Inline keyboards for the Admin Bot."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from app.bot.utils.formatting import report_category_label
from app.core.constants import LOGIN_ADMIN_LABEL
from app.modules.administration.schemas import AdminUserSummary
from app.modules.moderation.schemas import ReportView
from app.modules.verification.schemas import PendingCampusOutfitReview


def _back_menu_button() -> InlineKeyboardButton:
    return InlineKeyboardButton(text="Kembali ke Menu", callback_data="adm:menu")


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1. Dashboard", callback_data="adm:dashboard"),
                InlineKeyboardButton(
                    text="2. Verifikasi Campus Outfit", callback_data="adm:vfy:list:0"
                ),
            ],
            [
                InlineKeyboardButton(text="3. Laporan", callback_data="adm:rep:list:open:0"),
                InlineKeyboardButton(
                    text="4. Manajemen Pengguna", callback_data="adm:usr:menu"
                ),
            ],
            [
                InlineKeyboardButton(
                    text="5. Aktivitas Admin", callback_data="adm:activity:0"
                )
            ],
            [
                InlineKeyboardButton(text="Logout Admin", callback_data="adm:logout")
            ],
        ]
    )


def admin_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Dashboard")],
            [KeyboardButton(text="Verifikasi Campus Outfit")],
            [KeyboardButton(text="Laporan")],
            [KeyboardButton(text="Manajemen Pengguna")],
            [KeyboardButton(text="Aktivitas Admin")],
            [KeyboardButton(text="Logout Admin")],
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Pilih menu admin",
    )


def login_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=LOGIN_ADMIN_LABEL)]],
        resize_keyboard=True,
        one_time_keyboard=False,
        input_field_placeholder="Tekan Login Admin untuk masuk",
    )

def back_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_back_menu_button()]])


def cancel_keyboard(callback_data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Batal", callback_data=callback_data)]
        ]
    )


def verification_list_keyboard(
    items: list[PendingCampusOutfitReview],
    *,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for item in items:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"Tinjau #{item.verification_id} • ID {item.telegram_id}",
                    callback_data=f"adm:vfy:view:{page}:{item.verification_id}",
                )
            ]
        )
    nav: list[InlineKeyboardButton] = []
    if has_prev:
        nav.append(
            InlineKeyboardButton(text="Sebelumnya", callback_data=f"adm:vfy:list:{page - 1}")
        )
    if has_next:
        nav.append(
            InlineKeyboardButton(text="Berikutnya", callback_data=f"adm:vfy:list:{page + 1}")
        )
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="Segarkan", callback_data=f"adm:vfy:list:{page}")])
    rows.append([_back_menu_button()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def verification_detail_keyboard(
    verification_id: int, *, page: int
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Setujui",
                    callback_data=f"adm:vfy:ok:{verification_id}:{page}",
                ),
                InlineKeyboardButton(
                    text="Tolak",
                    callback_data=f"adm:vfy:no:{verification_id}:{page}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Kembali ke Antrean", callback_data=f"adm:vfy:list:{page}"
                )
            ],
            [_back_menu_button()],
        ]
    )


def report_list_keyboard(
    reports: list[ReportView],
    *,
    status: str,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for report in reports:
        name = report.reported_name or "-"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"#{report.report_id} {report_category_label(report.category)} • {name}",
                    callback_data=f"adm:rep:view:{status}:{page}:{report.report_id}",
                )
            ]
        )
    nav: list[InlineKeyboardButton] = []
    if has_prev:
        nav.append(
            InlineKeyboardButton(
                text="Sebelumnya", callback_data=f"adm:rep:list:{status}:{page - 1}"
            )
        )
    if has_next:
        nav.append(
            InlineKeyboardButton(
                text="Berikutnya", callback_data=f"adm:rep:list:{status}:{page + 1}"
            )
        )
    if nav:
        rows.append(nav)
    rows.append(
        [
            InlineKeyboardButton(text="Terbuka", callback_data="adm:rep:list:open:0"),
            InlineKeyboardButton(text="Ditindak", callback_data="adm:rep:list:actioned:0"),
            InlineKeyboardButton(text="Ditolak", callback_data="adm:rep:list:dismissed:0"),
        ]
    )
    rows.append([_back_menu_button()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def report_detail_keyboard(
    report_id: int, *, status: str, page: int
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if status == "open":
        rows.append(
            [
                InlineKeyboardButton(
                    text="Suspend",
                    callback_data=f"adm:rep:act:suspend:{status}:{page}:{report_id}",
                ),
                InlineKeyboardButton(
                    text="Ban",
                    callback_data=f"adm:rep:act:ban:{status}:{page}:{report_id}",
                ),
                InlineKeyboardButton(
                    text="Tolak",
                    callback_data=f"adm:rep:act:dismiss:{status}:{page}:{report_id}",
                ),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="Kembali ke Daftar",
                callback_data=f"adm:rep:list:{status}:{page}",
            )
        ]
    )
    rows.append([_back_menu_button()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Cari Pengguna", callback_data="adm:usr:search")],
            [_back_menu_button()],
        ]
    )


def user_results_keyboard(users: list[AdminUserSummary]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for user in users:
        name = user.name or "Tanpa nama"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{name} • {user.telegram_id}",
                    callback_data=f"adm:usr:view:{user.telegram_id}",
                )
            ]
        )
    rows.append(
        [InlineKeyboardButton(text="Cari Lagi", callback_data="adm:usr:search")]
    )
    rows.append([_back_menu_button()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_detail_keyboard(
    telegram_id: int, *, account_status: str, is_self: bool
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if not is_self:
        actions: list[InlineKeyboardButton] = []
        if account_status == "active":
            actions.append(
                InlineKeyboardButton(
                    text="Suspend",
                    callback_data=f"adm:usr:confirm:suspend:{telegram_id}",
                )
            )
            actions.append(
                InlineKeyboardButton(
                    text="Ban", callback_data=f"adm:usr:confirm:ban:{telegram_id}"
                )
            )
        elif account_status == "suspended":
            actions.append(
                InlineKeyboardButton(
                    text="Ban", callback_data=f"adm:usr:confirm:ban:{telegram_id}"
                )
            )
            actions.append(
                InlineKeyboardButton(
                    text="Pulihkan",
                    callback_data=f"adm:usr:confirm:restore:{telegram_id}",
                )
            )
        elif account_status == "banned":
            actions.append(
                InlineKeyboardButton(
                    text="Pulihkan",
                    callback_data=f"adm:usr:confirm:restore:{telegram_id}",
                )
            )
        if actions:
            rows.append(actions)
    rows.append([InlineKeyboardButton(text="Cari Pengguna", callback_data="adm:usr:search")])
    rows.append([_back_menu_button()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_confirm_keyboard(action: str, telegram_id: int) -> InlineKeyboardMarkup:
    labels = {"suspend": "Suspend", "ban": "Ban", "restore": "Pulihkan"}
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"Ya, {labels.get(action, action)}",
                    callback_data=f"adm:usr:do:{action}:{telegram_id}",
                ),
                InlineKeyboardButton(
                    text="Batal", callback_data=f"adm:usr:view:{telegram_id}"
                ),
            ]
        ]
    )


def activity_list_keyboard(
    *, page: int, has_prev: bool, has_next: bool
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    nav: list[InlineKeyboardButton] = []
    if has_prev:
        nav.append(
            InlineKeyboardButton(
                text="Sebelumnya", callback_data=f"adm:activity:{page - 1}"
            )
        )
    if has_next:
        nav.append(
            InlineKeyboardButton(
                text="Berikutnya", callback_data=f"adm:activity:{page + 1}"
            )
        )
    if nav:
        rows.append(nav)
    rows.append([_back_menu_button()])
    return InlineKeyboardMarkup(inline_keyboard=rows)
