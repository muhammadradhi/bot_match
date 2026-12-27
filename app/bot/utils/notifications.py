"""Telegram delivery helpers, including match notifications."""

from __future__ import annotations

from html import escape
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup, Message, ReplyKeyboardMarkup

from app.bot.keyboards.discovery import (
    incoming_like_prompt_keyboard,
    match_notification_keyboard,
    match_notification_reply_keyboard,
)
from app.bot.utils.formatting import match_caption
from app.core.logging import get_logger
from app.modules.matching.service import MatchingService
from app.modules.profiles.schemas import ProfileInfo

logger = get_logger(__name__)


async def safe_delete_message(message: Message) -> None:
    try:
        await message.delete()
    except TelegramAPIError:
        logger.debug("message_delete_failed", extra={"message_id": message.message_id})


async def send_profile_photo(
    bot: Bot,
    chat_id: int,
    profile: ProfileInfo | Any,
    *,
    caption: str,
    reply_markup: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
) -> Message | None:
    """Send a profile photo; fall back to text when Telegram rejects the file."""
    try:
        return await bot.send_photo(
            chat_id=chat_id,
            photo=profile.photo_file_id,
            caption=caption,
            reply_markup=reply_markup,
        )
    except TelegramAPIError as exc:
        logger.warning(
            "profile_photo_send_failed",
            extra={"chat_id": chat_id, "error": type(exc).__name__},
        )
    try:
        return await bot.send_message(
            chat_id=chat_id,
            text=caption,
            reply_markup=reply_markup,
        )
    except TelegramAPIError:
        logger.error("profile_message_send_failed", extra={"chat_id": chat_id})
        return None


async def send_user_notification(
    bot: Bot,
    chat_id: int,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
) -> bool:
    """Deliver a user-facing notification without failing committed actions."""
    try:
        await bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)
    except Exception as exc:  # noqa: BLE001 - delivery failure must stay isolated
        logger.warning(
            "user_notification_failed",
            extra={"chat_id": chat_id, "error_type": type(exc).__name__},
        )
        return False
    return True


async def notify_incoming_like(bot: Bot, chat_id: int, like_id: int) -> bool:
    """Notify the receiver without revealing the sender's identity."""
    return await send_user_notification(
        bot,
        chat_id,
        "Ada yang Like kamu nih! 💗\n\nMau lihat siapa orangnya?",
        reply_markup=incoming_like_prompt_keyboard(like_id),
    )


async def notify_match(bot: Bot, matching_service: MatchingService, match_id: int) -> None:
    """Notify both matched users. Failures never affect stored match state."""
    try:
        data = await matching_service.get_notification_data(match_id)
    except Exception:  # noqa: BLE001 - notification must not break the handler flow
        logger.exception("match_notification_lookup_failed", extra={"match_id": match_id})
        return
    if data is None:
        logger.warning("match_notification_missing", extra={"match_id": match_id})
        return

    deliveries = [
        (
            data.user_one_telegram_id,
            data.user_two_profile,
            data.user_two_username,
            data.note_for_user_one,
        ),
        (
            data.user_two_telegram_id,
            data.user_one_profile,
            data.user_one_username,
            data.note_for_user_two,
        ),
    ]
    for chat_id, other_profile, other_username, incoming_note in deliveries:
        lines: list[str] = []
        chat_url: str | None = None
        if other_username:
            username = escape(other_username, quote=False)
            chat_url = f"https://t.me/{other_username}"
            lines.append(
                f"Username Telegram: @{username}\n"
                "Match sudah aktif, jadi kamu bisa membuka chat lewat tombol di bawah."
            )
        else:
            lines.append(
                "Pasangan belum memiliki username Telegram. Kamu tetap bisa melihat "
                "profil dan detail match."
            )
        if incoming_note:
            lines.append(f"💌 Pesan untukmu: {escape(incoming_note, quote=False)}")
        caption = match_caption(
            other_profile,
            heading="<b>It's a Match!</b>\nKamu dan profil ini saling menyukai.",
            contact_note="\n".join(lines),
        )
        try:
            sent = await send_profile_photo(
                bot,
                chat_id,
                other_profile,
                caption=caption,
                reply_markup=match_notification_keyboard(
                    data.match_id,
                    chat_url=chat_url,
                    other_username=other_username,
                ),
            )
        except Exception:  # noqa: BLE001 - notification failure must be isolated
            logger.exception(
                "match_notification_failed",
                extra={"match_id": match_id, "chat_id": chat_id},
            )
        else:
            if sent is None:
                logger.error(
                    "match_notification_failed",
                    extra={"match_id": match_id, "chat_id": chat_id},
                )
            else:
                logger.info(
                    "match_notification_sent",
                    extra={"match_id": match_id, "chat_id": chat_id},
                )
                try:
                    await bot.send_message(
                        chat_id=chat_id,
                        text="Pilih Lihat Match untuk membuka detail match atau "
                        "Cari Profil untuk lanjut melihat profil lain.",
                        reply_markup=match_notification_reply_keyboard(),
                    )
                except Exception:  # noqa: BLE001 - notification failure isolated
                    logger.exception(
                        "match_notification_keyboard_failed",
                        extra={"match_id": match_id, "chat_id": chat_id},
                    )
