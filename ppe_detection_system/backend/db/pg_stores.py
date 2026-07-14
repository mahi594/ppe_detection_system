"""Postgres read/write for JSON-shaped config stores."""
from __future__ import annotations

import json

from psycopg.types.json import Jsonb

from db.connection import get_connection


def _jb(value):
    return Jsonb(value if value is not None else [])


def _camera_source_to_db(source):
    if source is None:
        return ""
    if isinstance(source, (int, float)):
        return str(int(source))
    return str(source)


def _camera_source_from_db(raw):
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    if s.isdigit():
        return int(s)
    return s


def _ensure_users_columns(conn):
    conn.execute(
        """
        ALTER TABLE users
        ADD COLUMN IF NOT EXISTS must_reset_password BOOLEAN NOT NULL DEFAULT FALSE
        """
    )


def read_users() -> dict:
    with get_connection() as conn:
        _ensure_users_columns(conn)
        rows = conn.execute(
            """
            SELECT id, email, username, name, password_hash, role,
                   scope_type, scope_ids, active, must_reset_password
            FROM users
            ORDER BY email, role
            """
        ).fetchall()
    users = []
    for row in rows:
        scope_ids = row["scope_ids"]
        if isinstance(scope_ids, str):
            scope_ids = json.loads(scope_ids)
        users.append(
            {
                "id": row["id"],
                "email": row["email"],
                "username": row["username"],
                "name": row["name"] or "",
                "password_hash": row["password_hash"],
                "role": row["role"],
                "scope_type": row["scope_type"] or "camera",
                "scope_ids": list(scope_ids or []),
                "active": bool(row["active"]),
                "must_reset_password": bool(row.get("must_reset_password")),
            }
        )
    return {"users": users}


def write_users(data: dict) -> None:
    users = list(data.get("users") or [])
    with get_connection() as conn:
        _ensure_users_columns(conn)
        existing = {
            row["id"]
            for row in conn.execute("SELECT id FROM users").fetchall()
        }
        keep = {(u.get("id") or "").strip() for u in users if (u.get("id") or "").strip()}
        for uid in existing - keep:
            conn.execute("DELETE FROM users WHERE id = %s", (uid,))
        for u in users:
            uid = (u.get("id") or "").strip()
            if not uid:
                continue
            conn.execute(
                """
                INSERT INTO users (
                    id, email, username, name, password_hash, role,
                    scope_type, scope_ids, active, must_reset_password, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (id) DO UPDATE SET
                    email = EXCLUDED.email,
                    username = EXCLUDED.username,
                    name = EXCLUDED.name,
                    password_hash = EXCLUDED.password_hash,
                    role = EXCLUDED.role,
                    scope_type = EXCLUDED.scope_type,
                    scope_ids = EXCLUDED.scope_ids,
                    active = EXCLUDED.active,
                    must_reset_password = EXCLUDED.must_reset_password,
                    updated_at = NOW()
                """,
                (
                    uid,
                    u.get("email") or "",
                    u.get("username") or "",
                    u.get("name") or "",
                    u.get("password_hash") or "",
                    u.get("role") or "",
                    u.get("scope_type") or "camera",
                    _jb(u.get("scope_ids") or []),
                    bool(u.get("active", True)),
                    bool(u.get("must_reset_password", False)),
                ),
            )


def read_locations() -> dict:
    with get_connection() as conn:
        locations = [
            {"id": row["id"], "name": row["name"]}
            for row in conn.execute(
                "SELECT id, name FROM locations ORDER BY LOWER(name)"
            ).fetchall()
        ]
        areas = [
            {
                "id": row["id"],
                "location_id": row["location_id"],
                "name": row["name"],
            }
            for row in conn.execute(
                "SELECT id, location_id, name FROM location_areas ORDER BY LOWER(name)"
            ).fetchall()
        ]
    return {"locations": locations, "location_areas": areas}


