"""Shared zone bounds normalization for web config and detection."""


def normalize_bounds(bounds):
    """Clamp zone bounds to 0–1 and ensure x1<=x2, y1<=y2."""
    if not bounds or len(bounds) != 4:
        return [0.0, 0.0, 1.0, 1.0]
    b = [max(0.0, min(1.0, float(v))) for v in bounds[:4]]
    if b[2] < b[0]:
        b[0], b[2] = b[2], b[0]
    if b[3] < b[1]:
        b[1], b[3] = b[3], b[1]
    return b
