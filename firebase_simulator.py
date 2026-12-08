import argparse
import os
import random
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

import firebase_admin
from dotenv import load_dotenv
from firebase_admin import credentials, firestore, storage

from ml import config as ml_config


load_dotenv()


def initialize_firestore():
    service_account = os.getenv("FIREBASE_SERVICE_ACCOUNT")
    if not service_account:
        raise RuntimeError("FIREBASE_SERVICE_ACCOUNT must be set in .env")

    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(service_account))
    return firestore.client()


def generate_event():
    return ml_config.make_event_record(
        ml_config.SENSOR_EVENT_TYPE,
        datetime.now(timezone.utc),
    )


def generate_sensor_reading(event_ref, event):
    return {
        "eventID": event_ref,
        "sensorID": random.randint(1, 3),
        "soilMoisture": round(random.uniform(0, 100), 1),
        "humidity": round(random.uniform(0, 100), 1),
        "temperature": round(event["localTemp"] + random.uniform(-1.5, 1.5), 1),
    }


def storage_object_name(image_path, bucket_name):
    if not isinstance(image_path, str) or not image_path:
        return None

    parsed = urlsplit(image_path)
    if parsed.scheme == "gs":
        if parsed.netloc != bucket_name:
            raise ValueError("imagePath references a different Storage bucket")
        object_name = unquote(parsed.path.lstrip("/"))
    elif not parsed.scheme:
        object_name = image_path.lstrip("/")
    elif parsed.hostname == "firebasestorage.googleapis.com":
        parts = parsed.path.split("/")
        if len(parts) < 6 or parts[1:3] != ["v0", "b"] or parts[4] != "o":
            raise ValueError("unsupported Firebase Storage download URL")
        if parts[3] != bucket_name:
            raise ValueError("imagePath references a different Storage bucket")
        object_name = unquote("/".join(parts[5:]))
    elif parsed.hostname == "storage.googleapis.com":
        parts = parsed.path.lstrip("/").split("/", 1)
        if len(parts) != 2 or parts[0] != bucket_name:
            raise ValueError("imagePath references a different Storage bucket")
        object_name = unquote(parts[1])
    else:
        raise ValueError("unsupported Storage URL host")

    if not object_name:
        raise ValueError("imagePath does not contain a Storage object name")
    return object_name


def _delete_references(db, references):
    for offset in range(0, len(references), 400):
        batch = db.batch()
        for reference in references[offset:offset + 400]:
            batch.delete(reference)
        batch.commit()


def _delete_unreferenced_images(bucket, target_documents, remaining_documents):
    if bucket is None or not target_documents:
        return

    remaining_raw_paths = set()
    remaining_object_names = set()
    has_unresolved_remaining_path = False
    for document in remaining_documents:
        image_path = (document.to_dict() or {}).get("imagePath")
        if not isinstance(image_path, str) or not image_path:
            continue
        remaining_raw_paths.add(image_path)
        try:
            object_name = storage_object_name(image_path, bucket.name)
        except ValueError:
            has_unresolved_remaining_path = True
            print(
                f"[warn] Cannot verify Storage references for "
                f"motion_detection/{document.id}; keeping candidate images."
            )
        else:
            remaining_object_names.add(object_name)

    candidates = {}
    for document in target_documents:
        image_path = (document.to_dict() or {}).get("imagePath")
        if not isinstance(image_path, str) or not image_path:
            continue
        try:
            object_name = storage_object_name(image_path, bucket.name)
        except ValueError:
            print(
                f"[warn] Cannot resolve the image for motion_detection/{document.id}; "
                "leaving it in Storage."
            )
            continue
        candidates[object_name] = image_path

    for object_name, raw_path in candidates.items():
        if raw_path in remaining_raw_paths or object_name in remaining_object_names:
            print(f"Kept shared Storage object {object_name}")
        elif has_unresolved_remaining_path:
            print(f"Kept Storage object {object_name}; another image path could not be checked")
        else:
            bucket.blob(object_name).delete()
            print(f"Deleted Storage object {object_name}")


