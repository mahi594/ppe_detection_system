"""
Camera setup and zone-centric policies.

Hierarchy: Location → Zone → Camera (one camera belongs to exactly one zone).
RTSP/source, ROI bounds, violation rule, and email prefs are per camera assignment.
"""
import os
import json
import uuid
import logging
from datetime import datetime
from threading import Lock

from bounds import normalize_bounds
from detection_areas import (
    assignment_from_storage,
    infer_zones_saved,
    normalize_detection_areas,
    runtime_detection_areas,
    stored_detection_areas,
    union_bounds_normalized,
)
from paths import DATA_DIR
from services import camera_detail_prefs as detail_prefs

POLICIES_JSON = os.path.join(DATA_DIR, "camera_policies.json")
_lock = Lock()
log = logging.getLogger(__name__)

# Rule types: what violation is generated when condition is met in that area that is being called in cameras.py
RULE_TYPES = [
    {"id": "ppe", "label": "PPE violation", "description": "Any helmet, vest, glasses, mask, or gloves issue"},
    {"id": "no_helmet", "label": "No helmet", "description": "Helmet missing or not detected"},
    {"id": "no_vest", "label": "No vest", "description": "Vest missing or not detected"},
    {"id": "no_glasses", "label": "No glasses", "description": "Eye protection missing or not detected"},
    {"id": "no_mask", "label": "No mask", "description": "Mask missing or not detected"},
    {"id": "no_gloves", "label": "No gloves", "description": "Gloves missing or not detected"},
    {"id": "person_detected", "label": "Person in restricted area", "description": "Any person in this area is a violation"},
    {"id": "person_out_of_lane", "label": "Person out of lane", "description": "Person outside defined walking lane"},
    {"id": "vehicle_detected", "label": "Vehicle detected", "description": "Any vehicle in this area is a violation"},
]

# Multi-select violation types in Camera Setup (person_out_of_lane stays single-rule legacy).
SELECTABLE_CAMERA_RULES = frozenset({"ppe", "no_helmet", "no_vest", "no_glasses", "no_mask", "no_gloves", "person_detected", "vehicle_detected"})


def normalize_camera_rules(rules=None, rule=None):
    """Return ordered list of enabled violation rule ids for a camera assignment."""
    out = []
    if rules is not None:
        for r in rules:
            rid = (r or "").strip().lower()
            if rid in SELECTABLE_CAMERA_RULES and rid not in out:
                out.append(rid)
    if not out:
        legacy = (rule or "ppe").strip().lower() or "ppe"
        if legacy in SELECTABLE_CAMERA_RULES:
            out = [legacy]
        elif legacy == "person_out_of_lane":
            out = ["ppe"]
        else:
            out = ["ppe"]
    return out

def _ensure_file():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(POLICIES_JSON):
        with open(POLICIES_JSON, "w") as f:
            json.dump({"cameras": [], "zone_configs": []}, f, indent=2)


def _persist(data):
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        pg_stores.write_camera_policies(data)
        return
    with open(POLICIES_JSON, "w") as f:
        json.dump(data, f, indent=2)


def _read_policies_unlocked():
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        return pg_stores.read_camera_policies()
    _ensure_file()
    try:
        with open(POLICIES_JSON, "r") as f:
            data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        data = {"cameras": [], "zone_configs": []}
    data.setdefault("cameras", [])
    data.setdefault("zone_configs", [])
    return data


def _load():
    with _lock:
        data = _read_policies_unlocked()
        if _migrate_legacy_areas(data):
            _persist(data)
        if _migrate_detection_areas(data):
            _persist(data)
        return data


def _save(data):
    global _sources_normalized_once
    with _lock:
        _persist(data)
        _sources_normalized_once = False


_sources_normalized_once = False


