"""
User store for login and role-based access.

Roles: system_admin, location_manager, zone_supervisor, camera_operator
Scope: system | location | zone | camera (see user_scope.py)
"""
import hashlib
import json
import os
import uuid
from threading import Lock

from paths import DATA_DIR
from services.user_scope import (
    ROLE_CAMERA_OPERATOR,
    ROLE_LOCATION_MANAGER,
    ROLE_SYSTEM_ADMIN,
    ROLE_ZONE_SUPERVISOR,
    infer_scope_from_user,
    merge_user_accesses,
    normalize_role,
    resolve_user_access,
)

USERS_JSON = os.path.join(DATA_DIR, "users.json")
_lock = Lock()


def _hash_password(password):
    return hashlib.sha256((password or "").encode("utf-8")).hexdigest()


def _default_users():
    """Seed a single system admin on first install."""
    return {
        "users": [
            {
                "id": "usr_system_admin",
                "email": "admin@company.com",
                "name": "System Admin",
                "username": "admin",
                "password_hash": _hash_password("admin"),
                "role": ROLE_SYSTEM_ADMIN,
                "scope_type": "system",
                "scope_ids": [],
                "active": True,
            },
        ]
    }


def _migrate_user_record(u):
    changed = False
    u = dict(u)
    if not u.get("id"):
        u["id"] = "usr_" + uuid.uuid4().hex[:8]
        changed = True
    role = normalize_role(u.get("role"))
    if u.get("role") != role:
        u["role"] = role
        changed = True
    scope_type, scope_ids = infer_scope_from_user(u)
    if u.get("scope_type") != scope_type:
        u["scope_type"] = scope_type
        changed = True
    if list(u.get("scope_ids") or []) != scope_ids and scope_ids:
        u["scope_ids"] = scope_ids
        changed = True
    if "active" not in u:
        u["active"] = True
        changed = True
    if not u.get("email") and u.get("username"):
        u["email"] = f"{u['username']}@local"
        changed = True
    if not u.get("name"):
        u["name"] = u.get("username") or u.get("email") or "User"
        changed = True
    if "locations" in u:
        u.pop("locations", None)
        changed = True
    return u, changed


