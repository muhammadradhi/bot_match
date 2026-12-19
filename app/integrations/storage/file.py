"""Private filesystem storage with restrictive permissions."""

from __future__ import annotations

import asyncio
import os
import re
import secrets
from pathlib import Path

from app.integrations.storage.base import PrivateStorage

_KEY_PATTERN = re.compile(r"^[a-f0-9]{32}$")


class PrivateStorageError(Exception):
    """Raised when private storage cannot complete an operation."""


class PrivateFileStorage(PrivateStorage):
    def __init__(self, root_dir: str | os.PathLike[str]) -> None:
        root = Path(root_dir)
        if any(part.lower() in {"public", "static", "www", "htdocs"} for part in root.parts):
            raise ValueError(
                "Private Campus Outfit storage must not use a public directory"
            )
        self._root = root
        self._ensure_root()

    def _ensure_root(self) -> None:
        try:
            self._root.mkdir(parents=True, mode=0o700, exist_ok=True)
            os.chmod(self._root, 0o700)
        except OSError as exc:
            raise PrivateStorageError("Private storage is unavailable") from exc

    def _path_for(self, key: str) -> Path:
        if not _KEY_PATTERN.fullmatch(key):
            raise PrivateStorageError("Invalid storage key")
        return self._root / key

    @staticmethod
    def _validate_key(key: str) -> None:
        if not _KEY_PATTERN.fullmatch(key):
            raise PrivateStorageError("Invalid storage key")

    def _save_sync(self, content: bytes) -> str:
        self._ensure_root()
        key = secrets.token_hex(16)
        target = self._path_for(key)
        temp = self._root / f".{key}.tmp"
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, content)
                os.fsync(fd)
            finally:
                os.close(fd)
            os.chmod(temp, 0o600)
            os.replace(temp, target)
            os.chmod(target, 0o600)
        except OSError as exc:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            raise PrivateStorageError("Failed to store private evidence") from exc
        return key

    async def save(self, content: bytes) -> str:
        return await asyncio.to_thread(self._save_sync, content)

    def _load_sync(self, key: str) -> bytes:
        path = self._path_for(key)
        try:
            return path.read_bytes()
        except OSError as exc:
            raise PrivateStorageError("Private evidence cannot be read") from exc

    async def load(self, key: str) -> bytes:
        return await asyncio.to_thread(self._load_sync, key)

    def _delete_sync(self, key: str) -> bool:
        self._validate_key(key)
        path = self._path_for(key)
        try:
            path.unlink(missing_ok=True)
            return True
        except OSError:
            return False

    async def delete(self, key: str) -> bool:
        return await asyncio.to_thread(self._delete_sync, key)