def _validate_camera_zone_location(data, cid, lid):
    try:
        from services import location_policies as loc_policies
        area_tpl = loc_policies.get_location_area(lid)
        if not area_tpl and not lid.startswith("legacy_"):
            raise ValueError("Zone not found in Location Setup")
        location_id = (area_tpl.get("location_id") or "").strip() if area_tpl else ""
        loc = loc_policies.get_location(location_id) if location_id else None
        expected_loc = (loc.get("name") or "").strip().casefold() if loc else ""
    except ImportError:
        expected_loc = ""
    cam = next((c for c in data.get("cameras", []) if (c.get("id") or "").strip() == cid), None)
    if not cam:
        raise ValueError(f"Camera not found: {cid}")
    if expected_loc:
        cam_loc = (cam.get("location_name") or "").strip().casefold()
        if cam_loc != expected_loc:
            raise ValueError(
                f"Camera must belong to location '{loc.get('name')}' for this zone"
            )
    return cam


def _apply_zone_assignment_to_data(data, camera_id, location_area_id, rule="ppe", bounds=None, detection_areas=None, rules=None):
    """Mutate policies data with a camera zone assignment. Returns updated zone config dict."""
    cid = (camera_id or "").strip()
    lid = (location_area_id or "").strip()
    _validate_camera_zone_location(data, cid, lid)
    rules = normalize_camera_rules(rules, rule)
    rule = rules[0] if rules else "ppe"
    incoming = detection_areas
    areas = normalize_detection_areas(
        incoming,
        bounds=None if incoming is not None else bounds,
        default_rules=rules,
    )
    if incoming is not None and len(incoming) > 0 and not areas:
        raise ValueError("Each detection zone needs at least 3 points.")
    derived_bounds = union_bounds_normalized(areas) if areas else normalize_bounds(bounds)
    assignment = {
        "camera_id": cid,
        "bounds": derived_bounds,
        "rule": rule,
        "rules": rules,
        "detection_areas": areas,
    }
    if incoming is not None and areas:
        assignment["zones_saved"] = True
        log.info("Saving %d zone(s) for camera %s", len(areas), cid)
    _remove_camera_from_all_zones(data, cid)
    zone_configs = list(data.get("zone_configs", []))
    updated = None
    for i, zc in enumerate(zone_configs):
        if (zc.get("location_area_id") or "").strip() != lid:
            continue
        cameras = [a for a in (zc.get("cameras") or []) if (a.get("camera_id") or "").strip() != cid]
        cameras.append(assignment)
        zone_configs[i] = {
            "location_area_id": lid,
            "rule": (zc.get("rule") or rule).strip(),
            "cameras": cameras,
        }
        updated = zone_configs[i]
        break
    if not updated:
        updated = {"location_area_id": lid, "rule": rule, "cameras": [assignment]}
        zone_configs.append(updated)
    data["zone_configs"] = zone_configs
    return updated, assignment

def get_rule_types():
    return list(RULE_TYPES)


def _source_identity(source):
    """Normalize source for change detection (file path, URL, or webcam index)."""
    if source is None:
        return ""
    if isinstance(source, (int, float)):
        return f"index:{int(source)}"
    return str(source).strip()

#use of this function is to cutoff the violations history from the current time
def _now_violations_cutoff():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

VIDEO_EXTENSIONS = (".mp4", ".avi", ".webm", ".mov", ".mkv")

#to resolve the video file path if the file is not found in the same directory
def resolve_video_file_path(source):
    """Return an existing video path, correcting common filename typos when possible."""
    if source is None or isinstance(source, (int, float)):
        return source
    src = str(source).strip()
    if not src or src.lower().startswith(("http://", "https://", "rtsp://")):
        return source
    if not src.lower().endswith(VIDEO_EXTENSIONS):
        return source

    path = os.path.abspath(src)
    if os.path.isfile(path):
        return path

    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        return source

    filename = os.path.basename(path)
    for fname in os.listdir(folder):
        if fname.lower() == filename.lower() and fname.lower().endswith(VIDEO_EXTENSIONS):
            return os.path.join(folder, fname)

    typo_map = {
        "sample_video3.mp4": ["sample_vide03.mp4"],
        "sample_vide03.mp4": ["sample_video3.mp4"],
    }
    for alt in typo_map.get(filename.lower(), []):
        candidate = os.path.join(folder, alt)
        if os.path.isfile(candidate):
            return candidate

    return source

