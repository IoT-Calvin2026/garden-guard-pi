"""Shared Firebase Admin initialization and linked Firestore writes."""

import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from national_weather_service import get_current_conditions


REPO_DIR = Path(__file__).resolve().parent
load_dotenv(REPO_DIR / ".env")

FIREBASE_SERVICE_ACCOUNT = os.getenv("FIREBASE_SERVICE_ACCOUNT")
FIREBASE_STORAGE_BUCKET = os.getenv(
    "FIREBASE_STORAGE_BUCKET", "garden-guard-2ef76.firebasestorage.app"
)
EVENT_COLLECTION = "event"
SENSOR_READING_COLLECTION = "sensor_reading"
MOTION_DETECTION_COLLECTION = "motion_detection"
SENSOR_EVENT_TYPE = "sensor"
MOTION_EVENT_TYPE = "motion"
STORAGE_FOLDER = "detections"


def make_event_record(event_type: str, created_at: datetime) -> dict[str, object]:
    return {
        "createdAt": created_at,
        "eventType": event_type,
        **get_current_conditions(),
    }


def initialize_app():
    import firebase_admin
    from firebase_admin import credentials

    service_account = FIREBASE_SERVICE_ACCOUNT
    if not service_account:
        raise RuntimeError("FIREBASE_SERVICE_ACCOUNT must be set in .env")

    key_path = Path(service_account).expanduser()
    if not key_path.is_absolute():
        key_path = REPO_DIR / key_path
    if not key_path.is_file():
        raise RuntimeError(f"Firebase service account file not found: {key_path}")

    try:
        return firebase_admin.get_app()
    except ValueError:
        return firebase_admin.initialize_app(
            credentials.Certificate(str(key_path)),
            {"storageBucket": FIREBASE_STORAGE_BUCKET},
        )


def initialize_firestore():
    from firebase_admin import firestore

    return firestore.client(app=initialize_app())


def get_storage_bucket():
    from firebase_admin import storage

    app = initialize_app()
    return storage.bucket(FIREBASE_STORAGE_BUCKET, app=app)


def write_event_with_child(db, event, child_collection, child_data):
    """Atomically write an event and a document linked to it by eventID."""
    event_ref = db.collection(EVENT_COLLECTION).document()
    child_ref = db.collection(child_collection).document()
    linked_data = dict(child_data)
    linked_data["eventID"] = event_ref

    batch = db.batch()
    batch.set(event_ref, event)
    batch.set(child_ref, linked_data)
    batch.commit()
    return event_ref, child_ref
