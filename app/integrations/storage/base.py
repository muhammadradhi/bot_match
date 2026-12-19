"""Private temporary storage interface for Campus Outfit evidence."""

from __future__ import annotations

from abc import ABC, abstractmethod


class PrivateStorage(ABC):
    """Stores short-lived review evidence outside any public directory."""

    @abstractmethod
    async def save(self, content: bytes) -> str:
        """Store content privately and return an opaque storage key."""
        raise NotImplementedError

    @abstractmethod
    async def load(self, key: str) -> bytes:
        """Load content by opaque key."""
        raise NotImplementedError

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """Delete content. Must be safe to call repeatedly."""
        raise NotImplementedError