def write_locations(data: dict) -> None:
    locations = list(data.get("locations") or [])
    areas = list(data.get("location_areas") or [])
    keep_locs = {(loc.get("id") or "").strip() for loc in locations if (loc.get("id") or "").strip()}
    keep_areas = {(a.get("id") or "").strip() for a in areas if (a.get("id") or "").strip()}
    with get_connection() as conn:
        for loc in locations:
            lid = (loc.get("id") or "").strip()
            if not lid:
                continue
            conn.execute(
                """
                INSERT INTO locations (id, name, updated_at)
                VALUES (%s, %s, NOW())
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    updated_at = NOW()
                """,
                (lid, loc.get("name") or ""),
            )
        for area in areas:
            aid = (area.get("id") or "").strip()
            if not aid:
                continue
            conn.execute(
                """
                INSERT INTO location_areas (id, location_id, name, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (id) DO UPDATE SET
                    location_id = EXCLUDED.location_id,
                    name = EXCLUDED.name,
                    updated_at = NOW()
                """,
                (aid, area.get("location_id") or "", area.get("name") or ""),
            )
        if keep_areas:
            conn.execute(
                """
                DELETE FROM location_areas
                WHERE id <> ALL(%s)
                  AND id NOT IN (SELECT location_area_id FROM camera_zone_assignments)
                """,
                (list(keep_areas),),
            )
        if keep_locs:
            conn.execute(
                """
                DELETE FROM locations
                WHERE id <> ALL(%s)
                  AND id NOT IN (SELECT location_id FROM location_areas)
                """,
                (list(keep_locs),),
            )


def read_camera_policies() -> dict:
    with get_connection() as conn:
        cameras = []
        for row in conn.execute("SELECT * FROM cameras ORDER BY LOWER(name)").fetchall():
            hidden = row["hidden_violation_images"]
            if isinstance(hidden, str):
                hidden = json.loads(hidden)
            cameras.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "source": _camera_source_from_db(row["source"]),
                    "location_name": row["location_name"] or "",
                    "violations_since": row["violations_since"] or "",
                    "detail_violations_since": row["detail_violations_since"] or "",
                    "hidden_violation_images": list(hidden or []),
                    "email_alerts": bool(row["email_alerts"]),
                }
            )
        assignments = conn.execute(
            "SELECT * FROM camera_zone_assignments"
        ).fetchall()
    by_area: dict[str, dict] = {}
    for row in assignments:
        lid = row["location_area_id"]
        rules = row["rules"]
        bounds = row["bounds"]
        areas = row["detection_areas"]
        if isinstance(rules, str):
            rules = json.loads(rules)
        if isinstance(bounds, str):
            bounds = json.loads(bounds)
        if isinstance(areas, str):
            areas = json.loads(areas)
        if lid not in by_area:
            by_area[lid] = {
                "location_area_id": lid,
                "rule": row["rule"] or "ppe",
                "cameras": [],
            }
        entry = {
            "camera_id": row["camera_id"],
            "rule": row["rule"] or "ppe",
            "rules": list(rules or ["ppe"]),
            "bounds": list(bounds or [0, 0, 1, 1]),
            "detection_areas": list(areas or []),
        }
        if row["zones_saved"]:
            entry["zones_saved"] = True
        by_area[lid]["cameras"].append(entry)
    return {"cameras": cameras, "zone_configs": list(by_area.values())}


