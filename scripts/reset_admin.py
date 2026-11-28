"""Break-glass: set a new password for an administrator account from the shell.

    python -m scripts.reset_admin                  # the .env ADMIN_USERNAME
    python -m scripts.reset_admin --username other_admin

Prompts twice for the new password (never echoed, never printed, never
logged). Also: reactivates the account, clears any login lockout, clears
must_change_password, and bumps token_version so every existing session for
that account dies. Writes a `user.password_reset` audit entry (via=cli).

Refuses to touch non-admin accounts -- use the admin UI for those. If the
admin row doesn't exist yet, start the API once (it seeds it from .env).
"""
import argparse
import getpass
import sys

from sqlalchemy import func

from api import audit
from api.security import hash_password, password_policy_error
from core import database
from core.config import ADMIN_USERNAME
from models.user import User


def main(argv=None, *, prompt=getpass.getpass) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--username", default=ADMIN_USERNAME, help="admin username (default: ADMIN_USERNAME from .env)")
    args = parser.parse_args(argv)

    import models  # noqa: F401

    with database.SessionLocal() as db:
        user = db.query(User).filter(func.lower(User.username) == args.username.lower()).first()
        if user is None:
            print(f"error: no user named {args.username!r}. Start the API once to seed the .env admin.", file=sys.stderr)
            return 2
        if user.role != "admin":
            print(f"error: {user.username!r} is not an administrator (role={user.role}); use the admin UI.", file=sys.stderr)
            return 2

        password = prompt(f"New password for {user.username}: ")
        error = password_policy_error(password)
        if error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        if prompt("Repeat new password: ") != password:
            print("error: passwords do not match; nothing changed.", file=sys.stderr)
            return 1

        user.password_hash = hash_password(password)
        user.must_change_password = False
        user.is_active = True
        user.failed_login_count = 0
        user.locked_until = None
        user.token_version += 1
        audit.record(
            db,
            audit.USER_PASSWORD_RESET,
            actor_id=None,
            entity="user",
            entity_id=user.id,
            details={"username": user.username, "via": "cli"},
        )
        db.commit()
        print(f"Password for {user.username} updated. All existing sessions for this account are now invalid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