def delete_event_groups(db, event_types, count, bucket=None):
    event_documents = []
    for event_type in event_types:
        documents = list(
            db.collection(ml_config.EVENT_COLLECTION)
            .where("eventType", "==", event_type)
            .stream()
        )
        documents.sort(key=lambda document: document.create_time)
        selected = documents[:count]
        event_documents.extend(selected)
        print(f"Selected {len(selected)} {event_type} event(s)")

    if not event_documents:
        return

    sensor_readings = {}
    motion_detections = {}
    for event_document in event_documents:
        for collection_name, found_documents in (
            (ml_config.SENSOR_READING_COLLECTION, sensor_readings),
            (ml_config.MOTION_DETECTION_COLLECTION, motion_detections),
        ):
            children = (
                db.collection(collection_name)
                .where("eventID", "==", event_document.reference)
                .stream()
            )
            for child in children:
                found_documents[child.reference.path] = child

    target_motion_documents = list(motion_detections.values())
    target_motion_paths = {
        document.reference.path for document in target_motion_documents
    }
    remaining_motion_documents = [
        document
        for document in db.collection(ml_config.MOTION_DETECTION_COLLECTION).stream()
        if document.reference.path not in target_motion_paths
    ]
    remaining_motion_documents.extend(db.collection("detections").stream())

    _delete_references(
        db,
        [document.reference for document in sensor_readings.values()],
    )
    _delete_references(
        db,
        [document.reference for document in target_motion_documents],
    )
    _delete_references(db, [document.reference for document in event_documents])
    print(
        f"Deleted {len(event_documents)} event(s), "
        f"{len(sensor_readings)} sensor reading(s), and "
        f"{len(target_motion_documents)} motion detection(s)"
    )
    _delete_unreferenced_images(
        bucket,
        target_motion_documents,
        remaining_motion_documents,
    )


def clear_collections(db, bucket):
    sensor_readings = list(
        db.collection(ml_config.SENSOR_READING_COLLECTION).stream()
    )
    motion_detections = list(
        db.collection(ml_config.MOTION_DETECTION_COLLECTION).stream()
    )
    legacy_detections = list(db.collection("detections").stream())
    events = list(db.collection(ml_config.EVENT_COLLECTION).stream())
    _delete_references(db, [document.reference for document in sensor_readings])
    _delete_references(db, [document.reference for document in motion_detections])
    _delete_references(db, [document.reference for document in events])
    print(
        f"Cleared {len(events)} event(s), {len(sensor_readings)} sensor reading(s), "
        f"and {len(motion_detections)} motion detection(s)"
    )
    _delete_unreferenced_images(bucket, motion_detections, legacy_detections)


def add_pair(db):
    event = generate_event()
    event_ref = db.collection(ml_config.EVENT_COLLECTION).document()
    reading_ref = db.collection(ml_config.SENSOR_READING_COLLECTION).document()

    batch = db.batch()
    batch.set(event_ref, event)
    batch.set(reading_ref, generate_sensor_reading(event_ref, event))
    batch.commit()
    print(f"Added {event_ref.path} and {reading_ref.path}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate related Garden Guard event and sensor reading data."
    )
    parser.add_argument("--clear", action="store_true", help="Clear the modeled collections")
    parser.add_argument(
        "--create",
        type=int,
        help="Number of Event and Sensor Reading pairs to create",
    )
    parser.add_argument(
        "--delete",
        type=int,
        nargs="?",
        const=-1,
        help="Number of oldest events to delete per selected event type, with linked records",
    )
    parser.add_argument(
        "--delete-type",
        choices=("sensor", "motion", "both"),
        help="Event type to delete; prompted for if omitted",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation prompts",
    )
    args = parser.parse_args()

    db = initialize_firestore()

    if args.clear:
        if not args.yes:
            print(
                "WARNING: This permanently deletes ALL documents from "
                "event, sensor_reading, and motion_detection, plus unshared linked images."
            )
            response = input("Type DELETE to continue: ").strip()
            if response != "DELETE":
                print("Clear cancelled.")
                return
        clear_collections(
            db,
            storage.bucket(ml_config.FIREBASE_STORAGE_BUCKET),
        )
        return

    if args.delete is not None:
        delete_type = args.delete_type
        if delete_type is None:
            delete_type = input(
                "Which event type do you want to delete? (sensor/motion/both): "
            ).strip().lower()
        if delete_type not in ("sensor", "motion", "both"):
            parser.error("Delete type must be sensor, motion, or both")

        delete_count = args.delete
        if delete_count == -1:
            try:
                count_prompt = (
                    "How many oldest events per type do you want to delete? "
                    if delete_type == "both"
                    else f"How many oldest {delete_type} event(s) do you want to delete? "
                )
                delete_count = int(
                    input(count_prompt).strip()
                )
            except ValueError:
                parser.error("Delete count must be an integer")
        if delete_count < 0:
            parser.error("--delete must be zero or greater")
        event_types = (
            (ml_config.SENSOR_EVENT_TYPE, ml_config.MOTION_EVENT_TYPE)
            if delete_type == "both"
            else (delete_type,)
        )
        bucket = (
            storage.bucket(ml_config.FIREBASE_STORAGE_BUCKET)
            if ml_config.MOTION_EVENT_TYPE in event_types
            else None
        )
        delete_event_groups(db, event_types, delete_count, bucket)
        return

    create_count = args.create
    if create_count is None:
        create_count = input(
            "How many Event and Sensor Reading pairs do you want to create? "
        ).strip()
        try:
            create_count = int(create_count)
        except ValueError:
            parser.error("Create count must be an integer")
    if create_count < 0:
        parser.error("Create count must be zero or greater")

    for _ in range(create_count):
        add_pair(db)


if __name__ == "__main__":
    main()
