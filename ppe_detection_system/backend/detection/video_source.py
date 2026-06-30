"""IP camera / MJPEG stream access when OpenCV fails."""
import cv2
import numpy as np
import requests

def test_stream_accessible(url):
    """Test if the stream URL is accessible via HTTP"""
    try:
        response = requests.get(url, stream=True, timeout=5)
        if response.status_code == 200:
            print(f"✓ Stream is accessible via HTTP (Status: {response.status_code})")
            return True
        else:
            print(f"✗ Stream returned status code: {response.status_code}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"✗ Cannot access stream via HTTP: {e}")
        return False

class MJPEGStreamReader:
    """
    Read MJPEG stream over HTTP when OpenCV VideoCapture fails (e.g. on Windows).
    Parses multipart/x-mixed-replace or raw JPEG stream and yields frames.
    """
    def __init__(self, url, timeout=10):
        self.url = url
        self.timeout = timeout
        self._response = None
        self._stream = None
        self._buffer = b""
        self._frame_size = None  # (width, height) from first frame
        self._open()

    def _open(self):
        self._response = requests.get(self.url, stream=True, timeout=self.timeout)
        self._response.raise_for_status()
        self._stream = self._response.iter_content(chunk_size=8192)
        self._buffer = b""
        # Parse boundary from Content-Type if present
        ct = self._response.headers.get("Content-Type", "")
        self._boundary = None
        if "boundary=" in ct:
            self._boundary = ct.split("boundary=")[-1].strip().strip('"').encode()

    def _find_jpeg_in_buffer(self):
        # JPEG starts with FFD8, ends with FFD9
        start = self._buffer.find(b"\xff\xd8")
        if start == -1:
            return None, None
        end = self._buffer.find(b"\xff\xd9", start)
        if end == -1:
            return None, start  # keep from start for next time
        end += 2
        jpeg_data = self._buffer[start:end]
        self._buffer = self._buffer[end:]
        return jpeg_data, None

    def read(self):
        """Return (ret, frame) like cv2.VideoCapture.read()"""
        while True:
            jpeg_data, keep_from = self._find_jpeg_in_buffer()
            if jpeg_data:
                arr = np.frombuffer(jpeg_data, dtype=np.uint8)
                frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if frame is not None:
                    self._frame_size = (frame.shape[1], frame.shape[0])
                    return True, frame
            if keep_from is not None:
                self._buffer = self._buffer[keep_from:]
            try:
                chunk = next(self._stream)
                if not chunk:
                    return False, None
                self._buffer += chunk
            except StopIteration:
                return False, None
            except Exception:
                return False, None

    def get(self, prop):
        """Emulate cv2.CAP_PROP_* for compatibility"""
        if self._frame_size is None:
            return 0
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            return float(self._frame_size[0])
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            return float(self._frame_size[1])
        if prop == cv2.CAP_PROP_FPS:
            return 30.0
        return 0

    def release(self):
        if self._response is not None:
            try:
                self._response.close()
            except Exception:
                pass
            self._response = None
        self._stream = None

def open_ip_camera(url):
    """Try OpenCV first, then fall back to HTTP MJPEG stream reader"""
    print(f"Attempting to connect to IP camera: {url}")
    print("Testing stream accessibility...")
    test_stream_accessible(url)

    # Try OpenCV backends first
    backends = [
        (cv2.CAP_FFMPEG, "FFMPEG"),
        (cv2.CAP_ANY, "ANY"),
        (cv2.CAP_DSHOW, "DSHOW"),
    ]
    print(f"\nTrying URL: {url}")
    for backend_id, backend_name in backends:
        try:
            print(f"  Trying backend: {backend_name}...", end=" ")
            cap = cv2.VideoCapture(url, backend_id)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            ret, frame = cap.read()
            if cap.isOpened() and ret and frame is not None:
                print("Success! Using OpenCV")
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                return cap
            cap.release()
            print("Failed (cannot read frame)")
        except Exception as e:
            print(f"Error: {e}")
            try:
                cap.release()
            except Exception:
                pass

    # OpenCV failed: use HTTP MJPEG stream reader
    print("\nUsing HTTP MJPEG stream reader (OpenCV cannot open this stream on this system)...")
    try:
        reader = MJPEGStreamReader(url)
        ret, frame = reader.read()
        if ret and frame is not None:
            print("Success! Connected via HTTP MJPEG stream.")
            return reader
        reader.release()
    except Exception as e:
        print(f"HTTP MJPEG reader failed: {e}")
    return None

