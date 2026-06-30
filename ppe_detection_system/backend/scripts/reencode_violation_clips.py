"""
Re-encode saved violation clips to H.264 MP4 so they play in the browser.

    python backend/scripts/reencode_violation_clips.py
"""
import glob
import os
import shutil
import subprocess
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
import backend._bootstrap  # noqa: F401

from services import violations_log as vlog


def _ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg")


def reencode(path, ffmpeg):
    base, _ = os.path.splitext(path)
    tmp = base + "_h264_tmp.mp4"
    result = subprocess.run(
        [
            ffmpeg, "-y", "-i", path,
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            tmp,
        ],
        capture_output=True,
        timeout=600,
    )
    if result.returncode != 0 or not os.path.isfile(tmp):
        return False
    os.replace(tmp, path)
    return True


def main():
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        print("Install imageio-ffmpeg: pip install imageio-ffmpeg")
        return 1
    clips = sorted(glob.glob(os.path.join(vlog.VIOLATIONS_DIR, "*_clip*.mp4")))
    if not clips:
        print("No clip files found.")
        return 0
    ok = 0
    for path in clips:
        name = os.path.basename(path)
        print(f"Re-encoding {name}...", end=" ", flush=True)
        if reencode(path, ffmpeg):
            print("OK")
            ok += 1
            image_stem = name.replace("_clip.mp4", ".jpg").replace("_h264", "")
            if not image_stem.endswith(".jpg"):
                continue
            row = vlog.get_violation_by_file(image_stem)
            if row and (row.get("clip") or "") != name:
                vlog.update_violation_clip(image_stem, name)
        else:
            print("FAILED")
    print(f"\nDone. {ok}/{len(clips)} clip(s) re-encoded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
