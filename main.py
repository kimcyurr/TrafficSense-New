import hmac
from dotenv import load_dotenv
import os
import json
load_dotenv()
ENABLE_LOCAL_DETECTION = (
    os.getenv("ENABLE_LOCAL_DETECTION", "true").lower() == "true"
)
LOCAL_SOURCE_CONTROL_URL = os.getenv(
    "LOCAL_SOURCE_CONTROL_URL",
    ""
).strip()
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Query
from database import vehicles_collection
from fastapi import (FastAPI,Request,Form,Depends,UploadFile,File,HTTPException,BackgroundTasks, WebSocket, WebSocketDisconnect)
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from fastapi.responses import JSONResponse, FileResponse
from database import (users_collection,
                      violations_collection,
                      ai_detected_violations_collection,
                      plates_collection,
                      driver_plate_registrations_collection,
                      notifications_collection,
                      payments_collection,
                      get_demo_fine_amount,
                      log_action,
                      appeals_collection,
                      feedback_collection,
                      points_history_collection,
                      admin_notifications_collection,
                      get_detection_settings,
                      camera_settings_collection
                      )
# from speed_detection import (
#     start_speed_detection,
#     get_latest_speed_frame
# )
import threading

if ENABLE_LOCAL_DETECTION:
    from speed2 import (
        generate_frames,
        detection_state,
        state_lock,
        run_detection,
        get_calibration_state,
        update_calibration_point,
        apply_web_calibration,
        save_web_calibration,
        reset_web_calibration,
        switch_camera_source,
    )
else:
    detection_state = {"status": "Disabled on cloud server"}
    state_lock = threading.Lock()
    def switch_camera_source(source):
        return False

    def generate_frames():
        return iter(())

    def run_detection():
        pass

    def get_calibration_state():
        return {"enabled": False, "message": "Local detection is disabled"}

    def update_calibration_point(*args, **kwargs):
        return {"success": False, "message": "Local detection is disabled"}

    def apply_web_calibration(*args, **kwargs):
        return {"success": False, "message": "Local detection is disabled"}

    def save_web_calibration(*args, **kwargs):
        return {"success": False, "message": "Local detection is disabled"}

    def reset_web_calibration(*args, **kwargs):
        return {"success": False, "message": "Local detection is disabled"}
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException
import re
import secrets
import hashlib
import smtplib
from email.message import EmailMessage
from security import hash_password, verify_password, is_hashed, login_required
from admin_settings import router as admin_router
from database import log_action
from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware
from mobile_api import router as mobile_router
from pathlib import Path
from uuid import uuid4
from pymongo.errors import DuplicateKeyError
from pydantic import BaseModel
from dotenv import load_dotenv
import asyncio
import time
from violation_events import configure_violation_events, broadcast_violation
# from speed_detection import get_speed_monitoring_data, get_speed_activity_data

import requests
import hmac
LOCAL_STREAM_TOKEN = os.getenv("LOCAL_STREAM_TOKEN", "").strip()
LOCAL_STREAM_URL = os.getenv("LOCAL_STREAM_URL", "").strip()
# Frontend URLs
DRIVER_WEBSITE_URL = os.getenv(
    "DRIVER_WEBSITE_URL",
    "http://127.0.0.1:5500"
).strip().rstrip("/")

ADMIN_WEBSITE_URL = os.getenv(
    "ADMIN_WEBSITE_URL",
    "http://127.0.0.1:8000"
).strip().rstrip("/")

FRONTEND_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        f"{DRIVER_WEBSITE_URL},http://localhost:5500,{ADMIN_WEBSITE_URL}"
    ).split(",")
    if origin.strip()
]

app = FastAPI()
# ============================================================
# CLOUDINARY + LOCAL AI INGESTION CONFIGURATION
# ============================================================
import cloudinary
import cloudinary.uploader

AI_INGEST_TOKEN = os.getenv("AI_INGEST_TOKEN", "")

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True,
)
@app.post("/api/ai/ingest-violation")
async def ingest_ai_violation(
    request: Request,
    event_id: str = Form(...),
    timestamp: str = Form(...),
    camera_id: str = Form(...),
    track_id: int = Form(...),
    plate_text: str = Form(...),
    plate_type: str = Form(...),
    speed_kmh: float = Form(...),
    speed_limit_kmh: float = Form(...),
    violation_types: str = Form(...),
    vehicle_image: UploadFile = File(...),
    plate_image: UploadFile = File(None),
):
    # Authenticate local AI process.
    supplied_token = request.headers.get("X-AI-INGEST-TOKEN", "")

    if not AI_INGEST_TOKEN or not hmac.compare_digest(
        supplied_token,
        AI_INGEST_TOKEN
    ):
        raise HTTPException(status_code=401, detail="Unauthorized AI request")

    # Prevent duplicate event insertion.
    existing = ai_detected_violations_collection.find_one({
        "event_id": event_id
    })

    if existing:
        return {
            "success": True,
            "duplicate": True,
            "message": "Event already received",
            "id": str(existing["_id"]),
        }

    # Validate violation types.
    try:
        types = json.loads(violation_types)
        if not isinstance(types, list) or not types:
            raise ValueError("Invalid violation types")
    except (ValueError, TypeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid violation_types format"
        )

    # Normalize types for dashboard display.
    type_labels = {
        "NO HELMET": "No Helmet",
        "OVERSPEED": "Overspeeding",
        "NO PLATE": "No Plate",
    }

    display_types = [
        type_labels.get(str(item).upper(), str(item))
        for item in types
    ]

    # Upload vehicle evidence.
    try:
        vehicle_upload = cloudinary.uploader.upload(
            vehicle_image.file,
            folder="trafficsense/new_pit/vehicles",
            resource_type="image",
        )

        vehicle_url = vehicle_upload["secure_url"]

        # Upload plate evidence when available.
        plate_url = None

        if plate_image and plate_image.filename:
            plate_upload = cloudinary.uploader.upload(
                plate_image.file,
                folder="trafficsense/new_pit/plates",
                resource_type="image",
            )
            plate_url = plate_upload["secure_url"]

        # Parse timestamp supplied by speed2.py.
        try:
            event_time = datetime.fromisoformat(timestamp)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid timestamp format"
            )

        primary_type = display_types[0]

        record = {
            "event_id": event_id,
            "timestamp": event_time,
            "date": event_time.strftime("%Y-%m-%d"),
            "time": event_time.strftime("%I:%M:%S %p"),
            "camera": camera_id,
            "track_id": track_id,
            "plate_text": plate_text,
            "plate": plate_text,
            "ocr_plate_text": plate_text,
            "plate_type": plate_type,
            "speed": round(speed_kmh, 1),
            "speed_limit": round(speed_limit_kmh, 1),
            "type": ", ".join(display_types),
            "violation_type": primary_type,
            "violation_types": types,
            "image_url": vehicle_url,
            "plate_image_url": plate_url,
            "review_status": "Pending",
            "is_deleted": False,
            "is_read": False,
            "source": "local_ai",
            "created_at": datetime.now(),
        }

        result = ai_detected_violations_collection.insert_one(record)

        print(
            f"[AI INGEST] Saved violation {result.inserted_id} "
            f"| {camera_id} | {plate_text} | {display_types}"
        )

        return {
            "success": True,
            "duplicate": False,
            "id": str(result.inserted_id),
            "image_url": vehicle_url,
            "plate_image_url": plate_url,
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"[AI INGEST ERROR] {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to upload or save AI violation"
        )

@app.post("/api/ai/attach-video")
async def attach_violation_video(
    request: Request,
    event_id: str = Form(...),
    video: UploadFile = File(...),
):
    # Authenticate the local AI process using the existing token.
    supplied_token = request.headers.get("X-AI-INGEST-TOKEN", "")

    if not AI_INGEST_TOKEN or not hmac.compare_digest(
        supplied_token,
        AI_INGEST_TOKEN
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized AI request"
        )

    # Only accept MP4 video files.
    if not video.filename or not video.filename.lower().endswith(".mp4"):
        raise HTTPException(
            status_code=400,
            detail="Only MP4 video files are supported"
        )

    try:
        # Find the existing violation using its shared event ID.
        violation = ai_detected_violations_collection.find_one({
            "event_id": event_id
        })

        if not violation:
            raise HTTPException(
                status_code=404,
                detail="Violation record not found yet"
            )

        # Avoid uploading the same video twice.
        if violation.get("video_url"):
            return {
                "success": True,
                "duplicate": True,
                "video_url": violation["video_url"],
                "message": "Video already attached"
            }

        # Upload the video to the existing Cloudinary account.
        video_upload = cloudinary.uploader.upload(
            video.file,
            folder="trafficsense/new_pit/videos",
            resource_type="video"
        )

        video_url = video_upload["secure_url"]
        video_public_id = video_upload.get("public_id")

        # Attach the video URL to the existing MongoDB violation.
        update_result = ai_detected_violations_collection.update_one(
            {"event_id": event_id},
            {
                "$set": {
                    "video_url": video_url,
                    "video_public_id": video_public_id,
                    "video_uploaded_at": datetime.now()
                }
            }
        )

        if update_result.matched_count == 0:
            raise HTTPException(
                status_code=404,
                detail="Violation record disappeared during upload"
            )

        print(
            f"[VIDEO UPLOAD] Attached video to event {event_id}"
        )

        return {
            "success": True,
            "video_url": video_url,
            "message": "Video evidence attached successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"[VIDEO UPLOAD ERROR] {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to upload or attach video evidence"
        )

DRIVER_WEBSITE_DIR = Path(__file__).resolve().parent / "TrafficSense_Public_Website"

@app.get("/driver", include_in_schema=False)
def driver_redirect():
    return RedirectResponse(url="/driver/")

# Mount the Driver Website only when its folder exists.
# This allows the backend to run on Render without deploying the Driver Website.
if DRIVER_WEBSITE_DIR.is_dir():
    app.mount(
        "/driver",
        StaticFiles(directory=str(DRIVER_WEBSITE_DIR), html=True),
        name="driver"
    )
router = APIRouter()

# ==========================================
# WEBSOCKET MANAGER - REAL-TIME VIOLATIONS
# ==========================================


class ViolationConnectionManager:

    def __init__(self):
        self.active_connections = []

    async def connect(self, websocket: WebSocket, username: str, role: str):
        await websocket.accept()

        self.active_connections.append({
            "websocket": websocket,
            "username": username,
            "role": role
        })

    def disconnect(self, websocket: WebSocket):
        self.active_connections = [
            connection
            for connection in self.active_connections
            if connection["websocket"] != websocket
        ]

    async def broadcast(self, data: dict):
        disconnected = []

        for connection in self.active_connections.copy():
            websocket = connection["websocket"]

            try:
                # Drivers receive only their own feedback events.
                if connection["role"] == "driver":
                    if data.get("event") not in [
                        "new_feedback",
                        "feedback_updated",
                        "appeal_Updated"
                    ]:
                        continue

                    if data.get("driver_username") != connection["username"]:
                        continue

                await websocket.send_json(data)

            except Exception:
                disconnected.append(websocket)

        for websocket in disconnected:
            self.disconnect(websocket)


violation_manager = ViolationConnectionManager()
violation_event_loop = None

def broadcast_violation(data: dict):
    if violation_event_loop is None:
        print("WebSocket broadcast skipped: event loop not available.")
        return

    asyncio.run_coroutine_threadsafe(
        violation_manager.broadcast(data),
        violation_event_loop
    )
# FRONTEND_ORIGINS = [
#     origin.strip().rstrip("/")
#     for origin in os.getenv(
#         "FRONTEND_ORIGINS",
#         "http://127.0.0.1:5500,http://localhost:5500"
#     ).split(",")
#     if origin.strip()
# ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)
app.include_router(mobile_router, prefix="/api/app")
app.add_middleware(

    SessionMiddleware,

    secret_key=os.getenv("SESSION_SECRET") or secrets.token_hex(32)

)
Path("captured_plates").mkdir(parents=True, exist_ok=True)
Path("captured_violations").mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/captured_plates", StaticFiles(directory="captured_plates"), name="captured_plates")

# ✅ ADDED — serves violation snapshots saved by detect.py's save_violation()
# app.mount("/captured_violations", StaticFiles(directory="captured_violations"), name="captured_violations")
# Existing captured violation images
app.mount(
    "/captured_violations",
    StaticFiles(directory="captured_violations"),
    name="captured_violations"
)
# New AI-detected violation images from speed2.py
app.mount(
    "/violations",
    StaticFiles(directory="violations"),
    name="violations"
)
templates = Jinja2Templates(directory="templates")

ROLES = {
   "admin":    ["dashboard", "violations", "plates", "users", "settings", "reports"],
  "enforcer": ["dashboard", "violations", "plates"],
}

def get_current_user(request: Request):
    return request.session.get("user")

def require_login(request: Request):
    session_user = get_current_user(request)
    if not session_user:
        return None

    db_user = users_collection.find_one({
        "username": session_user.get("username")
    })
    if (
        not db_user
        or db_user.get("disabled") is True
        or db_user.get("role") not in ["admin", "enforcer"]
        or db_user.get("email_verified", True) is False
    ):
        request.session.clear()
        return None
    current_user = {
        "username": db_user["username"],
        "role": db_user["role"],
        "name": db_user.get("name", db_user["username"]),
    }
    request.session["user"] = current_user
    return current_user
# ============================================================
# CAMERA SPEED LIMIT SETTINGS
# ============================================================



DEFAULT_CAMERA_SPEED_LIMITS = {
    "CAMERA-01": {
        "camera_id": "CAMERA-01",
        "camera_name": "USTP Mobod, Oroquieta City",
        "speed_limit": 60.0
    },
    "CAMERA-02": {
        "camera_id": "CAMERA-02",
        "camera_name": "Oroquieta City Plaza",
        "speed_limit": 60.0
    }
}


@router.get("/api/camera-speed-limits")
def get_camera_speed_limits(request: Request):
    # Only administrators can view these settings.
    require_admin(request)

    results = []

    for camera_id, default in DEFAULT_CAMERA_SPEED_LIMITS.items():
        saved = camera_settings_collection.find_one(
            {"camera_id": camera_id},
            {"_id": 0}
        )

        if saved:
            results.append({
                **default,
                **saved
            })
        else:
            results.append(default)

    return {
        "success": True,
        "cameras": results
    }


@router.put("/api/camera-speed-limits/{camera_id}")
async def update_camera_speed_limit(
    camera_id: str,
    request: Request
):
    # Only administrators can change speed limits.
    require_admin(request)

    camera_id = camera_id.upper()

    if camera_id not in DEFAULT_CAMERA_SPEED_LIMITS:
        raise HTTPException(
            status_code=404,
            detail="Camera not found."
        )

    try:
        body = await request.json()
        speed_limit = float(body.get("speed_limit"))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=400,
            detail="Please provide a valid speed limit."
        )

    if not 5 <= speed_limit <= 200:
        raise HTTPException(
            status_code=400,
            detail="Speed limit must be between 5 and 200 km/h."
        )

    camera = DEFAULT_CAMERA_SPEED_LIMITS[camera_id]

    camera_settings_collection.update_one(
        {"camera_id": camera_id},
        {
            "$set": {
                "camera_id": camera_id,
                "camera_name": camera["camera_name"],
                "speed_limit": speed_limit,
                "updated_at": datetime.now()
            }
        },
        upsert=True
    )

    return {
        "success": True,
        "message": f"{camera_id} speed limit updated successfully.",
        "camera_id": camera_id,
        "speed_limit": speed_limit
    }
# ============================================================
# CAMERA 1 - WEB HOMOGRAPHY CALIBRATION
# ============================================================

@app.get("/api/calibration")
async def api_get_calibration():

    return get_calibration_state()


@app.post("/api/calibration/point")
async def api_update_calibration_point(payload: dict):

    try:
        index = int(payload.get("index"))
        x = float(payload.get("x"))
        y = float(payload.get("y"))

    except (TypeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Invalid calibration point data."
        )

    success = update_calibration_point(index, x, y)

    if not success:
        raise HTTPException(
            status_code=400,
            detail="Could not update calibration point. Is detection running?"
        )

    return {
        "success": True,
        "calibration": get_calibration_state()
    }


