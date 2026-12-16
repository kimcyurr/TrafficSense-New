import os
import requests
from dotenv import load_dotenv
load_dotenv()
# Force TCP transport for Dahua RTSP
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
# Set PaddlePaddle options BEFORE importing paddleocr.
os.environ["PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT"] = "0"
os.environ["FLAGS_use_mkldnn"] = "0"
os.environ["FLAGS_enable_pir_api"] = "0"
import argparse
import cv2
import csv
import json
import queue
import re
import time
import threading
import traceback
import numpy as np
from collections import defaultdict, deque
from datetime import datetime
from ultralytics import YOLO
from paddleocr import PaddleOCR

# Import the same MongoDB collection used by main.py.
# database.py must define:
# camera_settings_collection = db["camera_settings"]
try:
    from database import camera_settings_collection
except Exception as import_error:
    camera_settings_collection = None
    print(
        "[SPEED LIMIT WARNING] Could not import "
        "camera_settings_collection from database.py:",
        import_error,
    )


# ============================================================
# FASTAPI LIVE-STREAM SHARED STATE
# ============================================================

latest_jpeg = None
frame_version = 0
frame_condition = threading.Condition()
state_lock = threading.Lock()

detection_state = {
    "status": "Stopped",
    "camera_id": os.getenv("TRAFFICSENSE_CAMERA_ID", "CAMERA-01"),
    "speed_limit": 60.0,
    "vehicles": 0,
    "motorcycle": 0,
    "car": 0,
    "truck": 0,
    "violations": 0,
    "no_helmet_count": 0,
    "avg_speed": 0.0,
    "fps": 0.0,
}


def generate_frames():
    """Yield newly processed frames as an MJPEG stream."""
    last_version = -1

    while True:
        with frame_condition:
            frame_condition.wait_for(
                lambda: frame_version != last_version,
                timeout=5.0,
            )

            current_jpeg = latest_jpeg
            current_version = frame_version

        if current_jpeg is None or current_version == last_version:
            continue

        last_version = current_version

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n"
            b"Cache-Control: no-cache\r\n\r\n"
            + current_jpeg
            + b"\r\n"
        )


# ============================================================
# 1. CONFIGURATION
# ============================================================

RTSP_URL = os.getenv("TRAFFICSENSE_RTSP_URL")
# ==========================================
# CAMERA 01 - DYNAMIC VIDEO SOURCE CONTROL
# ==========================================

CAMERA_SOURCE = "video"  # Default source
SOURCE_CONTROL_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "camera01_source.txt"
)

source_lock = threading.Lock()


def _write_source_file(source):
    """Save the requested Camera 01 source."""
    try:
        with open(SOURCE_CONTROL_FILE, "w", encoding="utf-8") as file:
            file.write(source)

    except OSError as error:
        print(f"[SOURCE WARNING] Could not save source: {error}")


def switch_camera_source(source):
    """
    Request a Camera 01 source change.

    Accepted values:
        video = prerecorded video
        cctv  = live RTSP CCTV
    """
    global CAMERA_SOURCE

    source = str(source).strip().lower()

    if source not in ("video", "cctv"):
        print("[SOURCE ERROR] Use 'video' or 'cctv'.")
        return False

    if source == "cctv" and not RTSP_URL:
        print("[SOURCE ERROR] TRAFFICSENSE_RTSP_URL is not configured.")
        return False

    with source_lock:
        CAMERA_SOURCE = source

    _write_source_file(source)

    print(f"[SOURCE REQUEST] Camera 01 -> {source.upper()}")

    return True


def get_requested_camera_source():
    """Read the latest source selection."""
    global CAMERA_SOURCE

    try:
        with open(SOURCE_CONTROL_FILE, "r", encoding="utf-8") as file:
            requested = file.read().strip().lower()

        if requested in ("video", "cctv"):
            if requested == "cctv" and not RTSP_URL:
                return CAMERA_SOURCE

            with source_lock:
                CAMERA_SOURCE = requested

    except FileNotFoundError:
        pass

    except OSError as error:
        print(f"[SOURCE WARNING] Could not read source: {error}")

    with source_lock:
        return CAMERA_SOURCE
VIDEO_PATH = os.getenv("TRAFFICSENSE_VIDEO")

# Camera ID used to retrieve this process's speed limit.
# Default: CAMERA-02 (Oroquieta City Plaza).
CAMERA_ID = os.getenv(
    "TRAFFICSENSE_CAMERA_ID",
    "CAMERA-01",
).strip().upper()

DEFAULT_SPEED_LIMIT_KMH = 60.0
SPEED_LIMIT_KMH = DEFAULT_SPEED_LIMIT_KMH

# Dynamic speed-limit shared state.
speed_limit_lock = threading.Lock()
speed_limit_refresh_stop = threading.Event()
speed_limit_refresh_thread = None

SPEED_LIMIT_REFRESH_SECONDS = 10.0
MIN_CONFIGURED_SPEED_LIMIT = 5.0
MAX_CONFIGURED_SPEED_LIMIT = 200.0

PLAYBACK_REALTIME = True
LOOP_VIDEO = True

MODEL_PATH = "yolo11n.engine"
PLATE_MODEL_PATH = "plate_v3.pt"
HELMET_MODEL_PATH = "helmet_detect.pt"

FRAME_WIDTH = 1280
FRAME_HEIGHT = 720

IMGSZ = 640
CONFIDENCE = 0.45

# COCO classes:
# 2 = car, 3 = motorcycle, 5 = bus, 7 = truck
VEHICLE_CLASSES = [2, 3, 5, 7]

MIN_SPEED_KMH = 2.0
MAX_SPEED_KMH = 180.0

SPEED_HISTORY_SIZE = 12
MIN_TIME_INTERVAL = 0.15

EMA_ALPHA = 0.40

HOMOGRAPHY_FILE = "road_homography.npy"
SOURCE_POINTS_FILE = "road_source_points.npy"


# ---------------- ANPR SETTINGS ----------------

OVERSPEED_CONFIRM_FRAMES = 3

PLATE_CONF_THRESH = 0.20
PLATE_RETRY_SECONDS = 0.30
MAX_PLATES_PER_FRAME = 2

OCR_MIN_CONFIDENCE = 0.20
OCR_GOOD_CONFIDENCE = 0.70
MAX_OCR_ATTEMPTS = 5

EVIDENCE_DIR = "violations"
EVIDENCE_CSV = os.path.join(EVIDENCE_DIR, "violations.csv")


# ---------------- HELMET SETTINGS ----------------

# Helmet V3 classes:
# 0 = With Helmet
# 1 = Without Helmet

NO_HELMET_CLASS_ID = 1
HELMET_CONF_THRESH = 0.35
VIOLATION_CONFIRM_FRAMES = 2
MOTORCYCLE_CLASS_ID = 3


# COCO class -> plate format group
CLASS_TO_PLATE_TYPE = {
    2: "CAR",
    3: "MOTORCYCLE",
    5: "CAR",
    7: "CAR",
}


# ============================================================
# 2. DYNAMIC CAMERA SPEED LIMIT
# ============================================================

def get_speed_limit():
    """Return the latest speed limit safely."""
    with speed_limit_lock:
        return float(SPEED_LIMIT_KMH)


def refresh_speed_limit():
    """
    Retrieve this camera's configured speed limit from MongoDB.

    A failed database read does not overwrite the last valid limit.
    """
    global SPEED_LIMIT_KMH

    if camera_settings_collection is None:
        print(
            "[SPEED LIMIT WARNING] MongoDB collection unavailable. "
            f"Using current limit: {get_speed_limit():.1f} km/h"
        )
        return False

    try:
        settings = camera_settings_collection.find_one(
            {"camera_id": CAMERA_ID},
            {"_id": 0, "speed_limit": 1},
        )

        if not settings:
            print(
                f"[SPEED LIMIT] No saved setting for {CAMERA_ID}. "
                f"Using default {DEFAULT_SPEED_LIMIT_KMH:.1f} km/h."
            )
            return False

        new_limit = float(settings.get("speed_limit"))

        if not np.isfinite(new_limit):
            raise ValueError("Speed limit is not a finite number.")

        if not (
            MIN_CONFIGURED_SPEED_LIMIT
            <= new_limit
            <= MAX_CONFIGURED_SPEED_LIMIT
        ):
            raise ValueError(
                f"Speed limit {new_limit} is outside the allowed range."
            )

        with speed_limit_lock:
            old_limit = SPEED_LIMIT_KMH
            SPEED_LIMIT_KMH = new_limit

        if abs(old_limit - new_limit) > 0.001:
            print(
                f"[SPEED LIMIT UPDATED] {CAMERA_ID}: "
                f"{old_limit:.1f} -> {new_limit:.1f} km/h"
            )
        else:
            print(
                f"[SPEED LIMIT] {CAMERA_ID}: "
                f"{new_limit:.1f} km/h"
            )

        return True

    except Exception as error:
        print(
            f"[SPEED LIMIT ERROR] Could not refresh {CAMERA_ID}: "
            f"{error}. Keeping {get_speed_limit():.1f} km/h."
        )
        return False


def speed_limit_refresh_worker():
    """Refresh the configured speed limit every 10 seconds."""
    while not speed_limit_refresh_stop.wait(
        SPEED_LIMIT_REFRESH_SECONDS
    ):
        refresh_speed_limit()


def start_speed_limit_refresh():
    """Load the limit immediately and start the background refresher."""
    global speed_limit_refresh_thread

    speed_limit_refresh_stop.clear()

    # Load saved value before the detection loop starts.
    refresh_speed_limit()

    if (
        speed_limit_refresh_thread is None
        or not speed_limit_refresh_thread.is_alive()
    ):
        speed_limit_refresh_thread = threading.Thread(
            target=speed_limit_refresh_worker,
            daemon=True,
            name="SpeedLimitRefresh",
        )
        speed_limit_refresh_thread.start()


