from __future__ import annotations

import ast
from pathlib import Path

import pytest
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

from app.bot.keyboards.discovery import (
    chat_open_keyboard,
    match_notification_keyboard,
)


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _inline_calls(tree: ast.AST, relative: str) -> set[tuple[str, str, str]]:
    found: set[tuple[str, str, str]] = set()

    def visit(current: ast.AST, function_name: str = "") -> None:
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function_name = current.name
        if isinstance(current, ast.Call):
            name = _call_name(current.func)
            if name in {"InlineKeyboardMarkup", "InlineKeyboardButton"}:
                found.add((relative, function_name, name))
        for child in ast.iter_child_nodes(current):
            visit(child, function_name)

    visit(tree)
    return found


def test_only_two_authorized_inline_keyboard_builders_exist() -> None:
    app_root = Path(__file__).resolve().parents[2] / "app"
    found: set[tuple[str, str, str]] = set()
    for path in app_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        relative = path.relative_to(app_root).as_posix()
        found.update(_inline_calls(tree, relative))

    assert found == {
        (
            "bot/keyboards/discovery.py",
            "match_notification_keyboard",
            "InlineKeyboardMarkup",
        ),
        (
            "bot/keyboards/discovery.py",
            "match_notification_keyboard",
            "InlineKeyboardButton",
        ),
        (
            "bot/keyboards/discovery.py",
            "chat_open_keyboard",
            "InlineKeyboardMarkup",
        ),
        (
            "bot/keyboards/discovery.py",
            "chat_open_keyboard",
            "InlineKeyboardButton",
        ),
    }


def test_match_notification_inline_is_url_only() -> None:
    markup = match_notification_keyboard(
        10, chat_url="https://t.me/bob_user", other_username="bob_user"
    )
    assert isinstance(markup, InlineKeyboardMarkup)
    assert len(markup.inline_keyboard) == 1
    assert len(markup.inline_keyboard[0]) == 1
    button = markup.inline_keyboard[0][0]
    assert button.text == "Buka chat dengan @bob_user"
    assert button.url == "https://t.me/bob_user"
    assert button.callback_data is None
    assert match_notification_keyboard(10) is None


def test_chat_open_inline_has_url_and_decline_callback_only() -> None:
    markup = chat_open_keyboard(
        42, chat_url="https://t.me/bob_user", other_username="bob_user"
    )
    assert isinstance(markup, InlineKeyboardMarkup)
    assert len(markup.inline_keyboard) == 2
    accept = markup.inline_keyboard[0][0]
    decline = markup.inline_keyboard[1][0]
    assert accept.text == "Buka chat dengan @bob_user"
    assert accept.url == "https://t.me/bob_user"
    assert accept.callback_data is None
    assert decline.text == "Bukan chat dengan @bob_user"
    assert decline.url is None
    assert decline.callback_data == "match:chat_decline:42"

    fallback = chat_open_keyboard(
        7, chat_url="https://t.me/partner", other_username=None
    )
    assert fallback.inline_keyboard[0][0].text == "Buka chat dengan pasangan"
    assert fallback.inline_keyboard[1][0].text == "Bukan chat dengan pasangan ini"
    assert fallback.inline_keyboard[1][0].callback_data == "match:chat_decline:7"


@pytest.mark.parametrize(
    "builder_name",
    [
        "main_menu_keyboard",
        "start_keyboard",
        "like_profile_nav_keyboard",
        "username_required_keyboard",
    ],
)
def test_primary_public_keyboards_are_reply_keyboards(builder_name: str) -> None:
    from app.bot.keyboards import common

    keyboard = getattr(common, builder_name)()
    assert isinstance(keyboard, ReplyKeyboardMarkup)