@app.post("/api/calibration/apply")
async def api_apply_calibration():

    success = apply_web_calibration()

    if not success:
        raise HTTPException(
            status_code=400,
            detail="Invalid calibration. Check the four road points."
        )

    return {
        "success": True,
        "message": "Calibration applied. Speed history reset.",
        "calibration": get_calibration_state()
    }


@app.post("/api/calibration/save")
async def api_save_calibration():

    success = save_web_calibration()

    if not success:
        raise HTTPException(
            status_code=400,
            detail="Apply the calibration before saving."
        )

    return {
        "success": True,
        "message": "Calibration saved successfully.",
        "calibration": get_calibration_state()
    }


@app.post("/api/calibration/reset")
async def api_reset_calibration():

    success = reset_web_calibration()

    if not success:
        raise HTTPException(
            status_code=400,
            detail="Could not reset calibration."
        )

    return {
        "success": True,
        "message": "Default calibration points restored and applied.",
        "calibration": get_calibration_state()
    }
# ==========================================
# WEBSOCKET ENDPOINT - LIVE VIOLATIONS
# ==========================================
@app.get("/api/speed-activity")
async def speed_activity(request: Request):
    user, error = require_admin(request)

    if error:
        return error

    return {"readings": []}
@app.websocket("/ws/violations")
async def websocket_violations(websocket: WebSocket):

    # Get the existing login session
    session = websocket.scope.get("session", {})
    session_user = session.get("user")

    if not session_user:
        await websocket.close(code=1008)
        return

    # Verify the user against MongoDB
    db_user = users_collection.find_one({
        "username": session_user.get("username")
    })

    if (
        not db_user
        or db_user.get("disabled") is True
        or db_user.get("role") not in ["admin", "enforcer", "driver"]
        or db_user.get("email_verified", True) is False
    ):
        await websocket.close(code=1008)
        return

    # Connect authenticated admin/enforcer
    await violation_manager.connect(
    websocket,
    username=db_user["username"],
    role=db_user["role"]
)

    print(
        f"WebSocket connected: "
        f"{db_user['username']} ({db_user['role']})"
    )

    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()

    except WebSocketDisconnect:
        violation_manager.disconnect(websocket)

        print(
            f"WebSocket disconnected: "
            f"{db_user['username']}"
        )

    except Exception as e:
        violation_manager.disconnect(websocket)
        print(f"WebSocket error: {e}")

@app.get("/bytetrack/video_feed")
def bytetrack_video_feed(request: Request):
    user = require_login(request)

    if not user:
        return RedirectResponse(url="/", status_code=302)

    return StreamingResponse(
        generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

# ==========================================
# SECURE LOCAL VIDEO STREAM FOR RENDER
# ==========================================

LOCAL_STREAM_TOKEN = os.getenv("LOCAL_STREAM_TOKEN", "").strip()


@app.get("/internal/video_feed")
def internal_video_feed(request: Request):

    if not ENABLE_LOCAL_DETECTION:
        raise HTTPException(
            status_code=503,
            detail="Local video detection is disabled."
        )

    if not LOCAL_STREAM_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Local stream token is not configured."
        )

    authorization = request.headers.get("authorization", "")

    if not hmac.compare_digest(
        authorization,
        f"Bearer {LOCAL_STREAM_TOKEN}"
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized."
        )

    return StreamingResponse(
        generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )
@app.post("/internal/switch-source")
async def internal_switch_camera_source(request: Request):

    if not ENABLE_LOCAL_DETECTION:
        raise HTTPException(
            status_code=503,
            detail="Local video detection is disabled."
        )

    if not LOCAL_STREAM_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Local stream token is not configured."
        )

    authorization = request.headers.get("authorization", "")

    if not hmac.compare_digest(
        authorization,
        f"Bearer {LOCAL_STREAM_TOKEN}"
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized."
        )

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON request."
        )

    source = str(payload.get("source", "")).strip().lower()

    if source not in ("video", "cctv"):
        raise HTTPException(
            status_code=400,
            detail="Source must be 'video' or 'cctv'."
        )

    if not switch_camera_source(source):
        raise HTTPException(
            status_code=400,
            detail="Could not change Camera 01 source. Check the CCTV configuration."
        )

    return {
        "success": True,
        "source": source,
        "message": f"Camera 01 source change requested: {source.upper()}."
    }

def require_admin(request: Request):
    user = require_login(request)
    if not user:
        return None, JSONResponse(
            {"error": "Not logged in"},
            status_code=401
        )
    if user.get("role") != "admin":
        return None, JSONResponse(
            {"error": "Admin access required"},
            status_code=403
        )
    return user, None
# @app.get("/api/speed-monitoring")
# async def speed_monitoring():
#     return get_speed_monitoring_data()
# @app.get("/api/speed-monitoring")
# def speed_monitoring(request: Request):

#     user, error = require_admin(request)

#     if error:
#         return error

#     data = get_speed_monitoring_data()

#     data["total_overspeeding"] = violations_collection.count_documents({
#         "violation_type": "overspeeding",
#         "is_deleted": {"$ne": True}
#     })

#     return data
def require_driver(request: Request):
    """Validate that the current session belongs to an active, verified driver."""

    session_user = request.session.get("user")

    if not session_user:
        raise HTTPException(
            status_code=401,
            detail="Please log in to your driver account."
        )

    username = session_user.get("username")

    user = users_collection.find_one({
        "username": username,
        "role": "driver",
        "disabled": {"$ne": True},
        "email_verified": True
    })

    if user is None:
        request.session.clear()
        raise HTTPException(
            status_code=401,
            detail="Your driver session is invalid or your account is not verified."
        )

    return user

def require_role(request: Request, required_role: str):
    user = require_login(request)
    if not user:
        return False
    role = user.get("role")
    if role == "admin":
        return True
    return required_role in ROLES.get(role, [])


@app.on_event("startup")
def create_admin():
    # Old operator/viewer accounts become enforcer
    users_collection.update_many(
        {"role": {"$in": ["operator", "viewer"]}},
        {"$set": {"role": "enforcer"}}
    )

    # Hash existing plaintext passwords
    for u in users_collection.find({}, {"password": 1}):
        pw = u.get("password")
        if pw and not is_hashed(pw):
            users_collection.update_one(
                {"_id": u["_id"]},
                {"$set": {"password": hash_password(pw)}}
            )

    # Create admin only if an admin account does not exist
    if not users_collection.find_one({"username": "admin"}):
        admin_password = os.getenv("ADMIN_PASSWORD")

        if not admin_password:
            raise RuntimeError(
                "ADMIN_PASSWORD must be configured before creating the admin account."
            )

        users_collection.insert_one({
            "username": "admin",
            "password": hash_password(admin_password),
            "role": "admin",
            "email_verified": True,
            "disabled": False
        })

        print("Admin account created successfully.")
    else:
        print("Admin account already exists.")


@app.on_event("startup")
async def capture_violation_event_loop():
    global violation_event_loop

    violation_event_loop = asyncio.get_running_loop()

    configure_violation_events(
        violation_manager,
        violation_event_loop
    )
    # start_speed_detection()

    print("WebSocket event loop captured!")
    print("Violation WebSocket broadcaster configured!")

# @app.on_event("startup")
# def start_detection():
#     thread = threading.Thread(
#         target=run_detection,
#         # kwargs={"video_path": "video/Cut0_20260204150943_20260204153943.mp4"},
#         daemon=True
#     )
#     thread.start()
#     print("✅ Test video detection thread started!")
@app.on_event("startup")
def start_detection():
    if ENABLE_LOCAL_DETECTION:
        thread = threading.Thread(target=run_detection, daemon=True)
        thread.start()
        print("Local TrafficSense detection started.")
    else:
        print("Local AI detection is disabled on Render.")

@app.get("/", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html"
    )

@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...)
):
    user = users_collection.find_one({
        "username": username
    })

    if (
        user
        and user.get("role") in ["admin", "enforcer"]
        and not user.get("disabled", False)
        and user.get("email_verified", True) is not False
        and verify_password(password, user.get("password", ""))
    ):
        # Update last login
        users_collection.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "last_login": datetime.now(timezone.utc)
                }
            }
        )

        # Clear previous account session
        request.session.clear()

        # Create a fresh session
        request.session["user"] = {
            "username": user["username"],
            "role": user["role"],
            "name": user.get("name", username)
        }

        log_action(user["username"], "login")

        # Force Enforcer to change temporary password
        return RedirectResponse(
    url="/dashboard",
    status_code=303
)

    log_action(username, "login_failed")

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "error": "Invalid credentials or unauthorized account."
        }
    )


@app.get("/logout")

def logout(request: Request):

    request.session.clear()

    return RedirectResponse(url="/", status_code=302)


@app.get("/dashboard", response_class=HTMLResponse)

def dashboard(request: Request):
    user = require_login(request)
    if not user:
        return RedirectResponse(url="/", status_code=302)

    return templates.TemplateResponse(

        request=request,

        name="dashboard.html",

        context={"user": user}

    )
# ═══════════════════════════════

# USERS PAGE — admin only

# ═══════════════════════════════

@app.get("/users", response_class=HTMLResponse)
def users_page(request: Request):
    user = require_login(request)
    if not user:
        return RedirectResponse(url="/", status_code=302)
    if not require_role(request, "users"):
        return templates.TemplateResponse(
            request=request,
            name="unauthorized.html",
            context={"user": user}
        )
    all_users = list(users_collection.find({}, {"_id": 0, "password": 0}))
    return templates.TemplateResponse(
        request=request,
        name="users.html",
        context={"user": user, "users": all_users}
    )
# ═══════════════════════════════

# API — CREATE USER (admin only)

# ═══════════════════════════════
def generate_temporary_password(length=16):
    alphabet = (
        "abcdefghijkmnopqrstuvwxyz"
        "ABCDEFGHJKLMNPQRSTUVWXYZ"
        "23456789"
        "!@#$%&*"
    )

    return "".join(
        secrets.choice(alphabet)
        for _ in range(length)
    )

@app.post("/api/enforcer/change-password")
def enforcer_change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    # Confirm that a user is logged in.
    session_user = request.session.get("user")

    if not session_user:
        return JSONResponse(
            {"error": "Please log in again."},
            status_code=401
        )

    # Only Enforcers may use this endpoint.
    if session_user.get("role") != "enforcer":
        return JSONResponse(
            {"error": "Only Enforcers can change passwords here."},
            status_code=403
        )

    username = session_user.get("username")

    # Retrieve the authenticated Enforcer's own account.
    user = users_collection.find_one({
        "username": username,
        "role": "enforcer"
    })

    if not user or user.get("disabled", False):
        return JSONResponse(
            {"error": "Enforcer account not found or disabled."},
            status_code=403
        )

    # Verify the current password.
    if not verify_password(current_password, user.get("password", "")):
        return JSONResponse(
            {"error": "Your current password is incorrect."},
            status_code=400
        )

    # Validate the new password.
    if len(new_password) < 8:
        return JSONResponse(
            {"error": "New password must be at least 8 characters."},
            status_code=400
        )

    if new_password != confirm_password:
        return JSONResponse(
            {"error": "The new passwords do not match."},
            status_code=400
        )

    if current_password == new_password:
        return JSONResponse(
            {"error": "Your new password must be different from your current password."},
            status_code=400
        )

    # Update only the authenticated Enforcer's password.
    users_collection.update_one(
        {
            "_id": user["_id"],
            "role": "enforcer"
        },
        {
            "$set": {
                "password": hash_password(new_password),
                "must_change_password": False
            }
        }
    )

    log_action(username, "changed_own_password")

    return JSONResponse({
        "success": True,
        "message": "Your password has been updated successfully."
    })

@app.post("/api/users/create")
def create_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(""),
    role: str = Form(...),
    name: str = Form(...),
    email: str = Form(...),
):
    # ==========================================
    # 1. ADMIN AUTHORIZATION
    # ==========================================
    actor = require_login(request)

    if not actor or actor.get("role") != "admin":
        return JSONResponse(
            {"error": "Unauthorized"},
            status_code=403
        )

    # ==========================================
    # 2. CLEAN INPUTS
    # ==========================================
    username = username.strip()
    name = name.strip()
    email = email.strip().lower()
    role = role.strip().lower()

    if not username or not name or not email:
        return JSONResponse(
            {"error": "Name, username, and email are required"},
            status_code=400
        )

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
        return JSONResponse(
            {
                "error": (
                    "Username must be 3–32 characters and use only "
                    "letters, numbers, dot, underscore, or hyphen"
                )
            },
            status_code=400
        )

    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return JSONResponse(
            {"error": "Enter a valid email address"},
            status_code=400
        )

    if role not in ["admin", "enforcer"]:
        return JSONResponse(
            {"error": "Invalid role"},
            status_code=400
        )

    # ==========================================
    # 3. GENERATE ENFORCER TEMPORARY PASSWORD
    # ==========================================
    temporary_password = None

    if role == "enforcer":
        temporary_password = generate_temporary_password()
        password = temporary_password

    else:
        password = password.strip()

        if len(password) < 8:
            return JSONResponse(
                {"error": "Password must be at least 8 characters"},
                status_code=400
            )

    # ==========================================
    # 4. CHECK DUPLICATE ACCOUNTS
    # ==========================================
    if users_collection.find_one({"username": username}):
        return JSONResponse(
            {"error": "Username already exists"},
            status_code=409
        )

    if users_collection.find_one({"email": email}):
        return JSONResponse(
            {
                "error": (
                    "That email address is already assigned "
                    "to another account"
                )
            },
            status_code=409
        )

    # ==========================================
    # 5. ACCOUNT CREATION RATE LIMIT
    # ==========================================
    now = datetime.now(timezone.utc)

    recent_creates = users_collection.count_documents({
        "created_by": actor["username"],
        "created_at": {"$gt": now - timedelta(hours=1)},
    })

    if recent_creates >= 10:
        return JSONResponse(
            {
                "error": (
                    "Account creation limit reached. "
                    "You can create up to 10 accounts per hour."
                )
            },
            status_code=429
        )

    # ==========================================
    # 6. GENERATE EMAIL VERIFICATION TOKEN
    # ==========================================
    raw_token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    expires_at = now + timedelta(hours=24)

    # ==========================================
    # 7. PREPARE USER DOCUMENT
    # ==========================================

    # Generate a temporary password for Enforcer accounts.

    # ==========================================
    # 7. PREPARE USER DOCUMENT
    # ==========================================

    user_doc = {
        "username": username,
        "password": hash_password(password),
        "role": role,
        "name": name,
        "email": email,
        "disabled": False,
        "email_verified": False,
        "must_change_password": role == "enforcer",
        "email_verification_token_hash": token_hash,
        "email_verification_expires_at": expires_at,
        "verification_email_sent_at": now,
        "verification_email_sends": 1,
        "last_login": None,
        "created_at": now,
        "created_by": actor["username"],
    }

    # ==========================================
    # 8. SEND VERIFICATION EMAIL
    # ==========================================

    try:
        verification_url = _send_verification_email(
            email,
            username,
            raw_token,
            str(request.base_url).rstrip("/"),
            temporary_password=temporary_password
        )

    except Exception as exc:
        print(
            f"[email verification] Could not send email for "
            f"{username}: {type(exc).__name__}: {exc}"
        )

        return JSONResponse(
            {
                "error": (
                    "Could not send confirmation email. "
                    "Check Gmail SMTP environment settings and try again."
                )
            },
            status_code=503
        )

    # ==========================================
    # 9. SAVE USER TO DATABASE
    # ==========================================

    users_collection.insert_one(user_doc)

    log_action(
        actor["username"],
        "create_user_pending_email",
        f"{username} ({role}); confirmation email sent"
    )

    return {
        "success": True,
        "pending_verification": True,
        "message": (
            f"Account created. A confirmation link and "
            f"{'temporary login credentials' if role == 'enforcer' else 'verification instructions'} "
            f"were sent to {email}. The user cannot log in until they confirm their email."
        )
    }