def _read_data():
    with _lock:
        os.makedirs(os.path.dirname(USERS_JSON), exist_ok=True)
        if not os.path.exists(USERS_JSON):
            data = _default_users()
            with open(USERS_JSON, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            return data
        with open(USERS_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)
    data.setdefault("users", [])
    migrated = []
    file_changed = False
    for u in data.get("users", []):
        mu, ch = _migrate_user_record(u)
        migrated.append(mu)
        file_changed = file_changed or ch
    data["users"] = migrated
    if file_changed:
        _write_data(data)
    return data


def _write_data(data):
    with _lock:
        os.makedirs(os.path.dirname(USERS_JSON), exist_ok=True)
        with open(USERS_JSON, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


def _norm_username_key(username):
    return (username or "").strip().casefold()


def _norm_email_key(email):
    return (email or "").strip().casefold()


def _existing_username_for_email(users, email):
    """Username already used for this email (another role row)."""
    email_key = _norm_email_key(email)
    if not email_key:
        return ""
    for u in users or []:
        if _norm_email_key(u.get("email")) != email_key:
            continue
        username = (u.get("username") or "").strip()
        if username:
            return username
    return ""


def _username_belongs_to_other_email(users, username, email, exclude_user_id=None):
    """True when this username is registered to a different email address."""
    exclude = (exclude_user_id or "").strip()
    un_key = _norm_username_key(username)
    email_key = _norm_email_key(email)
    if not un_key:
        return False
    for u in users or []:
        if exclude and (u.get("id") or "").strip() == exclude:
            continue
        if _norm_username_key(u.get("username")) != un_key:
            continue
        if _norm_email_key(u.get("email")) != email_key:
            return True
    return False


def _resolve_username(username, email):
    return (username or "").strip() or (email or "").split("@")[0].strip()


def _public_user(u):
    scope_type, scope_ids = infer_scope_from_user(u)
    return {
        "id": u.get("id"),
        "email": u.get("email") or "",
        "name": u.get("name") or "",
        "username": u.get("username") or "",
        "role": normalize_role(u.get("role")),
        "scope_type": scope_type,
        "scope_ids": list(scope_ids),
        "active": bool(u.get("active", True)),
    }


def list_users():
    data = _read_data()
    return [_public_user(u) for u in data.get("users", [])]


def get_user_record(user_id):
    uid = (user_id or "").strip()
    if not uid:
        return None
    for u in _read_data().get("users", []):
        if (u.get("id") or "").strip() == uid:
            return _public_user(u)
    return None


def authenticate(login_id, password):
    """Login by email or username. Returns resolved access dict or None."""
    key = (login_id or "").strip().casefold()
    if not key:
        return None
    pwd_hash = _hash_password(password)
    data = _read_data()
    matches = []
    for u in data.get("users", []):
        if not u.get("active", True):
            continue
        email = (u.get("email") or "").strip().casefold()
        username = (u.get("username") or "").strip().casefold()
        if key not in (email, username):
            continue
        if u.get("password_hash") != pwd_hash:
            continue
        matches.append(u)
    if not matches:
        return None
    accesses = [resolve_user_access(u) for u in matches]
    return merge_user_accesses(accesses)


def get_user(login_id, password):
    """Backward-compatible alias for authenticate()."""
    return authenticate(login_id, password)


def create_user(
    email,
    password,
    name="",
    role=ROLE_CAMERA_OPERATOR,
    scope_type="camera",
    scope_ids=None,
    username="",
):
    email = (email or "").strip()
    if not email:
        raise ValueError("Email is required")
    role = normalize_role(role)
    scope_type = (scope_type or "camera").strip().lower()
    scope_ids = [str(x).strip() for x in (scope_ids or []) if str(x).strip()]
    if role == ROLE_SYSTEM_ADMIN:
        scope_type = "system"
        scope_ids = []
    data = _read_data()
    users = data.get("users", [])
    existing_un = _existing_username_for_email(users, email)
    if existing_un and not (username or "").strip():
        final_username = existing_un
    else:
        final_username = _resolve_username(username, email)
    if not final_username:
        raise ValueError("Username is required")
    if _username_belongs_to_other_email(users, final_username, email):
        raise ValueError(
            "Username already taken by another email. Please choose a different username."
        )
    entry = {
        "id": "usr_" + uuid.uuid4().hex[:8],
        "email": email,
        "name": (name or "").strip() or email.split("@")[0],
        "username": final_username,
        "password_hash": _hash_password(password),
        "role": role,
        "scope_type": scope_type,
        "scope_ids": scope_ids,
        "active": True,
    }
    data.setdefault("users", []).append(entry)
    _write_data(data)
    return _public_user(entry)


def update_user(user_id, fields):
    uid = (user_id or "").strip()
    if not uid:
        raise ValueError("User id is required")
    data = _read_data()
    updated = None
    for i, u in enumerate(data.get("users", [])):
        if (u.get("id") or "").strip() != uid:
            continue
        entry = dict(u)
        if "email" in fields:
            entry["email"] = (fields.get("email") or "").strip()
        if "name" in fields:
            entry["name"] = (fields.get("name") or "").strip()
        if "username" in fields:
            entry["username"] = (fields.get("username") or "").strip()
        if "role" in fields:
            entry["role"] = normalize_role(fields.get("role"))
        if "scope_type" in fields:
            entry["scope_type"] = (fields.get("scope_type") or "").strip().lower()
        if "scope_ids" in fields:
            entry["scope_ids"] = [
                str(x).strip() for x in (fields.get("scope_ids") or []) if str(x).strip()
            ]
        if "active" in fields:
            entry["active"] = bool(fields.get("active"))
        if fields.get("password"):
            new_hash = _hash_password(fields.get("password"))
            entry["password_hash"] = new_hash
            email_key = (entry.get("email") or "").strip().casefold()
            if email_key:
                for j, other in enumerate(data.get("users", [])):
                    if (other.get("email") or "").strip().casefold() == email_key:
                        data["users"][j]["password_hash"] = new_hash
        if normalize_role(entry.get("role")) == ROLE_SYSTEM_ADMIN:
            entry["scope_type"] = "system"
            entry["scope_ids"] = []
        final_username = _resolve_username(entry.get("username"), entry.get("email"))
        if not final_username:
            raise ValueError("Username is required")
        if _username_belongs_to_other_email(
            data.get("users", []), final_username, entry.get("email"), exclude_user_id=uid
        ):
            raise ValueError(
                "Username already taken by another email. Please choose a different username."
            )
        entry["username"] = final_username
        email_key = _norm_email_key(entry.get("email"))
        if email_key:
            for j, other in enumerate(data.get("users", [])):
                if _norm_email_key(other.get("email")) == email_key:
                    data["users"][j]["username"] = final_username
        data["users"][i] = entry
        updated = _public_user(entry)
        break
    if updated is None:
        raise ValueError("User not found")
    _write_data(data)
    return updated


def delete_user(user_id):
    uid = (user_id or "").strip()
    data = _read_data()
    users = data.get("users", [])
    kept = [u for u in users if (u.get("id") or "").strip() != uid]
    if len(kept) == len(users):
        raise ValueError("User not found")
    data["users"] = kept
    _write_data(data)
    return True