#to check if the camera has a usable video file, stream URL, or webcam index
def camera_has_video_source(cam):
    """True when camera has a usable video file, stream URL, or webcam index."""
    source = cam.get("source") if cam else None
    if source is None:
        return False
    if isinstance(source, (int, float)):
        return int(source) >= 0
    src = str(source).strip()
    if not src or src.lower() == "virtual":
        return False
    if src.isdigit():
        return True
    lower = src.lower()
    if lower.startswith(("http://", "https://", "rtsp://")):
        return True
    if lower.endswith(VIDEO_EXTENSIONS):
        resolved = resolve_video_file_path(src)
        return os.path.isfile(os.path.abspath(str(resolved)))
    return False


def _is_video_file_source(source):
    return isinstance(source, str) and source.strip().lower().endswith(VIDEO_EXTENSIONS)


def _normalize_camera_sources(data):
    """Fix saved camera paths when the real file exists under a nearby name."""
    changed = False
    for i, cam in enumerate(data.get("cameras", [])):
        source = cam.get("source")
        if not _is_video_file_source(source):
            continue
        resolved = resolve_video_file_path(source)
        if resolved != source and os.path.isfile(str(resolved)):
            data["cameras"][i]["source"] = str(resolved)
            changed = True
    if changed:
        _save(data)
    return data


def _load_normalized():
    """Load policies JSON and persist any corrected video paths (once per process)."""
    global _sources_normalized_once
    data = _load()
    if _sources_normalized_once:
        return data
    data = _normalize_camera_sources(data)
    _sources_normalized_once = True
    return data


def _resolve_camera_source(cam):
    """Return a copy of cam with a resolved local video path when applicable."""
    entry = dict(cam)
    source = entry.get("source")
    if _is_video_file_source(source):
        entry["source"] = str(resolve_video_file_path(source))
    return entry


def _zone_name(location_area_id):
    lid = (location_area_id or "").strip()
    if not lid or lid.startswith("legacy_"):
        return ""
    try:
        from services import location_policies as loc_policies
        tpl = loc_policies.get_location_area(lid)
        return (tpl.get("name") or "").strip() if tpl else ""
    except Exception:
        return ""


def _build_camera_zone_lookup(data=None):
    if data is None:
        data = _load()
    lookup = {}
    try:
        from services import location_policies as loc_policies

        loc_data = loc_policies._load()
        areas_by_id = {
            (a.get("id") or "").strip(): a
            for a in (loc_data.get("location_areas") or [])
            if (a.get("id") or "").strip()
        }
        locs_by_id = {
            (loc.get("id") or "").strip(): loc
            for loc in (loc_data.get("locations") or [])
            if (loc.get("id") or "").strip()
        }
    except Exception:
        areas_by_id = {}
        locs_by_id = {}

    for zc in data.get("zone_configs", []):
        lid = (zc.get("location_area_id") or "").strip()
        if not lid:
            continue
        area_tpl = areas_by_id.get(lid)
        zone_name = ((area_tpl.get("name") or "").strip() if area_tpl else "") or (
            "" if lid.startswith("legacy_") else lid
        )
        zone_rule = (zc.get("rule") or "ppe").strip()
        location_id = (area_tpl.get("location_id") or "").strip() if area_tpl else ""
        loc = locs_by_id.get(location_id) if location_id else None
        location_name = (loc.get("name") or "").strip() if loc else ""
        for assign in zc.get("cameras") or []:
            cid = (assign.get("camera_id") or "").strip()
            if not cid:
                continue
            zones_saved = infer_zones_saved(assign)
            ui_areas = stored_detection_areas(assign) if zones_saved else []
            lookup[cid] = {
                "location_area_id": lid,
                "zone_name": zone_name,
                "location_id": location_id,
                "location_name": location_name,
                "rule": (assign.get("rule") or zone_rule or "ppe").strip(),
                "rules": normalize_camera_rules(assign.get("rules"), assign.get("rule") or zone_rule),
                "bounds": normalize_bounds(assign.get("bounds")),
                "detection_areas": ui_areas,
                "zones_saved": zones_saved,
            }
    return lookup