def normalize_ph_mobile(number: str) -> str:
    """Normalize Philippine mobile numbers to +63 format."""
    number = re.sub(r"[\s()-]", "", number.strip())

    if number.startswith("09") and len(number) == 11:
        number = "+63" + number[1:]
    elif number.startswith("639") and len(number) == 12:
        number = "+" + number

    if not re.fullmatch(r"\+639\d{9}", number):
        raise ValueError("Enter a valid Philippine mobile number.")

    return number


def send_textbee_otp(phone_number: str, otp: str):
    api_key = os.getenv("TEXTBEE_API_KEY", "").strip()
    device_id = os.getenv("TEXTBEE_DEVICE_ID", "").strip()
    base_url = os.getenv(
        "TEXTBEE_BASE_URL",
        "https://api.textbee.dev/api/v1"
    ).rstrip("/")

    if not api_key or not device_id:
        raise RuntimeError("TextBee configuration is missing.")

    url = f"{base_url}/gateway/send-sms"

    headers = {
        "x-api-key": api_key,
        "Content-Type": "application/json"
    }

    payload = {
        "recipients": [phone_number],
        "message": f"TrafficSense: Your verification code is {otp}. It expires in 5 minutes.",
        "deviceId": device_id
    }

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("data", {}).get("success"):
        raise RuntimeError("TextBee did not accept the SMS request.")

    return result



@app.post("/api/driver/register")
def register_driver(
    request: Request,
    username: str = Form(...),
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    phone_number: str = Form(...)
):
    username = username.strip()
    name = name.strip()
    email = email.strip().lower()

    try:
        phone_number = normalize_ph_mobile(phone_number)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    if not username or not name or not email:
        return JSONResponse(
            {"error": "Name, username, and email are required"},
            status_code=400
        )

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
        return JSONResponse(
            {"error": "Username must be 3–32 characters"},
            status_code=400
        )

    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return JSONResponse(
            {"error": "Enter a valid email address"},
            status_code=400
        )

    if len(password) < 8:
        return JSONResponse(
            {"error": "Password must be at least 8 characters"},
            status_code=400
        )

    if users_collection.find_one({"username": username}):
        return JSONResponse(
            {"error": "Username already exists"},
            status_code=409
        )

    if users_collection.find_one({"email": email}):
        return JSONResponse(
            {"error": "Email address is already registered"},
            status_code=409
        )

    if users_collection.find_one({"phone_number": phone_number}):
        return JSONResponse(
            {"error": "Mobile number is already registered"},
            status_code=409
        )

    now = datetime.now(timezone.utc)

    # Existing email verification
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    # New SMS OTP verification
    sms_otp = f"{secrets.randbelow(1000000):06d}"
    sms_otp_hash = hashlib.sha256(
        sms_otp.encode("utf-8")
    ).hexdigest()

    user_doc = {
        "username": username,
        "name": name,
        "email": email,
        "phone_number": phone_number,
        "password": hash_password(password),

        "role": "driver",
        "disabled": False,

        "email_verified": False,
        "phone_verified": False,

        "points_balance": 0,
        "points_initialized": False,

        "email_verification_token_hash": token_hash,
        "email_verification_expires_at": now + timedelta(hours=24),
        "verification_email_sent_at": now,
        "verification_email_sends": 1,

        "phone_otp_hash": sms_otp_hash,
        "phone_otp_expires_at": now + timedelta(minutes=5),
        "phone_otp_attempts": 0,
        "phone_otp_sent_at": now,

        "last_login": None,
        "created_at": now,
        "created_by": "public_registration"
    }

    try:
        # Send existing email verification
        _send_verification_email(
            email,
            username,
            raw_token,
            str(request.base_url).rstrip("/")
        )

        # Send new SMS OTP
        send_textbee_otp(phone_number, sms_otp)

    except Exception as exc:
        print(
            f"[driver registration] Verification delivery failed "
            f"for {username}: {type(exc).__name__}: {exc}"
        )

        return JSONResponse(
            {
                "error": "Could not send verification email or SMS. Please try again later."
            },
            status_code=503
        )

    users_collection.insert_one(user_doc)

    log_action(
        username,
        "driver_registration",
        "Public driver registration; email and SMS verification sent"
    )

    return {
        "success": True,
        "pending_verification": True,
        "message": "Registration successful. Please verify your email and mobile number."
    }

@app.post("/api/driver/verify-phone")
def verify_driver_phone(
    phone_number: str = Form(...),
    otp: str = Form(...)
):
    try:
        phone_number = normalize_ph_mobile(phone_number)
    except ValueError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=400
        )

    if not re.fullmatch(r"[0-9]{6}", otp):
        return JSONResponse(
            {"error": "Enter a valid six-digit OTP."},
            status_code=400
        )

    user = users_collection.find_one({
        "phone_number": phone_number,
        "role": "driver"
    })

    if not user:
        return JSONResponse(
            {"error": "Account not found."},
            status_code=404
        )

    if user.get("phone_verified") is True:
        return {
            "success": True,
            "message": "Mobile number is already verified."
        }


    now = datetime.now(timezone.utc)
    if user.get("phone_otp_attempts", 0) >= 5:
            return JSONResponse(
                {"error": "Too many incorrect attempts. Please request a new OTP."},
                status_code=429
            )
    expires_at = user.get("phone_otp_expires_at")

    if not expires_at:
        return JSONResponse(
            {"error": "otp_expired"},
            status_code=400
        )

    # MongoDB may return a naive datetime.
    # Treat it as UTC.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if now > expires_at:
        return JSONResponse(
            {"error": "otp_expired"},
            status_code=400
        )

    submitted_hash = hashlib.sha256(
        otp.encode("utf-8")
    ).hexdigest()

    if not hmac.compare_digest(
        submitted_hash,
        user.get("phone_otp_hash", "")
    ):
        users_collection.update_one(
            {"_id": user["_id"]},
            {"$inc": {"phone_otp_attempts": 1}}
        )

        return JSONResponse(
            {"error": "Incorrect OTP. Please try again."},
            status_code=400
        )

    users_collection.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "phone_verified": True,
                "phone_verified_at": now
            },
            "$unset": {
                "phone_otp_hash": "",
                "phone_otp_expires_at": "",
                "phone_otp_attempts": ""
            }
        }
    )

    log_action(
        user["username"],
        "phone_verification",
        "Driver mobile number verified"
    )

    return {
        "success": True,
        "message": "Mobile number successfully verified."
    }
class DriverLoginRequest(BaseModel):
    username: str
    password: str

@app.get("/api/driver/logout")
async def driver_logout(request: Request):
    request.session.clear()

    return RedirectResponse(
        url="http://localhost:8000/driver/",
        status_code=303
    )
@app.post("/api/driver/login")
async def driver_login(
    request: Request,
    data: DriverLoginRequest
):
    username = data.username.strip()
    password = data.password

    if not username or not password:
        return JSONResponse(
            {"error": "Username and password are required."},
            status_code=400
        )

    user = users_collection.find_one({
        "username": username,
        "role": "driver"
    })

    if not user:
        return JSONResponse(
            {"error": "Invalid username or password"},
            status_code=401
        )

    if user.get("disabled", False):
        return JSONResponse(
            {"error": "account_disabled"},
            status_code=403
        )

    if user.get("email_verified", False) is not True:
        return JSONResponse(
            {"error": "email_not_verified"},
            status_code=403
        )
    if user.get("phone_verified", False) is not True:
        return JSONResponse(
            {"error": "phone_not_verified"},
            status_code=403
    )
    if not verify_password(
        password,
        user.get("password", "")
    ):
        return JSONResponse(
            {"error": "Invalid username or password"},
            status_code=401
        )

    users_collection.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "last_login": datetime.now(timezone.utc)
            }
        }
    )

    request.session["user"] = {
        "username": user["username"],
        "role": "driver",
        "name": user.get("name", user["username"])
    }

    log_action(username, "driver_login")

    return JSONResponse({
        "success": True,
        "message": "Driver login successful",
        "redirect": "violations.html"
    })
@app.get("/api/driver/profile")
def get_driver_profile(request: Request):
    driver = require_driver(request)

    return {
        "success": True,
        "profile": {
            "name": driver.get("name", ""),
            "username": driver.get("username", ""),
            "email": driver.get("email", ""),
            "mobile": driver.get("mobile", ""),
            "points_balance": driver.get("points_balance", 0)
        }
    }



def _send_verification_email(
    email: str,
    username: str,
    raw_token: str,
    request_base_url: str,
    temporary_password: str = None
) -> str:
    """Send an email-confirmation link and, optionally, an Enforcer temporary password."""

    smtp_username = os.getenv("SMTP_USERNAME", "").strip()
    smtp_password = os.getenv("SMTP_APP_PASSWORD", "").replace(" ", "").strip()
    from_email = os.getenv("SMTP_FROM_EMAIL", smtp_username).strip()

    if not smtp_username or not smtp_password or not from_email:
        raise RuntimeError(
            "SMTP_USERNAME, SMTP_APP_PASSWORD, and SMTP_FROM_EMAIL are required"
        )

    app_base_url = os.getenv("APP_BASE_URL", request_base_url).rstrip("/")
    verification_url = f"{app_base_url}/verify-email?token={raw_token}"

    message = EmailMessage()
    message["From"] = from_email
    message["To"] = email

    # Enforcer email: include temporary password
    if temporary_password:
        message["Subject"] = "Your TrafficSense Enforcer Account"
        email_body = (
            f"Hello {username},\n\n"
            "An Enforcer account has been created for you in TrafficSense.\n\n"
            "YOUR ACCOUNT DETAILS\n"
            "-----------------------------------\n"
            f"Username: {username}\n"
            f"Temporary Password: {temporary_password}\n"
            "-----------------------------------\n\n"
            "IMPORTANT SECURITY REMINDER:\n"
            "This is a temporary password. Do not share it with anyone, "
            "including other personnel. Keep it confidential and change it "
            "immediately after your first login.\n\n"
            "Before logging in, confirm your email address using the link below:\n\n"
            f"{verification_url}\n\n"
            "This verification link expires in 24 hours and can only be used once. "
            "You cannot log in until your email address has been verified.\n\n"
            "If you were not expecting this account, please contact your system administrator.\n\n"
            "TrafficSense"
        )

    # Admin email: verification link only
    else:
        message["Subject"] = "Confirm your TrafficSense account email"
        email_body = (
            f"Hello {username},\n\n"
            "Someone registered a TrafficSense account using this email address. "
            "Confirm that you own this email address by opening the link below:\n\n"
            f"{verification_url}\n\n"
            "This link expires in 24 hours and can be used only once. Until you confirm, "
            "you cannot log in. If you were not expecting this message, you can ignore it.\n\n"
            "TrafficSense"
        )

    message.set_content(email_body)

    with smtplib.SMTP(
        os.getenv("SMTP_HOST", "smtp.gmail.com"),
        int(os.getenv("SMTP_PORT", "587")),
        timeout=20
    ) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(smtp_username, smtp_password)
        server.send_message(message)

    return verification_url



def _send_driver_notification_email(
    driver_username: str,
    subject: str,
    notification_message: str
):
    """Send a TrafficSense notification to a verified driver by email."""

    try:
        driver = users_collection.find_one({
            "username": driver_username,
            "role": "driver",
            "disabled": {"$ne": True},
            "email_verified": True
        })

        if not driver:
            print(f"Email skipped: driver {driver_username} not found or not verified.")
            return

        email = driver.get("email", "").strip()

        if not email:
            print(f"Email skipped: no email address for {driver_username}.")
            return

        smtp_username = os.getenv("SMTP_USERNAME", "").strip()
        smtp_password = os.getenv("SMTP_APP_PASSWORD", "").replace(" ", "").strip()
        from_email = os.getenv("SMTP_FROM_EMAIL", smtp_username).strip()
        smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))

        if not smtp_username or not smtp_password or not from_email:
            raise RuntimeError("Gmail SMTP settings are incomplete.")

        driver_url = os.getenv(
    "DRIVER_WEBSITE_URL",
    "http://127.0.0.1:5500"
).rstrip("/")

        driver_name = (
            driver.get("name")
            or driver.get("full_name")
            or driver_username
        )

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = from_email
        message["To"] = email

        message.set_content(
            f"Hello {driver_name},\n\n"
            f"{notification_message}\n\n"
            "Please log in to your TrafficSense account to view "
            "the complete notification and related information.\n\n"
            f"TrafficSense Driver Website: {driver_url}\n\n"
            "Thank you,\n"
            "TrafficSense Team"
        )

        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_username, smtp_password)
            server.send_message(message)

        print(f"Email notification successfully sent to {email}")

    except Exception as e:
        print(f"Failed to send driver notification email: {e}")

@app.get("/verify-email", response_class=HTMLResponse)
def verify_email_page(request: Request, token: str = ""):
    if not token or len(token) > 256:
        return templates.TemplateResponse(request=request, name="verify_email.html", context={"state": "invalid", "message": "This confirmation link is invalid or incomplete."}, status_code=400)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    pending = users_collection.find_one({
        "email_verification_token_hash": token_hash,
        "email_verification_expires_at": {"$gt": now},
        "email_verified": False,
    }, {"_id": 0, "username": 1})
    if not pending:
        return templates.TemplateResponse(request=request, name="verify_email.html", context={"state": "invalid", "message": "This confirmation link is expired, invalid, or has already been used."}, status_code=400)
    return templates.TemplateResponse(request=request, name="verify_email.html", context={"state": "confirm", "token": token, "username": pending.get("username", "your account"), "message": "Confirm your email address to activate your TrafficSense login."})

@app.post("/verify-email", response_class=HTMLResponse)
def verify_email_submit(
    request: Request,
    token: str = Form(...)

):
    if not token or len(token) > 256:
        return templates.TemplateResponse(
            request=request,
            name="verify_email.html",
            context={
                "state": "invalid",
                "message": "This confirmation link is invalid or incomplete."
            },
            status_code=400
        )

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    # Find the account before confirming it, so we know its role.
    pending_user = users_collection.find_one({
        "email_verification_token_hash": token_hash,
        "email_verification_expires_at": {"$gt": now},
        "email_verified": False,
    }, {
        "_id": 0,
        "username": 1,
        "role": 1
    })

    if not pending_user:
        return templates.TemplateResponse(
            request=request,
            name="verify_email.html",
            context={
                "state": "invalid",
                "message": "This confirmation link is expired, invalid, or has already been used."
            },
            status_code=400
        )

    result = users_collection.update_one(
        {
            "email_verification_token_hash": token_hash,
            "email_verification_expires_at": {"$gt": now},
            "email_verified": False,
        },
        {
            "$set": {
                "email_verified": True,
                "email_verified_at": now
            },
            "$unset": {
                "email_verification_token_hash": "",
                "email_verification_expires_at": ""
            }
        }
    )

    if result.modified_count != 1:
        return templates.TemplateResponse(
            request=request,
            name="verify_email.html",
            context={
                "state": "invalid",
                "message": "This confirmation link is expired, invalid, or has already been used."
            },
            status_code=400
        )

    username = pending_user.get("username", "unknown")
    role = pending_user.get("role", "").lower()

    # Select the correct login page based on account role.
    # if role == "driver":
    #     login_url = DRIVER_WEBSITE_URL
    # elif role in ["admin", "enforcer"]:
    #     login_url = ADMIN_WEBSITE_URL
    # else:
    #     login_url = ADMIN_WEBSITE_URL
    # Select the correct login page based on account role.
    if role == "driver":
        login_url = f"{DRIVER_WEBSITE_URL}/index.html?showLogin=true"
    elif role in ["admin", "enforcer"]:
        login_url = ADMIN_WEBSITE_URL
    else:
        login_url = ADMIN_WEBSITE_URL

    log_action(username, "verify_email")

    return templates.TemplateResponse(
        request=request,
        name="verify_email.html",
        context={
            "state": "success",
            "message": "Your email is confirmed. Your account is ready; you can now log in to TrafficSense.",
            "login_url": login_url
        }
    )

