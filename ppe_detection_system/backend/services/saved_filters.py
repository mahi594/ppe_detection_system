"""Per-user saved dashboard filter presets (keyed by login email)."""
import json
import os
import uuid
from threading import Lock

from paths import DATA_DIR

SAVED_FILTERS_JSON = os.path.join(DATA_DIR, "saved_filters.json")
_lock = Lock()

ALLOWED_CRITERIA_KEYS = frozenset({
    "violation_type",
    "date_from",
    "date_to",
    "time_from",
    "time_to",
    "location",
    "camera_id",
    "zone",
})

VALID_VIOLATION_TYPES = frozenset({
    "all",
    "no_helmet",
    "no_vest",
    "no_glasses",
    "no_mask",
    "vehicle_detected",
    "person_detected",
})


def _default_data():
    return {"by_email": {}}


def _load():
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        return pg_stores.read_saved_filters()
    if not os.path.isfile(SAVED_FILTERS_JSON):
        return _default_data()
    try:
        with open(SAVED_FILTERS_JSON, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return _default_data()
    if not isinstance(data, dict):
        return _default_data()
    if "by_email" not in data or not isinstance(data["by_email"], dict):
        data["by_email"] = {}
    return data


def _save(data):
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        pg_stores.write_saved_filters(data)
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = SAVED_FILTERS_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, SAVED_FILTERS_JSON)


def _user_key(email, username=""):
    key = (email or "").strip().lower()
    if key:
        return key
    return (username or "").strip().lower()


def normalize_criteria(criteria):
    raw = criteria if isinstance(criteria, dict) else {}
    out = {}
    for key in ALLOWED_CRITERIA_KEYS:
        val = raw.get(key)
        if val is None:
            out[key] = ""
            continue
        out[key] = str(val).strip()
    vtype = out.get("violation_type") or "all"
    if vtype not in VALID_VIOLATION_TYPES:
        vtype = "all"
    out["violation_type"] = vtype
    return out


def list_filters(email, username=""):
    key = _user_key(email, username)
    if not key:
        return []
    with _lock:
        data = _load()
        items = data.get("by_email", {}).get(key, [])
    if not isinstance(items, list):
        return []
    return [dict(item) for item in items if isinstance(item, dict) and item.get("id")]


def create_filter(email, label, criteria, username=""):
    key = _user_key(email, username)
    if not key:
        raise ValueError("User email or username required")
    name = (label or "").strip()
    if not name:
        raise ValueError("Label is required")
    if len(name) > 120:
        raise ValueError("Label is too long (max 120 characters)")
    crit = normalize_criteria(criteria)
    entry = {
        "id": "sf_" + uuid.uuid4().hex[:10],
        "label": name,
        "criteria": crit,
    }
    with _lock:
        data = _load()
        by_email = data.setdefault("by_email", {})
        items = list(by_email.get(key) or [])
        for item in items:
            if (item.get("label") or "").strip().lower() == name.lower():
                raise ValueError("A saved filter with this label already exists")
        items.append(entry)
        by_email[key] = items
        _save(data)
    return dict(entry)


def delete_filter(email, filter_id, username=""):
    key = _user_key(email, username)
    fid = (filter_id or "").strip()
    if not key or not fid:
        return False
    with _lock:
        data = _load()
        by_email = data.setdefault("by_email", {})
        items = list(by_email.get(key) or [])
        new_items = [item for item in items if (item.get("id") or "") != fid]
        if len(new_items) == len(items):
            return False
        by_email[key] = new_items
        _save(data)
    return True
