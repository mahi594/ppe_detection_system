"""
Tracks which violations each user has reviewed by submitting remarks.
Once remarks are provided, the violation is removed from the review section.
"""
import os
import json
from datetime import datetime
from threading import Lock

from paths import DATA_DIR

READ_JSON = os.path.join(DATA_DIR, "notifications_read.json")
# Keep enough history for large sites; trim oldest by timestamp when exceeded.
MAX_USER_REMARKS = 20000
_lock = Lock()

def _ensure_file():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(READ_JSON):
        with open(READ_JSON, "w") as f:
            json.dump({}, f)

def _normalize_user_data(raw):
    """Convert legacy list format to dict format. Returns dict of basename -> { remarks, timestamp }."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, list):
        return {str(b): {"remarks": "", "timestamp": ""} for b in raw if b}
    return {}

def get_read_ids(username):
    """Return set of violation image basenames that this user has reviewed (submitted remarks)."""
    with _lock:
        _ensure_file()
        try:
            with open(READ_JSON, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return set()
    key = (username or "").strip().lower()
    raw = data.get(key, {})
    return set(_normalize_user_data(raw).keys())

def _trim_user_remarks(user_data):
    """Drop oldest reviewed entries when over MAX_USER_REMARKS."""
    if len(user_data) <= MAX_USER_REMARKS:
        return user_data
    ranked = sorted(
        user_data.items(),
        key=lambda kv: kv[1].get("timestamp") or "",
        reverse=True,
    )[:MAX_USER_REMARKS]
    return dict(ranked)


def _save_user_remarks(username, user_data):
    """Persist one user's remarks dict."""
    user_data = _trim_user_remarks(user_data)
    with _lock:
        _ensure_file()
        try:
            with open(READ_JSON, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {}
        key = (username or "").strip().lower()
        data[key] = user_data
        with open(READ_JSON, "w") as f:
            json.dump(data, f, indent=2)


def submit_remarks(username, image_basename, remarks):
    """Save remarks for a violation; once submitted, it is considered reviewed and removed from review list."""
    key = (username or "").strip().lower()
    with _lock:
        _ensure_file()
        try:
            with open(READ_JSON, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {}
    user_data = _normalize_user_data(data.get(key, {}))
    user_data[(image_basename or "").strip()] = {
        "remarks": (remarks or "").strip(),
        "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _save_user_remarks(username, user_data)


def submit_remarks_bulk(username, image_basenames, remarks):
    """Mark many violations reviewed in one write."""
    images = [str(img).strip() for img in (image_basenames or []) if str(img).strip()]
    if not images:
        return 0
    key = (username or "").strip().lower()
    ts = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    remark_text = (remarks or "").strip()
    with _lock:
        _ensure_file()
        try:
            with open(READ_JSON, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {}
    user_data = _normalize_user_data(data.get(key, {}))
    for img in images:
        user_data[img] = {"remarks": remark_text, "timestamp": ts}
    _save_user_remarks(username, user_data)
    return len(images)

def remarks_text(username, image_basename):
    """Return trimmed remarks string for a violation image, or empty string."""
    r = get_remarks(username, image_basename)
    return (r.get("remarks") or "").strip() if r else ""


def attach_user_remarks(violations, username):
    """Add user_remarks field to each violation dict (mutates list)."""
    for v in violations or []:
        v["user_remarks"] = remarks_text(username, v.get("image"))
    return violations


def get_remarks(username, image_basename):
    """Return remarks dict for a violation, or None if not reviewed."""
    with _lock:
        _ensure_file()
        try:
            with open(READ_JSON, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return None
    key = (username or "").strip().lower()
    user_data = _normalize_user_data(data.get(key, {}))
    return user_data.get((image_basename or "").strip())
