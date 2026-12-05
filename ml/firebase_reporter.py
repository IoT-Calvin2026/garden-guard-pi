"""Saves each detection to Firebase: the photo to Storage, the details to Firestore.

Uses the same service account and .env setting as firebase_simulator.py.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import config
from detector import Detection


class FirebaseReporter:
    def __init__(self):
        import firebase_admin
        from firebase_admin import credentials, firestore, storage

        key = config.FIREBASE_SERVICE_ACCOUNT
        if not key:
            raise RuntimeError("FIREBASE_SERVICE_ACCOUNT isn't set in .env")
        key_path = Path(key)
        if not key_path.is_absolute():
            key_path = config.REPO_DIR / key_path   # .env paths are relative to the repo, not the ml folder
        if not key_path.exists():
            raise RuntimeError(f"Firebase key not found at {key_path}")

        if not firebase_admin._apps:
            firebase_admin.initialize_app(
                credentials.Certificate(str(key_path)),
                {"storageBucket": config.FIREBASE_STORAGE_BUCKET},
            )
        self.db = firestore.client()
        self.bucket = storage.bucket()
        print(f"Firebase ready: photos -> {self.bucket.name}/{config.STORAGE_FOLDER}, "
              f"details -> Firestore '{config.DETECTIONS_COLLECTION}'")

    def report(self, detection: Detection, image: Path, ts: datetime, motion_score: float) -> str:
        """Upload the photo, then add the Firestore document. Returns the new document's id."""
        storage_path = f"{config.STORAGE_FOLDER}/{image.name}"
        self.bucket.blob(storage_path).upload_from_filename(str(image), content_type="image/jpeg")

        _, doc = self.db.collection(config.DETECTIONS_COLLECTION).add({
            "label": detection.label,
            "confidence": round(detection.confidence, 3),
            "box": list(detection.box),
            "motionScore": round(motion_score, 1),
            "imagePath": storage_path,
            "createdAt": ts,
        })
        return doc.id


def connect() -> FirebaseReporter | None:
    """Return a reporter, or None if Firebase isn't set up (detections are still saved on the Pi)."""
    try:
        return FirebaseReporter()
    except Exception as error:   # missing key, no internet, package not installed...
        print(f"[warn] Firebase unavailable ({error}). Detections will only be saved on the Pi.")
        return None
