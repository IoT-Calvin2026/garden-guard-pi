"""Camera-independent pieces: motion scoring, YOLO26 detection, saving captures."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

import config


@dataclass
class Detection:
    label: str
    confidence: float
    box: tuple[int, int, int, int]   # x1, y1, x2, y2 in pixels


class MotionDetector:
    """Frame differencing on small grayscale frames. Returns a motion score per frame."""

    def __init__(self, threshold: float = config.MOTION_THRESHOLD):
        self.threshold = threshold
        self.prev: np.ndarray | None = None
        self.last_diff: np.ndarray | None = None   # |cur - prev| per pixel, for visualizing

    @staticmethod
    def to_gray_small(frame_bgr: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        return MotionDetector.shrink(gray)

    @staticmethod
    def shrink(gray: np.ndarray) -> np.ndarray:
        """Resize a grayscale frame to MOTION_SIZE (skipped if it's already that size)."""
        w, h = config.MOTION_SIZE
        if gray.shape[:2] == (h, w):
            return gray
        return cv2.resize(gray, (w, h), interpolation=cv2.INTER_AREA)

    def score(self, gray_small: np.ndarray) -> float:
        cur = gray_small.astype(np.float32)   # float: squared diffs (up to 255^2) overflow int16
        if self.prev is None:
            self.prev = cur
            return 0.0
        diff = cur - self.prev
        self.last_diff = np.abs(diff)
        mse = float(np.square(diff).mean())
        self.prev = cur
        return mse

    def is_motion(self, score: float) -> bool:
        return score >= self.threshold


class WildlifeDetector:
    """Wraps a YOLO26 model (.pt on Mac, NCNN folder on Pi) and filters to watched labels."""

    def __init__(self, model_path, watch_labels=config.WATCH_LABELS,
                 conf: float = config.CONF, imgsz: int = config.IMGSZ):
        self.model = YOLO(str(model_path), task="detect")
        self.conf = conf
        self.imgsz = imgsz
        names = self.model.names
        if watch_labels is None:
            self.classes = None
        else:
            self.classes = [i for i, n in names.items() if n in watch_labels]
            missing = set(watch_labels) - set(names.values())
            if missing:
                print(f"[warn] model has no class named: {', '.join(sorted(missing))}")

    def detect(self, frame_bgr: np.ndarray):
        """Return (detections sorted by confidence, annotated BGR frame)."""
        result = self.model(frame_bgr, imgsz=self.imgsz, conf=self.conf,
                            classes=self.classes, verbose=False)[0]
        detections = [
            Detection(
                label=self.model.names[int(b.cls)],
                confidence=float(b.conf),
                box=tuple(int(v) for v in b.xyxy[0].tolist()),
            )
            for b in result.boxes
        ]
        detections.sort(key=lambda d: d.confidence, reverse=True)
        return detections, result.plot()

    def best_of(self, frames):
        """Classify a burst of frames; return (best Detection, annotated frame) or None."""
        best = None
        for frame in frames:
            detections, annotated = self.detect(frame)
            if detections and (best is None or detections[0].confidence > best[0].confidence):
                best = (detections[0], annotated)
        return best


def save_capture(annotated_bgr: np.ndarray, label: str,
                 capture_dir: Path = config.CAPTURE_DIR) -> tuple[Path, datetime]:
    capture_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc)
    path = capture_dir / f"{ts:%Y%m%d_%H%M%S}_{label}.jpg"
    cv2.imwrite(str(path), annotated_bgr)
    return path, ts


def make_event(detection: Detection, image_path: Path, ts: datetime,
               motion_score: float) -> dict:
    """The detection as plain JSON, for printing and logs."""
    return {
        "type": "wildlife_detection",
        "label": detection.label,
        "confidence": round(detection.confidence, 3),
        "box": list(detection.box),
        "motionScore": round(motion_score, 1),
        "imagePath": str(image_path),
        "timestamp": ts.isoformat(),
    }