@app.post("/api/users/{username}/resend-confirmation")
def resend_confirmation(username: str, request: Request):
    actor = require_login(request)
    if not actor or actor.get("role") != "admin":
        return JSONResponse({"error": "Unauthorized"}, status_code=403)
    target = users_collection.find_one({"username": username})
    if not target:
        return JSONResponse({"error": "User not found"}, status_code=404)
    if target.get("email_verified", True):
        return JSONResponse({"error": "This account's email is already verified"}, status_code=400)
    email = (target.get("email") or "").strip().lower()
    if not email:
        return JSONResponse({"error": "This account has no email address"}, status_code=400)
    now = datetime.now(timezone.utc)
    sent_at = target.get("verification_email_sent_at")
    if sent_at and sent_at.tzinfo is None:
        sent_at = sent_at.replace(tzinfo=timezone.utc)
    if sent_at and (now - sent_at).total_seconds() < 60:
        return JSONResponse({"error": "Please wait at least 60 seconds before resending the confirmation email"}, status_code=429)
    window_start = now - timedelta(hours=1)
    if sent_at and sent_at >= window_start and int(target.get("verification_email_sends", 0)) >= 5:
        return JSONResponse({"error": "Confirmation email limit reached. Try again in an hour"}, status_code=429)
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    try:
        _send_verification_email(email, username, raw_token, str(request.base_url).rstrip("/"))
    except Exception as exc:
        print(f"[email verification] Resend failed for {username}: {type(exc).__name__}: {exc}")
        return JSONResponse({"error": "Could not send confirmation email. Check Gmail SMTP environment settings and try again."}, status_code=503)

    send_count = int(target.get("verification_email_sends", 0)) + 1 if sent_at and sent_at >= window_start else 1
    users_collection.update_one({"username": username, "email_verified": False}, {"$set": {
        "email_verification_token_hash": token_hash,
        "email_verification_expires_at": now + timedelta(hours=24),
        "verification_email_sent_at": now,
        "verification_email_sends": send_count,
    }})
    log_action(actor["username"], "resend_email_confirmation", username)
    return {"success": True, "message": f"Confirmation email resent to {email}"}

def _active_admin_count(exclude_username=None):
    query = {"role": "admin", "disabled": {"$ne": True}}
    if exclude_username:
        query["username"] = {"$ne": exclude_username}
    return users_collection.count_documents(query)

@app.patch("/api/users/{username}")
def update_user(
    username: str,
    request: Request,
    name: str = Form(...),
    email: str = Form(""),
    role: str = Form(...),
):
    actor = require_login(request)
    if not actor or actor.get("role") != "admin":
        return {"error": "Unauthorized"}

    target = users_collection.find_one({"username": username})
    if not target:
        return {"error": "User not found"}
    name = name.strip()
    email = email.strip()
    if not name:
        return {"error": "Name is required"}
    if target.get("email_verified", True) is False and email.lower() != (target.get("email") or "").lower():
        return {"error": "This account's email is still pending confirmation. Resend the confirmation link before changing its email."}
    if role not in ["admin", "enforcer", "driver"]:
        return {"error": "Invalid role"}
    if username == actor.get("username") and role != "admin":
        return {"error": "You cannot remove your own admin role"}
    if target.get("role") == "admin" and role != "admin" and _active_admin_count(exclude_username=username) == 0:
        return {"error": "Cannot demote the last active admin"}
    users_collection.update_one(
        {"username": username},
        {"$set": {"name": name, "email": email, "role": role}}
    )
    log_action(actor["username"], "update_user", f"{username}: name/email/role updated; role={role}")
    return {"success": True, "message": f"User {username} updated"}

@app.post("/api/users/{username}/reset-password")
def reset_user_password(
    username: str,
    request: Request,
    password: str = Form(...),
):
    actor = require_login(request)
    if not actor or actor.get("role") != "admin":
        return {"error": "Unauthorized"}
    if len(password) < 8:
        return {"error": "Password must be at least 8 characters"}
    target = users_collection.find_one({"username": username})
    if not target:
        return {"error": "User not found"}

    users_collection.update_one(
        {"username": username},
        {"$set": {"password": hash_password(password)}}
    )
    log_action(actor["username"], "reset_user_password", username)
    return {"success": True, "message": f"Password reset for {username}"}

@app.post("/api/users/{username}/toggle-status")
def toggle_user_status(username: str, request: Request):
    actor = require_login(request)
    if not actor or actor.get("role") != "admin":
        return {"error": "Unauthorized"}
    if username == actor.get("username"):
        return {"error": "You cannot disable your own account"}

    target = users_collection.find_one({"username": username})
    if not target:
        return {"error": "User not found"}
    currently_disabled = target.get("disabled", False) is True
    will_disable = not currently_disabled
    if will_disable and target.get("role") == "admin" and _active_admin_count(exclude_username=username) == 0:
        return {"error": "Cannot disable the last active admin"}

    users_collection.update_one(
        {"username": username},
        {"$set": {"disabled": will_disable}}
    )
    action = "disable_user" if will_disable else "enable_user"
    log_action(actor["username"], action, username)
    return {"success": True, "disabled": will_disable, "message": f"User {username} {'disabled' if will_disable else 'enabled'}"}

@app.delete("/api/users/{username}")
def delete_user(username: str, request: Request):
    actor = require_login(request)
    if not actor or actor.get("role") != "admin":
        return {"error": "Unauthorized"}
    if username == actor.get("username"):
        return {"error": "Cannot delete your own account"}
    target = users_collection.find_one({"username": username})
    if not target:
        return {"error": "User not found"}
    if target.get("role") == "admin" and not target.get("disabled") and _active_admin_count(exclude_username=username) == 0:
        return {"error": "Cannot delete the last active admin"}

    users_collection.delete_one({"username": username})
    log_action(actor["username"], "delete_user", username)
    return {"success": True, "message": f"User {username} deleted"}

@app.get("/api/users")
def get_users(request: Request):
    actor = require_login(request)
    if not actor or actor.get("role") != "admin":
        return JSONResponse({"error": "Unauthorized"}, status_code=403)

    users = []

    for doc in users_collection.find({}, {"_id": 0, "password": 0}):
        last_login = doc.get("last_login")

        if isinstance(last_login, datetime):
            last_login = last_login.isoformat()

        username = doc.get("username", "")
        role = doc.get("role", "enforcer")

        # Check if the driver has a verified registered plate.
        has_verified_plate = False

        if role == "driver":
            has_verified_plate = bool(
                driver_plate_registrations_collection.find_one({
                    "driver_username": username,
                    "status": "Verified"
                })
            )

        users.append({
            "username": username,
            "name": doc.get("name", ""),
            "email": doc.get("email", ""),
            "role": role,
            "disabled": bool(doc.get("disabled", False)),
            "email_verified": bool(doc.get("email_verified", True)),
            "last_login": last_login,

            # Driver points information
            "points_balance": doc.get("points_balance", 0),
            "points_initialized": bool(
                doc.get("points_initialized", False)
            ),
            "has_verified_plate": has_verified_plate,
        })

    return users

# ==========================================================
# DRIVER PLATE REGISTRATIONS
# ==========================================================

# Store OR/CR documents outside publicly mounted directories.
PRIVATE_DOCUMENT_DIR = (
    Path(__file__).resolve().parent
    / "private_documents"
    / "driver_orcr"
)

PRIVATE_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)

MAX_ORCR_SIZE = 10 * 1024 * 1024  # 10 MB

ALLOWED_ORCR_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/pdf": ".pdf",
}


def normalize_plate_number(value: str) -> str:
    """Normalize spacing and capitalization for plate comparisons."""
    return re.sub(r"\s+", "", value.strip().upper())


def registration_to_dict(doc: dict) -> dict:
    """Convert a MongoDB registration document to JSON-safe data."""

    submitted_at = doc.get("submitted_at")
    reviewed_at = doc.get("reviewed_at")

    return {
        "id": str(doc["_id"]),
        "driver_username": doc.get("driver_username", ""),
        "driver_name": doc.get("driver_name", ""),
        "driver_email": doc.get("driver_email", ""),
        "plate_number": doc.get("plate_number", ""),
        "status": doc.get("status", "Pending"),
        "submitted_at": (
            submitted_at.isoformat()
            if isinstance(submitted_at, datetime)
            else None
        ),
        "reviewed_at": (
            reviewed_at.isoformat()
            if isinstance(reviewed_at, datetime)
            else None
        ),
        "reviewed_by": doc.get("reviewed_by"),
        "rejection_reason": doc.get("rejection_reason"),
    }




@app.get("/api/driver/notifications")
def get_driver_notifications(request: Request):
    driver = require_driver(request)

    username = driver["username"]

    notifications = list(
        notifications_collection.find({
            "driver_username": username
        })
        .sort("created_at", -1)
        .limit(50)
    )

    unread_count = notifications_collection.count_documents({
        "driver_username": username,
        "is_read": False
    })

    return {
        "success": True,
        "unread_count": unread_count,
        "notifications": [
            {
                "id": str(item["_id"]),
                "title": item.get("title", "Traffic Violation Notice"),
                "message": item.get("message", ""),
                "violation_type": item.get("violation_type", ""),
                "plate_number": item.get("plate_number", ""),
                "location": item.get("location", ""),
                "violation_id": item.get("violation_id", ""),
                "created_at": (
                    item["created_at"].isoformat()
                    if isinstance(item.get("created_at"), datetime)
                    else None
                ),
                "is_read": item.get("is_read", False)
            }
            for item in notifications
        ]
    }


@app.post("/api/driver/notifications/{notification_id}/read")
def mark_driver_notification_read(
    notification_id: str,
    request: Request
):
    driver = require_driver(request)

    try:
        object_id = ObjectId(notification_id)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid notification ID."
        )

    result = notifications_collection.update_one(
        {
            "_id": object_id,
            "driver_username": driver["username"]
        },
        {
            "$set": {"is_read": True}
        }
    )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Notification not found."
        )

    unread_count = notifications_collection.count_documents({
        "driver_username": driver["username"],
        "is_read": False
    })

    return {
        "success": True,
        "message": "Notification marked as read.",
        "unread_count": unread_count
    }
# ----------------------------------------------------------
# DRIVER: SUBMIT A PLATE REGISTRATION
# ----------------------------------------------------------

@app.post("/api/driver/plates")
async def submit_driver_plate(
    request: Request,
    plate_number: str = Form(...),
    document: UploadFile = File(...),
):
    driver = require_driver(request)

    plate_number = plate_number.strip().upper()
    normalized_plate = normalize_plate_number(plate_number)

    if not normalized_plate:
        raise HTTPException(
            status_code=400,
            detail="Plate number is required."
        )

    if len(normalized_plate) < 3 or len(normalized_plate) > 15:
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid plate number."
        )

    if not re.fullmatch(r"[A-Z0-9-]+", normalized_plate):
        raise HTTPException(
            status_code=400,
            detail="Plate number may contain only letters, numbers, and hyphens."
        )

    # Check the uploaded file's declared content type.
    content_type = (document.content_type or "").lower()

    if content_type not in ALLOWED_ORCR_TYPES:
        raise HTTPException(
            status_code=400,
            detail="OR/CR must be a JPG, PNG, or PDF file."
        )

    # Read at most 10 MB plus one byte to detect oversized uploads.
    file_content = await document.read(MAX_ORCR_SIZE + 1)

    if not file_content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded document is empty."
        )

    if len(file_content) > MAX_ORCR_SIZE:
        raise HTTPException(
            status_code=413,
            detail="The OR/CR file must not exceed 10 MB."
        )

    # Do not trust the uploaded filename.
    filename = f"{uuid4().hex}{ALLOWED_ORCR_TYPES[content_type]}"
    document_path = PRIVATE_DOCUMENT_DIR / filename

    # Basic file-signature validation prevents a renamed file from
    # being accepted solely because of its declared content type.
    if content_type == "application/pdf":
        valid_signature = file_content.startswith(b"%PDF-")
    elif content_type == "image/jpeg":
        valid_signature = file_content.startswith(b"\xff\xd8\xff")
    else:
        valid_signature = file_content.startswith(b"\x89PNG\r\n\x1a\n")

    if not valid_signature:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file does not match its declared file type."
        )

    now = datetime.now(timezone.utc)

    registration = {
        "driver_username": driver["username"],
        "driver_name": driver.get("name", driver["username"]),
        "driver_email": driver.get("email", ""),
        "plate_number": plate_number,
        "plate_number_normalized": normalized_plate,
        "document_filename": filename,
        "document_content_type": content_type,
        "status": "Pending",
        "submitted_at": now,
        "reviewed_at": None,
        "reviewed_by": None,
        "rejection_reason": None,
    }

    # Check for an existing registration before writing the document.
    existing = driver_plate_registrations_collection.find_one({
        "plate_number_normalized": normalized_plate
    })

    if existing:
        raise HTTPException(
            status_code=409,
            detail=(
                "This plate number already has a registration record. "
                "Contact an administrator if you believe this is incorrect."
            )
        )

    # Save privately, then insert the corresponding database record.
    # Clean up the file if the database insert fails.
    try:
        with open(document_path, "xb") as file:
            file.write(file_content)

        result = driver_plate_registrations_collection.insert_one(
            registration
        )
        create_admin_notification(
    "New Plate Registration",
    f"Driver {registration['driver_name']} submitted plate {plate_number} for verification.",
    "plate"
)
        broadcast_violation({
    "event": "new_plate_registration",
    "registration_id": str(result.inserted_id),
    "plate_number": plate_number
})
    except DuplicateKeyError:
        document_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=409,
            detail="This plate number already has a registration record."
        )

    except Exception:
        document_path.unlink(missing_ok=True)
        raise

    log_action(
        driver["username"],
        "submit_driver_plate",
        f"Registration ID: {result.inserted_id}; plate: {plate_number}"
    )

    return {
        "success": True,
        "message": "Plate registration submitted. It is now pending admin review.",
        "registration": {
            "id": str(result.inserted_id),
            "plate_number": plate_number,
            "status": "Pending",
        },
    }


# ----------------------------------------------------------
# DRIVER: VIEW ONLY THEIR OWN REGISTRATIONS
# ----------------------------------------------------------

@app.get("/api/driver/plates")
def get_my_driver_plates(request: Request):

    driver = require_driver(request)

    documents = list(
        driver_plate_registrations_collection.find({
            "driver_username": driver["username"]
        }).sort("submitted_at", -1)
    )

    return {
        "success": True,
        "registrations": [
            registration_to_dict(doc)
            for doc in documents
        ],
    }


@app.get("/api/driver/violations")
def get_my_driver_violations(request: Request):
    driver = require_driver(request)

    if not driver:
        return JSONResponse(
            {"error": "Unauthorized"},
            status_code=401
        )

    # Get this driver's verified plates.
    registrations = list(
        driver_plate_registrations_collection.find({
            "driver_username": driver["username"],
            "status": "Verified"
        })
    )

    verified_plates = {
        normalize_plate_number(doc.get("plate_number", ""))
        for doc in registrations
        if doc.get("plate_number")
    }

    if not verified_plates:
        return {
            "success": True,
            "violations": []
        }

    # Retrieve confirmed violations.
    documents = list(
        violations_collection.find({
            "review_status": "Confirmed"
        }).sort("timestamp", -1)
    )

    results = []

    for doc in documents:
        # Prefer the corrected plate over the original OCR plate.
        plate_number = (
            doc.get("plate")
            or doc.get("plate_text")
            or doc.get("ocr_plate_text")
            or ""
        )

        normalized_plate = normalize_plate_number(plate_number)

        # Only include violations matching this driver's verified plates.
        if normalized_plate not in verified_plates:
            continue

        timestamp = doc.get("timestamp")

        if hasattr(timestamp, "strftime"):
            date_str = timestamp.strftime("%Y-%m-%d")
            time_str = timestamp.strftime("%I:%M:%S %p")
        else:
            date_str = doc.get("date", "—")
            time_str = doc.get("time", "—")

        image_path = doc.get("image_path")

        image_url = (
            f"/captured_violations/{os.path.basename(image_path)}"
            if image_path else None
        )

        results.append({
            "id": str(doc["_id"]),
            "violation_type": doc.get("violation_type")
                or doc.get("type", "Unknown"),
            "plate_number": plate_number,
            "date": date_str,
            "time": time_str,
            "location": doc.get("address", "Unknown location"),
            "image_url": image_url,
            "speed": doc.get("speed"),
            "review_status": doc.get("review_status"),
            "fine_amount": doc.get("fine_amount", get_demo_fine_amount(doc)),
            "payment_status": doc.get("payment_status", "Unpaid"),
            "due_date": doc.get("due_date"),
            "paid_at": doc.get("paid_at")
        })

    return {
        "success": True,
        "violations": results
    }



