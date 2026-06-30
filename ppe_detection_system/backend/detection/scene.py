"""Scene-break detection for stitched multi-clip videos."""
import cv2

def _scene_histogram_similarity(sig_a, sig_b):
    return float(cv2.compareHist(sig_a, sig_b, cv2.HISTCMP_CORREL))

def _clear_confirmation_histories(
    helmet_history,
    vest_history,
    mask_history,
    glasses_history,
    person_detected_history,
    vehicle_detected_history,
):
    helmet_history.clear()
    vest_history.clear()
    mask_history.clear()
    glasses_history.clear()
    person_detected_history.clear()
    vehicle_detected_history.clear()

def _frame_scene_signature(frame, size=(64, 64)):
    """Compact color histogram for scene-change detection between stitched clips."""
    small = cv2.resize(frame, size)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
    cv2.normalize(hist, hist)
    return hist

