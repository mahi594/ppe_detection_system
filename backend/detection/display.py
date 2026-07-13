"""OpenCV GUI helpers and frame resize for on-screen preview."""
import ctypes
import os

import cv2
import numpy as np


def check_opencv_gui():
    """Check if OpenCV GUI (cv2.imshow) is available"""
    try:
        # Try to create a test window
        test_img = cv2.imread("test.jpg") if os.path.exists("test.jpg") else None
        if test_img is None:
            test_img = np.zeros((100, 100, 3), dtype=np.uint8)
        cv2.namedWindow("test", cv2.WINDOW_NORMAL)
        cv2.imshow("test", test_img)
        cv2.waitKey(1)
        cv2.destroyWindow("test")
        return True
    except cv2.error:
        return False

def _get_screen_size():
    """Return primary screen size as (width, height), or None when unavailable."""
    try:
        user32 = ctypes.windll.user32
        return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
    except Exception:
        return None

def _resize_for_display(frame, max_w, max_h):
    """Resize frame to fit inside max_w x max_h while preserving aspect ratio."""
    h, w = frame.shape[:2]
    if w <= 0 or h <= 0:
        return frame
    scale = min(max_w / float(w), max_h / float(h), 1.0)
    if scale >= 1.0:
        return frame
    new_w = max(1, int(w * scale))
    new_h = max(1, int(h * scale))
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)

def save_frame(frame, frame_count, output_dir="output_frames"):
    """Save frame to file as fallback when GUI is not available"""
    os.makedirs(output_dir, exist_ok=True)
    filename = os.path.join(output_dir, f"frame_{frame_count:06d}.jpg")
    cv2.imwrite(filename, frame)
    return filename