# ----------------------------------------------------------
# ADMIN: LIST REGISTRATIONS
# ----------------------------------------------------------


@app.get("/api/registered-plates")
def get_registered_plates(
    request: Request,
    status: str = Query("all"),
):
    admin, error = require_admin(request)

    if error:
        return error

    allowed_statuses = {
        "all",
        "Pending",
        "Verified",
        "Rejected",
    }

    if status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="Invalid registration status."
        )

    query = {}

    if status != "all":
        query["status"] = status

    documents = list(
        driver_plate_registrations_collection.find(query)
        .sort("submitted_at", -1)
        .limit(500)
    )

    # Retrieve confirmed violations once.
    violation_documents = list(
    violations_collection.find({
        "review_status": {
            "$in": ["Confirmed", "Dismissed"]
        }
    }).sort("timestamp", -1)
)

    # Group violations by normalized plate number.
    violations_by_plate = {}

    for violation in violation_documents:
        plate_number = (
            violation.get("plate")
            or violation.get("plate_text")
            or violation.get("ocr_plate_text")
            or ""
        )

        normalized_plate = normalize_plate_number(plate_number)

        if not normalized_plate:
            continue

        violation_type = (
            violation.get("violation_type")
            or violation.get("type")
            or "Other Violation"
        )

        violation_data = {
            "id": str(violation["_id"]),
            "violation_type": violation_type.replace(
                "_", " "
            ).title(),
            "plate_number": plate_number,
            "review_status": violation.get(
                "review_status", "Confirmed"
            ),
            "fine_amount": violation.get(
                "fine_amount",
                get_demo_fine_amount(violation)
            ),
            "payment_status": violation.get(
                "payment_status", "Unpaid"
            ),
            "payment_reference": violation.get(
                "payment_reference"
            ),
            "due_date": violation.get("due_date"),
            "paid_at": (
                violation["paid_at"].isoformat()
                if hasattr(violation.get("paid_at"), "isoformat")
                else None
            ),
            "date": (
                violation["timestamp"].isoformat()
                if hasattr(violation.get("timestamp"), "isoformat")
                else str(violation.get("timestamp", ""))
            ),
            "location": violation.get("location", ""),
            "image_url": (
                violation.get("image_url")
                or violation.get("evidence_image")
                or ""
            )
        }

        violations_by_plate.setdefault(
            normalized_plate, []
        ).append(violation_data)

    # Attach matching violations to each registered plate.
    registrations = []

    for doc in documents:
        registration = registration_to_dict(doc)

        plate_number = registration.get("plate_number", "")
        normalized_plate = normalize_plate_number(plate_number)

        plate_violations = violations_by_plate.get(
            normalized_plate, []
        )

        registration["violations"] = plate_violations
        registration["violation_count"] = len(plate_violations)

        registrations.append(registration)

    return {
        "success": True,
        "registrations": registrations,
    }


@app.get("/api/registered-plates/{registration_id}/violations")
def get_registered_plate_violations(
    registration_id: str,
    request: Request
):
    admin, error = require_admin(request)

    if error:
        return error

    # Validate registration ID.
    try:
        registration_object_id = ObjectId(registration_id)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid registration ID."
        )

    # Find the registered plate.
    registration = driver_plate_registrations_collection.find_one({
        "_id": registration_object_id
    })

    if not registration:
        raise HTTPException(
            status_code=404,
            detail="Plate registration not found."
        )

    plate_number = registration.get("plate_number", "")
    normalized_plate = normalize_plate_number(plate_number)

    if not normalized_plate:
        return {
            "success": True,
            "registration": registration_to_dict(registration),
            "violations": [],
            "total": 0,
            "confirmed_count": 0,
            "pending_count": 0,
            "dismissed_count": 0
        }

    # Match the complete plate number while ignoring whitespace
    # and letter case. Punctuation remains significant.
    plate_pattern = (
        r"^\s*"
        + r"\s*".join(re.escape(char) for char in normalized_plate)
        + r"\s*$"
    )

    # Find violations associated with this exact plate.
    documents = list(
        violations_collection.find({
            "$or": [
                {
                    "plate_text": {
                        "$regex": plate_pattern,
                        "$options": "i"
                    }
                },
                {
                    "plate": {
                        "$regex": plate_pattern,
                        "$options": "i"
                    }
                }
            ]
        })
        .sort("timestamp", -1)
        .limit(500)
    )

    type_map = {
        "no_helmet": "No Helmet",
        "overspeeding": "Overspeeding",
        "no_plate": "No Plate"
    }

    # Get existing driver notifications to show notification status.
    violation_ids = [
        str(doc["_id"]) for doc in documents
    ]

    existing_notifications = notifications_collection.find({
        "driver_username": registration.get("driver_username"),
        "violation_id": {"$in": violation_ids}
    })

    notified_violation_ids = {
        notification.get("violation_id")
        for notification in existing_notifications
    }

    results = []

    for doc in documents:

        timestamp = doc.get("timestamp")

        if isinstance(timestamp, datetime):
            date_str = timestamp.strftime("%Y-%m-%d")
            time_str = timestamp.strftime("%I:%M:%S %p")
            timestamp_iso = timestamp.isoformat()
        else:
            date_str = doc.get("date", "—")
            time_str = doc.get("time", "—")
            timestamp_iso = None

        raw_type = (
            doc.get("violation_type")
            or doc.get("type")
        )

        display_type = type_map.get(
            raw_type,
            raw_type or "Unknown"
        )

        image_path = doc.get("image_path")

        image_url = (
            f"/captured_violations/{os.path.basename(image_path)}"
            if image_path else None
        )

        confidence = doc.get("confidence")

        if isinstance(confidence, (int, float)) and confidence <= 1:
            confidence = round(confidence * 100, 1)

        violation_id = str(doc["_id"])

        review_status = doc.get("review_status", "Pending")
        payment_status = doc.get("payment_status", "Unpaid")

        fine_amount = doc.get(
            "fine_amount",
            get_demo_fine_amount(doc)
        )

        paid_at = doc.get("paid_at")
        paid_at_iso = (
            paid_at.isoformat()
            if isinstance(paid_at, datetime)
            else None
        )

        results.append({
            "id": violation_id,
            "type": display_type,
            "plate": doc.get("plate_text") or doc.get("plate"),
            "ocr_plate": doc.get("ocr_plate_text"),
            "plate_corrected": bool(
                doc.get("plate_corrected", False)
            ),
            "plate_correction_reason": doc.get(
                "plate_correction_reason"
            ),
            "plate_corrected_by": doc.get(
                "plate_corrected_by"
            ),
            "track_id": doc.get("track_id"),
            "date": date_str,
            "time": time_str,
            "timestamp": timestamp_iso,
            "confidence": confidence,
            "speed": doc.get("speed"),
            "review_status": review_status,
            "fine_amount": fine_amount,
            "payment_status": payment_status,
            "payment_reference": doc.get("payment_reference"),
            "due_date": doc.get("due_date"),
            "paid_at": paid_at_iso,
            "reviewed_by": doc.get("reviewed_by"),
            "address": doc.get("address"),
            "location": doc.get("address") or "Unknown location",
            "camera": doc.get("camera"),
            "lat": doc.get("lat"),
            "lng": doc.get("lng"),
            "image_url": image_url,
            "notification_sent": (
                violation_id in notified_violation_ids
            )
        })

    return {
        "success": True,
        "registration": registration_to_dict(registration),
        "violations": results,
        "total": len(results),
        "confirmed_count": sum(
            1 for item in results
            if item["review_status"] == "Confirmed"
        ),
        "pending_count": sum(
            1 for item in results
            if item["review_status"] == "Pending"
        ),
        "dismissed_count": sum(
            1 for item in results
            if item["review_status"] == "Dismissed"
        )
    }


# ----------------------------------------------------------
# ADMIN: VIEW A PRIVATE OR/CR DOCUMENT
# ----------------------------------------------------------

@app.get("/api/registered-plates/{registration_id}/document")
def get_registration_document(
    registration_id: str,
    request: Request,
):

    admin, error = require_admin(request)

    if error:
        return error

    try:
        object_id = ObjectId(registration_id)
    except InvalidId:
        raise HTTPException(
            status_code=400,
            detail="Invalid registration ID."
        )

    registration = driver_plate_registrations_collection.find_one({
        "_id": object_id
    })

    if not registration:
        raise HTTPException(
            status_code=404,
            detail="Registration not found."
        )

    filename = registration.get("document_filename", "")

    # Only accept generated filenames with the expected extensions.
    if not re.fullmatch(
        r"[a-f0-9]{32}\.(jpg|png|pdf)",
        filename
    ):
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    document_path = PRIVATE_DOCUMENT_DIR / filename

    if not document_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="The uploaded document could not be found."
        )

    content_type = registration.get(
        "document_content_type",
        "application/octet-stream"
    )

    return FileResponse(
        path=document_path,
        media_type=content_type,
        filename=filename,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store"},
    )


# ----------------------------------------------------------
# ADMIN: APPROVE A REGISTRATION
# ----------------------------------------------------------

@app.post("/api/registered-plates/{registration_id}/approve")
def approve_driver_plate(
    registration_id: str,
    request: Request,
):

    admin, error = require_admin(request)

    if error:
        return error

    try:
        object_id = ObjectId(registration_id)
    except InvalidId:
        raise HTTPException(
            status_code=400,
            detail="Invalid registration ID."
        )

    now = datetime.now(timezone.utc)

    result = driver_plate_registrations_collection.update_one(
        {
            "_id": object_id,
            "status": "Pending",
        },
        {
            "$set": {
                "status": "Verified",
                "reviewed_at": now,
                "reviewed_by": admin["username"],
                "rejection_reason": None,
            }
        }
    )

    if result.matched_count == 0:
        existing = driver_plate_registrations_collection.find_one({
            "_id": object_id
        })

        if not existing:
            raise HTTPException(
                status_code=404,
                detail="Registration not found."
            )

        raise HTTPException(
            status_code=409,
            detail="Only pending registrations can be approved."
        )

    log_action(
        admin["username"],
        "approve_driver_plate",
        f"Registration ID: {registration_id}"
    )

    return {
        "success": True,
        "message": "Plate registration verified successfully.",
    }


# ----------------------------------------------------------
# ADMIN: REJECT A REGISTRATION
# ----------------------------------------------------------

@app.post("/api/registered-plates/{registration_id}/reject")
def reject_driver_plate(
    registration_id: str,
    request: Request,
    reason: str = Form(...),
):

    admin, error = require_admin(request)

    if error:
        return error

    reason = reason.strip()

    if not reason:
        raise HTTPException(
            status_code=400,
            detail="Please provide a reason for rejecting the registration."
        )

    if len(reason) > 500:
        raise HTTPException(
            status_code=400,
            detail="The rejection reason must not exceed 500 characters."
        )

    try:
        object_id = ObjectId(registration_id)
    except InvalidId:
        raise HTTPException(
            status_code=400,
            detail="Invalid registration ID."
        )

    now = datetime.now(timezone.utc)

    result = driver_plate_registrations_collection.update_one(
        {
            "_id": object_id,
            "status": "Pending",
        },
        {
            "$set": {
                "status": "Rejected",
                "reviewed_at": now,
                "reviewed_by": admin["username"],
                "rejection_reason": reason,
            }
        }
    )

    if result.matched_count == 0:
        existing = driver_plate_registrations_collection.find_one({
            "_id": object_id
        })

        if not existing:
            raise HTTPException(
                status_code=404,
                detail="Registration not found."
            )

        raise HTTPException(
            status_code=409,
            detail="Only pending registrations can be rejected."
        )

    log_action(
        admin["username"],
        "reject_driver_plate",
        f"Registration ID: {registration_id}; reason: {reason}"
    )

    return {
        "success": True,
        "message": "Plate registration rejected.",
    }

# ════════
@app.post("/api/users/change-password")
def change_password(
    request:      Request,
    old_password: str = Form(...),
    new_password: str = Form(...),

):

    user = require_login(request)
    if not user:
        return {"error": "Not logged in"}
    # VERIFY OLD PASSWORD
    db_user = users_collection.find_one({"username": user["username"]})
    if not db_user or not verify_password(old_password, db_user.get("password", "")):
        return {"error": "Old password is incorrect"}
    if len(new_password) < 8:
        return {"error": "New password must be at least 8 characters"}

    users_collection.update_one(
        {"username": user["username"]},
        {"$set": {"password": hash_password(new_password)}}
    )
    log_action(user["username"], "change_password")
    return {"success": True, "message": "Password changed successfully"}



@app.get("/video_feed")

def video_feed(request: Request):

    user = require_login(request)

    if not user:
        return RedirectResponse(url="/", status_code=302)
    return StreamingResponse(
        generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

@app.post("/api/local-camera/switch-source")
async def render_local_camera_switch_source(request: Request):

    user = require_login(request)

    if not user:
        raise HTTPException(status_code=401, detail="Please log in first.")

    if user.get("role") not in ("admin", "enforcer"):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to control the camera."
        )

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON request.")

    source = str(payload.get("source", "")).strip().lower()

    if source not in ("video", "cctv"):
        raise HTTPException(
            status_code=400,
            detail="Source must be 'video' or 'cctv'."
        )

    if not LOCAL_SOURCE_CONTROL_URL or not LOCAL_STREAM_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Local camera source control is not configured."
        )

    try:
        upstream = requests.post(
            LOCAL_SOURCE_CONTROL_URL,
            json={"source": source},
            headers={
                "Authorization": f"Bearer {LOCAL_STREAM_TOKEN}"
            },
            timeout=(5, 15)
        )

        if upstream.status_code != 200:
            error_text = upstream.text[:1000]

            print(
                f"[CAMERA SOURCE ERROR] "
                f"Status: {upstream.status_code}, "
                f"Response: {error_text}"
            )

            raise HTTPException(
                status_code=502,
                detail=f"Gateway error ({upstream.status_code}): {error_text}"
            )

        return upstream.json()

    except requests.RequestException as e:
        print(f"[CAMERA GATEWAY CONNECTION ERROR] {e}")

        raise HTTPException(
            status_code=502,
            detail=f"Cannot connect to the local camera gateway: {str(e)}"
        )

@app.get("/api/local-camera/video_feed")
def render_local_camera_feed(request: Request):

    user = require_login(request)

    if not user:
        return RedirectResponse(url="/", status_code=302)

    if not LOCAL_STREAM_URL or not LOCAL_STREAM_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="Local camera stream is not configured."
        )

    try:
        upstream = requests.get(
            LOCAL_STREAM_URL,
            headers={
                "Authorization": f"Bearer {LOCAL_STREAM_TOKEN}"
            },
            stream=True,
            timeout=(10, None)
        )

        if upstream.status_code != 200:
            status_code = upstream.status_code
            upstream.close()

            raise HTTPException(
                status_code=502,
                detail=f"Local stream returned HTTP {status_code}."
            )

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Cannot connect to the local TrafficSense camera."
        )

    def relay():
        try:
            for chunk in upstream.iter_content(chunk_size=8192):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    return StreamingResponse(
        relay(),
        media_type=upstream.headers.get(
            "Content-Type",
            "multipart/x-mixed-replace; boundary=frame"
        ),
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff"
        }
    )