def _enrich_camera(cam, include_has_video_source=False, zone_lookup=None):
    entry = _resolve_camera_source(cam)
    if include_has_video_source:
        entry["has_video_source"] = camera_has_video_source(entry)
    entry = detail_prefs.merge_into_camera(entry)
    if zone_lookup is None:
        zone_lookup = _build_camera_zone_lookup()
    zinfo = zone_lookup.get((entry.get("id") or "").strip())
    if zinfo:
        entry["zone_name"] = zinfo.get("zone_name") or ""
        entry["location_area_id"] = zinfo.get("location_area_id") or ""
        entry["zone_rule"] = zinfo.get("rule") or "ppe"
        entry["zone_rules"] = zinfo.get("rules") or normalize_camera_rules(None, entry["zone_rule"])
        entry["zone_bounds"] = zinfo.get("bounds")
        entry["detection_areas"] = zinfo.get("detection_areas") or []
        entry["zones_saved"] = bool(zinfo.get("zones_saved"))
        if zinfo.get("location_name"):
            entry["location_name"] = zinfo["location_name"]
        if zinfo.get("location_id"):
            entry["location_id"] = zinfo["location_id"]
    else:
        entry.setdefault("zone_name", "")
        entry.setdefault("location_area_id", "")
    if entry.get("email_alerts") is None:
        entry["email_alerts"] = True
    if not (entry.get("location_id") or "").strip() and (entry.get("location_name") or "").strip():
        try:
            from services import location_policies as loc_policies
            loc = loc_policies.find_location_by_name(entry.get("location_name"))
            if loc:
                entry["location_id"] = (loc.get("id") or "").strip()
        except ImportError:
            pass
    return entry


def _migrate_legacy_areas(data):
    legacy_areas = data.get("areas") or []
    active_by_cam = {}
    for cam in data.get("cameras", []):
        cid = (cam.get("id") or "").strip()
        aid = (cam.get("active_area_id") or "").strip()
        if cid and aid:
            active_by_cam[cid] = aid
        if "active_area_id" in cam:
            cam.pop("active_area_id", None)

    changed = bool(legacy_areas) or any("active_area_id" in c for c in data.get("cameras", []))

    if not legacy_areas:
        if "areas" in data:
            data.pop("areas", None)
            changed = True
        return changed

    zone_map = {}
    for zc in data.get("zone_configs", []):
        lid = (zc.get("location_area_id") or "").strip()
        if not lid:
            continue
        entry = zone_map.setdefault(lid, {"location_area_id": lid, "rule": "ppe", "cameras": {}})
        entry["rule"] = (zc.get("rule") or entry["rule"] or "ppe").strip()
        for assign in zc.get("cameras") or []:
            cid = (assign.get("camera_id") or "").strip()
            if cid:
                entry["cameras"][cid] = {
                    "bounds": normalize_bounds(assign.get("bounds")),
                    "rule": (assign.get("rule") or entry["rule"] or "ppe").strip(),
                }

    for area in legacy_areas:
        cid = (area.get("camera_id") or "").strip()
        if not cid:
            continue
        area_id = (area.get("id") or "").strip()
        if active_by_cam.get(cid) and active_by_cam[cid] != area_id:
            continue
        lid = (area.get("location_area_id") or "").strip()
        if not lid:
            lid = f"legacy_{area_id}" if area_id else f"legacy_{cid}_{(area.get('name') or 'zone').strip()}"
        entry = zone_map.setdefault(lid, {"location_area_id": lid, "rule": "ppe", "cameras": {}})
        entry["rule"] = (area.get("rule") or entry["rule"] or "ppe").strip()
        entry["cameras"][cid] = {
            "bounds": normalize_bounds(area.get("bounds")),
            "rule": (area.get("rule") or entry["rule"] or "ppe").strip(),
        }

    data["zone_configs"] = [
        {
            "location_area_id": z["location_area_id"],
            "rule": z["rule"],
            "cameras": [
                {
                    "camera_id": cid,
                    "bounds": info["bounds"],
                    "rule": info.get("rule") or z["rule"],
                }
                for cid, info in z["cameras"].items()
            ],
        }
        for z in zone_map.values()
    ]
    data.pop("areas", None)
    return True


