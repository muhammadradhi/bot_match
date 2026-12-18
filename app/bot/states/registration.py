"""FSM states for email verification and profile creation."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class VerificationStates(StatesGroup):
    waiting_email = State()
    waiting_otp = State()


class ProfileWizardStates(StatesGroup):
    waiting_photo = State()
    waiting_gender = State()
    waiting_name = State()
    waiting_year = State()
    waiting_faculty = State()
    waiting_description = State()
    waiting_preference = State()
    preview = State()


class ProfileEditStates(StatesGroup):
    waiting_photo = State()
    waiting_name = State()
    waiting_description = State()


class ReportStates(StatesGroup):
    waiting_description = State()