# ==========================================
# SPEED MONITORING API
# ==========================================

@app.get("/api/speed-monitoring")
def speed_monitoring(request: Request):
    user, error = require_admin(request)

    if error:
        return error

    overspeed_types = [
        "Overspeeding",
        "overspeeding",
        "OVERSPEED",
        "OVERSPEEDING"
    ]

    total_overspeeding = ai_detected_violations_collection.count_documents({
        "is_deleted": {"$ne": True},
        "$or": [
            {"type": {"$in": overspeed_types}},
            {"violation_type": {"$in": overspeed_types}},
            {"violation_types": {"$in": overspeed_types}}
        ]
    })

    return {
        "total_overspeeding": total_overspeeding
    }
@app.get("/api/stats")
def get_stats(request: Request):
    user, error = require_admin(request)
    if error:
        return error

    active_filter = {"is_deleted": {"$ne": True}}
    deleted_filter = {"is_deleted": True}

    def count_violation(filters, values):
        return ai_detected_violations_collection.count_documents({
        **filters,
        "$or": [
            {"type": {"$in": values}},
            {"violation_type": {"$in": values}},
            {"violation_types": {"$in": values}}
        ]
    })

    # ACTIVE VIOLATIONS
    helmet = count_violation(
        active_filter,
        ("No Helmet", "no_helmet", "NO HELMET")
    )

    overspeeding = count_violation(
        active_filter,
        ("Overspeeding", "overspeeding", "OVERSPEED", "OVERSPEEDING")
    )

    plate = count_violation(
        active_filter,
        ("No Plate", "no_plate", "NO PLATE")
    )

    total = ai_detected_violations_collection.count_documents(active_filter)

    # REVIEW STATUS COUNTS
    pending_review = ai_detected_violations_collection.count_documents({
        **active_filter,
        "review_status": {"$in": ["Pending", "Pending Review"]}
    })

    confirmed = ai_detected_violations_collection.count_documents({
        **active_filter,
        "review_status": "Confirmed"
    })

    dismissed = ai_detected_violations_collection.count_documents({
        **active_filter,
        "review_status": "Dismissed"
    })

    # DELETED VIOLATIONS
    deleted_helmet = count_violation(
        deleted_filter,
        ("No Helmet", "no_helmet", "NO HELMET")
    )

    deleted_overspeeding = count_violation(
        deleted_filter,
        ("Overspeeding", "overspeeding", "OVERSPEED", "OVERSPEEDING")
    )

    deleted_plate = count_violation(
        deleted_filter,
        ("No Plate", "no_plate", "NO PLATE")
    )

    deleted_total = ai_detected_violations_collection.count_documents(
        deleted_filter
    )

    return {
        "total": total,
        "helmet": helmet,
        "overspeeding": overspeeding,
        "plate": plate,

        "pending_review": pending_review,
        "confirmed": confirmed,
        "dismissed": dismissed,

        "deleted_total": deleted_total,
        "deleted_helmet": deleted_helmet,
        "deleted_overspeeding": deleted_overspeeding,
        "deleted_plate": deleted_plate
    }



@app.get("/api/camera_stats")
def get_camera_stats(request: Request):
    user = require_login(request)
    if not user:
        return {"error": "Unauthorized"}
    with state_lock:
        return {
            "vehicles":        detection_state.get("vehicles", 0),
            "violations":      detection_state.get("violations", 0),
            "status":          detection_state["status"],
            "motorcycle":      detection_state.get("motorcycle", 0),
            "car":             detection_state.get("car", 0),
            "truck":           detection_state.get("truck", 0),
            "no_helmet_count": detection_state.get("no_helmet_count", 0),
            "avg_speed":       detection_state.get("avg_speed", 0),
        }


@app.get("/api/violations")
def get_violations(request: Request, limit: int = 200):
    user = require_login(request)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    type_map = {
        "no_helmet": "No Helmet",
        "overspeeding": "Overspeeding",
        "no_plate": "No Plate",
    }

    try:
        docs = list(
        ai_detected_violations_collection
        .find({"is_deleted": {"$ne": True}})
        .sort("timestamp", -1)
        .limit(limit)
    )
    except Exception as e:
        print(f"violations query error: {e}")
        return []

    results = []

    for d in docs:
        ts = d.get("timestamp")

        if isinstance(ts, datetime):
            date_str = ts.strftime("%Y-%m-%d")
            time_str = ts.strftime("%I:%M:%S %p")
        else:
            date_str = d.get("date", "—")
            time_str = d.get("time", "—")

        raw_type = d.get("violation_type") or d.get("type")
        display_type = type_map.get(raw_type, raw_type or "Unknown")

        image_path = d.get("image_path")
        image_url = d.get("image_url")  # Prefer Cloudinary URL

        if not image_url and image_path:
            normalized_path = os.path.normpath(image_path)
            folder_name = os.path.basename(os.path.dirname(normalized_path))
            filename = os.path.basename(normalized_path)

            if folder_name == "violations":
                image_url = f"/violations/{filename}"
            else:
                image_url = f"/captured_violations/{filename}"

        conf = d.get("confidence")
        if isinstance(conf, (int, float)) and conf <= 1:
            conf = round(conf * 100, 1)

        address = d.get("address")

        results.append({
            "id": str(d.get("_id")),
            "type": display_type,
            "plate": d.get("plate_text") or d.get("plate"),
            "ocr_plate": d.get("ocr_plate_text"),
            "plate_corrected": bool(d.get("plate_corrected", False)),
            "plate_correction_reason": d.get("plate_correction_reason"),
            "plate_corrected_by": d.get("plate_corrected_by"),
            "track_id": d.get("track_id"),
            "date": date_str,
            "time": time_str,
            "confidence": conf,
            "speed": d.get("speed"),
            "review_status": d.get("review_status", "Pending"),
            "reviewed_by": d.get("reviewed_by"),
            "image_url": image_url,
            "video_url": d.get("video_url"),
            "address": address,
            "location": address,
            "camera": d.get("camera"),
            "lat": d.get("lat"),
            "lng": d.get("lng"),
            "is_read": d.get("is_read", False),
        })

    return results
@app.post("/api/violations/{violation_id}/read")
async def mark_violation_as_read(
    violation_id: str,
    request: Request
):
    user = require_login(request)

    if not user:
        return JSONResponse(
            {"error": "Unauthorized"},
            status_code=401
        )

    try:
        object_id = ObjectId(violation_id)

    except (InvalidId, TypeError):
        return JSONResponse(
            {"error": "Invalid violation ID"},
            status_code=400
        )

    result = ai_detected_violations_collection.update_one(
        {"_id": object_id},
        {
            "$set": {
                "is_read": True,
                "read_at": datetime.utcnow(),
                "read_by": user["username"]
            }
        }
    )

    if result.matched_count == 0:
        return JSONResponse(
            {"error": "Violation not found"},
            status_code=404
        )

    return {
        "success": True,
        "message": "Violation marked as read",
        "violation_id": violation_id
    }

# SOFT DELETE A VIOLATION
@app.delete("/api/violations/{violation_id}")
def delete_violation(violation_id: str, request: Request):
    user = require_login(request)

    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    if user.get("role") != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    try:
        object_id = ObjectId(violation_id)
    except InvalidId:
        return JSONResponse({"error": "Invalid violation ID"}, status_code=400)

    violation = ai_detected_violations_collection.find_one({"_id": object_id})

    if not violation:
        return JSONResponse({"error": "Violation not found"}, status_code=404)

    if violation.get("is_deleted") is True:
        return JSONResponse({"error": "Violation is already deleted"}, status_code=400)

    username = (
        user.get("username")
        or user.get("email")
        or "admin"
    )

    ai_detected_violations_collection.update_one(
        {"_id": object_id},
        {
            "$set": {
                "is_deleted": True,
                "deleted_at": datetime.now(timezone.utc),
                "deleted_by": username
            }
        }
    )
    broadcast_violation({
        "event": "violation_deleted",
        "violation_id": str(object_id),
        "deleted_by": username
    })
    return {
        "success": True,
        "message": "Violation moved to Deleted Violations successfully."
    }


# GET ALL DELETED VIOLATIONS
@app.get("/api/deleted-violations")
def get_deleted_violations(request: Request, limit: int = 500):
    user = require_login(request)

    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    docs = list(
        ai_detected_violations_collection
        .find({"is_deleted": True})
        .sort("deleted_at", -1)
        .limit(limit)
    )

    type_map = {
        "no_helmet": "No Helmet",
        "overspeeding": "Overspeeding",
        "no_plate": "No Plate",
    }

    results = []

    for d in docs:
        ts = d.get("timestamp")

        if isinstance(ts, datetime):
            date_str = ts.strftime("%Y-%m-%d")
            time_str = ts.strftime("%I:%M:%S %p")
        else:
            date_str = d.get("date", "—")
            time_str = d.get("time", "—")

        raw_type = d.get("violation_type") or d.get("type")
        display_type = type_map.get(raw_type, raw_type or "Unknown")

        image_path = d.get("image_path")
        image_url = d.get("image_url")

        if not image_url and image_path:
            image_url = (
                f"/captured_violations/{os.path.basename(image_path)}"
            )

        conf = d.get("confidence")
        if isinstance(conf, (int, float)) and conf <= 1:
            conf = round(conf * 100, 1)

        address = d.get("address")

        deleted_at = d.get("deleted_at")
        deleted_at_str = (
            deleted_at.strftime("%Y-%m-%d %I:%M:%S %p")
            if isinstance(deleted_at, datetime)
            else "—"
        )

        results.append({
            "id": str(d.get("_id")),
            "type": display_type,
            "plate": d.get("plate_text") or d.get("plate"),
            "ocr_plate": d.get("ocr_plate_text"),
            "plate_corrected": bool(d.get("plate_corrected", False)),
            "plate_correction_reason": d.get("plate_correction_reason"),
            "plate_corrected_by": d.get("plate_corrected_by"),
            "track_id": d.get("track_id"),
            "date": date_str,
            "time": time_str,
            "confidence": conf,
            "speed": d.get("speed"),
            "review_status": d.get("review_status", "Pending"),
            "reviewed_by": d.get("reviewed_by"),
            "image_url": image_url,
            "address": address,
            "location": address,
            "camera": d.get("camera"),
            "lat": d.get("lat"),
            "lng": d.get("lng"),
            "deleted_at": deleted_at_str,
            "deleted_by": d.get("deleted_by", "—"),
        })

    return results


# RESTORE A DELETED VIOLATION
@app.post("/api/deleted-violations/{violation_id}/restore")
def restore_violation(violation_id: str, request: Request):
    user = require_login(request)

    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    if user.get("role") != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    try:
        object_id = ObjectId(violation_id)
    except InvalidId:
        return JSONResponse({"error": "Invalid violation ID"}, status_code=400)

    violation = ai_detected_violations_collection.find_one({
        "_id": object_id,
        "is_deleted": True
    })

    if not violation:
        return JSONResponse({
            "error": "Deleted violation not found"
        }, status_code=404)

    ai_detected_violations_collection.update_one(
        {"_id": object_id},
        {
            "$set": {"is_deleted": False},
            "$unset": {
                "deleted_at": "",
                "deleted_by": ""
            }
        }
    )

    return {
        "success": True,
        "message": "Violation restored successfully."
    }



@app.post("/api/violations/{violation_id}/review")
async def review_violation(
    violation_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    review_status: str = Form(...)
):
    admin, error = require_admin(request)
    if error:
        return error

    review_status = review_status.strip().capitalize()

    if review_status not in ["Confirmed", "Dismissed"]:
        return JSONResponse(
            {"error": "Invalid review status."},
            status_code=400
        )

    try:
        object_id = ObjectId(violation_id)
    except (InvalidId, TypeError):
        return JSONResponse(
            {"error": "Invalid violation ID."},
            status_code=400
        )

    violation = ai_detected_violations_collection.find_one({"_id": object_id})

    if not violation:
        return JSONResponse(
            {"error": "Violation not found."},
            status_code=404
        )

    if violation.get("review_status", "Pending") != "Pending":
        return JSONResponse(
            {"error": "This violation has already been reviewed."},
            status_code=409
        )

    now = datetime.now(timezone.utc)

    # Update only if the violation is still Pending.
    update_fields = {
    "review_status": review_status,
    "reviewed_by": admin["username"],
    "reviewed_at": now
}

    if review_status == "Confirmed":
        update_fields.update({
        "appeal_status": "Not Filed"
    })

    update_result = ai_detected_violations_collection.update_one(
        {
            "_id": object_id,
            "review_status": "Pending"
        },
        {
            "$set": update_fields
        }
    )

    if update_result.matched_count == 0:
        return JSONResponse(
            {"error": "This violation has already been reviewed."},
            status_code=409
        )

    notification_created = False
    matched_driver = None

    # Only confirmed violations can notify drivers.
    if review_status == "Confirmed":

        # Get the final plate number, including any admin correction.
        # plate_number = (
        #     violation.get("plate_text")
        #     or violation.get("plate")
        #     or ""
        # )
        plate_number = (
            violation.get("plate")
            or violation.get("plate_text")
            or violation.get("ocr_plate_text")
            or ""
        )

        normalized_plate = normalize_plate_number(plate_number)

        if normalized_plate:

            # Find an exact match among verified registrations.
            registration = driver_plate_registrations_collection.find_one({
                "plate_number_normalized": normalized_plate,
                "status": "Verified"
            })

            if registration:
                matched_driver = registration.get("driver_username")

                notification = {
                    "driver_username": matched_driver,
                    "violation_id": str(object_id),
                    "title": "Traffic Violation Confirmed",
                    "message": (
                        f"A {violation.get('type') or violation.get('violation_type') or 'traffic'} "
                        f"violation has been confirmed for plate {plate_number}."
                    ),
                    "violation_type": (
                        violation.get("type")
                        or violation.get("violation_type")
                        or "Traffic Violation"
                    ),
                    "plate_number": plate_number,
                    "location": (
                        violation.get("address")
                        or violation.get("location")
                        or "Unknown location"
                    ),
                    "created_at": now,
                    "is_read": False
                }

                try:
                    notifications_collection.insert_one(notification)
                    notification_created = True

                    background_tasks.add_task(
                        _send_driver_notification_email,
                        matched_driver,
                        notification["title"],
                        notification["message"]
                    )

                except DuplicateKeyError:
                    notification_created = True

    log_action(
        admin["username"],
        f"Violation {review_status}",
        f"Violation ID: {violation_id}"
    )

    if review_status == "Confirmed" and not matched_driver:
        message = (
            "Violation confirmed, but no verified driver registration "
            "matches this plate number. No driver notification was created."
        )
    elif review_status == "Confirmed":
        message = "Violation confirmed successfully. Driver notification created."
    else:
        message = "Violation dismissed successfully."

    return JSONResponse({
        "success": True,
        "message": message,
        "review_status": review_status,
        "reviewed_by": admin["username"],
        "notification_created": notification_created
    })