def stop_speed_limit_refresh():
    """Stop the background speed-limit refresh thread."""
    global speed_limit_refresh_thread

    speed_limit_refresh_stop.set()

    if (
        speed_limit_refresh_thread is not None
        and speed_limit_refresh_thread.is_alive()
    ):
        speed_limit_refresh_thread.join(timeout=2.0)

    speed_limit_refresh_thread = None


# ============================================================
# 3. PHILIPPINE PLATE AUTO-CORRECTOR
# ============================================================

TO_LETTER = {
    "0": "O", "1": "I", "2": "Z", "4": "A",
    "5": "S", "6": "G", "8": "B",
}

TO_DIGIT = {
    "O": "0", "Q": "0", "D": "0", "I": "1", "L": "1",
    "Z": "2", "A": "4", "S": "5", "G": "6", "B": "8",
}

TEMPLATES = {
    "CAR": [
        "LLLDDDD",
        "LLLDDD",
    ],
    "MOTORCYCLE": [
        "DDDLLL",
        "LLDDDDD",
        "LLDDDD",
        "DDDDLL",
    ],
    "MV_FILE": [
        "DDDDDDDDDDDDDDD",
    ],
}


def clean_and_correct_plate(raw_text, vehicle_type="MOTORCYCLE"):
    """Clean OCR text and correct characters using plate-format slots."""
    cleaned = re.sub(r"[^A-Z0-9]", "", raw_text.upper())

    noise_words = [
        "PHILIPPINES", "LTO", "REGION", "NCR", "CAR", "MINDANAO",
        "VISAYAS", "LUZON", "REGISTERED", "TEMPORARY",
    ]

    for noise in noise_words:
        cleaned = cleaned.replace(noise, "")

    if not cleaned:
        return "", "UNKNOWN"

    vehicle_type = vehicle_type.upper() if vehicle_type else ""

    if vehicle_type in TEMPLATES:
        candidate_groups = {
            vehicle_type: TEMPLATES[vehicle_type],
            "MV_FILE": TEMPLATES["MV_FILE"],
        }
    else:
        candidate_groups = TEMPLATES

    best_plate = cleaned
    best_category = "UNKNOWN"
    highest_score = -1

    for category, patterns in candidate_groups.items():
        for pattern in patterns:
            if len(cleaned) != len(pattern):
                continue

            corrected_chars = []
            exact_type_matches = 0
            possible = True

            for char, slot in zip(cleaned, pattern):
                if slot == "L":
                    if char.isalpha():
                        corrected_chars.append(char)
                        exact_type_matches += 1
                    elif char in TO_LETTER:
                        corrected_chars.append(TO_LETTER[char])
                    else:
                        possible = False
                        break

                elif slot == "D":
                    if char.isdigit():
                        corrected_chars.append(char)
                        exact_type_matches += 1
                    elif char in TO_DIGIT:
                        corrected_chars.append(TO_DIGIT[char])
                    else:
                        possible = False
                        break

            if possible and exact_type_matches > highest_score:
                highest_score = exact_type_matches
                best_plate = "".join(corrected_chars)
                best_category = category

    return best_plate, best_category


# ============================================================
# 4. ANPR SHARED STATE
# ============================================================

ocr_queue = queue.Queue(maxsize=4)
# ============================================================
# AI VIOLATION UPLOAD QUEUE
# ============================================================

ai_ingest_queue = queue.Queue(maxsize=50)
# ============================================================
# AI VIDEO EVIDENCE UPLOAD QUEUE
# ============================================================

video_upload_queue = queue.Queue(maxsize=50)

VIDEO_ATTACH_URL = os.getenv(
    "VIDEO_ATTACH_URL",
    "http://127.0.0.1:8000/api/ai/attach-video",
).strip()

video_upload_worker_thread = None
video_upload_worker_lock = threading.Lock()
AI_INGEST_URL = os.getenv(
    "AI_INGEST_URL",
    "http://127.0.0.1:8000/api/ai/ingest-violation",
).strip()

AI_INGEST_TOKEN = os.getenv("AI_INGEST_TOKEN", "").strip()

ai_ingest_worker_thread = None
ai_ingest_worker_lock = threading.Lock()
plate_cache = {}
ocr_status = {}
plate_final = set()
in_progress_ids = set()
last_plate_try = {}

ocr_attempts = defaultdict(int)
best_reads = {}

ocr_available = threading.Event()
# Shared event IDs between video recording and AI evidence
violation_event_ids = {}
violation_event_ids_lock = threading.Lock()


def get_violation_event_id(track_id):
    with violation_event_ids_lock:
        if track_id not in violation_event_ids:
            now = datetime.now()

            violation_event_ids[track_id] = (
                f"{CAMERA_ID}_"
                f"{now.strftime('%Y%m%d_%H%M%S_%f')}_"
                f"ID{track_id}"
            )

        return violation_event_ids[track_id]

# ============================================================
# 5. HELMET DETECTION HELPER
# ============================================================

def detect_helmets(helmet_model, frame):
    """
    Helmet model classes:
    0 = With Helmet
    1 = Without Helmet
    """
    results = helmet_model.predict(
        frame,
        conf=HELMET_CONF_THRESH,
        device=0,
        half=False,
        verbose=False,
    )[0]

    detected_heads = []

    if results.boxes is not None:
        for helmet_box in results.boxes:
            class_id = int(helmet_box.cls[0])
            confidence = float(helmet_box.conf[0])

            hx1, hy1, hx2, hy2 = (
                helmet_box.xyxy[0].cpu().numpy().astype(int)
            )

            detected_heads.append(
                (
                    class_id,
                    confidence,
                    hx1,
                    hy1,
                    hx2,
                    hy2,
                )
            )

    return detected_heads


def match_helmet_to_motorcycle(
    vehicle_box,
    detected_heads,
    frame_width,
):
    """Match helmet detections to the motorcycle head zone."""
    x1, y1, x2, y2 = map(int, vehicle_box)

    bike_height = y2 - y1
    bike_width = x2 - x1

    if bike_height <= 0 or bike_width <= 0:
        return [], False

    zone_y1 = max(
        0,
        y1 - int(bike_height * 0.60),
    )

    zone_y2 = y2

    zone_x1 = max(
        0,
        x1 - int(bike_width * 0.20),
    )

    zone_x2 = min(
        frame_width,
        x2 + int(bike_width * 0.20),
    )

    matched_heads = []
    found_no_helmet = False

    for head in detected_heads:
        class_id, confidence, hx1, hy1, hx2, hy2 = head

        head_center_x = (hx1 + hx2) // 2
        head_center_y = (hy1 + hy2) // 2

        inside_head_zone = (
            zone_x1 <= head_center_x <= zone_x2
            and zone_y1 <= head_center_y <= zone_y2
        )

        if not inside_head_zone:
            continue

        matched_heads.append(head)

        if class_id == NO_HELMET_CLASS_ID:
            found_no_helmet = True

    return matched_heads, found_no_helmet


# ============================================================
# 6. PADDLEOCR 3.x RESULT PARSER
# ============================================================

def extract_ocr_lines(result, min_conf=OCR_MIN_CONFIDENCE):
    lines = []

    if not result:
        return lines

    for item in result:
        try:
            data = item if isinstance(item, dict) else getattr(
                item, "json", None
            )

            if callable(data):
                data = data()

            if isinstance(data, str):
                data = json.loads(data)

            if not isinstance(data, dict):
                continue

            res = data.get("res", data)

            texts = res.get("rec_texts", [])
            scores = res.get("rec_scores", [])

            for text, score in zip(texts, scores):
                if float(score) >= min_conf:
                    lines.append((str(text), float(score)))

        except Exception as error:
            print(f"[OCR PARSER WARNING] {error}")

    return lines


# ============================================================
# 7. PLATE IMAGE PREPROCESSING
# ============================================================

def preprocess_plate(plate_crop):
    if plate_crop is None or plate_crop.size == 0:
        return None

    width = plate_crop.shape[1]

    if width < 260:
        scale = 260 / max(width, 1)

        plate_crop = cv2.resize(
            plate_crop,
            (0, 0),
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_CUBIC,
        )

    blur = cv2.GaussianBlur(plate_crop, (0, 0), 2.0)

    sharpened = cv2.addWeighted(
        plate_crop, 1.6, blur, -0.6, 0
    )

    return cv2.copyMakeBorder(
        sharpened,
        30, 30, 30, 30,
        cv2.BORDER_CONSTANT,
        value=(255, 255, 255),
    )

