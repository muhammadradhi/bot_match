"""Interactive Argon2id hash generator for ADMIN_BOT_PASSWORD_HASH."""

from __future__ import annotations

import getpass
import sys

from argon2 import PasswordHasher


def _read_password() -> str:
    password = getpass.getpass("Admin Bot password: ")
    if len(password) < 12:
        print("Password minimal 12 karakter.", file=sys.stderr)
        raise SystemExit(1)
    confirmation = getpass.getpass("Ulangi password: ")
    if password != confirmation:
        print("Password tidak sama.", file=sys.stderr)
        raise SystemExit(1)
    return password


def main() -> None:
    password = _read_password()
    password_hash = PasswordHasher().hash(password)
    print(password_hash)


if __name__ == "__main__":
    main()
