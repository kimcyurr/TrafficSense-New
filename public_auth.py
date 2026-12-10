"""
public_auth.py: auth for the public TrafficSense website.

  POST /api/auth/register/driver   driver self-registration (the role is set HERE, never by the browser)
  POST /api/auth/login             JSON login (username or email), sets the same session cookie as /login
  GET  /api/drivers                admin only: registered drivers + counts, for the Users page
  GET  /driver                     placeholder driver home (replace with the real driver portal)

Admins cannot create driver accounts; drivers only exist through public registration.

Email verification reuses the /verify-email routes already in main.py (same token fields).
"""
import hashlib
import html
import os
import re
import secrets
import smtplib
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from database import users_collection, log_action
from security import hash_password, verify_password

router = APIRouter()

USER_RE   = re.compile(r"[A-Za-z0-9_.-]{3,32}")
EMAIL_RE  = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
MOBILE_RE = re.compile(r"\+639\d{9}")


# ── tiny in-memory rate limiter (per process; use Redis if you run several workers) ──
class _Limiter:
    def __init__(self, limit, window):
        self.limit, self.window, self.hits = limit, window, defaultdict(deque)

    def blocked(self, key):
        q, cutoff = self.hits[key], time.time() - self.window
        while q and q[0] < cutoff:
            q.popleft()
        return len(q) >= self.limit

    def hit(self, key):
        self.hits[key].append(time.time())

    def clear(self, key):
        self.hits.pop(key, None)


login_limiter    = _Limiter(5, 600)    # 5 failed logins / 10 min per IP + identifier
register_limiter = _Limiter(5, 3600)   # 5 registrations / hour per IP
_DUMMY_HASH = hash_password(secrets.token_hex(8))   # equalises timing for unknown users


def _err(status, detail):
    return JSONResponse({"detail": detail}, status_code=status)


def _ip(request: Request):
    return request.client.host if request.client else "unknown"


# ── email ──
def _send_verification_email(email, first_name, raw_token, request_base_url, account_type):
    smtp_username = os.getenv("SMTP_USERNAME", "").strip()
    smtp_password = os.getenv("SMTP_APP_PASSWORD", "").replace(" ", "").strip()
    from_email = os.getenv("SMTP_FROM_EMAIL", smtp_username).strip()
    if not smtp_username or not smtp_password or not from_email:
        raise RuntimeError("SMTP_USERNAME, SMTP_APP_PASSWORD, and SMTP_FROM_EMAIL are required")

    base = os.getenv("APP_BASE_URL", request_base_url).rstrip("/")
    url = f"{base}/verify-email?token={raw_token}"
    after = "After you confirm, you can log in."
    msg = EmailMessage()
    msg["Subject"] = "Confirm your TrafficSense account email"
    msg["From"], msg["To"] = from_email, email
    msg.set_content(
        f"Hello {first_name},\n\n"
        "Someone registered a TrafficSense account with this email address. "
        "Confirm that it is yours by opening the link below:\n\n"
        f"{url}\n\n"
        f"This link expires in 24 hours and can be used once. {after}\n"
        "If you did not register, you can ignore this message.\n\nTrafficSense"
    )
    with smtplib.SMTP(os.getenv("SMTP_HOST", "smtp.gmail.com"), int(os.getenv("SMTP_PORT", "587")), timeout=20) as s:
        s.ehlo(); s.starttls(); s.ehlo()
        s.login(smtp_username, smtp_password)
        s.send_message(msg)


# ── registration ──
class RegisterIn(BaseModel):
    first_name: str
    last_name: str
    email: str
    username: str
    password: str
    mobile: str


def _register(request: Request, data: RegisterIn, account_type: str):
    ip = _ip(request)
    if register_limiter.blocked(ip):
        return _err(429, "too_many_attempts")
    register_limiter.hit(ip)

    first, last = data.first_name.strip(), data.last_name.strip()
    email, username = data.email.strip().lower(), data.username.strip()

    if not (1 <= len(first) <= 60 and 1 <= len(last) <= 60):
        return _err(400, "Enter your first and last name.")
    if not USER_RE.fullmatch(username):
        return _err(400, "Username must be 3-32 characters: letters, numbers, dot, underscore or hyphen.")
    if not EMAIL_RE.fullmatch(email) or len(email) > 254:
        return _err(400, "Enter a valid email address.")
    if not (8 <= len(data.password) <= 128):
        return _err(400, "Password must be 8 to 128 characters.")

    mobile = data.mobile.strip()
    if not MOBILE_RE.fullmatch(mobile):
        return _err(400, "Enter a valid Philippine mobile number.")

    if users_collection.find_one({"username": username}):
        return _err(409, "username_taken")
    if users_collection.find_one({"email": email}):
        return _err(409, "email_taken")
    if users_collection.find_one({"mobile": mobile}):
        return _err(409, "mobile_taken")

    now = datetime.now(timezone.utc)
    raw_token = secrets.token_urlsafe(32)
    doc = {
        "username": username,
        "password": hash_password(data.password),
        "role": account_type,                                   # decided by the endpoint
        "name": f"{first} {last}",
        "first_name": first, "last_name": last,
        "email": email,
        "disabled": False,
        "email_verified": False,
        "email_verification_token_hash": hashlib.sha256(raw_token.encode()).hexdigest(),
        "email_verification_expires_at": now + timedelta(hours=24),
        "verification_email_sent_at": now,
        "verification_email_sends": 1,
        "approval_status": "approved",     # drivers only need to verify their email
        "registered_via": "public_website",
        "last_login": None,
        "created_at": now,
        "created_by": "self_registration",
        "mobile": mobile,
        "plates": [],
    }

    try:   # send first, so a failed email never leaves a half-made account behind
        _send_verification_email(email, first, raw_token, str(request.base_url).rstrip("/"), account_type)
    except Exception as exc:
        print(f"[public register] email failed for {username}: {type(exc).__name__}: {exc}")
        return _err(503, "We could not send the verification email. Please try again later.")

    users_collection.insert_one(doc)
    log_action(username, "self_register", account_type)
    return JSONResponse({"success": True, "message": "Account created. Check your email to verify it."}, status_code=201)


