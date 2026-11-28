"""Append-only audit trail helper (table: audit_log).

record() only adds the row to the session -- it does NOT commit, so the audit
entry lands in the same transaction as the change it describes (both or
neither). Callers commit.

Never put passwords, hashes, tokens or exam content in `details`: the admin
audit-log page displays it verbatim.
"""
import ipaddress
from typing import Any, Optional

from fastapi import Request
from sqlalchemy.orm import Session

from models.audit_log import AuditLog

# Action names (kept in one place so the frontend filter list and tests agree).
AUTH_LOGIN = "auth.login"
AUTH_LOGIN_FAILED = "auth.login_failed"
AUTH_LOCKED = "auth.locked"
AUTH_LOGOUT = "auth.logout"
AUTH_PASSWORD_CHANGED = "auth.password_changed"
USER_CREATED = "user.created"
USER_UPDATED = "user.updated"
USER_DEACTIVATED = "user.deactivated"
USER_REACTIVATED = "user.reactivated"
USER_PASSWORD_RESET = "user.password_reset"
PROGRAM_CREATED = "program.created"
PROGRAM_UPDATED = "program.updated"
PROGRAM_DEACTIVATED = "program.deactivated"
PROGRAM_REACTIVATED = "program.reactivated"
ASSESSMENT_REASSIGNED = "assessment.reassigned"
SUBMISSION_SUBMITTED = "submission.submitted"
SUBMISSION_WITHDRAWN = "submission.withdrawn"
REVIEW_CLAIMED = "review.claimed"
REVIEW_RELEASED = "review.released"
REVIEW_APPROVED = "review.approved"
REVIEW_DENIED = "review.denied"
PRINT_CLAIMED = "print.claimed"
PRINT_RELEASED = "print.released"
PRINT_TEST_PAPER_DOWNLOADED = "print.test_paper_downloaded"
PRINT_PRINTED = "print.printed"
SETTINGS_BRANDING_UPDATED = "settings.branding_updated"
SETTINGS_LOGO_UPLOADED = "settings.logo_uploaded"
SETTINGS_LOGO_REMOVED = "settings.logo_removed"

ALL_ACTIONS = (
    AUTH_LOGIN, AUTH_LOGIN_FAILED, AUTH_LOCKED, AUTH_LOGOUT, AUTH_PASSWORD_CHANGED,
    USER_CREATED, USER_UPDATED, USER_DEACTIVATED, USER_REACTIVATED, USER_PASSWORD_RESET,
    PROGRAM_CREATED, PROGRAM_UPDATED, PROGRAM_DEACTIVATED, PROGRAM_REACTIVATED,
    ASSESSMENT_REASSIGNED, SUBMISSION_SUBMITTED, SUBMISSION_WITHDRAWN,
    REVIEW_CLAIMED, REVIEW_RELEASED, REVIEW_APPROVED, REVIEW_DENIED,
    PRINT_CLAIMED, PRINT_RELEASED, PRINT_TEST_PAPER_DOWNLOADED, PRINT_PRINTED,
    SETTINGS_BRANDING_UPDATED, SETTINGS_LOGO_UPLOADED, SETTINGS_LOGO_REMOVED,
)


def client_ip(request: Optional[Request]) -> Optional[str]:
    """The caller's IP if it parses as one (TestClient reports 'testclient')."""
    if request is None or request.client is None:
        return None
    try:
        return str(ipaddress.ip_address(request.client.host))
    except ValueError:
        return None


def record(
    db: Session,
    action: str,
    *,
    actor_id: Optional[int] = None,
    entity: Optional[str] = None,
    entity_id: Optional[int] = None,
    details: Optional[dict[str, Any]] = None,
    request: Optional[Request] = None,
) -> None:
    db.add(
        AuditLog(
            user_id=actor_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            details=details or {},
            ip_address=client_ip(request),
        )
    )
