"""Violations store (SQLite or PostgreSQL via DATABASE_URL)."""
import json
import mimetypes
import os
import re
import sqlite3
import time
from threading import RLock

from paths import VIOLATIONS_DIR, MODEL_PATH

VIOLATIONS_JSON = os.path.join(VIOLATIONS_DIR, "violations_data.json")  # legacy migration source
VIOLATIONS_DB = os.path.join(VIOLATIONS_DIR, "violations.db")
_lock = RLock()
_metadata_backfill_complete = False
_camera_id_backfill_complete = False
_zone_metadata_backfill_complete = False
_last_disk_sync_at = 0.0
DISK_SYNC_INTERVAL_SEC = 15
SYNC_MIN_FILE_AGE_SEC = 3

IMAGE_FILENAME_RE = re.compile(
    r"^violation_(\d{4}-\d{2}-\d{2})_(\d{2})-(\d{2})-(\d{2})(?:_[^/\\]+)*\.jpg$",
    re.IGNORECASE,
)

PROCESS_CATEGORY_UNSAFE_ACT = "unsafe_act"
PROCESS_CATEGORY_NEAR_MISS = "near_miss"
PROCESS_CATEGORY_MINOR_INJURY = "minor_injury"
PROCESS_CATEGORY_LTI = "lost_time_injury"
PROCESS_CATEGORY_FATALITY = "fatality"

PROCESS_CATEGORY_CHOICES = [
    PROCESS_CATEGORY_UNSAFE_ACT,
    PROCESS_CATEGORY_NEAR_MISS,
    PROCESS_CATEGORY_MINOR_INJURY,
    PROCESS_CATEGORY_LTI,
    PROCESS_CATEGORY_FATALITY,
]

PROCESS_CATEGORY_LABELS = {
    PROCESS_CATEGORY_UNSAFE_ACT: "Unsafe Act",
    PROCESS_CATEGORY_NEAR_MISS: "Near Miss",
    PROCESS_CATEGORY_MINOR_INJURY: "Minor Injury",
    PROCESS_CATEGORY_LTI: "Lost Time Injury",
    PROCESS_CATEGORY_FATALITY: "Fatality",
}


def _get_connection():
    from db.compat import violations_connection

    return violations_connection()


def normalize_process_category(value):
    category = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    if category in PROCESS_CATEGORY_CHOICES:
        return category
    return PROCESS_CATEGORY_UNSAFE_ACT


def _init_db(conn):
    from db.connection import postgres_enabled

    if postgres_enabled():
        return
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS violations (
            id TEXT PRIMARY KEY,
            datetime TEXT NOT NULL,
            image TEXT NOT NULL UNIQUE,
            no_helmet INTEGER NOT NULL DEFAULT 0,
            no_vest INTEGER NOT NULL DEFAULT 0,
            no_glasses INTEGER NOT NULL DEFAULT 0,
            no_mask INTEGER NOT NULL DEFAULT 0,
            location TEXT NOT NULL DEFAULT '',
            clip TEXT NOT NULL DEFAULT '',
            process_category TEXT NOT NULL DEFAULT 'unsafe_act',
            image_blob BLOB,
            image_mime TEXT NOT NULL DEFAULT 'image/jpeg',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    _ensure_columns(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_violations_datetime ON violations(datetime DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_violations_location ON violations(location)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_violations_process_category ON violations(process_category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_violations_camera_id ON violations(camera_id)")
    conn.commit()


def _ensure_columns(conn):
    from db.connection import postgres_enabled

    if postgres_enabled():
        return
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(violations)").fetchall()
    }
    if "process_category" not in columns:
        conn.execute(
            "ALTER TABLE violations ADD COLUMN process_category TEXT NOT NULL DEFAULT 'unsafe_act'"
        )
        conn.commit()
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(violations)").fetchall()
    }
    if "person_detected" not in columns:
        conn.execute(
            "ALTER TABLE violations ADD COLUMN person_detected INTEGER NOT NULL DEFAULT 0"
        )
        conn.commit()
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(violations)").fetchall()
    }
    if "violation_summary" not in columns:
        conn.execute(
            "ALTER TABLE violations ADD COLUMN violation_summary TEXT NOT NULL DEFAULT ''"
        )
        conn.commit()
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(violations)").fetchall()
    }
    if "camera_id" not in columns:
        conn.execute(
            "ALTER TABLE violations ADD COLUMN camera_id TEXT NOT NULL DEFAULT ''"
        )
        conn.commit()
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(violations)").fetchall()
    }
    for col, ddl in (
        ("camera_name", "ALTER TABLE violations ADD COLUMN camera_name TEXT NOT NULL DEFAULT ''"),
        ("zone_name", "ALTER TABLE violations ADD COLUMN zone_name TEXT NOT NULL DEFAULT ''"),
        ("area_rule", "ALTER TABLE violations ADD COLUMN area_rule TEXT NOT NULL DEFAULT ''"),
        ("vehicle_detected", "ALTER TABLE violations ADD COLUMN vehicle_detected INTEGER NOT NULL DEFAULT 0"),
        ("image_raw", "ALTER TABLE violations ADD COLUMN image_raw TEXT NOT NULL DEFAULT ''"),
        ("image_raw_blob", "ALTER TABLE violations ADD COLUMN image_raw_blob BLOB"),
    ):
        if col not in columns:
            conn.execute(ddl)
            conn.commit()
            columns.add(col)


PERSON_DETECTED_SUMMARY = "Violation - person is detected in the restricted area"
VEHICLE_DETECTED_SUMMARY = "Vehicle detected"


def _area_rule_label(rule_id):
    rid = (rule_id or "").strip().lower()
    if not rid:
        return ""
    try:
        from services.camera_policies import get_rule_types
        for item in get_rule_types():
            if (item.get("id") or "").strip().lower() == rid:
                return (item.get("label") or rid).strip()
    except ImportError:
        pass
    return rid.replace("_", " ").title()


def build_violation_summary(
    no_helmet=False,
    no_vest=False,
    no_glasses=False,
    no_mask=False,
    person_detected=False,
):
    if person_detected:
        return PERSON_DETECTED_SUMMARY
    tags = []
    if no_helmet:
        tags.append("No Helmet")
    if no_vest:
        tags.append("No Vest")
    if no_glasses:
        tags.append("No Glasses")
    if no_mask:
        tags.append("No Mask")
    return " | ".join(tags)


