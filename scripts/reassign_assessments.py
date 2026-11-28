"""Move every assessment owned by one user to another (author) user.

Phase A use: the pre-roles assessments belong to the bootstrap admin (id=1),
but admins may not own assessments. Create a program + faculty account in the
admin UI first, then:

    python -m scripts.reassign_assessments --from-user 1 --to-user jdelacruz --dry-run
    python -m scripts.reassign_assessments --from-user 1 --to-user jdelacruz

--from-user / --to-user accept a numeric id or a username (case-insensitive).
The target must be an active faculty or program_head. Child rows (outcomes,
TOS slots, questions, ...) hang off assessment_id, so they move with it.
One audit entry per assessment, all in the same transaction as the update.
"""
import argparse
import sys

from sqlalchemy import func

from api import audit
from core import database
from models.assessment import Assessment
from models.user import AUTHOR_ROLES, User


def _find_user(db, ref: str) -> User | None:
    if ref.isdigit():
        return db.get(User, int(ref))
    return db.query(User).filter(func.lower(User.username) == ref.lower()).first()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from-user", required=True, help="source user id or username")
    parser.add_argument("--to-user", required=True, help="target user id or username (active faculty/program_head)")
    parser.add_argument("--dry-run", action="store_true", help="show what would move; change nothing")
    parser.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    args = parser.parse_args(argv)

    import models  # noqa: F401

    with database.SessionLocal() as db:
        src = _find_user(db, args.from_user)
        dst = _find_user(db, args.to_user)
        if src is None:
            print(f"error: source user {args.from_user!r} not found", file=sys.stderr)
            return 2
        if dst is None:
            print(f"error: target user {args.to_user!r} not found", file=sys.stderr)
            return 2
        if src.id == dst.id:
            print("error: source and target are the same user", file=sys.stderr)
            return 2
        if dst.role not in AUTHOR_ROLES or not dst.is_active:
            print(
                f"error: target {dst.username!r} must be an ACTIVE faculty or program_head "
                f"(is role={dst.role}, active={dst.is_active})",
                file=sys.stderr,
            )
            return 2

        rows = db.query(Assessment).filter(Assessment.user_id == src.id).order_by(Assessment.id).all()
        print(f"From: #{src.id} {src.username} ({src.role})")
        print(f"To:   #{dst.id} {dst.username} ({dst.role}, program {dst.program.code if dst.program else '-'})")
        print(f"Assessments to move: {len(rows)}")
        for a in rows:
            print(f"  #{a.id}  {a.course_code or '(no code)'}  {a.exam_term}  status={a.status}")
        if not rows:
            return 0
        if args.dry_run:
            print("Dry run: nothing changed.")
            return 0
        if not args.yes and input("Proceed? [y/N] ").strip().lower() != "y":
            print("Aborted: nothing changed.")
            return 1

        for a in rows:
            a.user_id = dst.id
            audit.record(
                db,
                audit.ASSESSMENT_REASSIGNED,
                actor_id=None,  # CLI: no authenticated actor
                entity="assessment",
                entity_id=a.id,
                details={"from_user_id": src.id, "to_user_id": dst.id, "via": "cli"},
            )
        db.commit()
        print(f"Moved {len(rows)} assessment(s) to {dst.username}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
