"""Single-process shared camera capture for browser live view + local detection."""
from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_hubs: dict[str, "SharedCameraHub"] = {}


def _hub_key(camera_id: str, source) -> str:
    from services.camera_policies import _source_identity

    return f"{(camera_id or '').strip()}:{_source_identity(source)}"


class SharedCameraHub:
    """One physical capture per camera; many HTTP/detection clients read latest frames."""

    def __init__(self, source, open_capture):
        self._source = source
        self._open_capture = open_capture
        self._cap = None
        self._latest = None
        self._running = False
        self._thread = None
        self._refcount = 0
        self._state_lock = threading.Lock()

    @property
    def refcount(self) -> int:
        return self._refcount

    def retain(self):
        with self._state_lock:
            self._refcount += 1
            if not self._running:
                self._start()

    def release(self):
        with self._state_lock:
            self._refcount = max(0, self._refcount - 1)
            if self._refcount == 0:
                self._stop()

    def _start(self):
        self._cap = self._open_capture(self._source)
        self._running = True
        self._thread = threading.Thread(
            target=self._loop,
            name="camera-stream-hub",
            daemon=True,
        )
        self._thread.start()

    def _loop(self):
        while self._running:
            cap = self._cap
            if cap is None:
                time.sleep(0.1)
                continue
            is_open = getattr(cap, "isOpened", None)
            if callable(is_open) and not is_open():
                time.sleep(0.1)
                continue
            ret, frame = cap.read()
            if ret and frame is not None and frame.size > 0 and float(frame.std()) >= 12.0:
                with self._state_lock:
                    self._latest = frame
            else:
                time.sleep(0.03)

    def _stop(self):
        self._running = False
        thread = self._thread
        if thread is not None:
            thread.join(timeout=2)
        self._thread = None
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        self._latest = None

    def read_latest(self):
        with self._state_lock:
            if self._latest is None:
                return False, None
            return True, self._latest.copy()


def get_hub(camera_id: str, source, open_capture) -> SharedCameraHub:
    key = _hub_key(camera_id, source)
    with _lock:
        hub = _hubs.get(key)
        if hub is None:
            hub = SharedCameraHub(source, open_capture)
            _hubs[key] = hub
        hub.retain()
        return hub


def release_hub(camera_id: str, source) -> None:
    key = _hub_key(camera_id, source)
    with _lock:
        hub = _hubs.get(key)
        if hub is None:
            return
        hub.release()
        if hub.refcount == 0:
            del _hubs[key]
