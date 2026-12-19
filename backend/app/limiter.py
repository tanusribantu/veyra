"""Rate limiter configuration for Veyra API."""

from flask import g
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address


def get_rate_limit_key() -> str:
    """Derive rate-limit key from authenticated user ID or client IP address."""
    if hasattr(g, "current_user") and g.current_user:
        return g.current_user.auth_user_id or g.current_user.id
    if hasattr(g, "current_user_id") and g.current_user_id:
        return g.current_user_id
    return get_remote_address()


limiter = Limiter(
    key_func=get_rate_limit_key,
    default_limits=[],
    storage_uri="memory://",
)