# ============================================================
# 8. EVIDENCE SAVING
# ============================================================
def save_evidence(
    track_id,
    plate_text,
    category,
    speed_kmh,
    speed_limit_kmh,
    vehicle_crop,
    plate_crop,
    violation_types=None,
    event_id=None,
):
    os.makedirs(EVIDENCE_DIR, exist_ok=True)

    now = datetime.now()
    stamp = now.strftime("%Y%m%d_%H%M%S")

    base = (
        f"{stamp}_{CAMERA_ID}_ID{track_id}_{plate_text}_"
        f"{speed_kmh:.0f}kmh"
    )

    vehicle_path = os.path.join(
        EVIDENCE_DIR,
        base + "_vehicle.jpg",
    )

    plate_path = os.path.join(
        EVIDENCE_DIR,
        base + "_plate.jpg",
    )

    vehicle_saved = (
        vehicle_crop is not None
        and vehicle_crop.size > 0
        and cv2.imwrite(vehicle_path, vehicle_crop)
    )

    plate_saved = (
        plate_crop is not None
        and plate_crop.size > 0
        and cv2.imwrite(plate_path, plate_crop)
    )

    if not vehicle_saved:
        print("[EVIDENCE ERROR] Vehicle image could not be saved.")
        return None

    new_file = not os.path.exists(EVIDENCE_CSV)

    with open(
        EVIDENCE_CSV,
        "a",
        newline="",
        encoding="utf-8",
    ) as f:
        writer = csv.writer(f)

        if new_file:
            writer.writerow([
                "timestamp",
                "camera_id",
                "track_id",
                "plate",
                "plate_type",
                "speed_kmh",
                "speed_limit_kmh",
                "vehicle_image",
                "plate_image",
            ])

        writer.writerow([
            now.strftime("%Y-%m-%d %H:%M:%S"),
            CAMERA_ID,
            track_id,
            plate_text,
            category,
            f"{speed_kmh:.1f}",
            f"{speed_limit_kmh:.1f}",
            vehicle_path,
            plate_path if plate_saved else "",
        ])

    now = datetime.now()

    if event_id is None:
        event_id = (
            f"{CAMERA_ID}_"
            f"{now.strftime('%Y%m%d_%H%M%S_%f')}_"
            f"ID{track_id}"
        )

    stamp = now.strftime("%Y%m%d_%H%M%S")

    print(
        f"[EVIDENCE] Saved: {base} | "
        f"Limit: {speed_limit_kmh:.1f} km/h"
    )

    return {
        "event_id": event_id,
        "timestamp": now.isoformat(),
        "camera_id": CAMERA_ID,
        "track_id": track_id,
        "plate_text": plate_text,
        "plate_type": category,
        "speed_kmh": speed_kmh,
        "speed_limit_kmh": speed_limit_kmh,
        "violation_types": violation_types or [],
        "vehicle_path": vehicle_path,
        "plate_path": plate_path if plate_saved else None,
    }

def ai_ingest_worker():
    if not AI_INGEST_TOKEN:
        print("[AI INGEST ERROR] AI_INGEST_TOKEN is missing.")
        return

    print("[AI INGEST] Background upload worker started.")

    while True:
        item = ai_ingest_queue.get()

        if item is None:
            ai_ingest_queue.task_done()
            break

        try:
            for attempt in range(1, 4):
                try:
                    data = {
                        "event_id": item["event_id"],
                        "timestamp": item["timestamp"],
                        "camera_id": item["camera_id"],
                        "track_id": str(item["track_id"]),
                        "plate_text": item["plate_text"],
                        "plate_type": item["plate_type"],
                        "speed_kmh": str(item["speed_kmh"]),
                        "speed_limit_kmh": str(item["speed_limit_kmh"]),
                        "violation_types": json.dumps(
                            item["violation_types"]
                        ),
                    }

                    headers = {
                        "X-AI-INGEST-TOKEN": AI_INGEST_TOKEN
                    }

                    with open(item["vehicle_path"], "rb") as vehicle_file:
                        files = {
                            "vehicle_image": (
                                os.path.basename(item["vehicle_path"]),
                                vehicle_file,
                                "image/jpeg",
                            )
                        }

                        if item.get("plate_path"):
                            with open(item["plate_path"], "rb") as plate_file:
                                files["plate_image"] = (
                                    os.path.basename(item["plate_path"]),
                                    plate_file,
                                    "image/jpeg",
                                )

                                response = requests.post(
                                    AI_INGEST_URL,
                                    data=data,
                                    files=files,
                                    headers=headers,
                                    timeout=(5, 45),
                                )
                        else:
                            response = requests.post(
                                AI_INGEST_URL,
                                data=data,
                                files=files,
                                headers=headers,
                                timeout=(5, 45),
                            )

                    response.raise_for_status()
                    result = response.json()

                    print(
                        f"[AI INGEST SUCCESS] "
                        f"Event: {item['event_id']} | "
                        f"MongoDB ID: {result.get('id')} | "
                        f"Duplicate: {result.get('duplicate', False)}"
                    )

                    break

                except Exception as error:
                    print(
                        f"[AI INGEST ATTEMPT {attempt}/3 FAILED] "
                        f"{error}"
                    )

                    if attempt < 3:
                        time.sleep(3 * attempt)
                    else:
                        print(
                            f"[AI INGEST FAILED] Event "
                            f"{item['event_id']} was not uploaded."
                        )

        finally:
            ai_ingest_queue.task_done()

def start_ai_ingest_worker():
    global ai_ingest_worker_thread

    with ai_ingest_worker_lock:
        if (
            ai_ingest_worker_thread is None
            or not ai_ingest_worker_thread.is_alive()
        ):
            ai_ingest_worker_thread = threading.Thread(
                target=ai_ingest_worker,
                daemon=True,
                name="TrafficSenseAIUpload",
            )

            ai_ingest_worker_thread.start()

def video_upload_worker():
    print("[VIDEO UPLOAD] Background uploader started.")

    while True:
        item = video_upload_queue.get()

        if item is None:
            video_upload_queue.task_done()
            break

        try:
            video_path = item["path"]
            event_id = item["event_id"]

            if not AI_INGEST_TOKEN:
                print("[VIDEO UPLOAD ERROR] AI_INGEST_TOKEN is missing.")
                continue

            if not os.path.isfile(video_path):
                print(f"[VIDEO UPLOAD ERROR] File not found: {video_path}")
                continue

            uploaded = False

            # Retry temporary errors and wait for the MongoDB
            # violation record if the API initially returns 404.
            for attempt in range(1, 11):
                try:
                    headers = {
                        "X-AI-INGEST-TOKEN": AI_INGEST_TOKEN
                    }

                    data = {
                        "event_id": event_id
                    }

                    with open(video_path, "rb") as video_file:
                        files = {
                            "video": (
                                os.path.basename(video_path),
                                video_file,
                                "video/mp4",
                            )
                        }

                        response = requests.post(
                            VIDEO_ATTACH_URL,
                            data=data,
                            files=files,
                            headers=headers,
                            timeout=(10, 180),
                        )

                    if response.status_code == 404:
                        raise RuntimeError(
                            "Violation record not found yet"
                        )

                    response.raise_for_status()
                    result = response.json()

                    print(
                        f"[VIDEO UPLOAD SUCCESS] "
                        f"Event: {event_id} | "
                        f"URL: {result.get('video_url')}"
                    )

                    uploaded = True
                    break

                except Exception as error:
                    print(
                        f"[VIDEO UPLOAD ATTEMPT "
                        f"{attempt}/10 FAILED] "
                        f"Event: {event_id} | {error}"
                    )

                    if attempt < 10:
                        time.sleep(min(attempt * 3, 15))

            if not uploaded:
                print(
                    f"[VIDEO UPLOAD FAILED] Event: {event_id}. "
                    f"Local backup retained: {video_path}"
                )

        finally:
            video_upload_queue.task_done()


def start_video_upload_worker():
    global video_upload_worker_thread

    with video_upload_worker_lock:
        if (
            video_upload_worker_thread is None
            or not video_upload_worker_thread.is_alive()
        ):
            video_upload_worker_thread = threading.Thread(
                target=video_upload_worker,
                daemon=True,
                name="TrafficSenseVideoUploader",
            )

            video_upload_worker_thread.start()

# ============================================================
# 9. BACKGROUND PADDLEOCR WORKER
# ============================================================
def finalize_track(
    track_id,
    plate_text,
    category,
    speed_kmh,
    speed_limit_kmh,
    vehicle_crop,
    plate_crop,
    violation_types=None,
    event_id=None,
):
    if plate_text:
        plate_cache[track_id] = plate_text
        ocr_status[track_id] = plate_text
    else:
        ocr_status[track_id] = "PLATE UNREADABLE"

    plate_final.add(track_id)

    evidence = save_evidence(
        track_id,
        plate_text if plate_text else "UNREADABLE",
        category,
        speed_kmh,
        speed_limit_kmh,
        vehicle_crop,
        plate_crop,
        violation_types,
        event_id,
    )

    if evidence:
        try:
            ai_ingest_queue.put_nowait(evidence)

            print(
                f"[AI INGEST QUEUED] "
                f"ID:{track_id} | "
                f"Types: {', '.join(violation_types or [])}"
            )

        except queue.Full:
            print(
                f"[AI INGEST WARNING] Upload queue full. "
                f"Event ID:{track_id} remains saved locally."
            )

    print(
        f"[CONFIRMED VIOLATION] ID:{track_id} | "
        f"Types: {', '.join(violation_types or [])}"
    )


def run_ocr(ocr, image):
    variants = build_plate_variants(image)

    if not variants:
        return []

    best_lines = []
    best_confidence = 0.0

    for variant in variants:
        if len(variant.shape) == 2:
            variant = cv2.cvtColor(
                variant,
                cv2.COLOR_GRAY2BGR,
            )

        try:
            lines = extract_ocr_lines(
                ocr.predict(variant)
            )

            if not lines:
                continue

            confidence = (
                sum(score for _, score in lines)
                / len(lines)
            )

            if confidence > best_confidence:
                best_confidence = confidence
                best_lines = lines

            if confidence >= OCR_GOOD_CONFIDENCE:
                break

        except Exception as error:
            print(f"[OCR VARIANT ERROR] {error}")

    return best_lines