@app.post("/api/violations/{violation_id}/correct-plate")
def correct_violation_plate(
    violation_id: str,
    request: Request,
    corrected_plate: str = Form(...),
    reason: str = Form(...),
):
    # Admin and enforcer are both allowed.
    actor = require_login(request)

    if not actor:
        return JSONResponse(
            {"error": "Unauthorized"},
            status_code=401
        )

    # Validate the violation ID.
    try:
        object_id = ObjectId(violation_id)
    except InvalidId:
        return JSONResponse(
            {"error": "Invalid violation ID"},
            status_code=400
        )

    # Normalize and validate the corrected plate.
    corrected_plate = normalize_plate_number(corrected_plate)

    if not corrected_plate:
        return JSONResponse(
            {"error": "Correct plate number is required"},
            status_code=400
        )

    if len(corrected_plate) < 3 or len(corrected_plate) > 15:
        return JSONResponse(
            {"error": "Plate number must be 3–15 characters"},
            status_code=400
        )

    if not re.fullmatch(r"[A-Z0-9-]+", corrected_plate):
        return JSONResponse(
            {"error": "Plate number may contain only letters, numbers, and hyphens"},
            status_code=400
        )

    reason = reason.strip()

    if not reason:
        return JSONResponse(
            {"error": "Please provide a reason for the correction"},
            status_code=400
        )

    if len(reason) > 500:
        return JSONResponse(
            {"error": "Correction reason must not exceed 500 characters"},
            status_code=400
        )

    violation = ai_detected_violations_collection.find_one({
        "_id": object_id
    })

    if not violation:
        return JSONResponse(
            {"error": "Violation record not found"},
            status_code=404
        )

    if violation.get("plate_corrected") is True:
        return JSONResponse(
            {"error": "This violation's plate has already been corrected"},
            status_code=409
        )

    now = datetime.now(timezone.utc)

    # Preserve the original OCR value if available.
    # If OCR has not finished yet, its later update can still save it.
    result = ai_detected_violations_collection.update_one(
        {
            "_id": object_id,
            "plate_corrected": {"$ne": True}
        },
        [
            {
                "$set": {
                    "ocr_plate_text": {
                        "$ifNull": [
                            "$ocr_plate_text",
                            {
                                "$ifNull": [
                                    "$plate_text",
                                    "$plate"
                                ]
                            }
                        ]
                    },
                    "plate_text": corrected_plate,
                    "plate": corrected_plate,
                    "plate_corrected": True,
                    "plate_correction_reason": reason,
                    "plate_corrected_by": actor["username"],
                    "plate_corrected_at": now
                }
            }
        ]
    )
    if result.matched_count == 0:
        return JSONResponse(
            {"error": "This violation's plate has already been corrected"},
            status_code=409
        )
    log_action(
        actor["username"],
        "correct_violation_plate",
        (
            f"Violation ID: {violation_id}; "
            f"Previous plate: {violation.get('plate_text') or violation.get('plate') or 'Unreadable'}; "
            f"Corrected plate: {corrected_plate}; "
            f"Reason: {reason}"
        )
    )
    return {
        "success": True,
        "message": "Plate number corrected successfully.",
        "corrected_plate": corrected_plate,
        "corrected_by": actor["username"]
    }

@app.get("/api/plates")
def get_plates(request: Request):
    user = require_login(request)
    if not user:
        return {"error": "Unauthorized"}
    try:
        docs = list(
            plates_collection
            .find({})
            .sort("timestamp", -1)
            .limit(50)
        )
        for doc in docs:
            doc["_id"] = str(doc["_id"])
        return docs
    except Exception as e:
        return []

@app.delete("/api/plates/{plate_id}")
async def delete_plate(plate_id: str, request: Request):
    user = require_login(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    try:
        obj_id = ObjectId(plate_id)
    except InvalidId:
        raise HTTPException(status_code=400, detail="Invalid plate ID")
    plate = plates_collection.find_one({"_id": obj_id})
    if not plate:
        raise HTTPException(status_code=404, detail="Plate not found")
    filename = plate.get("image_filename")
    if filename:
        filepath = os.path.join("captured_plates", filename)
        if os.path.exists(filepath):
            os.remove(filepath)
    plates_collection.delete_one({"_id": obj_id})
    log_action(user["username"], "delete_plate", plate_id)
    return {"status": "deleted", "id": plate_id}


@app.get("/api/heatmap")
def get_heatmap(
    request: Request,
    violation_type: str = "all"
):
    user, error = require_admin(request)
    if error:
        return error

    try:
        query = {
            "lat": {"$exists": True, "$ne": None},
            "lng": {"$exists": True, "$ne": None},
            "is_deleted": {"$ne": True}
        }

        # Filter by violation type
        if violation_type != "all":
            query["violation_type"] = violation_type.lower()

        docs = list(
            violations_collection.find(
                query,
                {
                    "_id": 0,
                    "lat": 1,
                    "lng": 1
                }
            )
        )

        if not docs:
            return []

        from collections import Counter

        coords = Counter(
            (d["lat"], d["lng"])
            for d in docs
            if isinstance(d.get("lat"), (int, float))
            and isinstance(d.get("lng"), (int, float))
        )

        if not coords:
            return []

        max_count = max(coords.values(), default=1)

        return [
            [lat, lng, round(count / max_count, 2)]
            for (lat, lng), count in coords.items()
        ]

    except Exception as e:
        print("Heatmap error:", e)
        return []

def get_date_range(range_type: str):
    now = datetime.utcnow()
    PH_OFFSET = timedelta(hours=8)
    if range_type == "day":
        local_now = now + PH_OFFSET
        local_midnight = datetime(local_now.year, local_now.month, local_now.day)
        start = local_midnight - PH_OFFSET
    elif range_type == "week":
        start = now - timedelta(days=7)
    elif range_type == "month":
        start = now - timedelta(days=30)
    else:
        start = None
    return start, now
PH_OFFSET = timedelta(hours=8)
# ✅ NOW REQUIRES LOGIN (was open to anyone before)

@router.get("/api/vehicles/summary")
def get_vehicle_summary(
    range: str = Query("day", enum=["day", "week", "month", "all"]),
    date: str = Query(None),
    user: dict = Depends(login_required),
):
    if user.get("role") != "admin":
        raise HTTPException(
        status_code=403,
        detail="Admin access required"
    )
    if date:
        local_midnight = datetime.strptime(date, "%Y-%m-%d")
        start = local_midnight - PH_OFFSET   # convert local midnight → correct UTC instant
        end = start + timedelta(days=1)
    else:
        start, end = get_date_range(range)
    match_stage = {}
    if start:
        match_stage["timestamp"] = {"$gte": start, "$lte": end}
    pipeline = []
    if match_stage:
        pipeline.append({"$match": match_stage})
    pipeline.append({"$group": {"_id": "$vehicle_class", "count": {"$sum": 1}}})
    results = list(vehicles_collection.aggregate(pipeline))
    counts = {doc["_id"]: doc["count"] for doc in results}
    total = sum(counts.values())
    return {"range": range, "date": date, "counts": counts, "total": total}

@app.post("/api/driver/payments/simulate")
async def simulate_driver_payment(request: Request):
    driver = require_driver(request)

    try:
        data = await request.json()
    except Exception:
        return JSONResponse(
            {"error": "Invalid payment request."},
            status_code=400
        )

    violation_id = str(data.get("violation_id", "")).strip()

    try:
        object_id = ObjectId(violation_id)
    except (InvalidId, TypeError):
        return JSONResponse(
            {"error": "Invalid violation ID."},
            status_code=400
        )

    violation = violations_collection.find_one({
        "_id": object_id,
        "review_status": "Confirmed"
    })

    if not violation:
        return JSONResponse(
            {"error": "Confirmed violation not found."},
            status_code=404
        )

    if violation.get("payment_status") == "Paid":
        return JSONResponse(
            {"error": "This violation has already been paid."},
            status_code=409
        )

    # Do not allow payment while an appeal is still pending.
    pending_appeal = appeals_collection.find_one({
        "violation_id": violation_id,
        "status": "Pending"
    })

    if pending_appeal:
        return JSONResponse(
            {"error": "Your appeal is still being reviewed."},
            status_code=409
        )

    # Verify ownership of the violation's registered plate.
    plate_number = (
        violation.get("plate")
        or violation.get("plate_text")
        or violation.get("ocr_plate_text")
        or ""
    )

    normalized_plate = normalize_plate_number(plate_number)

    registration = driver_plate_registrations_collection.find_one({
        "driver_username": driver["username"],
        "plate_number_normalized": normalized_plate,
        "status": "Verified"
    })

    if not registration:
        return JSONResponse(
            {"error": "You are not authorized to pay this violation."},
            status_code=403
        )

    # Determine the points required.
    violation_type = " ".join([
        str(violation.get("violation_type", "")),
        str(violation.get("type", "")),
        str(violation.get("violation", ""))
    ]).lower()

    if "no_helmet" in violation_type or "no helmet" in violation_type:
        points_amount = 30

    elif "overspeed" in violation_type:
        points_amount = 50

    else:
        return JSONResponse(
            {"error": "Unable to determine the points required for this violation."},
            status_code=400
        )

    now = datetime.now(timezone.utc)
    username = driver["username"]
    payment_reference = "TS-PTS-" + uuid4().hex[:12].upper()

    # Deduct points atomically. This prevents a negative balance.
    balance_update = users_collection.update_one(
        {
            "username": username,
            "role": "driver",
            "points_balance": {"$gte": points_amount}
        },
        {
            "$inc": {"points_balance": -points_amount}
        }
    )

    if balance_update.modified_count == 0:
        current_driver = users_collection.find_one(
            {"username": username}
        )
        current_balance = current_driver.get("points_balance", 0) if current_driver else 0

        return JSONResponse(
            {
                "error": "Insufficient points balance.",
                "required_points": points_amount,
                "available_points": current_balance
            },
            status_code=400
        )

    updated_driver = users_collection.find_one({"username": username})
    balance_after = updated_driver.get("points_balance", 0)

    payment = {
        "payment_reference": payment_reference,
        "violation_id": violation_id,
        "driver_username": username,
        "plate_number": plate_number,
        "amount": points_amount,
        "points_used": points_amount,
        "payment_method": "points",
        "status": "Successful",
        "is_simulated": True,
        "created_at": now,
        "paid_at": now
    }

    payment_id = None
    history_id = None

    try:
        # Save payment record.
        payment_result = payments_collection.insert_one(payment)
        payment_id = payment_result.inserted_id

        # Record the points deduction.
        history_result = points_history_collection.insert_one({
            "driver_username": username,
            "action": "payment",
            "amount": points_amount,
            "balance_after": balance_after,
            "reason": f"Points payment for violation {violation_id}",
            "violation_id": violation_id,
            "payment_reference": payment_reference,
            "performed_by": username,
            "created_at": now
        })
        history_id = history_result.inserted_id

        # Mark the violation as paid only once.
        update_result = ai_detected_violations_collection.update_one(
    {
        "_id": object_id,
        "review_status": "Confirmed",
        "payment_status": {"$ne": "Paid"}
    },
    {
        "$set": {
            "payment_status": "Paid",
            "payment_reference": payment_reference,
            "paid_at": datetime.now()
        }
    }
)

        if update_result.modified_count == 0:
            raise Exception("Violation payment status could not be updated.")

    except Exception as e:
        # Roll back records and restore points if payment processing fails.
        if history_id:
            points_history_collection.delete_one({"_id": history_id})

        if payment_id:
            payments_collection.delete_one({"_id": payment_id})

        users_collection.update_one(
            {"username": username},
            {"$inc": {"points_balance": points_amount}}
        )

        if isinstance(e, DuplicateKeyError):
            return JSONResponse(
                {"error": "A payment record already exists for this violation."},
                status_code=409
            )

        return JSONResponse(
            {"error": "Payment failed. Your points have been restored."},
            status_code=409
        )

    # Update the driver's existing notification.
    notifications_collection.update_one(
        {
            "driver_username": username,
            "violation_id": violation_id
        },
        {
            "$set": {
                "title": "Points Payment Successful",
                "message": (
                    f"You used {points_amount} points to settle "
                    f"the violation for plate {plate_number}. "
                    f"Remaining balance: {balance_after} points."
                ),
                "payment_status": "Paid",
                "payment_reference": payment_reference,
                "created_at": now,
                "is_read": False
            }
        },
        upsert=True
    )

    log_action(
        username,
        "points_payment_success",
        f"Violation ID: {violation_id}; "
        f"Points used: {points_amount}; "
        f"Reference: {payment_reference}"
    )

    return JSONResponse({
        "success": True,
        "message": "Points payment successful.",
        "payment_reference": payment_reference,
        "payment_status": "Successful",
        "violation_status": "Paid",
        "points_used": points_amount,
        "points_balance": balance_after,
        "payment_method": "points"
    })
@app.get("/api/driver/payments/history")
def get_driver_payment_history(request: Request):
    driver = require_driver(request)

    if not driver:
        return JSONResponse(
            {"error": "Unauthorized"},
            status_code=401
        )

    payments = list(
        payments_collection.find({
            "driver_username": driver["username"],
            "is_simulated": True
        }).sort("created_at", -1).limit(100)
    )

    results = []

    for payment in payments:
        violation_id = payment.get("violation_id", "")
        violation_type = "Traffic Violation"

        # Retrieve the associated violation details.
        try:
            violation = violations_collection.find_one({
                "_id": ObjectId(violation_id)
            })

            if violation:
                violation_type = (
                    violation.get("violation_type")
                    or violation.get("type")
                    or "Traffic Violation"
                ).replace("_", " ").title()

        except (InvalidId, TypeError):
            pass

        created_at = payment.get("created_at")

        if hasattr(created_at, "strftime"):
            payment_date = created_at.strftime("%Y-%m-%d")
            payment_time = created_at.strftime("%I:%M:%S %p")
        else:
            payment_date = "—"
            payment_time = "—"

        results.append({
            "payment_reference": payment.get("payment_reference"),
            "violation_id": violation_id,
            "violation_type": violation_type,
            "plate_number": payment.get("plate_number", "—"),
            "amount": payment.get("amount", 0),
            "payment_method": payment.get("payment_method", "—").upper(),
            "status": payment.get("status", "Unknown"),
            "payment_date": payment_date,
            "payment_time": payment_time,
            "is_simulated": True
        })

    return {
        "success": True,
        "payments": results,
        "total": len(results)
    }

@app.post("/api/driver/appeals")
async def submit_driver_appeal(
    request: Request,
    violation_id: str = Form(...),
    reason: str = Form(...)
):
    driver = require_driver(request)

    reason = reason.strip()

    if not reason:
        return JSONResponse(
            {"error": "Please provide a reason for your appeal."},
            status_code=400
        )

    if len(reason) > 2000:
        return JSONResponse(
            {"error": "Appeal reason must not exceed 2000 characters."},
            status_code=400
        )

    try:
        object_id = ObjectId(violation_id)
    except (InvalidId, TypeError):
        return JSONResponse(
            {"error": "Invalid violation ID."},
            status_code=400
        )

    violation = violations_collection.find_one({
        "_id": object_id,
        "review_status": "Confirmed"
    })

    if not violation:
        return JSONResponse(
            {"error": "Confirmed violation not found."},
            status_code=404
        )

    # Get the final plate number, including admin corrections.
    plate_number = (
        violation.get("plate")
        or violation.get("plate_text")
        or violation.get("ocr_plate_text")
        or ""
    )

    normalized_plate = normalize_plate_number(plate_number)

    if not normalized_plate:
        return JSONResponse(
            {"error": "This violation has no valid plate number."},
            status_code=400
        )

    # Verify that this violation belongs to the logged-in driver.
    registration = driver_plate_registrations_collection.find_one({
        "plate_number_normalized": normalized_plate,
        "driver_username": driver["username"],
        "status": "Verified"
    })

    if not registration:
        return JSONResponse(
            {"error": "You are not authorized to appeal this violation."},
            status_code=403
        )

    now = datetime.now(timezone.utc)

    appeal = {
        "violation_id": str(object_id),
        "driver_username": driver["username"],
        "reason": reason,
        "status": "Pending",
        "admin_decision": None,
        "reviewed_by": None,
        "submitted_at": now,
        "reviewed_at": None
    }

    try:
        result = appeals_collection.insert_one(appeal)
        create_admin_notification(
    "New Driver Appeal",
    f"Driver {appeal['driver_username']} submitted an appeal.",
    "appeal"
)

    except DuplicateKeyError:
        return JSONResponse(
            {"error": "An appeal has already been submitted for this violation."},
            status_code=409
        )

    violations_collection.update_one(
        {"_id": object_id},
        {"$set": {"appeal_status": "Pending"}}
    )

    broadcast_violation({
    "event": "new_appeal",
    "appeal_id": str(result.inserted_id),
    "violation_id": str(object_id),
    "driver_username": driver["username"],
    "status": "Pending"
})
    return JSONResponse({
        "success": True,
        "message": "Your appeal has been submitted successfully.",
        "appeal_id": str(result.inserted_id),
        "status": "Pending"
    })


@app.get("/api/driver/appeals")
def get_driver_appeals(request: Request):
    driver = require_driver(request)

    existing_appeals = list(
        appeals_collection.find(
            {"driver_username": driver["username"]},
            {
                "_id": 0,
                "violation_id": 1,
                "status": 1
            }
        )
    )

    return JSONResponse({
        "success": True,
        "appeals": existing_appeals
    })

@app.get("/api/appeals")
def get_appeals(request: Request):
    admin, error = require_admin(request)

    if error:
        return error

    appeals = list(
        appeals_collection.find().sort("submitted_at", -1).limit(500)
    )

    results = []

    for appeal in appeals:
        driver_username = appeal.get("driver_username", "")

        driver = users_collection.find_one({
            "username": driver_username
        }) or {}

        driver_name = driver.get("name") or driver_username
        violation = None

        try:
            violation_id = ObjectId(appeal["violation_id"])

            violation = violations_collection.find_one({
                "_id": violation_id
            })
        except (InvalidId, TypeError, KeyError):
            pass

        violation_details = None

        if violation:
            violation_details = {
                "id": str(violation["_id"]),
                "type": (
                    violation.get("type")
                    or violation.get("violation_type")
                    or "Traffic Violation"
                ),
                "plate_number": (
                    violation.get("plate")
                    or violation.get("plate_text")
                    or violation.get("ocr_plate_text")
                    or "Unknown"
                ),
                "location": (
                    violation.get("address")
                    or violation.get("location")
                    or "Unknown location"
                ),
                "timestamp": str(violation.get("timestamp", "")),
                "review_status": violation.get("review_status"),
                "evidence": (
                    violation.get("image_path")
                    or violation.get("evidence_image")
                    or violation.get("image")
                    or violation.get("screenshot")
                )
            }

        results.append({
            "id": str(appeal["_id"]),
            "violation_id": appeal.get("violation_id"),
            "driver_username": driver_username,
            "driver_name": driver_name,
            "reason": appeal.get("reason"),
            "status": appeal.get("status", "Pending"),
            "admin_decision": appeal.get("admin_decision"),
            "reviewed_by": appeal.get("reviewed_by"),
            "submitted_at": str(appeal.get("submitted_at", "")),
            "reviewed_at": str(appeal.get("reviewed_at", "")),
            "violation": violation_details
        })

    return JSONResponse({
        "success": True,
        "total": len(results),
        "appeals": results
    })

@app.post("/api/appeals/{appeal_id}/review")
async def review_driver_appeal(
    appeal_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    review_status: str = Form(...),
    admin_decision: str = Form(...)
):
    admin, error = require_admin(request)

    if error:
        return error

    review_status = review_status.strip().capitalize()
    admin_decision = admin_decision.strip()

    if review_status not in ["Accepted", "Rejected"]:
        return JSONResponse(
            {"error": "Invalid appeal review status."},
            status_code=400
        )

    if not admin_decision:
        return JSONResponse(
            {"error": "Please provide an explanation for your decision."},
            status_code=400
        )

    if len(admin_decision) > 2000:
        return JSONResponse(
            {"error": "Admin decision must not exceed 2000 characters."},
            status_code=400
        )

    try:
        appeal_object_id = ObjectId(appeal_id)
    except (InvalidId, TypeError):
        return JSONResponse(
            {"error": "Invalid appeal ID."},
            status_code=400
        )

    appeal = appeals_collection.find_one({
        "_id": appeal_object_id
    })

    if not appeal:
        return JSONResponse(
            {"error": "Appeal not found."},
            status_code=404
        )

    if appeal.get("status") != "Pending":
        return JSONResponse(
            {"error": "This appeal has already been reviewed."},
            status_code=409
        )

    try:
        violation_object_id = ObjectId(appeal["violation_id"])
    except (InvalidId, TypeError, KeyError):
        return JSONResponse(
            {"error": "The original violation reference is invalid."},
            status_code=400
        )

    violation = violations_collection.find_one({
        "_id": violation_object_id
    })

    if not violation:
        return JSONResponse(
            {"error": "The original violation could not be found."},
            status_code=404
        )

    now = datetime.now(timezone.utc)

    # Update only if the appeal is still pending.
    update_result = appeals_collection.update_one(
        {
            "_id": appeal_object_id,
            "status": "Pending"
        },
        {
            "$set": {
                "status": review_status,
                "admin_decision": admin_decision,
                "reviewed_by": admin["username"],
                "reviewed_at": now
            }
        }
    )

    if update_result.matched_count == 0:
        return JSONResponse(
            {"error": "This appeal has already been reviewed."},
            status_code=409
        )

    # Update the original violation.
    violation_updates = {
        "appeal_status": review_status,
        "appeal_reviewed_by": admin["username"],
        "appeal_reviewed_at": now,
        "appeal_decision": admin_decision
    }

    if review_status == "Accepted":
        violation_updates.update({
            "review_status": "Dismissed",
            "dismissal_reason": "Driver appeal accepted"
        })

    violations_collection.update_one(
        {"_id": violation_object_id},
        {"$set": violation_updates}
    )

    # Notify the driver of the appeal decision.
    notification = {
        "driver_username": appeal["driver_username"],
        "violation_id": appeal["violation_id"],
        "title": "Appeal " + review_status,
        "message": (
            f"Your appeal for violation "
            f"{appeal['violation_id']} has been {review_status.lower()}. "
            f"Admin decision: {admin_decision}"
        ),
        "created_at": now,
        "is_read": False
    }

    notification_result = notifications_collection.insert_one(notification)
    background_tasks.add_task(
    _send_driver_notification_email,
    appeal["driver_username"],
    notification["title"],
    notification["message"]
)

    print(
        "Appeal notification created:",
        notification_result.inserted_id
    )

    log_action(
        admin["username"],
        f"Driver Appeal {review_status}",
        f"Appeal ID: {appeal_id}"
    )
    broadcast_violation({
    "event": "appeal_updated",
    "appeal_id": appeal_id,
    "violation_id": appeal["violation_id"],
    "driver_username": appeal["driver_username"],
    "status": review_status,
    "admin_decision": admin_decision
})
    return JSONResponse({
        "success": True,
        "message": f"Appeal {review_status.lower()} successfully.",
        "appeal_status": review_status,
        "violation_status": (
            "Dismissed" if review_status == "Accepted" else "Confirmed"
        )
    })
@app.post("/api/feedback/{feedback_id}/review")
def review_driver_feedback(
    feedback_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    review_status: str = Form(...),
    admin_response: str = Form("")
):
    admin, error = require_admin(request)

    if error:
        return error

    review_status = review_status.strip().capitalize()
    admin_response = admin_response.strip()

    if review_status not in ["Accepted", "Rejected"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid feedback review status."
        )

    if len(admin_response) > 2000:
        raise HTTPException(
            status_code=400,
            detail="Admin response must not exceed 2000 characters."
        )

    try:
        feedback_object_id = ObjectId(feedback_id)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid feedback ID."
        )

    feedback = feedback_collection.find_one({
        "_id": feedback_object_id
    })

    if not feedback:
        raise HTTPException(
            status_code=404,
            detail="Feedback not found."
        )

    if feedback.get("status") != "Pending":
        raise HTTPException(
            status_code=409,
            detail="This feedback has already been reviewed."
        )

    now = datetime.now(timezone.utc)

    update_result = feedback_collection.update_one(
        {
            "_id": feedback_object_id,
            "status": "Pending"
        },
        {
            "$set": {
                "status": review_status,
                "admin_response": admin_response or None,
                "responded_by": admin["username"],
                "responded_at": now
            }
        }
    )

    if update_result.matched_count == 0:
        raise HTTPException(
            status_code=409,
            detail="This feedback has already been reviewed."
        )

    notification = {
        "driver_username": feedback["driver_username"],
        "title": f"Feedback {review_status}",
        "message": (
            f"Your feedback '{feedback['subject']}' "
            f"has been {review_status.lower()}."
            + (
                f" Admin response: {admin_response}"
                if admin_response else ""
            )
        ),
        "created_at": now,
        "is_read": False
    }

    notifications_collection.insert_one(notification)
    background_tasks.add_task(
    _send_driver_notification_email,
    feedback["driver_username"],
    notification["title"],
    notification["message"]
)

    log_action(
        admin["username"],
        f"Driver Feedback {review_status}",
        f"Feedback ID: {feedback_id}"
    )
    broadcast_violation({
        "event": "feedback_updated",
        "feedback_id": feedback_id,
        "driver_username": feedback["driver_username"],
        "status": review_status,
        "admin_response": admin_response or None
    })
    return {
        "success": True,
        "message": f"Feedback {review_status.lower()} successfully.",
        "status": review_status,
        "admin_response": admin_response or None
    }
