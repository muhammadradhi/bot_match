"""FSM states for Admin Bot flows."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class AdminMenuStates(StatesGroup):
    main = State()


class AdminVerificationStates(StatesGroup):
    waiting_rejection_reason = State()


class AdminUserStates(StatesGroup):
    waiting_search = State()
