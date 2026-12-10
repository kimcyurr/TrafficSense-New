from pymongo import MongoClient
from datetime import datetime, timezone
import dns.resolver
import os
dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
dns.resolver.default_resolver.nameservers = ["8.8.8.8", "1.1.1.1"]

MONGO_URI = os.getenv("MONGODB_URI")

if not MONGO_URI:
    raise RuntimeError("MONGODB_URI is missing from environment variables")

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000)
db = client["acts_db"]
camera_settings_collection = db["camera_settings"]
users_collection = db["users"]
violations_collection = db["violations"]
plates_collection = db["captured_plates"]
# plates_collection = db["captured_plates"]

# Driver-submitted plate registrations and admin approval
# Driver-submitted vehicle registrations; separate from CCTV-captured plates.
driver_plate_registrations_collection = db["driver_plate_registrations"]
notifications_collection = db["notifications"]
points_history_collection = db["points_history"]
points_history_collection.create_index("driver_username")
points_history_collection.create_index("created_at")
notifications_collection.create_index("driver_username")
notifications_collection.create_index("violation_id")
notifications_collection.create_index("created_at")

# ADMIN NOTIFICATIONS
admin_notifications_collection = db["admin_notifications"]

admin_notifications_collection.create_index("created_at")
admin_notifications_collection.create_index("is_read")

notifications_collection.create_index(
    [("driver_username", 1), ("violation_id", 1)],
    unique=False
)
payments_collection = db["payments"]
appeals_collection = db["appeals"]
feedback_collection = db["feedback"]

feedback_collection.create_index([
    ("driver_username", 1),
    ("submitted_at", -1)
])
appeals_collection.create_index(
    "violation_id",
    unique=True
)

appeals_collection.create_index(
    [("driver_username", 1), ("submitted_at", -1)]
)

payments_collection.create_index(
    "payment_reference",
    unique=True
)

payments_collection.create_index(
    "violation_id",
    unique=True
)

payments_collection.create_index("driver_username")
payments_collection.create_index("status")
payments_collection.create_index("created_at")
# Temporary fix: keep the existing non-unique index.
driver_plate_registrations_collection.create_index(
    "plate_number_normalized"
)




vehicles_collection = db["vehicles"]
vehicles_collection.create_index("track_id")
vehicles_collection.create_index("timestamp")
# --- New collections for admin settings ---
settings_collection = db["settings"]
cameras_collection = db["cameras"]
audit_logs_collection = db["audit_logs"]

# Indexes
cameras_collection.create_index("name", unique=True)
audit_logs_collection.create_index("timestamp")
# Driver plate registration indexes
driver_plate_registrations_collection.create_index("driver_username")
driver_plate_registrations_collection.create_index("plate_number_normalized")
driver_plate_registrations_collection.create_index("status")
driver_plate_registrations_collection.create_index("submitted_at")
# users_collection.create_index("username", unique=True)  # enable only after checking there are no duplicate usernames
# Simulated TrafficSense fines (capstone demonstration only)
DEMO_FINE_AMOUNTS = {
    "no_helmet": 30,
    "overspeeding": 50,
    "default": 500.00
}

def get_demo_fine_amount(violation):
    violation_type = (
        violation.get("violation_type")
        or violation.get("type")
        or ""
    ).strip().lower().replace(" ", "_")

    return DEMO_FINE_AMOUNTS.get(
        violation_type,
        DEMO_FINE_AMOUNTS["default"]
    )
# --- Default detection settings (used when nothing is saved yet) ---
DEFAULT_DETECTION_SETTINGS = {
    "_id": "detection",
    "conf_violation": 0.50,
    "conf_vehicle": 0.50,
    "conf_plate": 0.50,
    "plate_votes_required": 3,
    "duplicate_cooldown_sec": 30,
}

def get_detection_settings():
    """Return saved detection settings, filling in any missing keys with defaults."""
    doc = settings_collection.find_one({"_id": "detection"}) or {}
    return {**DEFAULT_DETECTION_SETTINGS, **doc}

def save_detection_settings(new_values: dict):
    new_values.pop("_id", None)
    settings_collection.update_one(
        {"_id": "detection"}, {"$set": new_values}, upsert=True
    )

# --- Audit log helper ---
def log_action(username: str, action: str, details: str = ""):
    audit_logs_collection.insert_one({
        "username": username,
        "action": action,          # e.g. "login", "create_user", "update_settings"
        "details": details,
        "timestamp": datetime.now(timezone.utc),
    })
