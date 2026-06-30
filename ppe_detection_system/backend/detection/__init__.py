"""Real-time PPE detection pipeline (YOLO, zones, tracking, snapshots)."""

# File	         One-line summary
# runner.py  -> Main loop: read frames, detect, save violations
# model_loader.py -> Fix YOLO/PyTorch loading
# video_source.py ->Open IP/RTSP/MJPEG streams
# zone_crop.py -> Crop to ROI before detection  
# detections.py -> Parse YOLO boxes (person, vehicle, PPE)
# geometry.py -> Box overlap, head/torso regions, zone checks
# zones.py -> Apply Camera Setup rules per zone
# ppe_rules.py -> Helmet/vest/mask/glasses violation logic  
# tracking.py -> Same-person / same-vehicle deduplication
# scene.py -> Detect scene cuts in long videos
# snapshots.py -> Save violation JPG + DB row
# clips.py -> Record before/after video clips
# display.py -> Optional OpenCV preview window
# constants.py -> Label maps and violation text