# GardenGuard detection (YOLO26)

Spots animals in the garden: when something moves, YOLO26 looks at a few frames, and if it
recognizes something we watch for, the photo goes to Firebase Storage and the details go to
Firestore.

```text
live stream ──► motion? ──► YOLO26n on 3 frames ──► photo saved in ml/captures/
                                                   ├─► Firebase Storage: detections/<time>_<label>.jpg
                                                   └─► Firestore event + motion_detection documents
```

Training and webcam testing happen on a Mac, in the `GardenGuard/ML` folder.

## Why it reads the stream

Only one program can use the Pi camera at a time. The `picam.service` system service runs
`stream.py`; by default detection watches `http://localhost:8000/stream.mjpg` locally on the Pi.
That lets detection and the live feed share the stream without opening the camera a second time.

Keep `picam.service` running when using the default mode. Do not start a second `stream.py`.
For a browser on another device, use `http://<pi-ip>:8000/` or forward port 8000 in VS Code;
`localhost` in the detector's terminal refers to the Pi, not your browser's computer.

Use `--camera` only when `picam.service` is stopped and the active Python environment can
access the system `picamera2` package.

## Setup (once, on the Pi)

These commands reuse the repository's root `.venv`; do not create a second
environment under `ml/`.

```bash
cd ~/garden-guard-pi
source .venv/bin/activate
mkdir -p "$HOME/pip-tmp"
TMPDIR="$HOME/pip-tmp" python -m pip install -r ml/requirements.txt
python ml/export.py                             # downloads yolo26n.pt and makes ml/models/yolo26n_ncnn_model
```

For Firebase, the repo's `.env` needs the same key the simulator uses:

```
FIREBASE_SERVICE_ACCOUNT=firebase-service-account.json
# optional, this is the default:
FIREBASE_STORAGE_BUCKET=garden-guard-2ef76.firebasestorage.app
```

Storage has to be turned on once in the Firebase console (Build → Storage → Get started).

## Run

```bash
cd ~/garden-guard-pi
source .venv/bin/activate

python ml/detect.py                 # watch the systemd-managed live stream
python ml/detect.py --camera        # direct camera access; stop picam.service first
python ml/detect.py --no-firebase   # test without uploading anything
```

Stop it with Ctrl+C.

## What gets saved

Each detection creates an `event` document with `eventType: "motion"` and a
linked document in the `motion_detection` collection. The `eventID` field is a
Firestore reference to the parent event. Local weather fields are placeholders
until an NWS source is connected.

The `motion_detection` document contains:

| Field | Example | Meaning |
| --- | --- | --- |
| `eventID` | reference to `event/<document-id>` | Parent motion event |
| `label` | `"cat"` | What YOLO thinks it is |
| `confidence` | `0.87` | How sure it is (0 to 1) |
| `box` | `[412, 230, 690, 515]` | Where it is in the photo: x1, y1, x2, y2 in pixels |
| `motionScore` | `24.5` | How much the picture changed |
| `imagePath` | `"detections/20261205_153012_cat.jpg"` | The photo's path in Firebase Storage |

Photos are also kept on the Pi in `ml/captures/`. If Firebase can't be reached, detection keeps
running and only saves locally.

## Tuning (`config.py`)

- `MOTION_THRESHOLD`: raise it if wind, plants or shadows keep setting it off.
- `CONF`: raise it for fewer wrong labels, lower it to catch animals that are far away or hidden.
- `COOLDOWN_S`: seconds to ignore motion after a detection (also limits uploads).
- `WATCH_LABELS`: which labels to report. Set it to `None` after fine-tuning on garden animals.

The stock model is trained on everyday photos, so it's less accurate on the NoIR camera's
night (infrared) images. Fine-tuning with our own captures will help; see `GardenGuard/ML`.
