"""Shared helpers for serving video files from disk."""


def video_mime_for_path(filepath):
    """Map a video file extension to a MIME type."""
    lower = (filepath or "").lower()
    if lower.endswith(".mp4"):
        return "video/mp4"
    if lower.endswith(".webm"):
        return "video/webm"
    if lower.endswith(".mov"):
        return "video/quicktime"
    if lower.endswith(".mkv"):
        return "video/x-matroska"
    if lower.endswith(".avi"):
        return "video/x-msvideo"
    return None
