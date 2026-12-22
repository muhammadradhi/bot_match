"""FSM states for Campus Outfit verification, profile management, filters, and reports."""

from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class CampusOutfitVerificationStates(StatesGroup):
    waiting_consent = State()
    waiting_photo = State()


VerificationStates = CampusOutfitVerificationStates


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
    waiting_gender = State()
    waiting_name = State()
    waiting_year = State()
    waiting_faculty = State()
    waiting_description = State()
    waiting_preference = State()


class DiscoveryFilterStates(StatesGroup):
    waiting_faculty = State()
    waiting_year = State()
    waiting_gender = State()
    waiting_preference = State()


class ReportStates(StatesGroup):
    waiting_category = State()
    waiting_description = State()


class LoveNoteStates(StatesGroup):
    waiting_note = State()
    confirm = State()


class MenuStates(StatesGroup):
    main = State()
    filters = State()
    matches = State()
    blocks = State()
