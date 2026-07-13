"""
One-time import of JSON + SQLite data into PostgreSQL.

Prerequisites:
  1. schema.sql already applied to ppe_detection
  2. DATABASE_URL set in .env

Run from ppe_detection_system/:
  python backend/scripts/migrate_to_postgres.py
"""
import json
import os
import sqlite3
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import backend._bootstrap  # noqa: F401

from db.connection import get_connection, postgres_enabled
from db import pg_stores
from paths import DATA_DIR, VIOLATIONS_DIR

USERS_JSON = os.path.join(DATA_DIR, "users.json")
LOCATIONS_JSON = os.path.join(DATA_DIR, "locations.json")
POLICIES_JSON = os.path.join(DATA_DIR, "camera_policies.json")
PREFS_JSON = os.path.join(DATA_DIR, "camera_detail_prefs.json")
SAVED_FILTERS_JSON = os.path.join(DATA_DIR, "saved_filters.json")
ESCALATIONS_JSON = os.path.join(DATA_DIR, "alert_escalations.json")
VIOLATIONS_DB = os.path.join(VIOLATIONS_DIR, "violations.db")


def _load_json(path, default):
    if not os.path.isfile(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def migrate_config():
    users = _load_json(USERS_JSON, {"users": []})
    pg_stores.write_users(users)
    print(f"  users: {len(users.get('users') or [])} rows")

    locations = _load_json(LOCATIONS_JSON, {"locations": [], "location_areas": []})
    pg_stores.write_locations(locations)
    print(
        f"  locations: {len(locations.get('locations') or [])}, "
        f"areas: {len(locations.get('location_areas') or [])}"
    )

    policies = _load_json(POLICIES_JSON, {"cameras": [], "zone_configs": []})
    pg_stores.write_camera_policies(policies)
    print(
        f"  cameras: {len(policies.get('cameras') or [])}, "
        f"zone configs: {len(policies.get('zone_configs') or [])}"
    )

    prefs = _load_json(PREFS_JSON, {})
    if not isinstance(prefs, dict):
        prefs = {}
    pg_stores.write_camera_detail_prefs(prefs)
    print(f"  camera detail prefs: {len(prefs)} cameras")

    filters = _load_json(SAVED_FILTERS_JSON, {"by_email": {}})
    pg_stores.write_saved_filters(filters)
    total_filters = sum(len(v) for v in (filters.get("by_email") or {}).values())
    print(f"  saved filters: {total_filters}")

    escalations = _load_json(ESCALATIONS_JSON, {"escalations": {}, "tokens": {}})
    pg_stores.write_alert_escalations(escalations)
    print(
        f"  escalations: {len(escalations.get('escalations') or {})}, "
        f"tokens: {len(escalations.get('tokens') or {})}"
    )


def migrate_violations():
    if not os.path.isfile(VIOLATIONS_DB):
        print("  violations: no SQLite file, skipped")
        return
    conn = sqlite3.connect(VIOLATIONS_DB)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM violations").fetchall()
    conn.close()
    if not rows:
        print("  violations: 0 rows")
        return
    with get_connection() as pg:
        pg.execute("DELETE FROM violations")
        for row in rows:
            pg.execute(
                """
                INSERT INTO violations (
                    id, datetime, image, no_helmet, no_vest, no_glasses, no_mask,
                    person_detected, vehicle_detected, location, camera_id, camera_name,
                    zone_name, area_rule, violation_summary, clip, process_category,
                    image_raw, image_mime, image_blob, image_raw_blob
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (image) DO UPDATE SET
                    datetime = EXCLUDED.datetime,
                    no_helmet = EXCLUDED.no_helmet,
                    no_vest = EXCLUDED.no_vest,
                    no_glasses = EXCLUDED.no_glasses,
                    no_mask = EXCLUDED.no_mask,
                    person_detected = EXCLUDED.person_detected,
                    vehicle_detected = EXCLUDED.vehicle_detected,
                    location = EXCLUDED.location,
                    camera_id = EXCLUDED.camera_id,
                    camera_name = EXCLUDED.camera_name,
                    zone_name = EXCLUDED.zone_name,
                    area_rule = EXCLUDED.area_rule,
                    violation_summary = EXCLUDED.violation_summary,
                    clip = EXCLUDED.clip,
                    process_category = EXCLUDED.process_category,
                    image_raw = EXCLUDED.image_raw,
                    image_mime = EXCLUDED.image_mime,
                    image_blob = EXCLUDED.image_blob,
                    image_raw_blob = EXCLUDED.image_raw_blob
                """,
                (
                    row["id"],
                    row["datetime"],
                    row["image"],
                    bool(row["no_helmet"]),
                    bool(row["no_vest"]),
                    bool(row["no_glasses"]),
                    bool(row["no_mask"]),
                    bool(row["person_detected"] if "person_detected" in row.keys() else 0),
                    bool(row["vehicle_detected"] if "vehicle_detected" in row.keys() else 0),
                    row["location"] or "",
                    row["camera_id"] if "camera_id" in row.keys() else "",
                    row["camera_name"] if "camera_name" in row.keys() else "",
                    row["zone_name"] if "zone_name" in row.keys() else "",
                    row["area_rule"] if "area_rule" in row.keys() else "",
                    row["violation_summary"] if "violation_summary" in row.keys() else "",
                    row["clip"] or "",
                    row["process_category"] if "process_category" in row.keys() else "unsafe_act",
                    row["image_raw"] if "image_raw" in row.keys() else "",
                    row["image_mime"] if "image_mime" in row.keys() else "image/jpeg",
                    row["image_blob"],
                    row["image_raw_blob"] if "image_raw_blob" in row.keys() else None,
                ),
            )
    print(f"  violations: {len(rows)} rows")


def main():
    if not postgres_enabled():
        print("ERROR: Set DATABASE_URL in .env first.", file=sys.stderr)
        print("Example: DATABASE_URL=postgresql://user_ppe:password@localhost:5432/ppe_detection")
        sys.exit(1)
    print("Migrating JSON + SQLite into PostgreSQL...")
    with get_connection() as conn:
        conn.execute("DELETE FROM alert_ack_tokens")
        conn.execute("DELETE FROM alert_escalations")
        conn.execute("DELETE FROM saved_filters")
        conn.execute("DELETE FROM camera_detail_prefs")
        conn.execute("DELETE FROM camera_zone_assignments")
        conn.execute("DELETE FROM violations")
        conn.execute("DELETE FROM cameras")
        conn.execute("DELETE FROM location_areas")
        conn.execute("DELETE FROM locations")
        conn.execute("DELETE FROM users")
    migrate_config()
    migrate_violations()
    print("Done.")


if __name__ == "__main__":
    main()
