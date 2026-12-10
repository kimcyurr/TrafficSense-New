"""Password hashing and role-checking helpers for TrafficSense."""
import hashlib
import hmac
import secrets

from fastapi import HTTPException, Request

from database import users_collection

_ITERATIONS = 200_000
_PREFIX = "pbkdf2"


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), _ITERATIONS
    ).hex()
    return f"{_PREFIX}${_ITERATIONS}${salt}${digest}"


def is_hashed(stored) -> bool:
    return isinstance(stored, str) and stored.startswith(_PREFIX + "$")


def verify_password(password: str, stored) -> bool:
    if not is_hashed(stored):
        return False
    try:
        _, iterations, salt, digest = stored.split("$")
        test = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
        ).hex()
    except ValueError:
        return False
    return hmac.compare_digest(test, digest)


def login_required(request: Request) -> dict:
    """FastAPI dependency: user must be logged in and not disabled.

    The role is read fresh from the database, so changing a user's role
    or disabling them takes effect immediately, not at their next login.
    """
    session_user = request.session.get("user")
    if not session_user:
        raise HTTPException(status_code=401, detail="Not logged in")

    db_user = users_collection.find_one({"username": session_user["username"]})
    if not db_user or db_user.get("disabled"):
        request.session.clear()
        raise HTTPException(status_code=401, detail="Account unavailable")

    return {
        "username": db_user["username"],
        "role": db_user.get("role", "enforcer"),
        "name": db_user.get("name", db_user["username"]),
    }


def admin_required(request: Request) -> dict:
    """FastAPI dependency: user must be an admin (403 otherwise)."""
    user = login_required(request)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user