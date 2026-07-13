"""Record pre/post violation video clips (H.264 via ffmpeg)."""
import os
import queue

import cv2

from config.settings import CLIP_FPS, CLIP_POST_SEC

def _save_clip_h264_mp4(frames, clip_path, fps):
    """Encode frames to H.264 MP4 for browser playback. Returns basename or None."""
    import shutil
    import subprocess
    import tempfile

    if not frames:
        return None
    ffmpeg = _ffmpeg_executable()
    h, w = frames[0].shape[:2]
    w, h = w & ~1, h & ~1
    normed = []
    for f in frames:
        if f.shape[1] != w or f.shape[0] != h:
            f = cv2.resize(f, (w, h))
        normed.append(f)

    out_path = clip_path if clip_path.lower().endswith(".mp4") else os.path.splitext(clip_path)[0] + ".mp4"
    if ffmpeg:
        tmpdir = tempfile.mkdtemp(prefix="ppe_clip_")
        try:
            for i, f in enumerate(normed):
                cv2.imwrite(
                    os.path.join(tmpdir, f"frame_{i:06d}.jpg"),
                    f,
                    [cv2.IMWRITE_JPEG_QUALITY, 85],
                )
            result = subprocess.run(
                [
                    ffmpeg, "-y",
                    "-framerate", str(max(1, int(fps))),
                    "-i", os.path.join(tmpdir, "frame_%06d.jpg"),
                    "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    out_path,
                ],
                capture_output=True,
                timeout=600,
            )
            if result.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
                return os.path.basename(out_path)
            if result.stderr:
                print("Clip ffmpeg:", result.stderr.decode("utf-8", errors="replace")[-400:])
        except Exception as e:
            print("Clip ffmpeg error:", e)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    print("Clip: ffmpeg unavailable — saving with OpenCV (may not play in browser). pip install imageio-ffmpeg")
    return _save_clip_opencv_fallback(normed, out_path, fps, w, h)

def _save_clip_opencv_fallback(frames, clip_path, fps, width, height):
    """Last resort when ffmpeg is unavailable (may not play in all browsers)."""
    w, h = width & ~1, height & ~1
    if w <= 0 or h <= 0:
        w, h = width, height
    out = None
    saved_path = clip_path
    for ext, fourcc in [(".mp4", "mp4v"), (".avi", "XVID")]:
        path = clip_path if clip_path.endswith(ext) else (os.path.splitext(clip_path)[0] + ext)
        out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*fourcc), fps, (w, h))
        if out.isOpened():
            saved_path = path
            break
        out.release()
        out = None
    if out is None or not out.isOpened():
        print("Clip: could not open VideoWriter for", clip_path)
        return None
    for f in frames:
        if f.shape[1] != w or f.shape[0] != h:
            f = cv2.resize(f, (w, h))
        out.write(f)
    out.release()
    return os.path.basename(saved_path)

def _write_clip_thread(pre_frames, clip_path, post_queue, width, height, fps, post_sec, image_basename, clip_basename):
    """Background thread: write pre_frames then post_queue frames to clip_path, then update violation."""
    from services import violations_log as vlog
    try:
        frames = list(pre_frames)
        target_post = int(post_sec * fps)
        for _ in range(target_post):
            try:
                frame = post_queue.get(timeout=post_sec + 10)
                if frame is None:
                    break
                frames.append(frame)
            except queue.Empty:
                break
        if not frames:
            print("Clip: no frames to save for", image_basename)
            return
        final_basename = _save_clip_h264_mp4(frames, clip_path, fps)
        if not final_basename:
            return
        vlog.update_violation_clip(image_basename, final_basename)
        print(f"Clip saved: {final_basename}")
    except Exception as e:
        import traceback
        print("Clip recording error:", e)
        traceback.print_exc()

def _ffmpeg_executable():
    """Return ffmpeg path (bundled via imageio-ffmpeg, or on PATH)."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass
    import shutil
    return shutil.which("ffmpeg")

