"""Private storage factory."""

from __future__ import annotations

from app.core.config import Settings
from app.integrations.storage.base import PrivateStorage
from app.integrations.storage.file import PrivateFileStorage


def build_private_storage(settings: Settings) -> PrivateStorage:
    return PrivateFileStorage(settings.campus_outfit_private_dir)
