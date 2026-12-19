"""SQLAlchemy ORM models. Importing this module registers all tables."""

from app.database.models.administration import AdminAuditLog
from app.database.models.discovery import DiscoveryFilter
from app.database.models.interaction import Like, Match, Pass
from app.database.models.moderation import Block, Report
from app.database.models.profile import Profile
from app.database.models.user import User
from app.database.models.verification import CampusOutfitVerification

__all__ = [
    "AdminAuditLog",
    "Block",
    "CampusOutfitVerification",
    "DiscoveryFilter",
    "Like",
    "Match",
    "Pass",
    "Profile",
    "Report",
    "User",
]
