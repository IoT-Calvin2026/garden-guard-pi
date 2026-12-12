"""
GardenGuard detection on the Pi: motion -> YOLO26 (NCNN) -> photo + Firebase.

    python detect.py                       # watch the team's live stream (stream.py must be running)
    python detect.py --camera              # use the camera directly (stream.py must NOT be running)
    python detect.py --no-firebase         # only save photos on the Pi and print detections
    python detect.py --model models/garden_ncnn_model   # after fine-tuning

Run export.py once first, so models/yolo26n_ncnn_model exists. Press Ctrl+C to stop.
"""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(1, str(Path(__file__).resolve().parent.parent))

import numpy as np

import config
import firebase_reporter
import firebase_store
from detector import MotionDetector, WildlifeDetector, make_event, save_capture
from sources import CameraSource, StreamSource


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--camera", action="store_true", help="open the camera directly instead of watching the stream")
    p.add_argument("--stream-url", default=config.STREAM_URL, help="MJPEG stream to watch")
    p.add_argument("--model", default=str(config.PI_MODEL))
    p.add_argument("--no-firebase", action="store_true", help="don't upload anything")
    return p.parse_args()


def main():
    args = parse_args()

    print("Loading YOLO26...")
    detector = WildlifeDetector(args.model)
    detector.detect(np.zeros((config.IMGSZ, config.IMGSZ, 3), np.uint8))   # warm-up, so the first real one isn't slow

    reporter = None if args.no_firebase else firebase_reporter.connect()
    source = CameraSource() if args.camera else StreamSource(args.stream_url)
    motion = MotionDetector()
    last_trigger = 0.0
    print("GardenGuard detection is running. Press Ctrl+C to stop.")

    try:
        while True:
            gray = source.next_gray()
            if gray is None:
                continue                                  # no new frame yet
            score = motion.score(MotionDetector.shrink(gray))
            if not motion.is_motion(score) or time.time() - last_trigger < config.COOLDOWN_S:
                continue
            last_trigger = time.time()

            t0 = time.perf_counter()
            burst = source.burst(config.BURST_FRAMES)
            hit = detector.best_of(burst) if burst else None
            ms = (time.perf_counter() - t0) * 1000

            if hit is None:
                print(f"motion (score {score:.1f}) but nothing we watch for [{ms:.0f} ms]")
                continue

            det, annotated = hit
            path, ts = save_capture(annotated, det.label)
            print(json.dumps(make_event(det, path, ts, score)), f"[{ms:.0f} ms]")

            if reporter:
                try:
                    doc_id = reporter.report(det, path, ts, score)
                    print(
                        f"  uploaded to Firebase: Firestore "
                        f"{firebase_store.MOTION_DETECTION_COLLECTION}/{doc_id}; "
                        f"Storage {firebase_store.STORAGE_FOLDER}/{path.name}"
                    )
                except Exception as error:   # no internet, permissions... keep watching anyway
                    print(f"  [warn] upload failed ({error}); the photo is still saved at {path}")
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        source.close()


if __name__ == "__main__":
    main()