def _migrate_detection_areas(data):
    """Ensure each camera assignment has detection_areas (migrate from bounds)."""
    changed = False
    for zc in data.get("zone_configs", []):
        cameras = []
        for assign in zc.get("cameras") or []:
            raw_areas = assign.get("detection_areas")
            zones_saved = infer_zones_saved(assign)
            if zones_saved:
                areas = stored_detection_areas(assign)
                bounds = union_bounds_normalized(areas) if areas else normalize_bounds(assign.get("bounds"))
            else:
                norm = assignment_from_storage(assign)
                areas = norm["detection_areas"]
                bounds = norm["bounds"]
                if raw_areas is None and areas:
                    changed = True
            rules = normalize_camera_rules(assign.get("rules"), assign.get("rule"))
            new_assign = {
                "camera_id": (assign.get("camera_id") or "").strip(),
                "rule": rules[0],
                "rules": rules,
                "bounds": bounds,
                "detection_areas": areas,
            }
            if assign.get("rules") != rules:
                changed = True
            if zones_saved:
                new_assign["zones_saved"] = True
            if bounds != normalize_bounds(assign.get("bounds")):
                changed = True
            if raw_areas is None and areas and not zones_saved:
                changed = True
            cameras.append(new_assign)
        zc["cameras"] = cameras
    return changed


def _detection_area_dict(zone_config, assignment, for_ui=False):
    norm = assignment_from_storage(assignment)
    lid = (zone_config.get("location_area_id") or "").strip()
    rule = norm.get("rule") or (zone_config.get("rule") or "ppe").strip()
    rules = normalize_camera_rules(assignment.get("rules"), rule)
    zones_saved = infer_zones_saved(assignment)
    if for_ui:
        areas = stored_detection_areas(assignment)
    else:
        areas = runtime_detection_areas(assignment)
    return {
        "id": lid,
        "location_area_id": lid,
        "name": _zone_name(lid) or "Zone",
        "rule": rule,
        "rules": rules,
        "bounds": norm.get("bounds"),
        "detection_areas": areas,
        "zones_saved": zones_saved,
        "camera_id": norm.get("camera_id"),
    }


def _detection_areas_from_data(data, camera_id, for_ui=False):
    cid = (camera_id or "").strip()
    if not cid:
        return []
    results = []
    for zc in data.get("zone_configs", []):
        for assign in zc.get("cameras") or []:
            if (assign.get("camera_id") or "").strip() == cid:
                results.append(_detection_area_dict(zc, assign, for_ui=for_ui))
    return results


def sync_demo_cameras_from_config():
    """
    Seed cameras from config.py DEMO_CAMERAS only when Camera Setup is empty.
    Does not re-add cameras you deleted in the UI (Camera Setup is authoritative).
    """
    try:
        from config.settings import DEMO_CAMERAS
    except ImportError:
        return

    if not DEMO_CAMERAS:
        return

    data = _load()
    if data.get("cameras"):
        return

    for cam in DEMO_CAMERAS:
        loc = (cam.get("location_name") or "").strip()
        name = (cam.get("name") or "Camera").strip()
        src = cam.get("source", "")
        if not loc:
            continue
        save_camera(None, name=name, source=src, location_name=loc)


def get_cameras():
    data = _load_normalized()
    zone_lookup = _build_camera_zone_lookup(data)
    return [
        _enrich_camera(cam, include_has_video_source=True, zone_lookup=zone_lookup)
        for cam in data.get("cameras", [])
    ]


