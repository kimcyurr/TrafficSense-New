import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from database import violations_collection
from security import verify_password

users = violations_collection.database["users"]

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
router = APIRouter()
bearer = HTTPBearer()


class LoginBody(BaseModel):
    username: str
    password: str


# def verify_password(plain: str, stored: str) -> bool:
#     try:
#         if stored.startswith(("$2a$", "$2b$", "$2y$")):          # bcrypt
#             import bcrypt
#             return bcrypt.checkpw(plain.encode(), stored.encode())
#         if stored.startswith(("pbkdf2:", "scrypt:")):             # werkzeug
#             from werkzeug.security import check_password_hash # type: ignore
#             return check_password_hash(stored, plain)
#         if stored.startswith("$"):                                # passlib / argon2
#             from passlib.context import CryptContext # type: ignore
#             ctx = CryptContext(schemes=["pbkdf2_sha256", "argon2", "bcrypt", "scrypt"])
#             return ctx.verify(plain, stored)
#     except Exception as e:
#         print("verify error:", repr(e))
#     return False

@router.post("/auth/login")
def login(body: LoginBody):
    user = users.find_one({"username": body.username})
    stored = (user or {}).get("password", "")

    if not user or not verify_password(body.password, stored):
        # Prints only the non-secret scheme prefix, in your server console
        print("login failed for", body.username, "| hash prefix:", stored[:12])
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if user.get("email_verified", True) is False:
        raise HTTPException(
        status_code=403,
        detail="Please confirm your email before logging in."
    )
    if user.get("disabled"):
        raise HTTPException(status_code=403, detail="Account disabled")

    payload = {
        "sub": user["username"],
        "role": user.get("role", "enforcer"),
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return {"access_token": token, "role": payload["role"]}


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        return jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def serialize(d: dict, base: str) -> dict:
    # Adjust the right-hand field names to match your Mongo documents
    img = d.get("image_path") or d.get("screenshot") or d.get("image")
    ts = d.get("timestamp")
    return {
        "_id": str(d["_id"]),
        "violation_type": d.get("violation_type") or d.get("type", "unknown"),
        "camera": d.get("camera", "CAMERA-01"),
        "review_status": d.get("review_status", "pending"),
        "reviewed_by": d.get("reviewed_by"),
        "plate_number": d.get("plate_text"),
        "timestamp": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
        "image_url": f"{base}/captured_violations/{os.path.basename(img)}" if img else None,
    }


@router.get("/violations")
def list_violations(request: Request, limit: int = 100, user=Depends(current_user)):
    base = str(request.base_url).rstrip("/")
    docs = violations_collection.find().sort("timestamp", -1).limit(limit)
    return [serialize(d, base) for d in docs]