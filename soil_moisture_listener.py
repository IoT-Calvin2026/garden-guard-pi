import json
import logging
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import firebase_admin
import paho.mqtt.client as mqtt
from firebase_admin import credentials, firestore
from google.api_core.exceptions import GoogleAPICallError

from ml import config as ml_config
from national_weather_service import WeatherAPIError, get_current_conditions


SENSOR_ID = os.getenv("SENSOR_ID")

MQTT_HOST = os.getenv("MQTT_HOST", "172.17.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = f"zigbee2mqtt/{SENSOR_ID}"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def initialize_firestore():
    service_account = ml_config.FIREBASE_SERVICE_ACCOUNT
    if not service_account:
        raise RuntimeError("FIREBASE_SERVICE_ACCOUNT must be set in .env")

    key_path = Path(service_account).expanduser()
    if not key_path.is_absolute():
        key_path = ml_config.REPO_DIR / key_path
    if not key_path.is_file():
        raise RuntimeError(f"Firebase service account file not found: {key_path}")

    try:
        app = firebase_admin.get_app()
    except ValueError:
        app = firebase_admin.initialize_app(
            credentials.Certificate(str(key_path))
        )
    return firestore.client(app=app)


def _number(payload, field, *, required=False):
    value = payload.get(field)
    if value is None and not required:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite")
    return float(value)


def save_reading(db, payload):
    soil_moisture = _number(payload, "soil_moisture", required=True)
    if not 0 <= soil_moisture <= 100:
        raise ValueError("soil_moisture must be between 0 and 100")

    reading = {
        "sensorID": SENSOR_ID,
        "soilMoisture": soil_moisture,
    }
    for payload_field in ("battery", "illuminance", "temperature"):
        value = _number(payload, payload_field)
        if value is not None:
            reading[payload_field] = value

    dry = payload.get("dry")
    if dry is not None:
        if not isinstance(dry, bool):
            raise ValueError("dry must be a boolean")
        reading["dry"] = dry

    temperature_unit = payload.get("temperature_unit")
    if temperature_unit is not None:
        if not isinstance(temperature_unit, str):
            raise ValueError("temperature_unit must be a string")
        reading["temperatureUnit"] = temperature_unit

    event_ref = db.collection(ml_config.EVENT_COLLECTION).document()
    reading_ref = db.collection(ml_config.SENSOR_READING_COLLECTION).document()
    reading["eventID"] = event_ref
    weather = get_current_conditions()

    batch = db.batch()
    batch.set(event_ref, {
        "createdAt": datetime.now(timezone.utc),
        "eventType": ml_config.SENSOR_EVENT_TYPE,
        **weather,
    })
    batch.set(reading_ref, reading)
    batch.commit()
    return reading_ref.id


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code != 0:
        logger.error("MQTT connection failed: %s", reason_code)
        return
    logger.info("Connected to MQTT broker; subscribing to %s", MQTT_TOPIC)
    client.subscribe(MQTT_TOPIC, qos=1)


def on_message(client, db, message):
    try:
        payload = json.loads(message.payload.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("payload must be a JSON object")
        document_id = save_reading(db, payload)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as error:
        logger.warning("Ignoring invalid reading on %s: %s", message.topic, error)
        return
    except WeatherAPIError:
        logger.exception("Weather lookup failed; skipping reading on %s", message.topic)
        return
    except GoogleAPICallError:
        logger.exception("Firestore write failed for message on %s", message.topic)
        return

    logger.info(
        "Saved sensor reading %s/%s from %s",
        ml_config.SENSOR_READING_COLLECTION,
        document_id,
        message.topic,
    )


def main():
    db = initialize_firestore()
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
    client.user_data_set(db)
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=60)

    logger.info("Connecting to MQTT broker at %s:%s", MQTT_HOST, MQTT_PORT)
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=60)
    logger.info("Listening for soil moisture readings. Press Ctrl+C to stop.")
    client.loop_forever()


if __name__ == "__main__":
    main()
