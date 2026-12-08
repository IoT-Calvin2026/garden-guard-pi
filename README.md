# garden-guard-pi

This repository holds the core Raspberry Pi code for the Garden Guard monitoring system, which includes the picamera live stream, YOLO AI motion detection, connection to Firebase, and the Zigbee2MQTT docker container.

## Zigbee2MQTT Setup

1. Install Mosquitto on the Pi with ```sudo apt install-y mosquitto mosquitto-clients```
2. Add a local config file at /etc/mosquitto/conf.d/local.conf and allow mosquitto to listen to the docker container that will run Zigbee2MQTT: 
```
listener 1883 172.17.0.1
allow_anonymous true
```
3. Enable and start the mosquitto broker service.
4. Install Docker on the Pi and create the ```docker-compose.yml``` file as shown [here](https://www.zigbee2mqtt.io/guide/installation/02_docker.html)
5. Connect the Zigbee USB to the Pi and place its name (found via ```ls -l /dev/serial/by-id```) under the devices section.
6. Spin up the docker container and navigate to the onboarding found at port 8080
7. Enable frontend, set the adapter's corresponding driver, set the mqtt server to route to ```mqtt://172.17.0.1:1883``` (the docker container), and then submit.
8. Navigate to the Pi's IP address at port 8080 and add devices!

## Local Development

Ensure the virtual environment and required packages are installed.
```
python3 -m venv .venv
source .venv/bin/activate
mkdir -p "$HOME/pip-tmp"
TMPDIR="$HOME/pip-tmp" python -m pip install -r requirements.txt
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

## Haozee Soil Moisture Sensor Listener

`soil_moisture_listener.py` subscribes to the configured Zigbee2MQTT device [Haozee HZ-SL10](https://www.zigbee2mqtt.io/devices/HZ-SL10.html) topic and writes each JSON reading to Firestore as a linked `event` and `sensor_reading`.

The following fields are tracked for each reading:
    - `soil_moisture` as `soilMoisture`
    - `temperature`, `battery`, `dry`, and `illuminance`
    - `temperature_unit` to `temperatureUnit`. 
    - `SENSOR_ID` to name the source of the reading, same as the Zigbee sensor name.

Each event also includes `localTemperature` and `localConditions` from the latest National Weather Service observation for the Grand Rapids airport (KGRR); the weather reading is cached for 10 minutes. If an NWS request fails after the
cached observation expires, that MQTT reading is logged and skipped.

`SENSOR_ID` string must be added to `.env`, optionally `MQTT_HOST` and `MQTT_PORT` if they ever change. Otherwise, the listener assumes the following defaults:

```ini
MQTT_HOST=172.17.0.1
MQTT_PORT=1883
MQTT_TOPIC=zigbee2mqtt/SENSOR_ID
```

To run manually:

```
source .venv/bin/activate
python3 soil_moisture_listener.py
```

The listener timestamps each received message. All temperatures by default are reported in Celsius. Messages without a numeric `soil_moisture`
value, or with a value outside 0-100, are logged and ignored.

## Camera Tools

The camera cannot be used by more than one script at the same time. To take a photo, stop picam.service from running. Next, set the DELAY_SECONDS, TOTAL_PHOTOS, and SAVE_DIRECTORY variables in ```tools/delayed_photo.py``` and run the script.