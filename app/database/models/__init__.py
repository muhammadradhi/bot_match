"""SQLAlchemy ORM models. Importing this module registers all tables."""

from app.database.models.interaction import Like, Match, Pass
from app.database.models.moderation import Block, Report
from app.database.models.profile import Profile
from app.database.models.user import User
from app.database.models.verification import EmailVerification

__all__ = [
    "Block",
    "EmailVerification",
    "Like",
    "Match",
    "Pass",
    "Profile",
    "Report",
    "User",
]
