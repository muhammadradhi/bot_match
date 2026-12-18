"""Application service container wired for the bot."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.database import Database
from app.integrations.email.base import EmailSender
from app.integrations.email.factory import build_email_sender
from app.modules.administration.service import AdministrationService
from app.modules.authentication.service import AuthenticationService
from app.modules.discovery.service import DiscoveryService
from app.modules.likes.service import LikesService
from app.modules.matching.service import MatchingService
from app.modules.moderation.service import ModerationService
from app.modules.profiles.service import ProfileService


@dataclass
class AppServices:
    settings: Settings
    database: Database
    email_sender: EmailSender
    auth_service: AuthenticationService
    profile_service: ProfileService
    discovery_service: DiscoveryService
    likes_service: LikesService
    matching_service: MatchingService
    moderation_service: ModerationService
    admin_service: AdministrationService


def build_services(
    settings: Settings,
    database: Database | None = None,
    email_sender: EmailSender | None = None,
) -> AppServices:
    db = database or Database(settings.database_url)
    sender = email_sender or build_email_sender(settings)
    session_factory = db.session_factory
    return AppServices(
        settings=settings,
        database=db,
        email_sender=sender,
        auth_service=AuthenticationService(session_factory, settings, sender),
        profile_service=ProfileService(session_factory, settings),
        discovery_service=DiscoveryService(session_factory),
        likes_service=LikesService(session_factory, settings),
        matching_service=MatchingService(session_factory),
        moderation_service=ModerationService(session_factory, settings),
        admin_service=AdministrationService(session_factory, settings),
    )
