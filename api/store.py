"""
In-memory per-session store, keyed by JWT session id (the "sid" claim).

Replaces Streamlit's st.session_state as the storage backend passed into
QuestionAPIService and used for outcomes/Bloom/TOS/TQS working state. Same
durability characteristics as st.session_state today (in-process memory,
lost on restart) -- not a regression, just not yet backed by a real database.
"""
from typing import Dict, Set

_SESSION_STORES: Dict[str, dict] = {}
_REVOKED_SESSIONS: Set[str] = set()


def get_store(session_id: str) -> dict:
    """Return (creating if needed) the private store dict for this session."""
    return _SESSION_STORES.setdefault(session_id, {})


def revoke_session(session_id: str) -> None:
    """Called on logout: invalidates the session id and drops its data."""
    _REVOKED_SESSIONS.add(session_id)
    _SESSION_STORES.pop(session_id, None)


def is_revoked(session_id: str) -> bool:
    return session_id in _REVOKED_SESSIONS
