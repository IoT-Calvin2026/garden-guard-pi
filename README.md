# garden-guard-pi

This repository holds the core Raspberry Pi code for the Garden Guard monitoring system, including simulated Firestore data and the HTTP MJPEG video live stream.

## Vscode PI Setup

- When logged into the pi over SSH, make sure the Remote - SSH extension is installed to develop in vscode.
- When logged in over raspberrypi connect, install the Remote - Tunnels extension and run ```code tunnel``` to start the vscode server. 

## Local Development

Ensure the virtual environment and required packages are installed.
```
python3 -m venv .venv
source .venv/bin/activate
mkdir -p "$HOME/pip-tmp"
TMPDIR="$HOME/pip-tmp" python -m pip install -r requirements.txt
```

Next, start the HiveMQ broker in a docker container using and replace EXAMPLE-KEY with your free license key:
```
docker run --name hivemq -p 8080:8080 -p 1883:1883 --pull=always -e HIVEMQ_LICENSE_KEY='EXAMPLE-KEY' -e HIVEMQ_LOG_BASED_CLUSTERING_ENABLED=true   hivemq/hivemq4:latest
```

## Firebase data simulator

The Pi writes random data directly to Firestore without a backend or MQTT
broker. Add `FIREBASE_SERVICE_ACCOUNT=firebase-service-account.json` to `.env`.

The simulator creates related `event` and `sensor_reading` documents. Firestore
document IDs are the primary keys; `sensor_reading.eventID` is a Firestore
reference to its parent event. It uses these fields:

- `event`: `createdAt`, `localTemp`, `localConditions`, `eventType`
- `sensor_reading`: `eventID`, `sensorID`, `soilMoisture`, `humidity`, `temperature`

For now, the simulator generates placeholder local weather values. `eventType`
is `sensor`; motion detections create their own `motion` event.

Create documents interactively:

```
source .venv/bin/activate
python3 firebase_simulator.py
```

The script asks how many Event and Sensor Reading pairs to create.

Create a specific number without a prompt:

```
python3 firebase_simulator.py --create 10
```

Delete the oldest sensor or motion events and their linked documents. With
`--delete-type both`, the count applies separately to each event type:

```
python3 firebase_simulator.py --delete 10
python3 firebase_simulator.py --delete 10 --delete-type sensor
```

The script asks for an event type when `--delete-type` is omitted, and asks for
a count when `--delete` has no number. Linked Firestore child documents are
deleted with their parent. Motion images in Firebase Storage are removed only
when no remaining `motion_detection` or legacy `detections` document refers to
the same object. The script accepts Storage object paths and Firebase download
URLs; it does not need or store a download token.

Clear the modeled `event`, `sensor_reading`, and `motion_detection` collections:

```
python3 firebase_simulator.py --clear
```

The clear command prints a warning and requires typing `DELETE` before
changes are made. It clears the modeled Firestore collections and removes
unshared linked Storage images. It does not migrate or clear documents in the
legacy `events`, `soil_moisture`, or `motion` collections; legacy `detections`
documents are retained and their image references are respected. Use `--yes`
only for trusted automation.

## Camera

To take a photo, set the DELAY_SECONDS, TOTAL_PHOTOS, and SAVE_DIRECTORY variables in ```delayed_photo.py``` and run the script.