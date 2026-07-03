"""Persistent state for response-based violation email escalation."""
from __future__ import annotations

import json
import os
import time
import uuid
from threading import Lock

from paths import DATA_DIR

ESCALATIONS_JSON = os.path.join(DATA_DIR, "alert_escalations.json")
_lock = Lock()


def _default_data():
    return {"escalations": {}, "tokens": {}}


def _load():
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        return pg_stores.read_alert_escalations()
    if not os.path.isfile(ESCALATIONS_JSON):
        return _default_data()
    try:
        with open(ESCALATIONS_JSON, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return _default_data()
    if not isinstance(data, dict):
        return _default_data()
    data.setdefault("escalations", {})
    data.setdefault("tokens", {})
    return data


def _save(data):
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        pg_stores.write_alert_escalations(data)
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = ESCALATIONS_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, ESCALATIONS_JSON)


def _empty_level():
    return {
        "sent_at": None,  #when that level’s email was sent
        "acked_at": None, #when that level’s email was acknowledged
        "acked_via": None, #how that level’s email was acknowledged (“email”, “dashboard”, “api”)
        "acked_by": None, #who acknowledged that level’s email (email address)
    }

"""create_escalation starts a new 3-level email escalation chain for one violation snapshot and saves it to data/alert_escalations.json."""
def create_escalation(
    image_basename,
    camera_id=None,
    violation_id=None,
    delay_sec=120,
):
    """Create a new escalation chain for one violation snapshot."""
    image = (image_basename or "").strip()
    if not image:
        return None
    esc_id = "esc_" + uuid.uuid4().hex[:12]
    now = time.time()
    record = {
        "id": esc_id,
        "image_basename": image,
        "violation_id": (violation_id or "").strip(),
        "camera_id": (camera_id or "").strip(),
        "delay_sec": max(0, int(delay_sec)),
        "created_at": now,
        "status": "active",
        "levels": {
            "1": _empty_level(),
            "2": _empty_level(),
            "3": _empty_level(),
        },
    }
    with _lock:
        data = _load()
        data["escalations"][esc_id] = record
        #Loads existing escalations, adds the new one, then saves.
        by_image = {
            eid: rec.get("image_basename")
            for eid, rec in data["escalations"].items()
            if rec.get("status") == "active"
        }
        #If another active escalation already exists for the same image_basename, that old one is marked "superseded".
        for eid, img in list(by_image.items()):
            if img == image and eid != esc_id:
                data["escalations"][eid]["status"] = "superseded"
        _save(data)
    return dict(record)


def get_escalation(esc_id):
    """get_escalation returns the escalation record for a given esc_id."""
    with _lock:
        data = _load()
        rec = data.get("escalations", {}).get((esc_id or "").strip())
        return dict(rec) if rec else None


def find_active_by_image(image_basename):
    image = (image_basename or "").strip()
    if not image:
        return None
    with _lock:
        data = _load()
        matches = [
            rec for rec in data.get("escalations", {}).values()
            if rec.get("status") == "active" and (rec.get("image_basename") or "").strip() == image
        ]
    if not matches:
        return None
    matches.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
    return dict(matches[0])


def register_ack_token(esc_id, level, email):
    token = "ack_" + uuid.uuid4().hex[:16]
    with _lock:
        data = _load()
        data.setdefault("tokens", {})[token] = {
            "esc_id": (esc_id or "").strip(),
            "level": int(level),
            "email": (email or "").strip(),
            "created_at": time.time(),
        }
        _save(data)
    return token


def resolve_token(token):
    tok = (token or "").strip()
    if not tok:
        return None
    with _lock:
        data = _load()
        meta = data.get("tokens", {}).get(tok)
        if not meta:
            return None
        esc = data.get("escalations", {}).get(meta.get("esc_id") or "")
        if not esc:
            return None
        return {
            "token": tok,
            "esc_id": meta.get("esc_id"),
            "level": int(meta.get("level") or 0),
            "email": meta.get("email") or "",
            "escalation": dict(esc),
        }


def _mark_levels_acked(record, up_to_level, via, who):
    levels = record.setdefault("levels", {})
    for lvl in range(1, int(up_to_level) + 1):
        key = str(lvl)
        entry = levels.setdefault(key, _empty_level())
        if not entry.get("acked_at"):
            entry["acked_at"] = time.time()
            entry["acked_via"] = via
            entry["acked_by"] = who


def is_level_acked(record, level):
    if not record:
        return False
    entry = (record.get("levels") or {}).get(str(level)) or {}
    return bool(entry.get("acked_at"))


def mark_level_sent(esc_id, level):
    with _lock:
        data = _load()
        rec = data.get("escalations", {}).get((esc_id or "").strip())
        if not rec:
            return False
        entry = rec.setdefault("levels", {}).setdefault(str(level), _empty_level())
        if not entry.get("sent_at"):
            entry["sent_at"] = time.time()
        _save(data)
    return True


def acknowledge(esc_id, level, via, who, cascade=True):
    """
    Record a response at `level`. If cascade=True (dashboard), also ack lower levels.
    Returns (ok, record_or_none).
    """
    esc_id = (esc_id or "").strip()
    level = int(level)
    if not esc_id or level < 1 or level > 3:
        return False, None
    with _lock:
        data = _load()
        rec = data.get("escalations", {}).get(esc_id)
        if not rec or rec.get("status") != "active":
            return False, None
        up_to = level if cascade else level
        _mark_levels_acked(rec, up_to, via, who)
        if is_level_acked(rec, 1) or is_level_acked(rec, 2):
            rec["status"] = "resolved"
        _save(data)
        return True, dict(rec)


def acknowledge_by_token(token):
    info = resolve_token(token)
    if not info:
        return False, None, "Invalid or expired acknowledgment link."
    ok, rec = acknowledge(
        info["esc_id"],
        info["level"],
        via="email",
        who=info.get("email") or "email recipient",
        cascade=False,
    )
    if not ok:
        return False, None, "This alert is no longer active."
    return True, rec, "Thank you — your response was recorded. Further escalation for this alert has been stopped."


def escalation_summary(record):
    if not record:
        return None
    delay = int(record.get("delay_sec") or 0)
    levels = record.get("levels") or {}
    out = {
        "id": record.get("id"),
        "image_basename": record.get("image_basename"),
        "violation_id": record.get("violation_id"),
        "status": record.get("status"),
        "delay_sec": delay,
        "levels": {},
    }
    for lvl in ("1", "2", "3"):
        entry = levels.get(lvl) or {}
        out["levels"][lvl] = {
            "sent_at": entry.get("sent_at"),
            "acked_at": entry.get("acked_at"),
            "acked_via": entry.get("acked_via"),
            "acked_by": entry.get("acked_by"),
        }
    return out
