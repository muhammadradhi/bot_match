"""Recent admin audit activity for the Admin Bot."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.admin_bot.formatting import action_label, format_datetime, safe
from app.admin_bot.keyboards import activity_list_keyboard, admin_reply_keyboard
from app.admin_bot.navigation import replace_callback_screen, send_screen
from app.admin_bot.states import AdminActivityStates, AdminMenuStates
from app.bot.container import AppServices
from app.core.constants import ADMIN_NEXT_LABEL, ADMIN_PREV_LABEL
from app.core.exceptions import TelMatchError
from app.modules.administration.schemas import AdminAuditView

router = Router(name="admin_activity")

_PAGE_SIZE = 10


async def _set_main(state: FSMContext) -> None:
    await state.set_state(AdminMenuStates.main)
    await state.set_data({})


def _parse_page(value: str) -> int | None:
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


def _activity_text(
    entries: list[AdminAuditView], *, page: int, total: int
) -> str:
    lines = ["<b>Aktivitas Admin Terbaru</b>", ""]
    if not entries:
        lines.append("Belum ada aktivitas admin yang tercatat.")
    else:
        for entry in entries:
            lines.append(
                f"• {format_datetime(entry.created_at)} — "
                f"<b>{safe(action_label(entry.action))}</b>"
            )
            target = f"{entry.target_type}"
            if entry.target_id is not None:
                target += f" #{entry.target_id}"
            lines.append(
                f"  Admin: <code>{entry.admin_telegram_id}</code> • Target: {safe(target)}"
            )
            if entry.details:
                detail_parts = [
                    f"{safe(key)}={safe(value)}"
                    for key, value in list(entry.details.items())[:6]
                ]
                lines.append("  Detail: " + ", ".join(detail_parts))
    lines.extend(["", f"Halaman {page + 1} • Total: {total}"])
    return "\n".join(lines)


async def send_activity_screen(
    bot: Bot,
    chat_id: int,
    app: AppServices,
    admin_telegram_id: int,
    page: int = 0,
    *,
    state: FSMContext | None = None,
) -> None:
    total = await app.admin_service.count_recent_activity(admin_telegram_id)
    if total <= 0:
        page = 0
        entries: list[AdminAuditView] = []
    else:
        page = min(page, (total - 1) // _PAGE_SIZE)
        entries = await app.admin_service.list_recent_activity(
            admin_telegram_id,
            limit=_PAGE_SIZE,
            offset=page * _PAGE_SIZE,
        )
    has_next = page * _PAGE_SIZE + len(entries) < total
    if state is not None:
        await state.set_state(AdminActivityStates.list)
        await state.set_data({"page": page})
    await send_screen(
        bot,
        chat_id,
        _activity_text(entries, page=page, total=total),
        activity_list_keyboard(page=page, has_prev=page > 0, has_next=has_next),
    )


@router.message(AdminActivityStates.list, F.text == ADMIN_PREV_LABEL)
async def handle_activity_prev_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    page = data.get("page", 0)
    if not isinstance(page, int) or page < 0:
        page = 0
    try:
        await send_activity_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            max(0, page - 1),
            state=state,
        )
    except TelMatchError as exc:
        await message.answer(str(exc))


@router.message(AdminActivityStates.list, F.text == ADMIN_NEXT_LABEL)
async def handle_activity_next_text(
    message: Message,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    data = await state.get_data()
    page = data.get("page", 0)
    if not isinstance(page, int) or page < 0:
        page = 0
    try:
        await send_activity_screen(
            message.bot,
            message.chat.id,
            app,
            admin_telegram_id,
            page + 1,
            state=state,
        )
    except TelMatchError as exc:
        await message.answer(str(exc))


@router.callback_query(F.data.startswith("adm:activity:"))
async def handle_activity_list(
    callback: CallbackQuery,
    state: FSMContext,
    app: AppServices,
    admin_telegram_id: int,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    page = _parse_page(parts[2])
    if page is None:
        await callback.answer("Tombol tidak valid.", show_alert=True)
        return
    await _set_main(state)
    try:
        total = await app.admin_service.count_recent_activity(admin_telegram_id)
        if total <= 0:
            page = 0
            entries: list[AdminAuditView] = []
        else:
            page = min(page, (total - 1) // _PAGE_SIZE)
            entries = await app.admin_service.list_recent_activity(
                admin_telegram_id,
                limit=_PAGE_SIZE,
                offset=page * _PAGE_SIZE,
            )
    except TelMatchError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    has_next = page * _PAGE_SIZE + len(entries) < total
    await state.set_state(AdminActivityStates.list)
    await state.set_data({"page": page})
    await callback.answer()
    await replace_callback_screen(
        callback,
        _activity_text(entries, page=page, total=total),
        activity_list_keyboard(
            page=page, has_prev=page > 0, has_next=has_next
        ),
    )


@router.callback_query(F.data == "adm:activity")
async def handle_activity_without_page(
    callback: CallbackQuery, state: FSMContext
) -> None:
    await _set_main(state)
    await callback.answer()
    await replace_callback_screen(
        callback,
        "Gunakan tombol Aktivitas Admin dari menu utama.",
        admin_reply_keyboard(),
    )