def get_camera(camera_id):
    cid = (camera_id or "").strip()
    if not cid:
        return None
    data = _load_normalized()
    zone_lookup = _build_camera_zone_lookup(data)
    for cam in data.get("cameras", []):
        if (cam.get("id") or "").strip() == cid:
            return _enrich_camera(cam, zone_lookup=zone_lookup)
    return None

def save_camera(camera_id=None, name="", source=0, location_name="", email_alerts=None):
    """
    Create or update camera. source can be int (index) or string (URL/RTSP).
    Returns (camera_id, violations_reset).
    """
    loc_name = (location_name or "").strip()
    if loc_name:
        try:
            from services import location_policies as loc_policies
            if not loc_policies.find_location_by_name(loc_name):
                raise ValueError(
                    f"Location '{loc_name}' is not defined. Add it in Location Setup first."
                )
        except ImportError:
            pass

    data = _load()
    cameras = list(data.get("cameras", []))
    new_source = source if isinstance(source, (int, float)) else str(source)
    if camera_id:
        for i, c in enumerate(cameras):
            if (c.get("id") or "") == camera_id:
                old_source = c.get("source")
                violations_since = (c.get("violations_since") or "").strip()
                source_changed = _source_identity(old_source) != _source_identity(new_source)
                if source_changed:
                    violations_since = _now_violations_cutoff()
                email_flag = c.get("email_alerts", True) if email_alerts is None else bool(email_alerts)
                cameras[i] = {
                    "id": camera_id,
                    "name": (name or "").strip() or c.get("name", ""),
                    "source": new_source,
                    "location_name": (location_name or "").strip() or c.get("location_name", ""),
                    "violations_since": violations_since,
                    "detail_violations_since": (
                        _now_violations_cutoff() if source_changed
                        else (c.get("detail_violations_since") or "").strip()
                    ),
                    "hidden_violation_images": list(c.get("hidden_violation_images") or []),
                    "email_alerts": email_flag,
                }
                data["cameras"] = cameras
                _save(data)
                return camera_id, source_changed
    new_id = "cam_" + uuid.uuid4().hex[:8]
    cameras.append({
        "id": new_id,
        "name": (name or "").strip() or "Camera",
        "source": new_source,
        "location_name": (location_name or "").strip() or "",
        "violations_since": _now_violations_cutoff(),
        "detail_violations_since": "",
        "hidden_violation_images": [],
        "email_alerts": True if email_alerts is None else bool(email_alerts),
    })
    data["cameras"] = cameras
    _save(data)
    return new_id, True

def _camera_index(cameras, camera_id):
    cid = (camera_id or "").strip()
    if not cid:
        return -1
    for i, c in enumerate(cameras):
        if (c.get("id") or "").strip() == cid:
            return i
    return -1


def reset_violations_history(camera_id):
    """
    Clear camera detail only: hide existing snapshots/clips from that view.
    Does not delete rows from the violations database or dashboard table.
    """
    data = _load()
    cameras = list(data.get("cameras", []))
    i = _camera_index(cameras, camera_id)
    if i < 0:
        return None
    loc = (cameras[i].get("location_name") or "").strip()
    return detail_prefs.clear_camera_detail(camera_id, loc)


def reset_all_cameras_detail():
    """Clear camera detail view for every registered camera."""
    return detail_prefs.clear_all_camera_details(_load().get("cameras", []))


def hide_violation_snapshot(camera_id, image_basename):
    """Hide one snapshot/clip pair from camera detail only (not deleted from DB)."""
    return detail_prefs.hide_snapshot(camera_id, image_basename)