def write_camera_policies(data: dict) -> None:
    cameras = list(data.get("cameras") or [])
    zone_configs = list(data.get("zone_configs") or [])
    keep_cams = {
        (c.get("id") or "").strip() for c in cameras if (c.get("id") or "").strip()
    }
    assignment_rows = []
    for zc in zone_configs:
        lid = (zc.get("location_area_id") or "").strip()
        zone_rule = (zc.get("rule") or "ppe").strip()
        for assignment in zc.get("cameras") or []:
            cid = (assignment.get("camera_id") or "").strip()
            if cid and lid:
                assignment_rows.append((cid, lid, zone_rule, assignment))
    keep_assigned = {cid for cid, _, _, _ in assignment_rows}

    with get_connection() as conn:
        for cam in cameras:
            cid = (cam.get("id") or "").strip()
            if not cid:
                continue
            conn.execute(
                """
                INSERT INTO cameras (
                    id, name, source, location_name, violations_since,
                    detail_violations_since, hidden_violation_images, email_alerts, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    source = EXCLUDED.source,
                    location_name = EXCLUDED.location_name,
                    violations_since = EXCLUDED.violations_since,
                    detail_violations_since = EXCLUDED.detail_violations_since,
                    hidden_violation_images = EXCLUDED.hidden_violation_images,
                    email_alerts = EXCLUDED.email_alerts,
                    updated_at = NOW()
                """,
                (
                    cid,
                    cam.get("name") or "",
                    _camera_source_to_db(cam.get("source")),
                    cam.get("location_name") or "",
                    cam.get("violations_since") or "",
                    cam.get("detail_violations_since") or "",
                    _jb(cam.get("hidden_violation_images") or []),
                    bool(cam.get("email_alerts", True)),
                ),
            )
        for cid, lid, zone_rule, assignment in assignment_rows:
            rules = assignment.get("rules") or [assignment.get("rule") or zone_rule]
            bounds = assignment.get("bounds") or [0, 0, 1, 1]
            areas = assignment.get("detection_areas") or []
            conn.execute(
                """
                INSERT INTO camera_zone_assignments (
                    id, camera_id, location_area_id, rule, rules,
                    bounds, detection_areas, zones_saved, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (camera_id) DO UPDATE SET
                    location_area_id = EXCLUDED.location_area_id,
                    rule = EXCLUDED.rule,
                    rules = EXCLUDED.rules,
                    bounds = EXCLUDED.bounds,
                    detection_areas = EXCLUDED.detection_areas,
                    zones_saved = EXCLUDED.zones_saved,
                    updated_at = NOW()
                """,
                (
                    f"cza_{cid}",
                    cid,
                    lid,
                    (assignment.get("rule") or zone_rule or "ppe").strip(),
                    _jb(list(rules)),
                    _jb(list(bounds)),
                    _jb(list(areas)),
                    bool(assignment.get("zones_saved")),
                ),
            )
        if keep_assigned:
            conn.execute(
                "DELETE FROM camera_zone_assignments WHERE camera_id <> ALL(%s)",
                (list(keep_assigned),),
            )
        else:
            conn.execute("DELETE FROM camera_zone_assignments")
        if keep_cams:
            conn.execute(
                "DELETE FROM cameras WHERE id <> ALL(%s)",
                (list(keep_cams),),
            )
        else:
            conn.execute("DELETE FROM cameras")


def read_camera_detail_prefs() -> dict:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM camera_detail_prefs").fetchall()
    out = {}
    for row in rows:
        hidden = row["hidden_violation_images"]
        if isinstance(hidden, str):
            hidden = json.loads(hidden)
        out[row["camera_id"]] = {
            "detail_violations_since": row["detail_violations_since"] or "",
            "hidden_violation_images": list(hidden or []),
        }
    return out


def write_camera_detail_prefs(data: dict) -> None:
    with get_connection() as conn:
        existing = {
            row["camera_id"]
            for row in conn.execute("SELECT camera_id FROM camera_detail_prefs").fetchall()
        }
        keep = set(data.keys())
        for cid in existing - keep:
            conn.execute(
                "DELETE FROM camera_detail_prefs WHERE camera_id = %s", (cid,)
            )
        for cid, entry in data.items():
            if not cid:
                continue
            exists = conn.execute(
                "SELECT 1 FROM cameras WHERE id = %s", (cid,)
            ).fetchone()
            if not exists:
                continue
            hidden = entry.get("hidden_violation_images") or entry.get("hidden_images") or []
            conn.execute(
                """
                INSERT INTO camera_detail_prefs (
                    camera_id, detail_violations_since, hidden_violation_images, updated_at
                ) VALUES (%s, %s, %s, NOW())
                ON CONFLICT (camera_id) DO UPDATE SET
                    detail_violations_since = EXCLUDED.detail_violations_since,
                    hidden_violation_images = EXCLUDED.hidden_violation_images,
                    updated_at = NOW()
                """,
                (
                    cid,
                    (entry.get("detail_violations_since") or "").strip(),
                    _jb([str(h).strip() for h in hidden if str(h).strip()]),
                ),
            )


