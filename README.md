# garden-guard-pi

This repository holds the core Raspberry Pi code for the Garden Guard monitoring system, which includes the picamera live stream, YOLO AI motion detection, connection to Firebase, and the Zigbee2MQTT docker container.

## Local Development

Ensure the virtual environment and required packages are installed. No requirements are needed for the picam service to run, but the venv is needed with the requirements defined in the root folder for `soil_moisture_listener.py` to run, and requirements defined under the `ml/` folder are needed for the vision system to run.
```
python3 -m venv .venv
source .venv/bin/activate
mkdir -p "$HOME/pip-tmp"
TMPDIR="$HOME/pip-tmp" python -m pip install -r requirements.txt
```

## Firebase Setup

The firestore app initialization is done globally in `firebase_store.py`. Add the service account path to the repo's `.env`:

```
FIREBASE_SERVICE_ACCOUNT=firebase-service-account.json
```

## Zigbee2MQTT and Mosquitto Setup

1. Install Mosquitto on the Pi with ```sudo apt install-y mosquitto mosquitto-clients```
2. Add a local config file at /etc/mosquitto/conf.d/local.conf and allow mosquitto to listen to the docker container that will run Zigbee2MQTT: 
```
listener 1883 172.17.0.1
allow_anonymous true
```
3. To make sure mosquitto can start on reboot, edit the system service file and add `After=docker.service` and `Requires=docker.serice` so that it waits for the zigbee container before trying to connect. Enable and start the mosquitto broker service.
4. Install Docker on the Pi and create the ```docker-compose.yml``` file as shown [here](https://www.zigbee2mqtt.io/guide/installation/02_docker.html)
5. Connect the Zigbee USB to the Pi and place its name (found via ```ls -l /dev/serial/by-id```) under the devices section.
6. Spin up the docker container and navigate to the onboarding found at port 8080
7. Enable frontend, set the adapter's corresponding driver, set the mqtt server to route to ```mqtt://172.17.0.1:1883``` (the docker container), and then submit.
8. Navigate to the Pi's IP address at port 8080 and add devices!

## Soil Moisture Sensor Listener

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

When run, the listener timestamps each received message. All temperatures by default are reported in Celsius. Messages without a numeric `soil_moisture` value, or with a value outside 0-100, are logged and ignored.

## Camera and Livestream

The streaming server is setup in `stream.py` and runs in the background via picam.service, served to the default root endpoint `/` at port 8000. Expose the port on the pi to tunnel to the stream or visit the pi's ip address at port 8000 when on the local network.

The camera cannot be used by more than one script at the same time. To take a photo manually, stop picam.service from running. Next, set the DELAY_SECONDS, TOTAL_PHOTOS, and SAVE_DIRECTORY variables in ```tools/delayed_photo.py``` and run the script.

Visit the README in the `ml/` directory for instructions on running the YOLO AI vision system.