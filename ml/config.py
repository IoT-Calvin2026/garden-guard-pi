"""Settings for GardenGuard detection on the Pi.

Anything marked "(.env)" can be changed in the repo's .env file without editing code.
"""

import os
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
REPO_DIR = ML_DIR.parent
MODELS_DIR = ML_DIR / "models"
CAPTURE_DIR = ML_DIR / "captures"

# Same .env file that firebase_simulator.py uses
try:
    from dotenv import load_dotenv
    load_dotenv(REPO_DIR / ".env")
except ImportError:
    pass

# --- model ---
# NCNN is the fastest format on the Pi. Run export.py once to create it.
BASE_MODEL = MODELS_DIR / "yolo26n.pt"
PI_MODEL = MODELS_DIR / "yolo26n_ncnn_model"

IMGSZ = 640            # image size YOLO works at
CONF = 0.40            # how sure YOLO has to be to count a detection

# Labels we care about. The stock model only knows COCO classes (no squirrel,
# rabbit, deer...). After fine-tuning on garden animals, set this to None so
# every class the new model knows gets reported.
WATCH_LABELS: set[str] | None = {
    "person", "bird", "cat", "dog", "horse", "sheep", "cow", "bear",
}

# --- where frames come from ---
# By default we watch the team's live stream, so stream.py and detection can run
# at the same time (only one program can open the camera).
STREAM_URL = os.getenv("STREAM_URL", "http://localhost:8000/stream.mjpg")   # (.env)
CAMERA_MAIN_SIZE = (1536, 864)   # used only with --camera (a native mode of the Camera Module 3)

# --- motion trigger ---
MOTION_SIZE = (320, 180)   # frames are shrunk to this before comparing (16:9, like the camera)
MOTION_THRESHOLD = 12.0    # raise it if wind, plants or shadows set it off
BURST_FRAMES = 3           # frames YOLO looks at per trigger; the best one wins
COOLDOWN_S = 10            # seconds to ignore motion after a trigger

# --- Firebase ---
FIREBASE_SERVICE_ACCOUNT = os.getenv("FIREBASE_SERVICE_ACCOUNT")   # (.env) same key as the simulator
FIREBASE_STORAGE_BUCKET = os.getenv(                                # (.env)
    "FIREBASE_STORAGE_BUCKET", "garden-guard-2ef76.firebasestorage.app"
)
DETECTIONS_COLLECTION = "detections"
STORAGE_FOLDER = "detections"