@app.get("/api/feedback")
def get_all_driver_feedback(request: Request):
    admin, error = require_admin(request)

    if error:
        return error

    feedback_items = list(
        feedback_collection.find()
        .sort("submitted_at", -1)
        .limit(500)
    )

    return {
        "success": True,
        "total": len(feedback_items),
        "feedback": [
            {
                "id": str(item["_id"]),
                "driver_username": item.get("driver_username", ""),
                "category": item.get("category", ""),
                "subject": item.get("subject", ""),
                "message": item.get("message", ""),
                "status": item.get("status", "Pending"),
                "admin_response": item.get("admin_response"),
                "submitted_at": (
                    item["submitted_at"].isoformat()
                    if isinstance(item.get("submitted_at"), datetime)
                    else None
                ),
                "responded_at": (
                    item["responded_at"].isoformat()
                    if isinstance(item.get("responded_at"), datetime)
                    else None
                )
            }
            for item in feedback_items
        ]
    }

@app.post("/api/driver/feedback")
def submit_driver_feedback(
    request: Request,
    category: str = Form(...),
    subject: str = Form(...),
    message: str = Form(...)
):
    driver = require_driver(request)

    category = category.strip()
    subject = subject.strip()
    message = message.strip()

    allowed_categories = [
        "Suggestion",
        "Complaint",
        "System Issue",
        "Violation Detection",
        "Other"
    ]

    if category not in allowed_categories:
        raise HTTPException(
            status_code=400,
            detail="Invalid feedback category."
        )

    if not subject or len(subject) > 120:
        raise HTTPException(
            status_code=400,
            detail="Subject is required and must not exceed 120 characters."
        )

    if not message or len(message) > 2000:
        raise HTTPException(
            status_code=400,
            detail="Message is required and must not exceed 2000 characters."
        )

    now = datetime.now(timezone.utc)
    feedback = {
        "driver_username": driver["username"],
        "category": category,
        "subject": subject,
        "message": message,
        "status": "Pending",
        "admin_response": None,
        "submitted_at": now,
        "responded_at": None,
        "responded_by": None
    }

    result = feedback_collection.insert_one(feedback)
    create_admin_notification(
    "New Driver Feedback",
    f"A driver ({feedback['driver_username']}) submitted new feedback.",
    "feedback"
)
    broadcast_violation({
    "event": "new_feedback",
    "feedback_id": str(result.inserted_id),
    "driver_username": driver["username"],
    "subject": subject,
    "status": "Pending"
})

    return {
        "success": True,
        "message": "Your feedback was submitted successfully.",
        "feedback_id": str(result.inserted_id)
    }
@app.post("/api/users/{username}/points")
def manage_driver_points(
    username: str,
    request: Request,
    action: str = Form(...),
    amount: int = Form(...),
    reason: str = Form(...)
):
    admin, error = require_admin(request)

    if error:
        return error

    username = username.strip()
    reason = reason.strip()

    if amount <= 0:
        raise HTTPException(
            status_code=400,
            detail="Points amount must be greater than zero."
        )

    if not reason:
        raise HTTPException(
            status_code=400,
            detail="Please provide a reason."
        )

    driver = users_collection.find_one({
        "username": username,
        "role": "driver"
    })

    if not driver:
        raise HTTPException(
            status_code=404,
            detail="Driver not found."
        )

    if action not in ["assign", "add", "deduct"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid points action."
        )

    if action == "assign":
        verified_plate = driver_plate_registrations_collection.find_one({
            "driver_username": username,
            "status": "Verified"
        })

        if not verified_plate:
            raise HTTPException(
                status_code=403,
                detail="Driver must have a verified plate before receiving initial points."
            )

        if driver.get("points_initialized", False):
            raise HTTPException(
                status_code=409,
                detail="Initial points have already been assigned."
            )

        update = users_collection.update_one(
            {
                "username": username,
                "points_initialized": {"$ne": True}
            },
            {
                "$set": {
                    "points_balance": amount,
                    "points_initialized": True
                }
            }
        )

    elif action == "add":
        update = users_collection.update_one(
            {"username": username, "role": "driver"},
            {"$inc": {"points_balance": amount}}
        )

    else:
        update = users_collection.update_one(
            {
                "username": username,
                "role": "driver",
                "points_balance": {"$gte": amount}
            },
            {"$inc": {"points_balance": -amount}}
        )

    if update.modified_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Points could not be updated. Check the driver's balance or initialization status."
        )

    updated_driver = users_collection.find_one({
        "username": username
    })

    points_history_collection.insert_one({
        "driver_username": username,
        "action": action,
        "amount": amount,
        "balance_after": updated_driver.get("points_balance", 0),
        "reason": reason,
        "performed_by": admin["username"],
        "created_at": datetime.now(timezone.utc)
    })

    log_action(
        admin["username"],
        "manage_driver_points",
        f"{action.title()} {amount} points for {username}: {reason}"
    )

    return {
        "success": True,
        "message": "Driver points updated successfully.",
        "points_balance": updated_driver.get("points_balance", 0)
    }
@app.get("/driver-website")
async def driver_website_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )


@app.get("/api/admin/notifications/count")
def get_admin_notification_count(request: Request):
    user = require_login(request)

    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    if user.get("role") != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    unread_count = admin_notifications_collection.count_documents({
        "is_read": {"$ne": True}
    })

    return {
        "success": True,
        "unread_count": unread_count
    }


@app.get("/api/admin/notifications")
def get_admin_notifications(request: Request):
    user = require_login(request)

    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    if user.get("role") != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    notifications = list(
        admin_notifications_collection.find()
        .sort("created_at", -1)
        .limit(50)
    )

    results = []

    for notification in notifications:
        results.append({
            "id": str(notification["_id"]),
            "title": notification.get("title", ""),
            "message": notification.get("message", ""),
            "type": notification.get("type", "general"),
            "is_read": notification.get("is_read", False),
            "created_at": (
                notification["created_at"].isoformat()
                if notification.get("created_at")
                else None
            )
        })

    return {
        "success": True,
        "notifications": results
    }

@app.post("/api/admin/notifications/{notification_id}/read")
def mark_admin_notification_read(
    notification_id: str,
    request: Request
):
    user = require_login(request)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    if user.get("role") != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    if not ObjectId.is_valid(notification_id):
        return JSONResponse({"error": "Invalid notification ID"}, status_code=400)

    result = admin_notifications_collection.update_one(
        {"_id": ObjectId(notification_id)},
        {"$set": {"is_read": True}}
    )
    if result.matched_count == 0:
        return JSONResponse({"error": "Notification not found"}, status_code=404)
    return {"success": True, "message": "Notification marked as read."}

def create_admin_notification(title: str, message: str, notification_type: str):
    notification = {
        "title": title,
        "message": message,
        "type": notification_type,
        "is_read": False,
        "created_at": datetime.now(timezone.utc)
    }
    result = admin_notifications_collection.insert_one(notification)
    broadcast_violation({
        "event": "new_admin_notification",
        "notification_id": str(result.inserted_id),
        "title": title,
        "type": notification_type
    })
    return result.inserted_id
app.include_router(router)
app.include_router(admin_router)