def _snapshot_has_ppe_violation_title(frame):
    """True when the snapshot header is the wide red 'PPE VIOLATION' banner."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False

    h, w = frame.shape[:2]
    title = frame[int(h * 0.04) : int(h * 0.10), 0:int(w)]
    red = cv2.inRange(title, np.array([0, 0, 150]), np.array([100, 100, 255]))
    cols = np.where(red.any(axis=0))[0]
    if cols.size == 0:
        return False
    title_span = (cols[-1] - cols[0] + 1) / float(max(w, 1))
    return title_span > 0.25


def _location_uses_ppe_area_rule(location_name):
    """True when this location has no person-in-zone area rules (PPE checks apply)."""
    try:
        from services import camera_policies as cam_policies
    except ImportError:
        return True

    areas = cam_policies.get_areas_for_location(location_name)
    if not areas:
        return True
    rules = [(a.get("rule") or "ppe").strip().lower() for a in areas]
    return "person_detected" not in rules


def _snapshot_is_person_restricted_area_overlay(frame):
    """
    True only for snapshots saved with the person-in-restricted-area overlay
    (narrow red 'VIOLATION' title + long orange subtitle). PPE snapshots use a
    wide 'PPE VIOLATION' title and must not match this check.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False

    if _snapshot_has_ppe_violation_title(frame):
        return False

    h, w = frame.shape[:2]
    title = frame[int(h * 0.045) : int(h * 0.078), 0:int(w)]
    red = cv2.inRange(title, np.array([0, 0, 150]), np.array([100, 100, 255]))
    if int(red.sum()) < 1500:
        return False
    cols = np.where(red.any(axis=0))[0]
    if cols.size == 0:
        return False
    title_span = (cols[-1] - cols[0] + 1) / float(max(w, 1))
    if title_span > 0.20:
        return False
    # Person subtitle is drawn at y≈88 on the saved frame (see save_violation_image).
    person_line = frame[int(h * 0.10) : int(h * 0.22), int(w * 0.01) : int(w * 0.85)]
    orange = cv2.inRange(person_line, np.array([0, 130, 190]), np.array([60, 210, 255]))
    min_orange = max(8000, int(150000 * (h * w) / (1080 * 1920)))
    return int(orange.sum()) > min_orange


_infer_yolo_model = None


def _get_infer_yolo_model():
    """Load YOLO once for snapshot backfill (avoid reloading per image)."""
    global _infer_yolo_model
    if _infer_yolo_model is None:
        from ultralytics import YOLO

        _infer_yolo_model = YOLO(MODEL_PATH)
    return _infer_yolo_model


def infer_violation_flags_from_snapshot(image_path, location=None):
    """Read violation type from snapshot overlay text layout or re-run detection."""
    if not image_path or not os.path.isfile(image_path):
        return {}
    try:
        import cv2
        import numpy as np
    except ImportError:
        return {}

    frame = cv2.imread(image_path)
    if frame is None:
        return {}

    h, w = frame.shape[:2]

    loc = (location or "").strip()
    person_overlay = _snapshot_is_person_restricted_area_overlay(frame)
    if person_overlay and not (loc and _location_uses_ppe_area_rule(loc)):
        return {
            "no_helmet": False,
            "no_vest": False,
            "no_glasses": False,
            "no_mask": False,
            "person_detected": True,
            "violation_summary": PERSON_DETECTED_SUMMARY,
        }

    try:
        from detection.ppe_rules import get_violation_types_from_results

        model = _get_infer_yolo_model()
        results = model(frame, conf=0.25, verbose=False)
        nh, nv, ng, nm, _ = get_violation_types_from_results(results, frame=frame)
        if any([nh, nv, ng, nm]):
            return {
                "no_helmet": nh,
                "no_vest": nv,
                "no_glasses": ng,
                "no_mask": nm,
                "person_detected": False,
                "violation_summary": build_violation_summary(nh, nv, ng, nm, False),
            }
    except Exception:
        pass

    title = frame[int(h * 0.04) : int(h * 0.09), int(w * 0.01) : int(w * 0.45)]
    red_mask = cv2.inRange(title, np.array([0, 0, 150]), np.array([100, 100, 255]))
    if int(red_mask.sum()) > 2000:
        return {
            "no_helmet": False,
            "no_vest": False,
            "no_glasses": False,
            "no_mask": False,
            "person_detected": False,
            "violation_summary": "PPE violation (imported)",
        }
    return {}


