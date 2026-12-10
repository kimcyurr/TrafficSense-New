"""Admin-only settings APIs: detection thresholds, audit log, system status."""
import os

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from database import (
    client,
    audit_logs_collection,
    get_detection_settings,
    save_detection_settings,
    log_action,
)
# from detect import detection_state, state_lock
import threading

state_lock = threading.Lock()

detection_state = {
    "status": "Disabled on cloud server"
}
from security import admin_required

router = APIRouter(prefix="/api/admin", tags=["admin"])


# ───────────── Detection settings ─────────────
class DetectionSettings(BaseModel):
    conf_violation: float = Field(ge=0.05, le=0.95)
    conf_vehicle: float = Field(ge=0.05, le=0.95)
    conf_plate: float = Field(ge=0.05, le=0.95)
    plate_votes_required: int = Field(ge=1, le=10)
    duplicate_cooldown_sec: int = Field(ge=0, le=600)


@router.get("/detection-settings")
def read_detection_settings(admin: dict = Depends(admin_required)):
    settings = get_detection_settings()
    settings.pop("_id", None)
    return settings


@router.put("/detection-settings")
def update_detection_settings(
    body: DetectionSettings, admin: dict = Depends(admin_required)
):
    values = body.model_dump() if hasattr(body, "model_dump") else body.dict()
    save_detection_settings(values)
    log_action(admin["username"], "update_detection_settings", str(values))
    return {"success": True, **values}


# ───────────── Audit log ─────────────
@router.get("/audit-logs")
def read_audit_logs(
    limit: int = Query(100, ge=1, le=500), admin: dict = Depends(admin_required)
):
    docs = audit_logs_collection.find({}).sort("timestamp", -1).limit(limit)
    return [
        {
            "username": d.get("username"),
            "action": d.get("action"),
            "details": d.get("details", ""),
            "timestamp": d["timestamp"].isoformat() + "Z",  # stored as UTC
        }
        for d in docs
    ]


# ───────────── System status ─────────────
def _folder_size_mb(path: str) -> float:
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return round(total / 1024 / 1024, 1)


@router.get("/system-status")
def system_status(admin: dict = Depends(admin_required)):
    try:
        client.admin.command("ping")
        db_status = "online"
    except Exception:
        db_status = "offline"

    with state_lock:
        detection_status = detection_state.get("status")

    return {
        "database": db_status,
        "detection": detection_status,
        "storage_mb": {
            "captured_plates": _folder_size_mb("captured_plates"),
            "captured_violations": _folder_size_mb("captured_violations"),
        },
    }