@router.post("/api/auth/register/driver")
def register_driver(request: Request, data: RegisterIn):
    return _register(request, data, "driver")


# ── login ──
class LoginIn(BaseModel):
    identifier: str
    password: str


@router.post("/api/auth/login")
def api_login(request: Request, data: LoginIn):
    ident = data.identifier.strip()
    key = f"{_ip(request)}|{ident.lower()}"
    if login_limiter.blocked(key):
        return _err(429, "too_many_attempts")

    user = None
    if ident:
        user = users_collection.find_one({"$or": [{"username": ident}, {"email": ident.lower()}]})
    stored = (user or {}).get("password") or _DUMMY_HASH
    ok = verify_password(data.password, stored) and user is not None
    if not ok:
        login_limiter.hit(key)
        log_action(ident or "unknown", "login_failed")
        return _err(401, "invalid_credentials")

    # password is correct: now it is safe to explain why the account cannot log in
    if user.get("disabled"):
        return _err(403, "account_disabled")
    if user.get("email_verified", True) is False:
        return _err(403, "email_not_verified")
    status = user.get("approval_status", "approved")
    if status == "pending":
        return _err(403, "pending_approval")
    if status != "approved":
        return _err(403, "account_disabled")

    login_limiter.clear(key)
    users_collection.update_one({"_id": user["_id"]}, {"$set": {"last_login": datetime.now(timezone.utc)}})
    role = user.get("role", "enforcer")
    request.session.clear()
    request.session["user"] = {"username": user["username"], "role": role, "name": user.get("name", user["username"])}
    log_action(user["username"], "login")
    return {"success": True, "role": role, "redirect": "/driver" if role == "driver" else "/dashboard"}


# ── admin helper ──
def _admin(request: Request):
    s = request.session.get("user")
    if not s:
        return None
    u = users_collection.find_one({"username": s.get("username")})
    return u if u and u.get("role") == "admin" and not u.get("disabled") else None


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else None


@router.get("/api/drivers")
def list_drivers(request: Request):
    if not _admin(request):
        return _err(403, "Unauthorized")
    fields = {"_id": 0, "username": 1, "name": 1, "email": 1, "mobile": 1, "created_at": 1,
              "email_verified": 1, "disabled": 1, "last_login": 1}
    rows = []
    for d in users_collection.find({"role": "driver"}, fields).sort("created_at", -1):
        verified = d.get("email_verified") is True
        disabled = d.get("disabled") is True
        rows.append({
            "username": d.get("username", ""), "name": d.get("name", ""),
            "email": d.get("email", ""), "mobile": d.get("mobile", ""),
            "registered_at": _iso(d.get("created_at")), "last_login": _iso(d.get("last_login")),
            "email_verified": verified, "disabled": disabled,
            "status": "Disabled" if disabled else ("Active" if verified else "Unverified"),
        })
    return {
        "total": len(rows),
        "verified": sum(r["email_verified"] for r in rows),
        "unverified": sum(not r["email_verified"] for r in rows),
        "disabled": sum(r["disabled"] for r in rows),
        "drivers": rows,
    }


# ── placeholder driver home (swap for the real driver portal) ──
@router.get("/driver", response_class=HTMLResponse)
def driver_home(request: Request):
    s = request.session.get("user")
    if not s:
        return RedirectResponse(url=os.getenv("PUBLIC_SITE_URL", "/site/"), status_code=302)
    if s.get("role") != "driver":
        return RedirectResponse(url="/dashboard", status_code=302)
    name = html.escape(s.get("name", "Driver"))
    return HTMLResponse(
        "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
        "<title>TrafficSense Driver</title><body style='font-family:sans-serif;max-width:480px;margin:15vh auto;padding:0 20px'>"
        f"<h1>Welcome, {name}</h1><p>Your driver account is active. The driver portal is coming soon.</p>"
        "<p><a href='/logout'>Log out</a></p></body>")