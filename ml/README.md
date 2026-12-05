# GardenGuard detection (YOLO26)

Spots animals in the garden: when something moves, YOLO26 looks at a few frames, and if it
recognizes something we watch for, the photo goes to Firebase Storage and the details go to
Firestore.

```text
live stream (stream.py) ──► motion? ──► YOLO26n on 3 frames ──► photo saved in ml/captures/
                                                              ├─► Firebase Storage: detections/<time>_<label>.jpg
                                                              └─► Firestore "detections" document
```

Training and webcam testing happen on a Mac, in the `GardenGuard/ML` folder.

## Why it reads the stream

Only one program can use the Pi camera at a time. `stream.py` already has it, so by default
detection watches `http://localhost:8000/stream.mjpg` like any other viewer. That way the live
feed and detection can run together, and nothing in `stream.py` changes.

If the stream isn't running, use `--camera` to open the camera directly.

## Setup (once, on the Pi)

```bash
cd ~/garden-guard-pi/ml
python3 -m venv --system-site-packages .venv   # --system-site-packages lets it see picamera2
source .venv/bin/activate
pip install -r requirements.txt                 # about 1-1.5 GB, mostly PyTorch
python export.py                                # downloads yolo26n.pt and makes models/yolo26n_ncnn_model
```

For Firebase, the repo's `.env` (one folder up) needs the same key the simulator uses:

```
FIREBASE_SERVICE_ACCOUNT=firebase-service-account.json
# optional, this is the default:
FIREBASE_STORAGE_BUCKET=garden-guard-2ef76.firebasestorage.app
```

Storage has to be turned on once in the Firebase console (Build → Storage → Get started).

## Run

```bash
cd ~/garden-guard-pi/ml
source .venv/bin/activate

python detect.py                 # watch the live stream (start stream.py first)
python detect.py --camera        # use the camera directly (stream.py must be stopped)
python detect.py --no-firebase   # test without uploading anything
```

Stop it with Ctrl+C.

## What gets saved

Each detection makes one document in Firestore's `detections` collection:

| Field | Example | Meaning |
| --- | --- | --- |
| `label` | `"cat"` | What YOLO thinks it is |
| `confidence` | `0.87` | How sure it is (0 to 1) |
| `box` | `[412, 230, 690, 515]` | Where it is in the photo: x1, y1, x2, y2 in pixels |
| `motionScore` | `24.5` | How much the picture changed |
| `imagePath` | `"detections/20261205_153012_cat.jpg"` | The photo's path in Firebase Storage |
| `createdAt` | timestamp | When it was seen |

Photos are also kept on the Pi in `ml/captures/`. If Firebase can't be reached, detection keeps
running and only saves locally.

## Tuning (`config.py`)

- `MOTION_THRESHOLD`: raise it if wind, plants or shadows keep setting it off.
- `CONF`: raise it for fewer wrong labels, lower it to catch animals that are far away or hidden.
- `COOLDOWN_S`: seconds to ignore motion after a detection (also limits uploads).
- `WATCH_LABELS`: which labels to report. Set it to `None` after fine-tuning on garden animals.

The stock model is trained on everyday photos, so it's less accurate on the NoIR camera's
night (infrared) images. Fine-tuning with our own captures will help; see `GardenGuard/ML`.