def get_camera_detail_violations(camera_id, violations=None):
    """Violations for camera detail page only (hidden snapshots excluded)."""
    from services import violations_log as vlog

    cid = (camera_id or "").strip()
    if not cid:
        return []
    data = _load_normalized()
    cam_raw = next(
        (c for c in data.get("cameras", []) if (c.get("id") or "").strip() == cid),
        None,
    )
    if not cam_raw:
        return []
    cam = _enrich_camera(cam_raw)
    cam_id = (cam.get("id") or "").strip()
    loc = (cam.get("location_name") or "").strip()

    # Count cameras sharing this location to avoid cross-camera mixing on legacy rows.
    same_location_cams = [
        c for c in data.get("cameras", [])
        if (c.get("location_name") or "").strip() == loc
    ]
    location_is_unique = len(same_location_cams) <= 1

    if violations is None:
        # Camera-scoped SQL — do not load the full violations table.
        rows = vlog.get_violations_for_camera_detail(
            cam_id,
            location_name=loc,
            include_legacy_location=location_is_unique,
        )
    else:
        rows = []
        for v in violations:
            v_cam_id = (v.get("camera_id") or "").strip()
            if v_cam_id and cam_id:
                if v_cam_id == cam_id:
                    rows.append(v)
                continue
            # Legacy rows without camera_id: fallback by location only when location is unique.
            if not location_is_unique:
                continue
            if (v.get("location") or "").strip() == loc:
                rows.append(v)

    cam_since = (cam.get("violations_since") or "").strip()
    if cam_since:
        rows = [v for v in rows if detail_prefs._violation_on_or_after(v.get("datetime"), cam_since)]
    return detail_prefs.filter_violations_for_detail(camera_id, rows)


def delete_camera(camera_id):
    cid = (camera_id or "").strip()
    data = _load()
    data["cameras"] = [c for c in data.get("cameras", []) if (c.get("id") or "") != cid]
    _remove_camera_from_all_zones(data, cid)
    _save(data)
    detail_prefs.remove_camera_prefs(cid)


def get_detection_areas(camera_id, for_ui=False):
    """Zones watching this camera. for_ui=True returns only user-saved polygons."""
    cid = (camera_id or "").strip()
    areas = _detection_areas_from_data(_load(), cid, for_ui=for_ui)
    if for_ui:
        count = len(areas[0].get("detection_areas") or []) if areas else 0
        log.info("Camera loaded: %s", cid)
        log.info("Saved zones found: %s", count)
        if count:
            log.info("Rendering saved zones")
        log.info("Default zone created: %s", count == 0)
    return areas


def get_detection_areas_for_ui(camera_id):
    return get_detection_areas(camera_id, for_ui=True)


def _remove_camera_from_all_zones(data, camera_id):
    cid = (camera_id or "").strip()
    if not cid:
        return
    for zc in data.get("zone_configs", []):
        zc["cameras"] = [
            a for a in (zc.get("cameras") or [])
            if (a.get("camera_id") or "").strip() != cid
        ]


def _zone_config_template(zc):
    lid = (zc.get("location_area_id") or "").strip()
    return {
        "location_area_id": lid,
        "name": _zone_name(lid) or lid,
        "rule": (zc.get("rule") or "ppe").strip(),
        "cameras": [
            {
                "camera_id": (a.get("camera_id") or "").strip(),
                "bounds": normalize_bounds(a.get("bounds")),
                "rule": (a.get("rule") or zc.get("rule") or "ppe").strip(),
                "detection_areas": stored_detection_areas(a) if infer_zones_saved(a) else [],
                "zones_saved": infer_zones_saved(a),
            }
            for a in (zc.get("cameras") or [])
            if (a.get("camera_id") or "").strip()
        ],
    }


def update_camera_zone_assignment(
    camera_id,
    location_area_id,
    rule="ppe",
    bounds=None,
    detection_areas=None,
    rules=None,
):
    """Assign camera to exactly one zone with per-camera rule and detection polygons."""
    cid = (camera_id or "").strip()
    lid = (location_area_id or "").strip()
    if not cid or not lid:
        raise ValueError("camera_id and location_area_id are required")
    with _lock:
        data = _read_policies_unlocked()
        _migrate_legacy_areas(data)
        _migrate_detection_areas(data)
        updated, _assignment = _apply_zone_assignment_to_data(
            data, cid, lid, rule=rule, bounds=bounds, detection_areas=detection_areas, rules=rules
        )
        _persist(data)
    return _zone_config_template(updated)


