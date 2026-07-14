"""
User store for login and role-based access.

Roles: system_admin, location_manager, zone_supervisor, camera_operator
Scope: system | location | zone | camera (see user_scope.py)
"""
import hashlib
import json
import os
import re
import secrets
import string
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

STRONG_PASSWORD_HINT = (
    "Password must be at least 8 characters and include an uppercase letter, "
    "a lowercase letter, a number, and a special character (!@#$%^&* etc.)."
)
_SPECIAL_CHAR_RE = re.compile(r"[!@#$%^&*(),.?\":{}|<>_\-+=\[\]\\;/'`~]")


def _hash_password(password):
    return hashlib.sha256((password or "").encode("utf-8")).hexdigest()


def generate_temporary_password(length=16):
    lowers = string.ascii_lowercase
    uppers = string.ascii_uppercase
    digits = string.digits
    specials = "!@#$%^&*"
    parts = [
        secrets.choice(lowers),
        secrets.choice(uppers),
        secrets.choice(digits),
        secrets.choice(specials),
    ]
    pool = lowers + uppers + digits + specials
    parts.extend(secrets.choice(pool) for _ in range(max(length, 8) - 4))
    secrets.SystemRandom().shuffle(parts)
    return "".join(parts)


def validate_strong_password(password):
    """Raise ValueError when password does not meet site policy."""
    pwd = (password or "").strip()
    if len(pwd) < 8:
        raise ValueError(STRONG_PASSWORD_HINT)
    if not re.search(r"[A-Z]", pwd):
        raise ValueError(STRONG_PASSWORD_HINT)
    if not re.search(r"[a-z]", pwd):
        raise ValueError(STRONG_PASSWORD_HINT)
    if not re.search(r"\d", pwd):
        raise ValueError(STRONG_PASSWORD_HINT)
    if not _SPECIAL_CHAR_RE.search(pwd):
        raise ValueError(STRONG_PASSWORD_HINT)
    return pwd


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
                "must_reset_password": False,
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
    if "must_reset_password" not in u:
        u["must_reset_password"] = False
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
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        with _lock:
            return pg_stores.read_users()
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
    from db.connection import postgres_enabled
    from db import pg_stores

    if postgres_enabled():
        with _lock:
            pg_stores.write_users(data)
        return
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


def _resolve_username(username, email, role=None):
    explicit = (username or "").strip()
    if explicit:
        return explicit
    email = (email or "").strip()
    if not email:
        return ""
    if normalize_role(role) == ROLE_SYSTEM_ADMIN:
        return email.split("@")[0] or "admin"
    return email


def _sync_password_for_email(data, email_key, password_hash, *, must_reset_password=None):
    """Keep password (and optional reset flag) in sync for all rows sharing an email."""
    for i, u in enumerate(data.get("users") or []):
        if _norm_email_key(u.get("email")) == email_key:
            data["users"][i]["password_hash"] = password_hash
            if must_reset_password is not None:
                data["users"][i]["must_reset_password"] = bool(must_reset_password)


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
    access = merge_user_accesses(accesses)
    access["must_reset_password"] = any(u.get("must_reset_password") for u in matches)
    return access


def reload_access_from_db(session_user):
    """
    Re-resolve access from the current user store.
    Returns None when the account was deleted or deactivated (session should end).
    """
    if not session_user:
        return None
    email_key = _norm_email_key(session_user.get("email"))
    uid = (session_user.get("id") or "").strip()
    username_key = (session_user.get("username") or "").strip().casefold()
    data = _read_data()
    users = data.get("users", [])
    matches = []
    if email_key:
        matches = [
            u for u in users
            if u.get("active", True) and _norm_email_key(u.get("email")) == email_key
        ]
    if not matches and uid:
        matches = [
            u for u in users
            if u.get("active", True) and (u.get("id") or "").strip() == uid
        ]
    if not matches and username_key:
        matches = [
            u for u in users
            if u.get("active", True)
            and (u.get("username") or "").strip().casefold() == username_key
        ]
    if not matches:
        return None
    accesses = [resolve_user_access(u) for u in matches]
    access = merge_user_accesses(accesses)
    if not access:
        return None
    access["must_reset_password"] = any(u.get("must_reset_password") for u in matches)
    return access


