"""
Location & Area Setup: master list of locations and zone name templates.
Violation rules are configured per camera in Camera Setup, not here.
"""
import os
import json
import uuid
from threading import Lock

from services import camera_policies as cam_policies

from paths import PROJECT_ROOT, DATA_DIR, VIOLATIONS_DIR, ENV_PATH

LOCATIONS_JSON = os.path.join(DATA_DIR, "locations.json")
_lock = Lock()


def _ensure_file():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(LOCATIONS_JSON):
        with open(LOCATIONS_JSON, "w") as f:
            json.dump({"locations": [], "location_areas": []}, f, indent=2)


def _load():
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        with _lock:
            return pg_stores.read_locations()
    with _lock:
        _ensure_file()
        try:
            with open(LOCATIONS_JSON, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"locations": [], "location_areas": []}
        data.setdefault("locations", [])
        data.setdefault("location_areas", [])
        return _strip_legacy_area_rules_inplace(data)


def _save(data):
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        with _lock:
            pg_stores.write_locations(data)
        return
    with _lock:
        _ensure_file()
        with open(LOCATIONS_JSON, "w") as f:
            json.dump(data, f, indent=2)


def _area_template(area):
    """Location areas are name-only zone templates (no violation rule)."""
    return {
        "id": area.get("id") or "",
        "location_id": area.get("location_id") or "",
        "name": area.get("name") or "",
    }


def _strip_legacy_area_rules_inplace(data):
    """Remove legacy rule field from location area templates (caller holds _lock)."""
    changed = False
    for area in data.get("location_areas") or []:
        if "rule" in area:
            del area["rule"]
            changed = True
    if changed:
        with open(LOCATIONS_JSON, "w") as f:
            json.dump(data, f, indent=2)
    return data


def _norm_name(name):
    return (name or "").strip().casefold()


def get_locations():
    """Return locations sorted by name."""
    data = _load()
    locs = list(data.get("locations") or [])
    if not locs:
        _seed_locations_from_cameras()
        data = _load()
        locs = list(data.get("locations") or [])
    locs.sort(key=lambda x: (x.get("name") or "").lower())
    return locs


def _seed_locations_from_cameras():
    """One-time: create location entries from camera location_name values."""
    seen = set()
    for cam in cam_policies.get_cameras():
        name = (cam.get("location_name") or "").strip()
        if not name or _norm_name(name) in seen:
            continue
        seen.add(_norm_name(name))
        try:
            save_location(name=name)
        except ValueError:
            pass


def get_location(location_id):
    lid = (location_id or "").strip()
    for loc in get_locations():
        if (loc.get("id") or "") == lid:
            return loc
    return None


def find_location_by_name(location_name):
    target = _norm_name(location_name)
    if not target:
        return None
    for loc in get_locations():
        if _norm_name(loc.get("name")) == target:
            return loc
    return None


def save_location(location_id=None, name=""):
    name = (name or "").strip()
    if not name:
        raise ValueError("Location name is required")
    data = _load()
    locations = list(data.get("locations") or [])
    target_norm = _norm_name(name)
    for loc in locations:
        if _norm_name(loc.get("name")) == target_norm and (loc.get("id") or "") != (location_id or ""):
            raise ValueError(f"Location '{name}' already exists")
    if location_id:
        for i, loc in enumerate(locations):
            if (loc.get("id") or "") == location_id:
                locations[i] = {"id": location_id, "name": name}
                data["locations"] = locations
                _save(data)
                return location_id
    new_id = "loc_" + uuid.uuid4().hex[:8]
    locations.append({"id": new_id, "name": name})
    data["locations"] = locations
    _save(data)
    return new_id


def delete_location(location_id):
    lid = (location_id or "").strip()
    if not lid:
        return False
    data = _load()
    before = len(data.get("locations") or [])
    data["locations"] = [l for l in data.get("locations", []) if (l.get("id") or "") != lid]
    data["location_areas"] = [
        a for a in data.get("location_areas", [])
        if (a.get("location_id") or "") != lid
    ]
    _save(data)
    return len(data["locations"]) < before


def get_location_areas(location_id):
    lid = (location_id or "").strip()
    areas = [
        a for a in (_load().get("location_areas") or [])
        if (a.get("location_id") or "") == lid
    ]
    areas.sort(key=lambda x: (x.get("name") or "").lower())
    return [_area_template(a) for a in areas]


def get_location_areas_by_name(location_name):
    loc = find_location_by_name(location_name)
    if not loc:
        return []
    return get_location_areas(loc.get("id") or "")


def get_location_area(location_area_id):
    aid = (location_area_id or "").strip()
    for area in _load().get("location_areas") or []:
        if (area.get("id") or "") == aid:
            return _area_template(area)
    return None


def save_location_area(area_id=None, location_id="", name=""):
    location_id = (location_id or "").strip()
    if not location_id:
        raise ValueError("location_id is required")
    if not get_location(location_id):
        raise ValueError("Location not found")
    name = (name or "").strip() or "Area"
    data = _load()
    areas = list(data.get("location_areas") or [])
    if area_id:
        for i, a in enumerate(areas):
            if (a.get("id") or "") == area_id:
                areas[i] = {
                    "id": area_id,
                    "location_id": location_id,
                    "name": name,
                }
                data["location_areas"] = areas
                _save(data)
                return area_id
    new_id = "larea_" + uuid.uuid4().hex[:8]
    areas.append({
        "id": new_id,
        "location_id": location_id,
        "name": name,
    })
    data["location_areas"] = areas
    _save(data)
    return new_id


def delete_location_area(area_id):
    aid = (area_id or "").strip()
    if not aid:
        return False
    data = _load()
    before = len(data.get("location_areas") or [])
    data["location_areas"] = [
        a for a in data.get("location_areas", [])
        if (a.get("id") or "") != aid
    ]
    _save(data)
    return len(data["location_areas"]) < before
