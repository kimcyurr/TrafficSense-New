"""
TrafficSense – user management API (FastAPI + MongoDB).

Replaces your existing /api/users routes (list, create, delete) and adds
edit, enable/disable and reset-password. Responses follow your current
convention: {"success": true/false, "error": "..."}.

In main.py:   from users_api import router as users_router
              app.include_router(users_router)

No migration needed: users without an `is_active` field count as active.
ADAPT the lines marked ← before running.
"""
import re
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException

from database import users_collection, log_action

# ← point these at your existing code:
#   get_current_user(): gives your routes the logged-in `user`
#   hash_password():    the SAME hashing your login uses to check passwords
from auth import get_current_user, hash_password

PASSWORD_FIELD = "password"     # ← field that stores the password hash
ROLES = ("admin", "enforcer")

router = APIRouter()


def _field(user, key):
    return user.get(key) if isinstance(user, dict) else getattr(user, key, None)


def require_admin(user=Depends(get_current_user)):
    if not user or _field(user, "role") != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    return user


def ok(**extra):
    return {"success": True, **extra}


def fail(msg):
    return {"success": False, "error": msg}


def record_login(username: str):
    """Call from your login route after a successful login."""
    users_collection.update_one(
        {"username": username},
        {"$set": {"last_login": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}})


def is_active(doc) -> bool:
    return doc.get("is_active", True) is not False


# ── list ──
@router.get("/api/users")
def list_users(_=Depends(require_admin)):
    docs = users_collection.find(
        {}, {"_id": 0, "name": 1, "username": 1, "email": 1,
             "role": 1, "is_active": 1, "last_login": 1}
    ).sort("username", 1)
    return [{**d, "is_active": is_active(d), "last_login": d.get("last_login")}
            for d in docs]


# ── create ──
@router.post("/api/users/create")
def create_user(name: str = Form(...), username: str = Form(...), email: str = Form(""),
                password: str = Form(...), role: str = Form(...),
                admin=Depends(require_admin)):
    username = username.strip()
    if not username or role not in ROLES:
        return fail("Enter a username and choose a valid role.")
    if len(password) < 8:
        return fail("Password needs at least 8 characters.")
    taken = users_collection.find_one(
        {"username": {"$regex": f"^{re.escape(username)}$", "$options": "i"}})
    if taken:
        return fail(f"The username {username} is already taken.")
    users_collection.insert_one({
        "name": name.strip(), "username": username, "email": email.strip(),
        PASSWORD_FIELD: hash_password(password), "role": role,
        "is_active": True, "last_login": None,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    log_action(_field(admin, "username"), "create_user", f"{username} ({role})")
    return ok()


# ── edit (name, email, role) ──
@router.put("/api/users/{username}")
def edit_user(username: str, name: str = Form(""), email: str = Form(""),
              role: str = Form(...), admin=Depends(require_admin)):
    me = _field(admin, "username")
    if role not in ROLES:
        return fail("Invalid role.")
    if username == me and role != "admin":
        return fail("You can't change your own role.")
    res = users_collection.update_one(
        {"username": username},
        {"$set": {"name": name.strip(), "email": email.strip(), "role": role}})
    if not res.matched_count:
        return fail("User not found.")
    log_action(me, "edit_user", f"{username} -> role {role}")
    return ok()


# ── enable / disable ──
@router.post("/api/users/{username}/toggle")
def toggle_user(username: str, admin=Depends(require_admin)):
    me = _field(admin, "username")
    if username == me:
        return fail("You can't disable your own account.")
    doc = users_collection.find_one({"username": username})
    if not doc:
        return fail("User not found.")
    new_state = not is_active(doc)
    users_collection.update_one({"username": username}, {"$set": {"is_active": new_state}})
    log_action(me, "enable_user" if new_state else "disable_user", username)
    return ok(is_active=new_state)


# ── reset password ──
@router.post("/api/users/{username}/reset-password")
def reset_password(username: str, password: str = Form(""), admin=Depends(require_admin)):
    new_pw = password.strip() or secrets.token_urlsafe(9)
    if len(new_pw) < 8:
        return fail("Password needs at least 8 characters.")
    res = users_collection.update_one(
        {"username": username}, {"$set": {PASSWORD_FIELD: hash_password(new_pw)}})
    if not res.matched_count:
        return fail("User not found.")
    log_action(_field(admin, "username"), "reset_password", username)   # password is never logged
    return ok(password=new_pw)


# ── delete ──
@router.delete("/api/users/{username}")
def delete_user(username: str, admin=Depends(require_admin)):
    me = _field(admin, "username")
    if username == me:
        return fail("You can't delete your own account.")
    res = users_collection.delete_one({"username": username})
    if not res.deleted_count:
        return fail("User not found.")
    log_action(me, "delete_user", username)
    return ok()