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
    pick = State()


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


class FeedbackStates(StatesGroup):
    waiting_category = State()
    waiting_message = State()


class LoveNoteStates(StatesGroup):
    waiting_note = State()
    confirm = State()


class MenuStates(StatesGroup):
    main = State()
    discover = State()
    likes = State()
    like_profile = State()
    profile = State()
    profile_edit = State()
    settings = State()
    delete_confirm = State()
    filters = State()
    matches = State()
    match_detail = State()
    match_unmatch_confirm = State()
    match_block_confirm = State()
    blocks = State()
    block_detail = State()
    unblock_confirm = State()
