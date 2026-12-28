"""FSM states for Admin Bot flows."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class AdminMenuStates(StatesGroup):
    main = State()


class AdminVerificationStates(StatesGroup):
    list = State()
    detail = State()
    waiting_rejection_reason = State()


class AdminReportStates(StatesGroup):
    list = State()
    detail = State()
    confirm = State()


class AdminUserStates(StatesGroup):
    menu = State()
    waiting_search = State()
    results = State()
    detail = State()
    confirm = State()


class AdminActivityStates(StatesGroup):
    list = State()


class AdminFeedbackStates(StatesGroup):
    list = State()
    detail = State()


class AdminShutdownStates(StatesGroup):
    menu = State()
    confirm = State()


class AdminAnnouncementStates(StatesGroup):
    menu = State()
    waiting_content = State()
    preview = State()
    history_list = State()
    history_detail = State()