def backfill_violation_metadata():
    """Fill violation type labels for imported or legacy rows."""
    generic_summaries = {"", "Violation"}
    # Rows already labeled by a previous backfill pass — do not re-run inference.
    stable_imported_summaries = {"Violation (imported)", "PPE violation (imported)"}
    with _lock:
        _ensure_db()
        updated = 0
        with _get_connection() as conn:
            rows = conn.execute(
                """
                SELECT image, no_helmet, no_vest, no_glasses, no_mask, person_detected, violation_summary, location
                FROM violations
                """
            ).fetchall()
            for row in rows:
                summary = (row["violation_summary"] or "").strip()
                if summary in stable_imported_summaries:
                    continue
                nh = bool(row["no_helmet"])
                nv = bool(row["no_vest"])
                ng = bool(row["no_glasses"])
                nm = bool(row["no_mask"])
                pd = bool(row["person_detected"])
                image_path = os.path.join(VIOLATIONS_DIR, row["image"])
                row_location = (row["location"] if "location" in row.keys() else "") or ""

                # Re-check only ambiguous person_detected / restricted-area rows (once).
                needs_person_recheck = (
                    "restricted area" in summary.lower()
                    or (pd and summary in generic_summaries)
                )
                if needs_person_recheck:
                    inferred = infer_violation_flags_from_snapshot(image_path, location=row_location)
                    if inferred:
                        nh = bool(inferred.get("no_helmet"))
                        nv = bool(inferred.get("no_vest"))
                        ng = bool(inferred.get("no_glasses"))
                        nm = bool(inferred.get("no_mask"))
                        pd = bool(inferred.get("person_detected"))
                        summary = inferred.get("violation_summary") or build_violation_summary(
                            nh, nv, ng, nm, pd
                        )
                    new_tuple = (int(nh), int(nv), int(ng), int(nm), int(pd), summary)
                    old_tuple = (
                        int(row["no_helmet"]), int(row["no_vest"]), int(row["no_glasses"]),
                        int(row["no_mask"]), int(row["person_detected"]),
                        (row["violation_summary"] or "").strip(),
                    )
                    if new_tuple != old_tuple:
                        conn.execute(
                            """
                            UPDATE violations
                            SET no_helmet = ?, no_vest = ?, no_glasses = ?, no_mask = ?,
                                person_detected = ?, violation_summary = ?
                            WHERE image = ?
                            """,
                            ( _sql_flag(nh), _sql_flag(nv), _sql_flag(ng), _sql_flag(nm), _sql_flag(pd), summary, row["image"]),
                        )
                        updated += 1
                    continue

                if summary not in generic_summaries and (nh or nv or ng or nm or pd):
                    continue
                if summary not in generic_summaries:
                    continue

                if (nh or nv or ng or nm or pd) and summary in generic_summaries:
                    new_summary = build_violation_summary(nh, nv, ng, nm, pd)
                    if new_summary != summary:
                        conn.execute(
                            "UPDATE violations SET violation_summary = ? WHERE image = ?",
                            (new_summary, row["image"]),
                        )
                        updated += 1
                    continue

                inferred = infer_violation_flags_from_snapshot(image_path, location=row_location)
                if inferred:
                    nh = bool(inferred.get("no_helmet"))
                    nv = bool(inferred.get("no_vest"))
                    ng = bool(inferred.get("no_glasses"))
                    nm = bool(inferred.get("no_mask"))
                    pd = bool(inferred.get("person_detected"))
                    summary = inferred.get("violation_summary") or build_violation_summary(nh, nv, ng, nm, pd)
                else:
                    summary = "Violation (imported)"

                new_tuple = (int(nh), int(nv), int(ng), int(nm), int(pd), summary)
                old_tuple = (
                    int(row["no_helmet"]), int(row["no_vest"]), int(row["no_glasses"]),
                    int(row["no_mask"]), int(row["person_detected"]),
                    (row["violation_summary"] or "").strip(),
                )
                if new_tuple != old_tuple:
                    conn.execute(
                        """
                        UPDATE violations
                        SET no_helmet = ?, no_vest = ?, no_glasses = ?, no_mask = ?,
                            person_detected = ?, violation_summary = ?
                        WHERE image = ?
                        """,
                        (_sql_flag(nh), _sql_flag(nv), _sql_flag(ng), _sql_flag(nm), _sql_flag(pd), summary, row["image"]),
                    )
                    updated += 1
            conn.commit()
        return updated


def _ensure_db():
    from db.connection import postgres_enabled

    if postgres_enabled():
        return
    os.makedirs(VIOLATIONS_DIR, exist_ok=True)
    with _get_connection() as conn:
        _init_db(conn)
        _migrate_from_legacy_json(conn)


