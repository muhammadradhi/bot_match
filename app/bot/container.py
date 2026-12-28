"""Application service container wired for the bot."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.database import Database
from app.integrations.storage.base import PrivateStorage
from app.integrations.storage.factory import build_private_storage
from app.modules.administration.service import AdministrationService
from app.modules.announcements.service import GeneralAnnouncementService
from app.modules.authentication.service import AuthenticationService
from app.modules.broadcast.service import BroadcastService
from app.modules.discovery.service import DiscoveryService
from app.modules.feedback.service import FeedbackService
from app.modules.likes.service import LikesService
from app.modules.matching.service import MatchingService
from app.modules.moderation.service import ModerationService
from app.modules.profiles.service import ProfileService
from app.modules.verification.service import VerificationService


@dataclass
class AppServices:
    settings: Settings
    database: Database
    storage: PrivateStorage
    auth_service: AuthenticationService
    verification_service: VerificationService
    profile_service: ProfileService
    discovery_service: DiscoveryService
    likes_service: LikesService
    matching_service: MatchingService
    moderation_service: ModerationService
    admin_service: AdministrationService
    broadcast_service: BroadcastService
    general_announcement_service: GeneralAnnouncementService
    feedback_service: FeedbackService


def build_services(
    settings: Settings,
    database: Database | None = None,
    storage: PrivateStorage | None = None,
) -> AppServices:
    db = database or Database(settings.database_url)
    session_factory = db.session_factory
    private_storage = storage or build_private_storage(settings)
    verification_service = VerificationService(session_factory, settings, private_storage)
    return AppServices(
        settings=settings,
        database=db,
        storage=private_storage,
        auth_service=AuthenticationService(session_factory, private_storage),
        verification_service=verification_service,
        profile_service=ProfileService(session_factory, settings),
        discovery_service=DiscoveryService(session_factory, settings),
        likes_service=LikesService(session_factory, settings),
        matching_service=MatchingService(session_factory),
        moderation_service=ModerationService(session_factory, settings),
        admin_service=AdministrationService(session_factory, settings, verification_service),
        broadcast_service=BroadcastService(session_factory),
        general_announcement_service=GeneralAnnouncementService(session_factory, settings),
        feedback_service=FeedbackService(session_factory, settings),
    )
