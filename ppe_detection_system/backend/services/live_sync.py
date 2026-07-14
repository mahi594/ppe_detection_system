"""Shared config revision for multi-user live page updates."""
from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_revision = 1
_updated_at = time.time()


def get_revision() -> int:
    with _lock:
        return int(_revision)


def bump_revision(reason: str = "") -> int:
    """Increment after admin saves cameras / locations / users."""
    global _revision, _updated_at
    with _lock:
        _revision += 1
        _updated_at = time.time()
        rev = _revision
    if reason:
        print(f"Live sync revision -> {rev} ({reason})")
    return rev


def snapshot() -> dict:
    with _lock:
        return {
            "revision": int(_revision),
            "updated_at": float(_updated_at),
        }