def ocr_worker():
    try:
        ocr = PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            enable_mkldnn=False,
            device="cpu",
            lang="en",
        )

        ocr_available.set()

        print("[OCR READY] PaddleOCR initialized.")

    except Exception as error:
        print(f"[OCR INIT ERROR] {error}")
        return

    while True:
        item = ocr_queue.get()

        if item is None:
            ocr_queue.task_done()
            break

        track_id = item["track_id"]
        event_id = item["event_id"]

        speed_kmh = item["speed"]
        speed_limit_kmh = item["speed_limit"]
        vehicle_crop = item["vehicle_crop"]
        plate_crop = item["plate_crop"]
        vehicle_type = item["plate_type"]
        violation_types = item.get("violation_types", [])

        try:
            padded = preprocess_plate(plate_crop)

            if padded is None:
                ocr_status[track_id] = "Invalid plate crop"
                continue

            lines = run_ocr(ocr, padded)

            ocr_attempts[track_id] += 1

            if lines:
                raw_joined = "".join(
                    text for text, _ in lines
                )

                mean_conf = (
                    sum(score for _, score in lines)
                    / len(lines)
                )

                plate_text, category = clean_and_correct_plate(
                    raw_joined,
                    vehicle_type=vehicle_type,
                )

                print(
                    f"[OCR DEBUG] ID:{track_id} | "
                    f"Raw: {[t for t, _ in lines]} -> "
                    f"{plate_text} ({category}) "
                    f"conf={mean_conf:.2f}"
                )

                if len(plate_text) >= 4:
                    candidate = {
                        "valid": category != "UNKNOWN",
                        "conf": mean_conf,
                        "plate": plate_text,
                        "category": category,
                        "plate_crop": plate_crop,
                    }

                    old = best_reads.get(track_id)

                    if old is None or (
                        (candidate["valid"], candidate["conf"])
                        > (old["valid"], old["conf"])
                    ):
                        best_reads[track_id] = candidate

            best = best_reads.get(track_id)

            if (
                best
                and best["valid"]
                and best["conf"] >= OCR_GOOD_CONFIDENCE
            ) or (
                ocr_attempts[track_id] >= MAX_OCR_ATTEMPTS
            ):
                if best:
                    finalize_track(
                        track_id,
                        best["plate"],
                        best["category"],
                        speed_kmh,
                        speed_limit_kmh,
                        vehicle_crop,
                        best["plate_crop"],
                        violation_types,
                        event_id,
                    )
                else:
                    finalize_track(
                        track_id,
                        "",
                        "UNKNOWN",
                        speed_kmh,
                        speed_limit_kmh,
                        vehicle_crop,
                        plate_crop,
                        violation_types,
                        event_id,
                    )

            else:
                guess = f" {best['plate']}?" if best else ""

                ocr_status[track_id] = (
                    f"Reading{guess} "
                    f"({ocr_attempts[track_id]}/{MAX_OCR_ATTEMPTS})"
                )

        except Exception as error:
            ocr_status[track_id] = "OCR Err"
            print(f"[OCR RUNTIME ERROR] {error}")

        finally:
            in_progress_ids.discard(track_id)
            ocr_queue.task_done()



# ============================================================
# 10. PLATE DETECTION FOR ONE VIOLATING VEHICLE
# ============================================================

def request_plate_read(
    plate_model,
    track_id,
    box_native,
    class_id,
    native_frame,
    speed_kmh,
    speed_limit_kmh,
    violation_types,
):
    nh, nw = native_frame.shape[:2]

    x1, y1, x2, y2 = box_native

    bw = x2 - x1
    bh = y2 - y1

    if bw <= 0 or bh <= 0:
        return False

    vx1 = max(0, x1 - int(bw * 0.10))
    vy1 = max(0, y1 - int(bh * 0.10))

    vx2 = min(nw, x2 + int(bw * 0.10))
    vy2 = min(nh, y2 + int(bh * 0.10))

    vehicle_crop = native_frame[
        vy1:vy2,
        vx1:vx2,
    ].copy()

    if vehicle_crop.size == 0:
        return False

    vehicle_crop = np.ascontiguousarray(vehicle_crop)

    try:
        results = plate_model.predict(
            vehicle_crop,
            conf=PLATE_CONF_THRESH,
            device=0,
            half=False,
            verbose=False,
        )[0]

    except Exception as error:
        print(f"[PLATE DETECTION ERROR] {error}")
        ocr_status[track_id] = "Plate detection error"
        return False

    if results.boxes is None or len(results.boxes) == 0:
        ocr_status[track_id] = "Searching plate..."
        return False

    best_idx = int(results.boxes.conf.argmax())

    px1, py1, px2, py2 = (
        results.boxes.xyxy[best_idx]
        .cpu()
        .numpy()
        .astype(int)
    )

    pw = px2 - px1
    ph = py2 - py1

    cx1 = max(0, px1 - int(pw * 0.15))
    cy1 = max(0, py1 - int(ph * 0.15))

    cx2 = min(
        vehicle_crop.shape[1],
        px2 + int(pw * 0.15),
    )

    cy2 = min(
        vehicle_crop.shape[0],
        py2 + int(ph * 0.15),
    )

    plate_crop = vehicle_crop[
        cy1:cy2,
        cx1:cx2,
    ].copy()

    if plate_crop.size == 0:
        return False

    event_id = get_violation_event_id(track_id)

    in_progress_ids.add(track_id)

    try:
        ocr_queue.put_nowait({
            "event_id": event_id,
            "track_id": track_id,
            "plate_crop": plate_crop,
            "vehicle_crop": vehicle_crop,
            "plate_type": CLASS_TO_PLATE_TYPE.get(
                class_id,
                "CAR",
            ),
            "speed": speed_kmh,
            "speed_limit": speed_limit_kmh,
            "violation_types": list(violation_types),
        })

        ocr_status[track_id] = "Sending to OCR..."
        return True

    except queue.Full:
        in_progress_ids.discard(track_id)
        return False


# ============================================================
# 11. INTERACTIVE HOMOGRAPHY CALIBRATION
# ============================================================