def change_password(login_id, current_password, new_password, confirm_password):
    """Verify current password and set a new one for all rows with the same email."""
    current = (current_password or "").strip()
    new = (new_password or "").strip()
    confirm = (confirm_password or "").strip()
    if not current or not new:
        raise ValueError("Current and new password are required")
    if new != confirm:
        raise ValueError("New password and confirmation do not match")
    validate_strong_password(new)
    access = authenticate(login_id, current)
    if not access:
        raise ValueError("Current password is incorrect")
    email_key = _norm_email_key(access.get("email"))
    if not email_key:
        raise ValueError("Invalid account")
    data = _read_data()
    ph = _hash_password(new)
    _sync_password_for_email(data, email_key, ph, must_reset_password=False)
    _write_data(data)
    access = authenticate(login_id, new)
    return access


def create_user(
    email,
    password,
    name="",
    role=ROLE_CAMERA_OPERATOR,
    scope_type="camera",
    scope_ids=None,
    username="",
    send_welcome_email=True,
):
    email = (email or "").strip()
    if not email:
        raise ValueError("Email is required")
    plain_password = generate_temporary_password()
    must_reset = True
    role = normalize_role(role)
    scope_type = (scope_type or "camera").strip().lower()
    scope_ids = [str(x).strip() for x in (scope_ids or []) if str(x).strip()]
    if role == ROLE_SYSTEM_ADMIN:
        scope_type = "system"
        scope_ids = []
    data = _read_data()
    users = data.get("users", [])
    existing_un = _existing_username_for_email(users, email)
    final_username = existing_un or _resolve_username(username, email, role)
    if not final_username:
        raise ValueError("Could not derive login id from email")
    if _username_belongs_to_other_email(users, final_username, email):
        raise ValueError(
            "Username already taken by another email. Please choose a different username."
        )
    entry = {
        "id": "usr_" + uuid.uuid4().hex[:8],
        "email": email,
        "name": (name or "").strip() or email.split("@")[0],
        "username": final_username,
        "password_hash": _hash_password(plain_password),
        "role": role,
        "scope_type": scope_type,
        "scope_ids": scope_ids,
        "active": True,
        "must_reset_password": must_reset,
    }
    data.setdefault("users", []).append(entry)
    _write_data(data)
    public = _public_user(entry)
    welcome_email_sent = False
    welcome_email_error = ""
    if must_reset and send_welcome_email:
        from services import user_assignment_email

        access = resolve_user_access(entry)
        welcome_email_sent, welcome_email_error = user_assignment_email.send_user_assignment_email(
            access, plain_password
        )
    public["welcome_email_sent"] = welcome_email_sent
    public["welcome_email_error"] = welcome_email_error
    return public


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
            preserved_admin = (
                normalize_role(entry.get("role")) == ROLE_SYSTEM_ADMIN
                and (u.get("username") or "").strip().casefold() == "admin"
            )
            if not preserved_admin and "username" not in fields:
                entry["username"] = _resolve_username("", entry.get("email"), entry.get("role"))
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
            pwd = validate_strong_password(fields.get("password"))
            new_hash = _hash_password(pwd)
            entry["password_hash"] = new_hash
            entry["must_reset_password"] = False
            email_key = _norm_email_key(entry.get("email"))
            if email_key:
                _sync_password_for_email(
                    data, email_key, new_hash, must_reset_password=False
                )
        if normalize_role(entry.get("role")) == ROLE_SYSTEM_ADMIN:
            entry["scope_type"] = "system"
            entry["scope_ids"] = []
        final_username = _resolve_username(entry.get("username"), entry.get("email"), entry.get("role"))
        if not final_username:
            raise ValueError("Could not derive login id from email")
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