def read_saved_filters() -> dict:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, user_email, label, criteria FROM saved_filters ORDER BY created_at"
        ).fetchall()
    by_email: dict[str, list] = {}
    for row in rows:
        key = (row["user_email"] or "").strip().lower()
        criteria = row["criteria"]
        if isinstance(criteria, str):
            criteria = json.loads(criteria)
        by_email.setdefault(key, []).append(
            {
                "id": row["id"],
                "label": row["label"],
                "criteria": criteria or {},
            }
        )
    return {"by_email": by_email}


def write_saved_filters(data: dict) -> None:
    by_email = data.get("by_email") or {}
    with get_connection() as conn:
        conn.execute("DELETE FROM saved_filters")
        for email_key, items in by_email.items():
            for item in items or []:
                fid = (item.get("id") or "").strip()
                if not fid:
                    continue
                conn.execute(
                    """
                    INSERT INTO saved_filters (id, user_email, label, criteria)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        fid,
                        email_key,
                        item.get("label") or "",
                        _jb(item.get("criteria") or {}),
                    ),
                )


def read_alert_escalations() -> dict:
    with get_connection() as conn:
        esc_rows = conn.execute("SELECT * FROM alert_escalations").fetchall()
        token_rows = conn.execute("SELECT * FROM alert_ack_tokens").fetchall()
    escalations = {}
    for row in esc_rows:
        levels = row["levels"]
        if isinstance(levels, str):
            levels = json.loads(levels)
        escalations[row["id"]] = {
            "id": row["id"],
            "image_basename": row["image_basename"],
            "violation_id": row["violation_id"] or "",
            "camera_id": row["camera_id"] or "",
            "delay_sec": int(row["delay_sec"] or 0),
            "created_at": float(row["created_at"]),
            "status": row["status"] or "active",
            "levels": levels or {},
        }
    tokens = {}
    for row in token_rows:
        tokens[row["token"]] = {
            "esc_id": row["esc_id"],
            "level": int(row["level"]),
            "email": row["email"] or "",
            "created_at": float(row["created_at"]),
        }
    return {"escalations": escalations, "tokens": tokens}


def write_alert_escalations(data: dict) -> None:
    escalations = data.get("escalations") or {}
    tokens = data.get("tokens") or {}
    with get_connection() as conn:
        conn.execute("DELETE FROM alert_ack_tokens")
        conn.execute("DELETE FROM alert_escalations")
        for esc_id, rec in escalations.items():
            conn.execute(
                """
                INSERT INTO alert_escalations (
                    id, image_basename, violation_id, camera_id,
                    delay_sec, status, levels, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    esc_id,
                    rec.get("image_basename") or "",
                    (rec.get("violation_id") or "").strip() or None,
                    (rec.get("camera_id") or "").strip() or None,
                    int(rec.get("delay_sec") or 0),
                    rec.get("status") or "active",
                    _jb(rec.get("levels") or {}),
                    float(rec.get("created_at") or 0),
                ),
            )
        for token, meta in tokens.items():
            conn.execute(
                """
                INSERT INTO alert_ack_tokens (token, esc_id, level, email, created_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    token,
                    meta.get("esc_id") or "",
                    int(meta.get("level") or 0),
                    meta.get("email") or "",
                    float(meta.get("created_at") or 0),
                ),
            )
