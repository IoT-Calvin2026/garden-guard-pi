"""Saves each detection to Firebase Storage and Firestore."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import firebase_store

try:
    import config
except ImportError:
    from ml import config

if TYPE_CHECKING:
    from ml.detector import Detection


class FirebaseReporter:
    def __init__(self):
        self.db = firebase_store.initialize_firestore()
        self.bucket = firebase_store.get_storage_bucket()
        print(f"Firebase ready: photos -> {self.bucket.name}/{firebase_store.STORAGE_FOLDER}, "
              f"details -> Firestore '{firebase_store.MOTION_DETECTION_COLLECTION}'")

    def report(self, detection: Detection, image: Path, ts: datetime, motion_score: float) -> str:
        """Upload a photo and create a linked motion event and detection."""
        event = firebase_store.make_event_record(firebase_store.MOTION_EVENT_TYPE, ts)
        storage_path = f"{firebase_store.STORAGE_FOLDER}/{image.name}"
        self.bucket.blob(storage_path).upload_from_filename(str(image), content_type="image/jpeg")

        detection_data = {
            "label": detection.label,
            "confidence": round(detection.confidence, 3),
            "box": list(detection.box),
            "motionScore": round(motion_score, 1),
            "imagePath": storage_path,
        }
        _, detection_ref = firebase_store.write_event_with_child(
            self.db,
            event,
            firebase_store.MOTION_DETECTION_COLLECTION,
            detection_data,
        )
        return detection_ref.id


def connect() -> FirebaseReporter | None:
    """Return a reporter, or None if Firebase isn't set up (detections are still saved on the Pi)."""
    try:
        return FirebaseReporter()
    except Exception as error:   # missing key, no internet, package not installed...
        print(f"[warn] Firebase unavailable ({error}). Detections will only be saved on the Pi.")
        return None