def _read_legacy_json():
    if not os.path.exists(VIOLATIONS_JSON) or os.path.getsize(VIOLATIONS_JSON) == 0:
        return []
    try:
        with open(VIOLATIONS_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get("violations", [])
    return items if isinstance(items, list) else []


def _migrate_from_legacy_json(conn):
    row = conn.execute("SELECT COUNT(*) AS count FROM violations").fetchone()
    if row and row["count"] > 0:
        return
    legacy_rows = _read_legacy_json()
    if not legacy_rows:
        return
    for item in legacy_rows:
        image_name = (item.get("image") or "").strip()
        if not image_name:
            continue
        image_path = os.path.join(VIOLATIONS_DIR, image_name)
        image_blob, image_mime = _read_image_payload(image_path)
        conn.execute(
            """
            INSERT OR IGNORE INTO violations (
                id, datetime, image, no_helmet, no_vest, no_glasses, no_mask,
                location, clip, process_category, image_blob, image_mime
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (item.get("id") or "").strip() or None,
                (item.get("datetime") or "").strip(),
                image_name,
                int(bool(item.get("no_helmet"))),
                int(bool(item.get("no_vest"))),
                int(bool(item.get("no_glasses"))),
                int(bool(item.get("no_mask"))),
                (item.get("location") or "").strip(),
                (item.get("clip") or "").strip(),
                normalize_process_category(item.get("process_category")),
                image_blob,
                image_mime,
            ),
        )
    conn.commit()


def _read_image_payload(image_path):
    if not image_path or not os.path.isfile(image_path):
        return None, "image/jpeg"
    try:
        with open(image_path, "rb") as f:
            blob = f.read()
    except OSError:
        return None, "image/jpeg"
    mime, _ = mimetypes.guess_type(image_path)
    return blob, mime or "image/jpeg"


def _datetime_from_image_match(match):
    date = match.group(1)
    h, mi, s = match.group(2), match.group(3), match.group(4)
    return f"{date} {h}:{mi}:{s}"


def _clip_for_image(image_basename):
    base, _ = os.path.splitext(image_basename)
    clip_name = f"{base}_clip.mp4"
    clip_path = os.path.join(VIOLATIONS_DIR, clip_name)
    return clip_name if os.path.isfile(clip_path) else ""


def _location_from_violation_filename(name):
    """Turn main_gate in violation_..._main_gate_abc123.jpg into 'main gate'."""
    stem, _ = os.path.splitext((name or "").strip())
    parts = stem.split("_")
    # violation, YYYY-MM-DD, HH-MM-SS, microsec, <location tokens...>, uuid6
    if len(parts) < 6:
        return ""
    loc_parts = parts[4:-1]
    if not loc_parts:
        return ""
    return " ".join(loc_parts)


def _sql_flag(value):
    """SQLite stores flags as 0/1; Postgres uses BOOLEAN."""
    from db.connection import postgres_enabled

    return bool(value) if postgres_enabled() else int(bool(value))


def sync_violations_from_disk():
    """Import violation images/clips saved on disk into the SQLite database."""
    from db.connection import postgres_enabled

    if postgres_enabled():
        return {"imported": 0, "updated": 0}
    with _lock:
        _ensure_db()
        imported = 0
        updated = 0
        with _get_connection() as conn:
            known = {
                row["image"]: (row["clip"] or "")
                for row in conn.execute("SELECT image, clip FROM violations").fetchall()
            }
            for name in sorted(os.listdir(VIOLATIONS_DIR)):
                if name.lower().endswith("_raw.jpg"):
                    continue
                match = IMAGE_FILENAME_RE.match(name)
                if not match:
                    continue
                clip = _clip_for_image(name)
                if name in known:
                    if clip and not known[name]:
                        conn.execute(
                            "UPDATE violations SET clip = ? WHERE image = ?",
                            (clip, name),
                        )
                        updated += 1
                    continue
                image_path = os.path.join(VIOLATIONS_DIR, name)
                try:
                    if (time.time() - os.path.getmtime(image_path)) < SYNC_MIN_FILE_AGE_SEC:
                        continue
                except OSError:
                    continue
                dt = _datetime_from_image_match(match)
                image_blob, image_mime = _read_image_payload(image_path)
                vid = _next_id(conn)
                inferred = infer_violation_flags_from_snapshot(image_path)
                nh = bool(inferred.get("no_helmet")) if inferred else False
                nv = bool(inferred.get("no_vest")) if inferred else False
                ng = bool(inferred.get("no_glasses")) if inferred else False
                nm = bool(inferred.get("no_mask")) if inferred else False
                pd = bool(inferred.get("person_detected")) if inferred else False
                summary = (
                    (inferred.get("violation_summary") if inferred else "")
                    or build_violation_summary(nh, nv, ng, nm, pd)
                    or "Violation (imported)"
                )
                inferred_location = _location_from_violation_filename(name)
                conn.execute(
                    """
                    INSERT INTO violations (
                        id, datetime, image, no_helmet, no_vest, no_glasses, no_mask,
                        person_detected, location, clip, process_category, image_blob, image_mime,
                        violation_summary
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vid,
                        dt,
                        name,
                        int(nh),
                        int(nv),
                        int(ng),
                        int(nm),
                        int(pd),
                        inferred_location,
                        clip,
                        PROCESS_CATEGORY_UNSAFE_ACT,
                        image_blob,
                        image_mime,
                        summary,
                    ),
                )
                imported += 1
            conn.commit()
        if imported:
            backfill_violation_metadata()
        return {"imported": imported, "updated": updated}


def backfill_camera_ids():
    """Attach camera_id to imported rows when location + rule type uniquely identifies one camera."""
    try:
        from services import camera_policies as cp
    except ImportError:
        return 0
    all_cameras = cp.get_cameras() or []
    cams_by_location = {}
    for cam in all_cameras:
        loc = (cam.get("location_name") or "").strip()
        if loc:
            cams_by_location.setdefault(loc, []).append(cam)
    rules_by_camera = {}

    def _rules_for_camera(cid):
        if cid not in rules_by_camera:
            rules_by_camera[cid] = {a.get("rule") for a in cp.get_areas(cid)}
        return rules_by_camera[cid]

    updated = 0
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            rows = conn.execute(
                """
                SELECT image, location, person_detected, violation_summary, no_helmet, no_vest
                FROM violations
                WHERE COALESCE(camera_id, '') = ''
                """
            ).fetchall()
            for row in rows:
                loc = (row["location"] or "").strip() or _location_from_violation_filename(row["image"])
                if not loc:
                    continue
                cams_at_loc = cams_by_location.get(loc, [])
                camera_id = ""
                if len(cams_at_loc) == 1:
                    camera_id = (cams_at_loc[0].get("id") or "").strip()
                elif len(cams_at_loc) > 1:
                    summary = (row["violation_summary"] or "").lower()
                    person_hit = bool(row["person_detected"]) or "restricted area" in summary
                    vehicle_hit = "vehicle" in summary
                    ppe_hit = bool(row["no_helmet"] or row["no_vest"]) or "ppe" in summary or "helmet" in summary or "vest" in summary
                    image_path = os.path.join(VIOLATIONS_DIR, row["image"])
                    if not person_hit and os.path.isfile(image_path):
                        try:
                            import cv2
                            frame = cv2.imread(image_path)
                            if frame is not None and _snapshot_is_person_restricted_area_overlay(frame):
                                person_hit = True
                        except Exception:
                            pass
                    matches = []
                    for cam in cams_at_loc:
                        cid = (cam.get("id") or "").strip()
                        rules = _rules_for_camera(cid)
                        if person_hit and "person_detected" in rules:
                            matches.append(cid)
                        elif vehicle_hit and "vehicle_detected" in rules:
                            matches.append(cid)
                        elif ppe_hit and not person_hit and not vehicle_hit and "ppe" in rules:
                            matches.append(cid)
                    if len(matches) == 1:
                        camera_id = matches[0]
                if not camera_id:
                    continue
                conn.execute(
                    "UPDATE violations SET camera_id = ?, location = ? WHERE image = ?",
                    (camera_id, loc, row["image"]),
                )
                updated += 1
            conn.commit()
    return updated


def _next_id(conn):
    row = conn.execute(
        """
        SELECT id
        FROM violations
        WHERE id GLOB 'VID[0-9]*'
        ORDER BY CAST(SUBSTR(id, 4) AS INTEGER) DESC
        LIMIT 1
        """
    ).fetchone()
    if not row or not row["id"]:
        return "VID001"
    match = re.match(r"VID(\d+)", row["id"].strip().upper())
    next_num = (int(match.group(1)) + 1) if match else 1
    return f"VID{next_num:03d}"


_clip_names_cache = None
_clip_names_cache_at = 0.0
_CLIP_NAMES_CACHE_TTL_SEC = 10.0
_enrichment_cache = None
_enrichment_cache_at = 0.0
_ENRICHMENT_CACHE_TTL_SEC = 10.0


def _clip_names_on_disk():
    """Set of clip basenames in violations/ (one listdir per bulk load)."""
    global _clip_names_cache, _clip_names_cache_at
    now = time.time()
    if _clip_names_cache is not None and (now - _clip_names_cache_at) < _CLIP_NAMES_CACHE_TTL_SEC:
        return _clip_names_cache
    names = set()
    try:
        for name in os.listdir(VIOLATIONS_DIR):
            lower = name.lower()
            if lower.endswith((".mp4", ".webm", ".mov", ".avi", ".mkv")):
                names.add(name)
    except OSError:
        pass
    _clip_names_cache = names
    _clip_names_cache_at = now
    return names


def _clip_file_on_disk(clip_basename, clip_names=None):
    """True when the recorded clip file exists in violations/."""
    name = (clip_basename or "").strip()
    if not name:
        return False
    if clip_names is not None:
        return name in clip_names
    return os.path.isfile(os.path.join(VIOLATIONS_DIR, name))


def _build_enrichment_cache():
    """Load camera + zone data once for a violations list response."""
    global _enrichment_cache, _enrichment_cache_at
    now = time.time()
    if _enrichment_cache is not None and (now - _enrichment_cache_at) < _ENRICHMENT_CACHE_TTL_SEC:
        return _enrichment_cache
    try:
        from services import camera_policies as cam_policies

        data = cam_policies._load()
        zone_lookup = cam_policies._build_camera_zone_lookup(data)
        cameras = {}
        detection_areas = {}
        for cam in data.get("cameras") or []:
            cid = (cam.get("id") or "").strip()
            if not cid:
                continue
            cameras[cid] = cam_policies._enrich_camera(cam, zone_lookup=zone_lookup)
            areas = cam_policies._detection_areas_from_data(data, cid)
            if areas:
                detection_areas[cid] = areas[0]
        _enrichment_cache = (cameras, detection_areas)
        _enrichment_cache_at = now
        return _enrichment_cache
    except Exception:
        return {}, {}


def _violation_select_sql():
    return """
        SELECT id, datetime, image, no_helmet, no_vest, no_glasses, no_mask,
               person_detected, location, camera_id, clip, process_category, violation_summary,
               camera_name, zone_name, area_rule, vehicle_detected, image_raw
        FROM violations
    """


def _row_to_violation(row, clip_names=None, enrich_cache=None):
    if not row:
        return None
    process_category = normalize_process_category(row["process_category"] if "process_category" in row.keys() else None)
    clip = (row["clip"] or "").strip()
    if clip and not _clip_file_on_disk(clip, clip_names):
        clip = ""
    summary = (row["violation_summary"] or "").strip() if "violation_summary" in row.keys() else ""
    vehicle_hit = bool(row["vehicle_detected"]) if "vehicle_detected" in row.keys() else False
    if not vehicle_hit and summary.lower() == VEHICLE_DETECTED_SUMMARY.lower():
        vehicle_hit = True
    area_rule = (row["area_rule"] or "").strip() if "area_rule" in row.keys() else ""
    item = {
        "id": (row["id"] or "").strip(),
        "datetime": row["datetime"],
        "image": row["image"],
        "no_helmet": bool(row["no_helmet"]),
        "no_vest": bool(row["no_vest"]),
        "no_glasses": bool(row["no_glasses"]),
        "no_mask": bool(row["no_mask"]),
        "person_detected": bool(row["person_detected"]) if "person_detected" in row.keys() else False,
        "vehicle_detected": vehicle_hit,
        "violation_summary": summary,
        "location": row["location"] or "",
        "camera_id": (row["camera_id"] or "").strip() if "camera_id" in row.keys() else "",
        "camera_name": (row["camera_name"] or "").strip() if "camera_name" in row.keys() else "",
        "zone_name": (row["zone_name"] or "").strip() if "zone_name" in row.keys() else "",
        "area_rule": area_rule,
        "area_rule_label": _area_rule_label(area_rule),
        "clip": clip,
        "image_raw": (row["image_raw"] or "").strip() if "image_raw" in row.keys() else "",
        "process_category": process_category,
        "process_category_label": PROCESS_CATEGORY_LABELS.get(process_category, "Unsafe Act"),
    }
    return _enrich_violation(item, enrich_cache)


def _active_detection_area_for_camera(camera_id):
    """Return the camera's active detection zone config, if any."""
    cid = (camera_id or "").strip()
    if not cid:
        return None
    try:
        from services import camera_policies as cam_policies
        areas = cam_policies.get_detection_areas(cid)
        if areas:
            return areas[0]
    except Exception:
        pass
    return None


def _infer_area_rule_from_violation(item):
    if item.get("vehicle_detected"):
        return "vehicle_detected"
    if item.get("person_detected"):
        return "person_detected"
    summary = (item.get("violation_summary") or "").lower()
    if "vehicle detected" in summary:
        return "vehicle_detected"
    if "restricted area" in summary or "person is detected" in summary:
        return "person_detected"
    if item.get("no_helmet") or item.get("no_vest") or item.get("no_glasses") or item.get("no_mask"):
        return "ppe"
    return ""


def _enrich_violation(item, cache=None):
    """Fill camera display name and zone/rule labels from camera policies when missing."""
    if not item:
        return item
    cid = (item.get("camera_id") or "").strip()
    try:
        if cache:
            cameras, detection_areas = cache
            if cid and not (item.get("camera_name") or "").strip():
                cam = cameras.get(cid)
                if cam:
                    item["camera_name"] = (cam.get("name") or "").strip()
            area = detection_areas.get(cid) if cid else None
        else:
            from services import camera_policies as cam_policies

            if cid and not (item.get("camera_name") or "").strip():
                cam = cam_policies.get_camera(cid)
                if cam:
                    item["camera_name"] = (cam.get("name") or "").strip()
            area = _active_detection_area_for_camera(cid) if cid else None
        if area:
            if not (item.get("zone_name") or "").strip():
                item["zone_name"] = (area.get("name") or "").strip()
            if not (item.get("area_rule") or "").strip():
                item["area_rule"] = (area.get("rule") or "ppe").strip().lower()
        if not (item.get("area_rule") or "").strip():
            inferred = _infer_area_rule_from_violation(item)
            if inferred:
                item["area_rule"] = inferred
    except Exception:
        pass
    if not (item.get("area_rule_label") or "").strip() and (item.get("area_rule") or "").strip():
        item["area_rule_label"] = _area_rule_label(item.get("area_rule"))
    return item


def _normalize_location_key(name):
    return (name or "").strip().casefold()


def _location_allowed(item, locations):
    if locations is None:
        return True
    allowed = {_normalize_location_key(loc) for loc in locations if loc}
    if not allowed:
        return True
    return _normalize_location_key(item.get("location")) in allowed


def _access_allowed(item, access=None):
    if not access:
        return True
    if access.get("full_access"):
        return True
    cid = (item.get("camera_id") or "").strip()
    allowed = set(access.get("allowed_camera_ids") or [])
    if cid:
        return cid in allowed
    locs = access.get("allowed_location_names") or []
    if locs:
        return _location_allowed(item, locs)
    return False


def violation_access_allowed(item, access=None, locations=None):
    """Public helper: check violation visibility for user access or legacy locations."""
    if access is not None:
        return _access_allowed(item, access)
    return _location_allowed(item, locations)


def backfill_violation_zone_metadata():
    """Fill empty zone_name / area_rule from each camera's active detection zone."""
    enrich_cache = _build_enrichment_cache()
    _, detection_areas = enrich_cache
    with _lock:
        _ensure_db()
        updated = 0
        with _get_connection() as conn:
            rows = conn.execute(
                """
                SELECT image, camera_id, zone_name, area_rule,
                       person_detected, vehicle_detected,
                       no_helmet, no_vest, no_glasses, no_mask, violation_summary
                FROM violations
                WHERE camera_id IS NOT NULL AND TRIM(camera_id) != ''
                  AND (
                    zone_name IS NULL OR TRIM(zone_name) = ''
                    OR area_rule IS NULL OR TRIM(area_rule) = ''
                  )
                """
            ).fetchall()
            for row in rows:
                cid = (row["camera_id"] or "").strip()
                zone = (row["zone_name"] or "").strip()
                rule = (row["area_rule"] or "").strip().lower()
                area = detection_areas.get(cid) if cid else None
                if area:
                    if not zone:
                        zone = (area.get("name") or "").strip()
                    if not rule:
                        rule = (area.get("rule") or "ppe").strip().lower()
                if not rule:
                    rule = _infer_area_rule_from_violation(
                        {
                            "person_detected": bool(row["person_detected"]),
                            "vehicle_detected": bool(row["vehicle_detected"]),
                            "no_helmet": bool(row["no_helmet"]),
                            "no_vest": bool(row["no_vest"]),
                            "no_glasses": bool(row["no_glasses"]),
                            "no_mask": bool(row["no_mask"]),
                            "violation_summary": row["violation_summary"] or "",
                        }
                    )
                if not zone and not rule:
                    continue
                conn.execute(
                    """
                    UPDATE violations
                    SET zone_name = CASE WHEN TRIM(COALESCE(zone_name, '')) = '' THEN ? ELSE zone_name END,
                        area_rule = CASE WHEN TRIM(COALESCE(area_rule, '')) = '' THEN ? ELSE area_rule END
                    WHERE image = ?
                    """,
                    (zone, rule, row["image"]),
                )
                updated += 1
            conn.commit()
        return updated


_ids_backfill_complete = False


def backfill_violation_ids():
    """Assign VID### ids to legacy rows that have no id."""
    global _ids_backfill_complete
    if _ids_backfill_complete:
        return
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            _init_db(conn)
            rows = conn.execute(
                "SELECT image FROM violations WHERE id IS NULL OR TRIM(id) = ''"
            ).fetchall()
            for row in rows:
                vid = _next_id(conn)
                conn.execute(
                    "UPDATE violations SET id = ? WHERE image = ?",
                    (vid, row["image"]),
                )
            conn.commit()
    _ids_backfill_complete = True


def _normalize_violation_id_query(raw):
    """Accept VID042, vid42, 042 -> canonical VID042 style for lookup."""
    q = (raw or "").strip()
    if not q:
        return ""
    upper = q.upper()
    if upper.startswith("VID"):
        digits = upper[3:].lstrip("0") or "0"
        if digits.isdigit():
            return f"VID{int(digits):03d}"
        return upper
    if q.isdigit():
        return f"VID{int(q):03d}"
    return upper


def _handle_violation_insert_conflict(conn, row_vals, image_basename):
    conn.execute(
        """
        UPDATE violations
        SET datetime = ?, no_helmet = ?, no_vest = ?, no_glasses = ?, no_mask = ?,
            person_detected = ?, vehicle_detected = ?, location = ?, camera_id = ?,
            camera_name = ?, zone_name = ?, area_rule = ?, clip = ?,
            process_category = ?, image_blob = ?, image_mime = ?, violation_summary = ?,
            image_raw = ?, image_raw_blob = ?
        WHERE image = ?
        """,
        row_vals + (image_basename,),
    )


def add_violation(
    datetime_str,
    image_basename,
    no_helmet=False,
    no_vest=False,
    no_glasses=False,
    no_mask=False,
    person_detected=False,
    vehicle_detected=False,
    location=None,
    camera_id=None,
    camera_name=None,
    zone_name=None,
    area_rule=None,
    clip=None,
    image_path=None,
    image_raw_basename=None,
    image_raw_path=None,
    process_category=PROCESS_CATEGORY_UNSAFE_ACT,
    violation_summary=None,
):
    """Insert one violation row and store the image bytes in the database."""
    summary = violation_summary
    if summary is None:
        summary = build_violation_summary(
            no_helmet, no_vest, no_glasses, no_mask, person_detected
        )
    with _lock:
        _ensure_db()
        image_blob, image_mime = _read_image_payload(image_path or os.path.join(VIOLATIONS_DIR, image_basename))
        raw_name = (image_raw_basename or "").strip()
        if raw_name and image_raw_path:
            image_raw_blob, _raw_mime = _read_image_payload(image_raw_path)
        else:
            image_raw_blob = None
        with _get_connection() as conn:
            _init_db(conn)
            new_location = (location or "").strip()
            new_camera_id = (camera_id or "").strip()
            new_camera_name = (camera_name or "").strip()
            new_zone = (zone_name or "").strip()
            new_area_rule = (area_rule or "").strip().lower()
            row_vals = (
                datetime_str,
                _sql_flag(no_helmet),
                _sql_flag(no_vest),
                _sql_flag(no_glasses),
                _sql_flag(no_mask),
                _sql_flag(person_detected),
                _sql_flag(vehicle_detected),
                new_location,
                new_camera_id,
                new_camera_name,
                new_zone,
                new_area_rule,
                (clip or "").strip(),
                normalize_process_category(process_category),
                image_blob,
                image_mime,
                (summary or "").strip(),
                raw_name,
                image_raw_blob,
            )
            existing = conn.execute(
                """
                SELECT camera_id, location, camera_name, zone_name, area_rule
                FROM violations WHERE image = ? LIMIT 1
                """,
                (image_basename,),
            ).fetchone()
            if existing:
                merged_location = new_location or (existing["location"] or "").strip()
                merged_camera = new_camera_id or (existing["camera_id"] or "").strip()
                merged_cam_name = new_camera_name or (existing["camera_name"] or "").strip()
                merged_zone = new_zone or (existing["zone_name"] or "").strip()
                merged_rule = new_area_rule or (existing["area_rule"] or "").strip()
                row_vals = (
                    row_vals[0],
                    row_vals[1],
                    row_vals[2],
                    row_vals[3],
                    row_vals[4],
                    row_vals[5],
                    row_vals[6],
                    merged_location,
                    merged_camera,
                    merged_cam_name,
                    merged_zone,
                    merged_rule,
                    row_vals[12],
                    row_vals[13],
                    row_vals[14],
                    row_vals[15],
                    row_vals[16],
                    row_vals[17],
                    row_vals[18],
                )
                conn.execute(
                    """
                    UPDATE violations
                    SET datetime = ?, no_helmet = ?, no_vest = ?, no_glasses = ?, no_mask = ?,
                        person_detected = ?, vehicle_detected = ?, location = ?, camera_id = ?,
                        camera_name = ?, zone_name = ?, area_rule = ?, clip = ?,
                        process_category = ?, image_blob = ?, image_mime = ?, violation_summary = ?,
                        image_raw = ?, image_raw_blob = ?
                    WHERE image = ?
                    """,
                    row_vals + (image_basename,),
                )
            else:
                vid = _next_id(conn)
                try:
                    conn.execute(
                        """
                        INSERT INTO violations (
                            id, datetime, image, no_helmet, no_vest, no_glasses, no_mask,
                            person_detected, vehicle_detected, location, camera_id, camera_name,
                            zone_name, area_rule, clip, process_category,
                            image_blob, image_mime, violation_summary, image_raw, image_raw_blob
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (vid, datetime_str, image_basename) + row_vals[1:],
                    )
                except (sqlite3.IntegrityError, Exception) as exc:
                    from db.connection import postgres_enabled

                    if postgres_enabled():
                        from psycopg.errors import UniqueViolation

                        if not isinstance(exc, UniqueViolation):
                            raise
                    elif not isinstance(exc, sqlite3.IntegrityError):
                        raise
                    _handle_violation_insert_conflict(conn, row_vals, image_basename)
            conn.commit()


def _unlink_violation_files(image_basename, clip_basename="", image_raw_basename=""):
    """Remove snapshot, raw snapshot, and clip files from the violations folder if present."""
    for name in (
        (image_basename or "").strip(),
        (clip_basename or "").strip(),
        (image_raw_basename or "").strip(),
    ):
        if not name:
            continue
        path = os.path.join(VIOLATIONS_DIR, name)
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass


def list_violation_images_for_location(location_name):
    """Return image basenames for all violations at a location (fast DB query)."""
    loc = (location_name or "").strip()
    if not loc:
        return []
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            rows = conn.execute(
                "SELECT image FROM violations WHERE location = ?",
                (loc,),
            ).fetchall()
    return [(row["image"] or "").strip() for row in rows if (row["image"] or "").strip()]


def delete_violation(image_basename, allowed_locations=None, access=None):
    """Delete one violation row and its snapshot/clip files. Returns True if deleted."""
    image = (image_basename or "").strip()
    if not image:
        return False
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            row = conn.execute(
                "SELECT location, clip, camera_id, image_raw FROM violations WHERE image = ?",
                (image,),
            ).fetchone()
            if not row:
                return False
            if access is not None:
                item = {"location": row["location"], "camera_id": row["camera_id"]}
                if not _access_allowed(item, access):
                    return False
            else:
                loc = (row["location"] or "").strip()
                if allowed_locations is not None:
                    allowed = {str(location).strip() for location in allowed_locations if location}
                    if allowed and loc not in allowed:
                        return False
            _unlink_violation_files(image, row["clip"], row["image_raw"] if "image_raw" in row.keys() else "")
            conn.execute("DELETE FROM violations WHERE image = ?", (image,))
            conn.commit()
    return True


def delete_violations_by_images(image_basenames, allowed_locations=None, access=None):
    """Delete many violations by image basename. Returns number deleted."""
    names = []
    seen = set()
    for raw in image_basenames or []:
        name = (raw or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        names.append(name)
    deleted = 0
    for name in names:
        if delete_violation(name, allowed_locations=allowed_locations, access=access):
            deleted += 1
    return deleted


def update_violation_clip(image_basename, clip_basename):
    """Set the clip filename for the violation with the given image basename."""
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            conn.execute(
                "UPDATE violations SET clip = ? WHERE image = ?",
                ((clip_basename or "").strip(), (image_basename or "").strip()),
            )
            conn.commit()


def _get_all_raw(camera_ids=None, location_names=None):
    """Return list of violation records (newest first), optionally scoped."""
    backfill_violation_ids()
    params = []
    where_parts = []
    if camera_ids is not None:
        ids = [str(cid).strip() for cid in camera_ids if str(cid).strip()]
        if not ids and not location_names:
            return []
        if ids:
            placeholders = ",".join("?" for _ in ids)
            where_parts.append(f"camera_id IN ({placeholders})")
            params.extend(ids)
        # Keep legacy rows (empty camera_id) that still match allowed locations.
        if location_names:
            locs = [str(loc).strip() for loc in location_names if str(loc).strip()]
            if locs:
                loc_ph = ",".join("?" for _ in locs)
                where_parts.append(
                    f"((camera_id IS NULL OR TRIM(camera_id) = '') AND location IN ({loc_ph}))"
                )
                params.extend(locs)
            else:
                where_parts.append("(camera_id IS NULL OR TRIM(camera_id) = '')")
        clause = " OR ".join(where_parts) if where_parts else "1=0"
        sql = _violation_select_sql() + f" WHERE ({clause}) ORDER BY datetime DESC, id DESC"
    else:
        sql = _violation_select_sql() + " ORDER BY datetime DESC, id DESC"
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            rows = conn.execute(sql, params).fetchall() if params else conn.execute(sql).fetchall()
    clip_names = _clip_names_on_disk()
    enrich_cache = _build_enrichment_cache()
    return [_row_to_violation(row, clip_names, enrich_cache) for row in rows]


def get_violation_by_id(violation_id, locations=None, access=None):
    """Return one violation by VID### id, or None if not found / not allowed."""
    vid = _normalize_violation_id_query(violation_id)
    if not vid:
        return None
    backfill_violation_ids()
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            row = conn.execute(
                _violation_select_sql() + " WHERE UPPER(id) = ? LIMIT 1",
                (vid.upper(),),
            ).fetchone()
    item = _row_to_violation(row) if row else None
    if item and not violation_access_allowed(item, access=access, locations=locations):
        return None
    return item


def get_violations_for_camera(camera_id, locations=None, exclude_id=None, limit=50, access=None):
    """Return violations for one camera (newest first), for detail history panel."""
    cid = (camera_id or "").strip()
    if not cid:
        return []
    backfill_violation_ids()
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            rows = conn.execute(
                _violation_select_sql()
                + " WHERE camera_id = ? ORDER BY datetime DESC, id DESC LIMIT ?",
                (cid, max(1, int(limit))),
            ).fetchall()
    clip_names = _clip_names_on_disk()
    enrich_cache = _build_enrichment_cache()
    items = [_row_to_violation(row, clip_names, enrich_cache) for row in rows]
    ex = _normalize_violation_id_query(exclude_id)
    filtered = []
    for item in items:
        if not violation_access_allowed(item, access=access, locations=locations):
            continue
        if ex and (item.get("id") or "").strip().upper() == ex.upper():
            continue
        filtered.append(item)
    return filtered


def get_violations_for_camera_detail(camera_id, location_name="", include_legacy_location=False, limit=5000):
    """Camera-scoped violations for detail page (avoids full-table scan)."""
    cid = (camera_id or "").strip()
    if not cid:
        return []
    backfill_violation_ids()
    loc = (location_name or "").strip()
    params = [cid]
    where = "camera_id = ?"
    if include_legacy_location and loc:
        where = (
            "camera_id = ? OR ("
            "(camera_id IS NULL OR TRIM(camera_id) = '') AND location = ?"
            ")"
        )
        params.append(loc)
    lim = max(1, int(limit))
    params.append(lim)
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            rows = conn.execute(
                _violation_select_sql()
                + f" WHERE ({where}) ORDER BY datetime DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
    clip_names = _clip_names_on_disk()
    enrich_cache = _build_enrichment_cache()
    return [_row_to_violation(row, clip_names, enrich_cache) for row in rows]


def get_all_violations(locations=None, access=None, sync_disk=False):
    """Return list of violation records (newest first).

    Hot path for the dashboard: no disk/YOLO sync and no backfills.
    Startup maintenance (app lifespan) handles sync + backfills once.
    Pass sync_disk=True only for explicit repair jobs.
    """
    global _metadata_backfill_complete, _camera_id_backfill_complete, _zone_metadata_backfill_complete, _last_disk_sync_at
    if sync_disk:
        now = time.time()
        if now - _last_disk_sync_at >= DISK_SYNC_INTERVAL_SEC:
            sync_result = sync_violations_from_disk()
            _last_disk_sync_at = now
            if sync_result.get("imported"):
                backfill_violation_metadata()
                backfill_camera_ids()
                backfill_violation_zone_metadata()
                _metadata_backfill_complete = True
                _camera_id_backfill_complete = True
                _zone_metadata_backfill_complete = True

    camera_ids = None
    location_names = None
    if access is not None and not access.get("full_access"):
        camera_ids = list(access.get("allowed_camera_ids") or [])
        location_names = list(access.get("allowed_location_names") or [])
        items = _get_all_raw(camera_ids=camera_ids, location_names=location_names)
        return [item for item in items if _access_allowed(item, access)]
    items = _get_all_raw()
    if locations is None:
        return items
    return [item for item in items if _location_allowed(item, locations)]


def run_startup_maintenance():
    """One-time sync + backfills at process start (keeps dashboard reads fast)."""
    global _metadata_backfill_complete, _camera_id_backfill_complete, _zone_metadata_backfill_complete, _last_disk_sync_at
    sync_result = sync_violations_from_disk()
    _last_disk_sync_at = time.time()
    filled = backfill_violation_metadata()
    cam_filled = backfill_camera_ids()
    zone_filled = backfill_violation_zone_metadata()
    _metadata_backfill_complete = True
    _camera_id_backfill_complete = True
    _zone_metadata_backfill_complete = True
    return {
        "imported": sync_result.get("imported", 0),
        "updated": sync_result.get("updated", 0),
        "metadata_filled": filled or 0,
        "camera_ids_filled": cam_filled or 0,
        "zone_filled": zone_filled or 0,
    }


def get_kpis(locations=None, access=None):
    """Return counts: total, no_helmet, no_vest, no_glasses, no_mask."""
    items = get_all_violations(locations=locations, access=access)
    process_triangle = {
        category: 0 for category in PROCESS_CATEGORY_CHOICES
    }
    for item in items:
        process_triangle[normalize_process_category(item.get("process_category"))] += 1
    return {
        "total": len(items),
        "no_helmet": sum(1 for item in items if item.get("no_helmet")),
        "no_vest": sum(1 for item in items if item.get("no_vest")),
        "no_glasses": sum(1 for item in items if item.get("no_glasses")),
        "no_mask": sum(1 for item in items if item.get("no_mask")),
        "process_triangle": process_triangle,
    }


def get_violation_by_file(filename):
    """Return violation metadata for an image filename or clip filename."""
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            row = conn.execute(
                _violation_select_sql() + " WHERE image = ? OR clip = ? OR image_raw = ? LIMIT 1",
                ((filename or "").strip(), (filename or "").strip(), (filename or "").strip()),
            ).fetchone()
    return _row_to_violation(row) if row else None


def get_violation_image_blob(image_basename):
    """Return (blob, mime_type) for a violation image stored in the DB."""
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            row = conn.execute(
                "SELECT image_blob, image_mime FROM violations WHERE image = ? LIMIT 1",
                ((image_basename or "").strip(),),
            ).fetchone()
    if not row:
        return None, None
    return row["image_blob"], row["image_mime"] or "image/jpeg"


def get_violation_raw_image_blob(image_raw_basename):
    """Return (blob, mime_type) for the raw (pre-box) violation frame stored in the DB."""
    name = (image_raw_basename or "").strip()
    if not name:
        return None, None
    with _lock:
        _ensure_db()
        with _get_connection() as conn:
            row = conn.execute(
                "SELECT image_raw_blob, image_mime FROM violations WHERE image_raw = ? LIMIT 1",
                (name,),
            ).fetchone()
    if not row or not row["image_raw_blob"]:
        return None, None
    return row["image_raw_blob"], row["image_mime"] or "image/jpeg"


def get_process_category_choices():
    """Return process category ids and labels for the UI."""
    return [
        {"id": category, "label": PROCESS_CATEGORY_LABELS[category]}
        for category in PROCESS_CATEGORY_CHOICES
    ]
