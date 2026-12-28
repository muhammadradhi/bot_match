"""SQLAlchemy ORM models. Importing this module registers all tables."""

from app.database.models.administration import AdminAuditLog
from app.database.models.announcement import (
    GeneralAnnouncement,
    GeneralAnnouncementDelivery,
)
from app.database.models.broadcast import BroadcastDeliveryStatus, ShutdownAnnouncement
from app.database.models.discovery import DiscoveryFilter
from app.database.models.feedback import UserFeedback
from app.database.models.interaction import Like, Match, Pass
from app.database.models.moderation import Block, Report
from app.database.models.profile import Profile
from app.database.models.user import User
from app.database.models.verification import CampusOutfitVerification

__all__ = [
    "AdminAuditLog",
    "Block",
    "BroadcastDeliveryStatus",
    "CampusOutfitVerification",
    "DiscoveryFilter",
    "GeneralAnnouncement",
    "GeneralAnnouncementDelivery",
    "Like",
    "Match",
    "Pass",
    "Profile",
    "Report",
    "ShutdownAnnouncement",
    "User",
    "UserFeedback",
]