def save_camera_configuration(
    camera_id,
    location_area_id,
    rule="ppe",
    detection_areas=None,
    bounds=None,
    source=None,
    email_alerts=None,
    rules=None,
):
    """Save camera source/prefs and zone polygons in one atomic write."""
    cid = (camera_id or "").strip()
    lid = (location_area_id or "").strip()
    if not cid or not lid:
        raise ValueError("camera_id and location_area_id are required")
    with _lock:
        data = _read_policies_unlocked()
        _migrate_legacy_areas(data)
        _migrate_detection_areas(data)
        updated, assignment = _apply_zone_assignment_to_data(
            data, cid, lid, rule=rule, bounds=bounds, detection_areas=detection_areas, rules=rules
        )
        cameras = list(data.get("cameras", []))
        idx = _camera_index(cameras, cid)
        if idx < 0:
            raise ValueError(f"Camera not found: {cid}")
        cam = dict(cameras[idx])
        if source is not None:
            new_source = source if isinstance(source, (int, float)) else str(source)
            old_source = cam.get("source")
            source_changed = _source_identity(old_source) != _source_identity(new_source)
            cam["source"] = new_source
            if source_changed:
                cam["violations_since"] = _now_violations_cutoff()
                cam["detail_violations_since"] = _now_violations_cutoff()
        if email_alerts is not None:
            cam["email_alerts"] = bool(email_alerts)
        cameras[idx] = cam
        data["cameras"] = cameras
        _persist(data)
    return {
        "camera": _enrich_camera(cam),
        "assignment": assignment,
        "zone": _zone_config_template(updated),
    }


def get_hierarchy_tree():
    try:
        from services import location_policies as loc_policies
    except ImportError:
        return []

    data = _load_normalized()
    zone_lookup = _build_camera_zone_lookup(data)
    cameras = [
        _enrich_camera(cam, include_has_video_source=True, zone_lookup=zone_lookup)
        for cam in data.get("cameras", [])
    ]
    cam_by_id = {(c.get("id") or "").strip(): c for c in cameras}
    assigned_ids = set(zone_lookup.keys())
    tree = []

    for loc in loc_policies.get_locations():
        loc_id = (loc.get("id") or "").strip()
        loc_name = (loc.get("name") or "").strip()
        loc_norm = loc_name.casefold()
        loc_entry = {"id": loc_id, "name": loc_name, "zones": []}

        for area in loc_policies.get_location_areas(loc_id):
            aid = (area.get("id") or "").strip()
            zc = next(
                (z for z in data.get("zone_configs", [])
                 if (z.get("location_area_id") or "").strip() == aid),
                None,
            )
            zone_cams = []
            for assign in (zc.get("cameras") or []) if zc else []:
                cid = (assign.get("camera_id") or "").strip()
                if cid in cam_by_id:
                    zone_cams.append(cam_by_id[cid])
            loc_entry["zones"].append({
                "id": aid,
                "name": (area.get("name") or "").strip() or aid,
                "rule": (zc.get("rule") or "ppe").strip() if zc else "ppe",
                "cameras": zone_cams,
            })

        unassigned = [
            c for c in cameras
            if (c.get("id") or "").strip() not in assigned_ids
            and (c.get("location_name") or "").strip().casefold() == loc_norm
        ]
        if unassigned:
            loc_entry["zones"].append({
                "id": "",
                "name": "Unassigned",
                "rule": "",
                "cameras": unassigned,
            })
        tree.append(loc_entry)
    return tree


def get_areas(camera_id):
    return get_detection_areas(camera_id)


def get_areas_for_location(location_name):
    loc = (location_name or "").strip().casefold()
    if not loc:
        return []
    data = _load()
    results = []
    for zc in data.get("zone_configs", []):
        for assign in zc.get("cameras") or []:
            cid = (assign.get("camera_id") or "").strip()
            cam = next((c for c in data.get("cameras", []) if (c.get("id") or "").strip() == cid), None)
            if cam and (cam.get("location_name") or "").strip().casefold() == loc:
                results.append(_detection_area_dict(zc, assign))
    return results