class InteractiveCalibration:

    def __init__(self):
        self.width = FRAME_WIDTH
        self.height = FRAME_HEIGHT

        self.real_width = 3.5
        self.real_length = 15.0

        self.dst_points = np.float32([
            [0, 0],
            [self.real_width, 0],
            [self.real_width, self.real_length],
            [0, self.real_length],
        ])

        self.default_points = np.float32([
            [450, 300],
            [850, 300],
            [1100, 620],
            [200, 620],
        ])

        if os.path.exists(SOURCE_POINTS_FILE):
            try:
                loaded_points = np.load(SOURCE_POINTS_FILE)

                if loaded_points.shape == (4, 2):
                    self.src_points = loaded_points.astype(
                        np.float32
                    )

                    self.src_points[:, 0] = np.clip(
                        self.src_points[:, 0],
                        20,
                        self.width - 21,
                    )

                    self.src_points[:, 1] = np.clip(
                        self.src_points[:, 1],
                        20,
                        self.height - 21,
                    )

                    print("[SUCCESS] Saved source points loaded.")

                else:
                    self.src_points = self.default_points.copy()

            except Exception as error:
                print(
                    "[WARNING] Could not load source points:",
                    error,
                )
                self.src_points = self.default_points.copy()

        else:
            self.src_points = self.default_points.copy()

        self.matrix = self.calculate_homography()

        self.selected_point = None
        self.dragging = False
        self.dirty = False
        self.drag_radius = 40

    def calculate_homography(self):
        return cv2.getPerspectiveTransform(
            self.src_points.astype(np.float32),
            self.dst_points.astype(np.float32),
        )

    def mouse_callback(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            nearest_point = None
            nearest_distance = float("inf")

            for i, point in enumerate(self.src_points):
                distance = np.hypot(
                    float(point[0]) - x,
                    float(point[1]) - y,
                )

                if (
                    distance < self.drag_radius
                    and distance < nearest_distance
                ):
                    nearest_distance = distance
                    nearest_point = i

            if nearest_point is not None:
                self.selected_point = nearest_point
                self.dragging = True
                print(f"[INFO] Selected P{nearest_point + 1}")

        elif event == cv2.EVENT_MOUSEMOVE and self.dragging:
            if self.selected_point is not None:
                new_x = np.clip(
                    x,
                    20,
                    self.width - 21,
                )

                new_y = np.clip(
                    y,
                    20,
                    self.height - 21,
                )

                self.src_points[self.selected_point] = [
                    new_x,
                    new_y,
                ]

                self.dirty = True

        elif event == cv2.EVENT_LBUTTONUP:
            self.dragging = False
            self.selected_point = None

    def draw(self, frame):
        display = frame.copy()

        points = self.src_points.astype(np.int32)

        cv2.polylines(
            display,
            [points],
            True,
            (255, 255, 0),
            3,
        )

        for i, point in enumerate(points):
            x, y = map(int, point)

            point_color = (
                (0, 255, 0)
                if self.selected_point == i
                else (0, 0, 255)
            )

            cv2.circle(
                display,
                (x, y),
                24,
                (255, 255, 255),
                3,
            )

            cv2.circle(
                display,
                (x, y),
                17,
                point_color,
                -1,
            )

            cv2.circle(
                display,
                (x, y),
                5,
                (255, 255, 255),
                -1,
            )

            label_x = min(x + 28, self.width - 65)
            label_y = max(y - 25, 35)

            cv2.rectangle(
                display,
                (label_x - 5, label_y - 23),
                (label_x + 55, label_y + 5),
                (0, 0, 0),
                -1,
            )

            cv2.putText(
                display,
                f"P{i + 1}",
                (label_x, label_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 255),
                2,
            )

        cv2.rectangle(
            display,
            (10, 10),
            (460, 165),
            (0, 0, 0),
            -1,
        )

        instructions = [
            "TRAFFICSENSE CALIBRATION",
            "DRAG P1 - P4: Adjust road corners",
            "C: Apply calibration",
            "S: Save calibration",
            "R: Reset calibration",
            "Q: Exit",
        ]

        for i, text in enumerate(instructions):
            cv2.putText(
                display,
                text,
                (20, 35 + i * 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.58,
                (0, 255, 255),
                2,
            )

        if self.dirty:
            status = "CALIBRATION NOT APPLIED - PRESS C"
            status_color = (0, 165, 255)
        else:
            status = "CALIBRATION ACTIVE"
            status_color = (0, 255, 0)

        cv2.putText(
            display,
            status,
            (20, FRAME_HEIGHT - 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            status_color,
            2,
        )

        return display

    def apply(self):
        contour = self.src_points.reshape(
            (-1, 1, 2)
        ).astype(np.int32)

        if abs(cv2.contourArea(contour)) < 100:
            print("[ERROR] Calibration area is too small.")
            return False

        if not cv2.isContourConvex(contour):
            print("[ERROR] Points must form a convex quadrilateral.")
            return False

        new_matrix = self.calculate_homography()

        if not np.isfinite(new_matrix).all():
            print("[ERROR] Invalid homography matrix.")
            return False

        if abs(np.linalg.det(new_matrix)) < 1e-12:
            print("[ERROR] Homography matrix is singular.")
            return False

        self.matrix = new_matrix
        self.dirty = False

        print("[SUCCESS] Homography updated successfully.")
        return True

    def save(self):
        if self.dirty:
            print("[WARNING] Press C before saving calibration.")
            return

        np.save(HOMOGRAPHY_FILE, self.matrix)
        np.save(SOURCE_POINTS_FILE, self.src_points)

        print("[SUCCESS] Calibration saved.")

    def reset(self):
        self.src_points = self.default_points.copy()

        self.selected_point = None
        self.dragging = False
        self.dirty = True

        print("[INFO] Calibration points reset.")
        print("[INFO] Press C to apply the default points.")

    def set_dimensions(self, width, length):
        if width <= 0 or length <= 0:
            print("[ERROR] Dimensions must be positive.")
            return False

        self.real_width = float(width)
        self.real_length = float(length)

        self.dst_points = np.float32([
            [0, 0],
            [self.real_width, 0],
            [self.real_width, self.real_length],
            [0, self.real_length],
        ])

        self.dirty = True

        print("[INFO] Road dimensions changed.")
        return True


# ============================================================
# 12. WEB CALIBRATION SHARED STATE
# ============================================================

calibration_lock = threading.RLock()
active_calibration = None
active_speed_estimator = None


def get_calibration_state():
    with calibration_lock:
        if active_calibration is None:
            return {
                "ready": False,
                "message": "Detection is not running.",
            }

        return {
            "ready": True,
            "points": active_calibration.src_points.tolist(),
            "dirty": active_calibration.dirty,
            "width": FRAME_WIDTH,
            "height": FRAME_HEIGHT,
            "real_width": active_calibration.real_width,
            "real_length": active_calibration.real_length,
        }


def update_calibration_point(index, x, y):
    with calibration_lock:
        if active_calibration is None or index not in range(4):
            return False

        try:
            x = float(x)
            y = float(y)

            if not np.isfinite(x) or not np.isfinite(y):
                return False

            x = np.clip(x, 20, FRAME_WIDTH - 21)
            y = np.clip(y, 20, FRAME_HEIGHT - 21)

            active_calibration.src_points[index] = [x, y]
            active_calibration.dirty = True

            return True

        except (TypeError, ValueError):
            return False


def apply_web_calibration():
    with calibration_lock:
        if active_calibration is None:
            return False

        success = active_calibration.apply()

        if success and active_speed_estimator is not None:
            active_speed_estimator.reset(
                active_calibration.matrix.copy()
            )

        return success


def save_web_calibration():
    with calibration_lock:
        if active_calibration is None or active_calibration.dirty:
            return False

        try:
            active_calibration.save()

            return (
                os.path.exists(HOMOGRAPHY_FILE)
                and os.path.exists(SOURCE_POINTS_FILE)
            )

        except Exception as error:
            print(f"[CALIBRATION SAVE ERROR] {error}")
            return False


def reset_web_calibration():
    with calibration_lock:
        if active_calibration is None:
            return False

        active_calibration.reset()
        success = active_calibration.apply()

        if success and active_speed_estimator is not None:
            active_speed_estimator.reset(
                active_calibration.matrix.copy()
            )

        return success


# ============================================================
# 13. NON-BLOCKING RTSP FRAME GRABBER
# ============================================================

class RTSPStreamGrabber:

    def __init__(self, src):
        self.cap = cv2.VideoCapture(
            src,
            cv2.CAP_FFMPEG,
            [
                cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 10000,
                cv2.CAP_PROP_READ_TIMEOUT_MSEC, 10000,
            ],
        )

        if not self.cap.isOpened():
            self.cap.release()

            raise RuntimeError(
                "Unable to connect to Dahua CCTV. "
                "Check RTSP URL, credentials and camera settings."
            )

        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.lock = threading.Lock()
        self.running = True

        self.ret = False
        self.frame = None
        self.timestamp = None

        self.thread = threading.Thread(
            target=self._update,
            daemon=True,
        )

        self.thread.start()

        print("[SUCCESS] RTSP stream connected.")

    def _update(self):
        while self.running:
            ret, frame = self.cap.read()

            if not ret:
                time.sleep(0.05)
                continue

            capture_time = time.time()

            with self.lock:
                self.ret = True
                self.frame = frame
                self.timestamp = capture_time

    def read(self):
        with self.lock:
            if self.frame is None:
                return False, None, None

            return (
                True,
                self.frame.copy(),
                self.timestamp,
            )

    def stop(self):
        self.running = False

        if self.thread.is_alive():
            self.thread.join(timeout=2.0)

        self.cap.release()

        print("[INFO] RTSP stream stopped.")


# ============================================================
# 14. VIDEO FILE GRABBER
# ============================================================

class VideoFileGrabber:

    def __init__(self, path, loop=False):
        self.cap = cv2.VideoCapture(path)

        if not self.cap.isOpened():
            self.cap.release()

            raise RuntimeError(
                f"Could not open video file: {path}"
            )

        fps = self.cap.get(cv2.CAP_PROP_FPS)

        if not fps or fps <= 0 or not np.isfinite(fps):
            fps = 25.0

        self.fps = fps
        self.loop = loop
        self.frame_index = 0
        self.finished = False

        print(f"[SUCCESS] Video opened: {path}")
        print(f"[VIDEO] FPS: {self.fps:.2f}")

    def read(self):
        if self.finished:
            return False, None, None

        ret, frame = self.cap.read()

        if not ret:
            if self.loop:
                self.cap.set(
                    cv2.CAP_PROP_POS_FRAMES,
                    0,
                )

                self.frame_index = 0
                ret, frame = self.cap.read()

            if not ret:
                self.finished = True
                print("[VIDEO] Finished processing.")
                return False, None, None

        timestamp = self.frame_index / self.fps
        self.frame_index += 1

        return True, frame, timestamp

    def stop(self):
        self.cap.release()
        print("[INFO] Video stopped.")


def open_camera01_source(source, video_path):
    """Open the requested Camera 01 video source."""

    if source == "video":
        if not video_path:
            raise RuntimeError(
                "TRAFFICSENSE_VIDEO is not configured."
            )

        return VideoFileGrabber(
            video_path,
            loop=LOOP_VIDEO
        )

    if source == "cctv":
        if not RTSP_URL:
            raise RuntimeError(
                "TRAFFICSENSE_RTSP_URL is not configured."
            )

        return RTSPStreamGrabber(RTSP_URL)

    raise ValueError(f"Unsupported camera source: {source}")

# ============================================================
# 15. SPEED ESTIMATOR
# ============================================================

class SpeedEstimator:

    def __init__(self, matrix, window_size=12):
        self.matrix = matrix

        self.tracks = defaultdict(
            lambda: deque(maxlen=window_size)
        )

        self.speeds = {}

    def calculate(
        self,
        track_id,
        bottom_center_px,
        timestamp,
    ):
        point = np.array(
            [[[
                float(bottom_center_px[0]),
                float(bottom_center_px[1]),
            ]]],
            dtype=np.float32,
        )

        transformed = cv2.perspectiveTransform(
            point,
            self.matrix,
        )

        world_x = float(transformed[0][0][0])
        world_y = float(transformed[0][0][1])

        self.tracks[track_id].append(
            (world_x, world_y, timestamp)
        )

        history = self.tracks[track_id]

        if len(history) < 5:
            return self.speeds.get(track_id, 0.0)

        x1, y1, t1 = history[0]
        x2, y2, t2 = history[-1]

        elapsed_time = t2 - t1

        if elapsed_time < MIN_TIME_INTERVAL:
            return self.speeds.get(track_id, 0.0)

        distance_m = np.hypot(
            x2 - x1,
            y2 - y1,
        )

        speed_kmh = (
            distance_m / elapsed_time
        ) * 3.6

        if not np.isfinite(speed_kmh):
            return self.speeds.get(track_id, 0.0)

        if not (
            MIN_SPEED_KMH
            <= speed_kmh
            <= MAX_SPEED_KMH
        ):
            return self.speeds.get(track_id, 0.0)

        previous_speed = self.speeds.get(track_id)

        if previous_speed is None:
            smoothed_speed = speed_kmh
        else:
            smoothed_speed = (
                EMA_ALPHA * speed_kmh
                + (1 - EMA_ALPHA) * previous_speed
            )

        self.speeds[track_id] = round(
            smoothed_speed,
            1,
        )

        return self.speeds[track_id]

    def reset(self, new_matrix):
        self.matrix = new_matrix

        self.tracks.clear()
        self.speeds.clear()

        print("[INFO] Speed histories reset.")


# ============================================================
# 16. LOAD MODELS
# ============================================================

def load_models():
    print("[INFO] Loading YOLO vehicle model...")

    vehicle_model = YOLO(
        MODEL_PATH,
        task="detect",
    )

    print("[INFO] Loading YOLO plate model...")

    plate_model = YOLO(
        PLATE_MODEL_PATH,
        task="detect",
    )

    print("[INFO] Loading YOLO helmet model...")

    helmet_model = YOLO(
        HELMET_MODEL_PATH,
        task="detect",
    )

    print(
        "[INFO] Helmet model classes:",
        helmet_model.names,
    )

    helmet_names = helmet_model.names

    if NO_HELMET_CLASS_ID not in helmet_names:
        raise ValueError(
            f"Class ID {NO_HELMET_CLASS_ID} not found in "
            f"helmet model. Available classes: {helmet_names}"
        )

    print("[SUCCESS] All models loaded.")

    return vehicle_model, plate_model, helmet_model


# ============================================================
# VIDEO EVIDENCE RECORDER
# ============================================================

VIDEO_EVIDENCE_DIR = os.path.join(EVIDENCE_DIR, "videos")
VIDEO_FPS = 15
VIDEO_WIDTH = 1280
VIDEO_HEIGHT = 720

VIDEO_PRE_SECONDS = 3
VIDEO_POST_SECONDS = 2

VIDEO_PRE_FRAMES = VIDEO_FPS * VIDEO_PRE_SECONDS
VIDEO_POST_FRAMES = VIDEO_FPS * VIDEO_POST_SECONDS



class ViolationVideoRecorder:

    def __init__(self):
        self.pre_buffer = deque(maxlen=VIDEO_PRE_FRAMES)
        self.active_events = {}
        self.seen_tracks = set()

        self.last_sample_time = 0.0
        self.sample_interval = 1.0 / VIDEO_FPS

        self.video_queue = queue.Queue()
        self.running = True

        os.makedirs(VIDEO_EVIDENCE_DIR, exist_ok=True)

        self.worker = threading.Thread(
            target=self._writer_worker,
            daemon=True,
            name="TrafficSenseVideoWriter",
        )
        self.worker.start()

        print("[VIDEO] Background video recorder started.")

    def observe(self, frame, confirmed_violations):
        """
        Maintain a rolling 3-second buffer and capture
        2 seconds after the first confirmed violation.
        """

        now = time.monotonic()
        sample = None

        # Sample frames at the configured video FPS.
        if now - self.last_sample_time >= self.sample_interval:
            sample = frame.copy()
            self.last_sample_time = now

        # Preserve frames before the current sample.
        previous_frames = list(self.pre_buffer)

        if sample is not None:
            self.pre_buffer.append(sample)

        newly_started = set()

        # Start recordings for confirmed violations.
        for track_id, violation_types in confirmed_violations.items():

            # Merge additional violation types into an active event.
            if track_id in self.active_events:
                existing_types = self.active_events[track_id]["types"]

                for violation in violation_types:
                    if violation not in existing_types:
                        existing_types.append(violation)

                continue

            if track_id in self.seen_tracks:
                continue

            self.seen_tracks.add(track_id)
            newly_started.add(track_id)

            event_frames = list(previous_frames)

            if sample is not None:
                event_frames.append(sample)

            # Use the same event ID as the AI violation ingestion.
            event_id = get_violation_event_id(track_id)

            self.active_events[track_id] = {
                "frames": event_frames,
                "remaining": VIDEO_POST_FRAMES,
                "types": list(violation_types),
                "event_id": event_id,
            }

            print(
                f"[VIDEO] Recording started | "
                f"ID:{track_id} | "
                f"Event:{event_id} | "
                f"Pre-buffer:{len(previous_frames)} frames"
            )

        # Capture the 2-second post-event footage.
        if sample is not None:

            completed_tracks = []

            for track_id, event in self.active_events.items():

                if track_id in newly_started:
                    continue

                event["frames"].append(sample)
                event["remaining"] -= 1

                if event["remaining"] <= 0:
                    completed_tracks.append(track_id)

            # Queue completed recordings for background encoding.
            for track_id in completed_tracks:

                event = self.active_events.pop(track_id)

                self._queue_video(
                    track_id,
                    event["types"],
                    event["frames"],
                    event["event_id"],
                )

                print(
                    f"[VIDEO] Recording completed | "
                    f"ID:{track_id} | "
                    f"Frames:{len(event['frames'])}"
                )

    def _queue_video(
        self,
        track_id,
        violation_types,
        frames,
        event_id
    ):

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        type_name = "_".join(
            item.replace(" ", "")
            for item in violation_types
        )

        filename = (
            f"{timestamp}_{CAMERA_ID}_"
            f"ID{track_id}_{type_name}.mp4"
        )

        output_path = os.path.join(
            VIDEO_EVIDENCE_DIR,
            filename,
        )

        self.video_queue.put({
            "track_id": track_id,
            "types": list(violation_types),
            "frames": frames,
            "path": output_path,
            "event_id": event_id,
        })

    def _writer_worker(self):

        while True:

            item = self.video_queue.get()

            if item is None:
                self.video_queue.task_done()
                break

            writer = None

            try:
                frames = item["frames"]
                output_path = item["path"]

                if not frames:
                    print("[VIDEO ERROR] No frames available.")
                    continue

                height, width = frames[0].shape[:2]

                selected_codec = None

                # Try H.264 first, then MP4V.
                for codec in ("avc1", "mp4v"):

                    fourcc = cv2.VideoWriter_fourcc(*codec)

                    test_writer = cv2.VideoWriter(
                        output_path,
                        fourcc,
                        VIDEO_FPS,
                        (width, height),
                    )

                    if test_writer.isOpened():
                        writer = test_writer
                        selected_codec = codec
                        break

                    test_writer.release()

                if writer is None:
                    print(
                        "[VIDEO ERROR] Neither H.264 nor MP4V "
                        "could open a video writer."
                    )
                    continue

                for video_frame in frames:
                    writer.write(video_frame)

                writer.release()
                writer = None
                if os.path.exists(output_path):
                    print(
                        f"[VIDEO SAVED] {output_path} | "
                        f"Codec:{selected_codec} | "
                        f"Frames:{len(frames)} | "
                        f"Event:{item['event_id']}"
                    )

                    # Send the completed MP4 to the background uploader.
                    try:
                        video_upload_queue.put_nowait({
                            "path": output_path,
                            "event_id": item["event_id"],
                        })

                        print(
                            f"[VIDEO QUEUED FOR UPLOAD] "
                            f"Event: {item['event_id']}"
                        )

                    except queue.Full:
                        print(
                            f"[VIDEO UPLOAD QUEUE FULL] "
                            f"Local backup retained: {output_path}"
                        )


            except Exception as error:
                print(f"[VIDEO WRITER ERROR] {error}")

            finally:
                if writer is not None:
                    writer.release()

                self.video_queue.task_done()

    def stop(self):

        # Finish any recordings that are still active.
        for track_id, event in list(self.active_events.items()):

            self._queue_video(
                track_id,
                event["types"],
                event["frames"],
                event["event_id"],
            )

        self.active_events.clear()

        # Wait for all queued videos to finish encoding.
        self.video_queue.join()

        # Stop the background writer.
        self.video_queue.put(None)
        self.worker.join(timeout=30)

        if self.worker.is_alive():
            print("[VIDEO WARNING] Writer thread did not stop in time.")
        else:
            print("[VIDEO] Background video recorder stopped.")


# ============================================================
# 17. MAIN EXECUTION LOOP
# ============================================================

def main(video_path=None, web_mode=False):
    global latest_jpeg, frame_version
    global active_calibration, active_speed_estimator

    # Camera 01 always starts with prerecorded footage.
    global CAMERA_SOURCE

    active_source = "video"

    if not video_path:
        raise RuntimeError(
            "No prerecorded video configured. "
            "Set TRAFFICSENSE_VIDEO."
        )

    with source_lock:
        CAMERA_SOURCE = "video"

    _write_source_file("video")

    print("[CAMERA 01] Default source: VIDEO FOOTAGE")

    # Start dynamic speed-limit retrieval before detection.
    start_speed_limit_refresh()

    if web_mode:
        with state_lock:
            detection_state.update({
                "status": "Starting",
                "camera_id": CAMERA_ID,
                "speed_limit": get_speed_limit(),
                "vehicles": 0,
                "motorcycle": 0,
                "car": 0,
                "truck": 0,
                "violations": 0,
                "no_helmet_count": 0,
                "avg_speed": 0.0,
                "fps": 0.0,
            })

        with frame_condition:
            latest_jpeg = None
            frame_version = 0

    stream = None
    worker = None
    video_recorder = None

    try:
        model, plate_model, helmet_model = load_models()

        stream = open_camera01_source(
            active_source,
            video_path
        )

        if active_source == "video":
            frame_delay_ms = max(
                1,
                int(1000 / stream.fps)
            )
        else:
            frame_delay_ms = 1

        calibration = InteractiveCalibration()

        speed_estimator = SpeedEstimator(
            calibration.matrix.copy(),
            SPEED_HISTORY_SIZE,
        )

        with calibration_lock:
            active_calibration = calibration
            active_speed_estimator = speed_estimator

        # Start AI upload worker.
        # Start AI upload worker.
        start_ai_ingest_worker()

        # Start background video upload worker.
        start_video_upload_worker()

        # Start background video evidence recorder.
        video_recorder = ViolationVideoRecorder()
        # Start OCR worker.
        ocr_available.clear()

        worker = threading.Thread(
            target=ocr_worker,
            daemon=True,
            name="TrafficSenseOCR",
        )

        worker.start()

        overspeed_strikes = {}
        confirmed_violators = set()
        max_speed = {}

        no_helmet_strikes = {}
        confirmed_no_helmet = set()

        WINDOW_NAME = (
            "TrafficSense - Speed + ANPR + Helmet Detection"
        )

        if not web_mode:
            cv2.namedWindow(
                WINDOW_NAME,
                cv2.WINDOW_AUTOSIZE,
            )

            cv2.setMouseCallback(
                WINDOW_NAME,
                calibration.mouse_callback,
            )

        prev_time = time.time()
        fps = 0.0

        print("\n======================================")
        print(" TRAFFICSENSE SPEED + ANPR + HELMET")
        print("======================================")
        print(f"[CAMERA] {CAMERA_ID}")
        print(
            f"[SPEED LIMIT] {get_speed_limit():.1f} km/h"
        )

        if not web_mode:
            print("Mouse Drag : Adjust P1, P2, P3, P4")
            print("C          : Apply homography")
            print("S          : Save calibration")
            print("R          : Reset points")
            print("Q          : Exit")
        else:
            print("[INFO] FastAPI web-stream mode enabled.")

        print("======================================\n")

        while True:
            loop_start = time.time()
                # ==========================================
    # CAMERA 01 - CHECK FOR SOURCE CHANGES
    # ==========================================

            requested_source = get_requested_camera_source()

            if requested_source != active_source:

                print(
                    f"[CAMERA 01] Switching from "
                    f"{active_source.upper()} to "
                    f"{requested_source.upper()}..."
                )

                new_stream = None

                try:
                    # Open the new source before releasing the old one.
                    new_stream = open_camera01_source(
                        requested_source,
                        video_path
                    )

                    old_stream = stream
                    stream = new_stream

                    active_source = requested_source

                    # Release the previous source.
                    old_stream.stop()

                    if active_source == "video":
                        frame_delay_ms = max(
                            1,
                            int(1000 / stream.fps)
                        )
                    else:
                        frame_delay_ms = 1

                    # Reset speed calculations for the new source.
                    speed_estimator.reset(calibration.matrix)

                    # Reset vehicle violation history.
                    overspeed_strikes.clear()
                    confirmed_violators.clear()
                    max_speed.clear()

                    no_helmet_strikes.clear()
                    confirmed_no_helmet.clear()

                    # Reset ByteTrack trackers when available.
                    try:
                        predictor = getattr(model, "predictor", None)

                        trackers = getattr(
                            predictor,
                            "trackers",
                            []
                        )

                        for tracker in trackers:
                            if hasattr(tracker, "reset"):
                                tracker.reset()

                    except Exception as tracker_error:
                        print(
                            f"[TRACKER WARNING] {tracker_error}"
                        )

                    # Reset FPS timing.
                    prev_time = time.time()
                    fps = 0.0

                    print(
                        f"[CAMERA 01] Successfully switched to "
                        f"{active_source.upper()}."
                    )

                except Exception as switch_error:

                    print(
                        f"[SOURCE ERROR] Could not switch to "
                        f"{requested_source.upper()}: {switch_error}"
                    )

                    # Keep the old source running.
                    if new_stream is not None:
                        new_stream.stop()

                    with source_lock:
                        CAMERA_SOURCE = active_source

                    _write_source_file(active_source)

            # Read the latest limit once per frame. This keeps the
            # comparison and evidence request consistent for this frame.
            current_speed_limit = get_speed_limit()

            ret, native_frame, frame_timestamp = stream.read()

            if active_source == "video" and getattr(stream, "finished", False):
                break

            if not ret or native_frame is None:
                time.sleep(0.01)
                continue

            native_h, native_w = native_frame.shape[:2]

            scale_x = native_w / FRAME_WIDTH
            scale_y = native_h / FRAME_HEIGHT

            raw_frame = cv2.resize(
                native_frame,
                (FRAME_WIDTH, FRAME_HEIGHT),
            )

            detection_frame = raw_frame.copy()

            # -----------------------------------------------
            # YOLO VEHICLE TRACKING
            # -----------------------------------------------

            results = model.track(
                detection_frame,
                persist=True,
                tracker="bytetrack.yaml",
                classes=VEHICLE_CLASSES,
                imgsz=IMGSZ,
                conf=CONFIDENCE,
                verbose=False,
            )[0]

            # -----------------------------------------------
            # FULL-FRAME HELMET DETECTION
            # -----------------------------------------------

            detected_heads = detect_helmets(
                helmet_model,
                detection_frame,
            )

            # -----------------------------------------------
            # CALIBRATION OVERLAY
            # -----------------------------------------------

            frame = (
                raw_frame.copy()
                if web_mode
                else calibration.draw(raw_frame)
            )

            plate_calls_this_frame = 0

            current_motorcycles = 0
            current_cars = 0
            current_trucks = 0
            confirmed_violations_this_frame = {}

            # -----------------------------------------------
            # PROCESS VEHICLE DETECTIONS
            # -----------------------------------------------

            if (
                results.boxes is not None
                and results.boxes.id is not None
            ):
                boxes = (
                    results.boxes.xyxy
                    .cpu()
                    .numpy()
                    .astype(int)
                )

                track_ids = (
                    results.boxes.id
                    .cpu()
                    .numpy()
                    .astype(int)
                )

                class_ids = (
                    results.boxes.cls
                    .cpu()
                    .numpy()
                    .astype(int)
                )

                for box, track_id, cls_id in zip(
                    boxes,
                    track_ids,
                    class_ids,
                ):
                    if cls_id == 3:
                        current_motorcycles += 1
                    elif cls_id == 2:
                        current_cars += 1
                    elif cls_id in (5, 7):
                        current_trucks += 1

                    x1, y1, x2, y2 = map(int, box)

                    bottom_center = (
                        float((x1 + x2) / 2.0),
                        float(y2),
                    )

                    # ---------------------------------------
                    # CHECK CALIBRATION ZONE
                    # ---------------------------------------

                    with calibration_lock:
                        in_zone = (
                            cv2.pointPolygonTest(
                                calibration.src_points.astype(
                                    np.float32
                                ),
                                bottom_center,
                                False,
                            ) >= 0
                        )

                        calibration_is_applied = (
                            not calibration.dirty
                        )

                        if in_zone and calibration_is_applied:
                            kmh = speed_estimator.calculate(
                                track_id,
                                bottom_center,
                                frame_timestamp,
                            )
                        else:
                            kmh = speed_estimator.speeds.get(
                                track_id,
                                0.0,
                            )

                    # ---------------------------------------
                    # DYNAMIC SPEED VIOLATION CONFIRMATION
                    # ---------------------------------------

                    if in_zone and calibration_is_applied:
                        if kmh > current_speed_limit:
                            overspeed_strikes[track_id] = (
                                overspeed_strikes.get(track_id, 0) + 1
                            )

                            if (
                                overspeed_strikes[track_id]
                                >= OVERSPEED_CONFIRM_FRAMES
                            ):
                                if track_id not in confirmed_violators:
                                    print(
                                        f"[SPEED VIOLATION] "
                                        f"Camera:{CAMERA_ID} "
                                        f"ID:{track_id} "
                                        f"{kmh:.1f} km/h > "
                                        f"{current_speed_limit:.1f} km/h"
                                    )

                                confirmed_violators.add(track_id)

                        else:
                            overspeed_strikes[track_id] = 0

                    max_speed[track_id] = max(
                        max_speed.get(track_id, 0.0),
                        kmh,
                    )

                    is_speed_violator = (
                        track_id in confirmed_violators
                    )

                    # ---------------------------------------
                    # HELMET DETECTION
                    # ---------------------------------------

                    matched_heads = []
                    found_no_helmet = False

                    if cls_id == MOTORCYCLE_CLASS_ID:
                        matched_heads, found_no_helmet = (
                            match_helmet_to_motorcycle(
                                box,
                                detected_heads,
                                FRAME_WIDTH,
                            )
                        )

                        for head in matched_heads:
                            (
                                helmet_class,
                                helmet_conf,
                                hx1,
                                hy1,
                                hx2,
                                hy2,
                            ) = head

                            if helmet_class == NO_HELMET_CLASS_ID:
                                cv2.rectangle(
                                    frame,
                                    (hx1, hy1),
                                    (hx2, hy2),
                                    (0, 0, 255),
                                    3,
                                )

                                cv2.putText(
                                    frame,
                                    f"NO HELMET {helmet_conf:.2f}",
                                    (hx1, max(20, hy1 - 8)),
                                    cv2.FONT_HERSHEY_SIMPLEX,
                                    0.55,
                                    (0, 0, 255),
                                    2,
                                )

                            else:
                                cv2.rectangle(
                                    frame,
                                    (hx1, hy1),
                                    (hx2, hy2),
                                    (0, 255, 0),
                                    2,
                                )

                                cv2.putText(
                                    frame,
                                    f"HELMET {helmet_conf:.2f}",
                                    (hx1, max(20, hy1 - 8)),
                                    cv2.FONT_HERSHEY_SIMPLEX,
                                    0.55,
                                    (0, 255, 0),
                                    2,
                                )

                        if found_no_helmet:
                            no_helmet_strikes[track_id] = (
                                no_helmet_strikes.get(track_id, 0) + 1
                            )

                            if (
                                no_helmet_strikes[track_id]
                                >= VIOLATION_CONFIRM_FRAMES
                            ):
                                if track_id not in confirmed_no_helmet:
                                    print(
                                        f"[HELMET VIOLATION] "
                                        f"ID:{track_id} Without Helmet"
                                    )

                                confirmed_no_helmet.add(track_id)

                        else:
                            no_helmet_strikes[track_id] = 0

                    is_helmet_violator = (
                        track_id in confirmed_no_helmet
                    )

                    is_violator = (
                        is_speed_violator
                        or is_helmet_violator
                    )
                    if is_violator:

                        current_violation_types = []

                        if is_speed_violator:
                            current_violation_types.append("OVERSPEED")

                        if is_helmet_violator:
                            current_violation_types.append("NO HELMET")

                        confirmed_violations_this_frame[track_id] = (
                            current_violation_types
                        )

                    # ---------------------------------------
                    # ANPR: SPEED OR NO-HELMET VIOLATORS
                    # ---------------------------------------

                    if (
                        is_violator
                        and ocr_available.is_set()
                        and track_id not in plate_final
                        and track_id not in in_progress_ids
                        and plate_calls_this_frame < MAX_PLATES_PER_FRAME
                        and not ocr_queue.full()
                        and (
                            time.time()
                            - last_plate_try.get(track_id, 0)
                        ) > PLATE_RETRY_SECONDS
                    ):
                        last_plate_try[track_id] = time.time()
                        plate_calls_this_frame += 1

                        box_native = (
                            int(x1 * scale_x),
                            int(y1 * scale_y),
                            int(x2 * scale_x),
                            int(y2 * scale_y),
                        )

                        violation_types = []

                        if is_speed_violator:
                            violation_types.append("OVERSPEED")

                        if is_helmet_violator:
                            violation_types.append("NO HELMET")

                        request_plate_read(
                            plate_model,
                            track_id,
                            box_native,
                            int(cls_id),
                            native_frame,
                            max_speed[track_id],
                            current_speed_limit,
                            violation_types,
                        )

                    # ---------------------------------------
                    # COLOR-CODE + LABEL
                    # ---------------------------------------

                    color = (
                        (0, 0, 255)
                        if (
                            kmh > current_speed_limit
                            or is_violator
                        )
                        else (0, 255, 0)
                    )

                    label = (
                        f"ID:{track_id} | {kmh:.1f} km/h"
                    )

                    if is_speed_violator:
                        label += " | OVERSPEED"

                    if is_helmet_violator:
                        label += " | NO HELMET"

                    plate_text = plate_cache.get(
                        track_id,
                        ocr_status.get(
                            track_id,
                            "Searching plate..."
                        ),
                    )

                    if is_violator:
                        plate_label = f"PLATE: {plate_text}"

                        cv2.putText(
                            frame,
                            plate_label,
                            (x1, min(FRAME_HEIGHT - 10, y2 + 25)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            (0, 255, 255),
                            2,
                        )

                    # Slightly shrink the displayed vehicle box.
                    shrink = 0.01

                    box_w = x2 - x1
                    box_h = y2 - y1

                    draw_x1 = int(x1 + box_w * shrink)
                    draw_y1 = int(y1 + box_h * shrink)
                    draw_x2 = int(x2 - box_w * shrink)
                    draw_y2 = int(y2 - box_h * shrink)

                    cv2.rectangle(
                        frame,
                        (draw_x1, draw_y1),
                        (draw_x2, draw_y2),
                        color,
                        1,
                    )

                    cv2.circle(
                        frame,
                        (
                            int(bottom_center[0]),
                            int(bottom_center[1]),
                        ),
                        5,
                        (0, 255, 255),
                        -1,
                    )

                    cv2.putText(
                        frame,
                        label,
                        (x1, max(190, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.65,
                        color,
                        2,
                    )

            # -----------------------------------------------
            # DISPLAY CAMERA ID AND CURRENT SPEED LIMIT
            # -----------------------------------------------

            cv2.rectangle(
                frame,
                (10, 10),
                (420, 75),
                (0, 0, 0),
                -1,
            )

            cv2.putText(
                frame,
                f"{CAMERA_ID} | SPEED LIMIT: "
                f"{current_speed_limit:.1f} km/h",
                (20, 38),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 255),
                2,
            )

            cv2.putText(
                frame,
                f"FPS: {fps:.1f}",
                (20, FRAME_HEIGHT - 55),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 255),
                2,
            )

            # -----------------------------------------------
            # CALCULATE FPS
            # -----------------------------------------------

            current_time = time.time()
            elapsed = current_time - prev_time

            fps = 1.0 / max(1e-5, elapsed)
            prev_time = current_time

            # Update FPS overlay after calculation.
            cv2.putText(
                frame,
                f"FPS: {fps:.1f}",
                (20, FRAME_HEIGHT - 55),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 255),
                2,
            )
            # -----------------------------------------------
            # RECORD ANNOTATED VIOLATION VIDEO
            # -----------------------------------------------

            if video_recorder is not None:
                video_recorder.observe(
                    frame,
                    confirmed_violations_this_frame,
                )
            # -----------------------------------------------
            # PUBLISH FRAME OR DISPLAY DESKTOP WINDOW
            # -----------------------------------------------

            if web_mode:
                success, encoded_frame = cv2.imencode(
                    ".jpg",
                    frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 80],
                )

                if success:
                    with frame_condition:
                        latest_jpeg = encoded_frame.tobytes()
                        frame_version += 1
                        frame_condition.notify_all()

                current_speeds = [
                    speed
                    for speed in speed_estimator.speeds.values()
                    if speed > 0
                ]

                average_speed = (
                    sum(current_speeds) / len(current_speeds)
                    if current_speeds
                    else 0.0
                )

                all_violators = (
                    confirmed_violators | confirmed_no_helmet
                )

                with state_lock:
                    detection_state.update({
                        "status": "Running",
                        "camera_id": CAMERA_ID,
                        "speed_limit": current_speed_limit,
                        "vehicles": (
                            current_motorcycles
                            + current_cars
                            + current_trucks
                        ),
                        "motorcycle": current_motorcycles,
                        "car": current_cars,
                        "truck": current_trucks,
                        "violations": len(all_violators),
                        "no_helmet_count": len(
                            confirmed_no_helmet
                        ),
                        "avg_speed": round(average_speed, 1),
                        "fps": round(fps, 1),
                    })

                if active_source == "video" and PLAYBACK_REALTIME:
                    spent_ms = int(
                        (time.time() - loop_start) * 1000
                    )

                    wait_ms = max(
                        1,
                        frame_delay_ms - spent_ms,
                    )

                    time.sleep(wait_ms / 1000.0)

            else:
                cv2.imshow(WINDOW_NAME, frame)

                if active_source == "video" and PLAYBACK_REALTIME:
                    spent_ms = int(
                        (time.time() - loop_start) * 1000
                    )

                    wait_ms = max(
                        1,
                        frame_delay_ms - spent_ms,
                    )
                else:
                    wait_ms = 1

                key = cv2.waitKey(wait_ms) & 0xFF

                if key == ord("c"):
                    if calibration.apply():
                        speed_estimator.reset(
                            calibration.matrix
                        )

                elif key == ord("s"):
                    calibration.save()

                elif key == ord("r"):
                    calibration.reset()

                elif key == ord("q"):
                    break

                elif key == ord(" ") and active_source == "video":
                    print(
                        "[SYSTEM] Paused. "
                        "Press any key to continue."
                    )
                    cv2.waitKey(0)

    except KeyboardInterrupt:
        print("\n[INFO] Detection interrupted.")

    finally:
        if video_path:
            wait_until = time.time() + 10

            while (
                (in_progress_ids or not ocr_queue.empty())
                and time.time() < wait_until
            ):
                time.sleep(0.2)

        try:
            ocr_queue.put(
                None,
                timeout=2,
            )

        except queue.Full:
            print(
                "[WARNING] OCR queue is full; "
                "worker will stop when possible."
            )
        # Finish encoding all active and queued video recordings.
        if video_recorder is not None:
            video_recorder.stop()

        # All completed videos have now been sent to the upload queue.
        # Wait until the background uploader finishes its pending jobs.
        video_upload_queue.join()

        # Stop the background video uploader.
        if (
            video_upload_worker_thread is not None
            and video_upload_worker_thread.is_alive()
        ):
            video_upload_queue.put(None)
            video_upload_worker_thread.join(timeout=180)

            if video_upload_worker_thread.is_alive():
                print("[VIDEO UPLOAD WARNING] Uploader did not stop in time.")

        if stream is not None:
            stream.stop()


        with calibration_lock:
            if active_calibration is locals().get("calibration"):
                active_calibration = None
                active_speed_estimator = None

        if not web_mode:
            cv2.destroyAllWindows()

        if web_mode:
            with state_lock:
                detection_state["status"] = "Stopped"

        stop_speed_limit_refresh()

        print("[INFO] TrafficSense detection stopped.")

def set_camera01_source(source):
    """Use the active Camera 01 source controller."""
    return switch_camera_source(source)
# ============================================================
# 18. FASTAPI DETECTION ENTRY POINT
# ============================================================

def run_detection():
    """Start the detection loop in FastAPI web-stream mode."""
    try:
        print(
            f"[TrafficSense] Starting speed2.py "
            f"for {CAMERA_ID} in FastAPI mode..."
        )

        main(VIDEO_PATH, web_mode=True)

    except Exception as error:
        print("\n========== TRAFFICSENSE ERROR ==========")
        print(f"[ERROR] {error}")
        traceback.print_exc()
        print("========================================\n")

        with state_lock:
            detection_state["status"] = "Error"

    finally:
        stop_speed_limit_refresh()

        with state_lock:
            if detection_state["status"] != "Error":
                detection_state["status"] = "Stopped"

        with frame_condition:
            frame_condition.notify_all()

        print("[TrafficSense] Detection worker stopped.")


# ============================================================
# 19. PLATE IMAGE VARIANTS FOR OCR
# ============================================================

def build_plate_variants(plate_crop):
    if plate_crop is None or plate_crop.size == 0:
        return []

    h, w = plate_crop.shape[:2]

    if w < 10 or h < 5:
        return []

    target_width = max(w, 400)
    scale = target_width / w

    new_width = int(w * scale)
    new_height = int(h * scale)

    enlarged = cv2.resize(
        plate_crop,
        (new_width, new_height),
        interpolation=cv2.INTER_CUBIC,
    )

    color = enlarged.copy()

    gray = cv2.cvtColor(
        enlarged,
        cv2.COLOR_BGR2GRAY,
    )

    clahe = cv2.createCLAHE(
        clipLimit=2.0,
        tileGridSize=(8, 8),
    )

    enhanced_gray = clahe.apply(gray)

    kernel = np.array([
        [0, -1, 0],
        [-1, 5, -1],
        [0, -1, 0],
    ])

    sharpened = cv2.filter2D(
        enhanced_gray,
        -1,
        kernel,
    )

    return [
        color,
        enhanced_gray,
        sharpened,
    ]


# ============================================================
# 20. RUN PROGRAM
# ============================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=(
            "TrafficSense speed + ANPR + helmet detection"
        )
    )

    parser.add_argument(
        "--video",
        default=VIDEO_PATH,
        help=(
            "Path to a video file. "
            "If omitted, the RTSP camera is used."
        ),
    )

    parser.add_argument(
        "--camera-id",
        default=CAMERA_ID,
        help=(
            "Camera ID used to retrieve the MongoDB speed limit. "
            "Example: CAMERA-01 or CAMERA-02"
        ),
    )

    args = parser.parse_args()

    CAMERA_ID = args.camera_id.strip().upper()

    main(args.video)
