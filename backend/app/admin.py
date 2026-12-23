"""
Tasks for the person who runs the server:

    python -m app.admin backup                    saves a copy of the database
    python -m app.admin reset-password EMAIL      gives someone who forgot it a new password
"""

import os
import secrets
import sqlite3
import sys
import time
from contextlib import closing

from app.auth.security import hash_password
from app.config import settings
from app.db.repository import UserRepository

KEEP_BACKUPS = 7


def backup() -> str:
    """Copies the database while it is in use. Only the newest copies are kept."""
    folder = os.path.join(os.path.dirname(os.path.abspath(settings.db_path)), "backups")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime("socracode-%Y%m%d-%H%M%S.db"))
    # Read-only: a wrong path gives an error here instead of an empty copy.
    source = f"file:{os.path.abspath(settings.db_path).replace(os.sep, '/')}?mode=ro"
    with closing(sqlite3.connect(source, uri=True)) as live, closing(sqlite3.connect(path)) as copy:
        live.backup(copy)
    copies = sorted(name for name in os.listdir(folder) if name.startswith("socracode-") and name.endswith(".db"))
    for old in copies[:-KEEP_BACKUPS]:
        os.remove(os.path.join(folder, old))
    return path


def reset_password(email: str) -> str:
    password = secrets.token_urlsafe(9)
    if not UserRepository().set_password_hash(email, hash_password(password)):
        raise SystemExit("No account has this email address.")
    return password


def main() -> None:
    if sys.argv[1:] == ["backup"]:
        print(f"Saved {backup()}")
    elif len(sys.argv) == 3 and sys.argv[1] == "reset-password":
        print(f"New password: {reset_password(sys.argv[2])}\nGive it to this person only, after you have checked who is asking.")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
