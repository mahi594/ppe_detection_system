"""Same-person and same-vehicle deduplication across frames."""
import time

from config.settings import REPORTED_PERSON_IOU_THRESHOLD, VIOLATION_LOCK_DISTANCE_FRAC
from detection.geometry import _box_iou, _center_distance


def _match_distance_limit(frame_width, frame_height, threshold_frac, violation_saved=False):
    base = threshold_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    if violation_saved:
        lock = VIOLATION_LOCK_DISTANCE_FRAC * min(frame_width, frame_height) if (frame_width and frame_height) else base
        return max(base, lock)
    return base


def person_matches_saved_violation(
    person,
    reported_list,
    frame_width,
    frame_height,
    lock_frac=None,
):
    """True when this person already has a violation snapshot and is still considered on screen."""
    saved = [t for t in (reported_list or []) if t.get("violation_saved")]
    if not saved or person is None:
        return False
    # Match by position only — do not block every sole person in frame (blocks new people
    # in demo videos when the previous violator left but tracking was not cleared yet).
    frac = lock_frac if lock_frac is not None else VIOLATION_LOCK_DISTANCE_FRAC
    dist_limit = frac * min(frame_width, frame_height) if (frame_width and frame_height) else 200
    box = person["box"]
    for tracked in saved:
        tracked_box = tracked["box"]
        if _box_iou(box, tracked_box) >= REPORTED_PERSON_IOU_THRESHOLD:
            return True
        if _center_distance(box, tracked_box) <= dist_limit:
            return True
    return False

def refresh_reported_persons(
    person_detections,
    reported_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec=None,
):
    """Update positions for matching reported tracks. Tracks are cleared only when the zone is empty."""
    now = time.time()
    active = [dict(t) for t in reported_list]
    matched_indices = set()

    for person in person_detections or []:
        current_box = person["box"]
        best_idx = None
        best_score = -1.0
        for idx, tracked in enumerate(active):
            if idx in matched_indices:
                continue
            tracked_box = tracked["box"]
            iou = _box_iou(current_box, tracked_box)
            dist = _center_distance(current_box, tracked_box)
            dist_limit = _match_distance_limit(
                frame_width, frame_height, threshold_frac,
                violation_saved=bool(tracked.get("violation_saved")),
            )
            if iou >= REPORTED_PERSON_IOU_THRESHOLD or dist <= dist_limit:
                score = max(iou, 1.0 - min(1.0, dist / max(dist_limit, 1.0)))
                if score > best_score:
                    best_score = score
                    best_idx = idx
        if best_idx is not None:
            active[best_idx]["last_seen"] = now
            active[best_idx]["box"] = current_box
            active[best_idx]["confidence"] = person["confidence"]
            active[best_idx]["violation_saved"] = True
            matched_indices.add(best_idx)

    return active

def _person_matches_tracked(
    person_detection,
    tracked_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec=None,
    ignore_stale=True,
):
    """True when this person box matches someone already reported and still active."""
    if person_detection is None:
        return False
    now = time.time()
    current_box = person_detection["box"]
    for tracked in tracked_list:
        if (
            not ignore_stale
            and left_frame_sec
            and now - tracked.get("last_seen", 0) > left_frame_sec
        ):
            continue
        tracked_box = tracked["box"]
        iou = _box_iou(current_box, tracked_box)
        dist = _center_distance(current_box, tracked_box)
        dist_limit = _match_distance_limit(
            frame_width, frame_height, threshold_frac,
            violation_saved=bool(tracked.get("violation_saved")),
        )
        if iou >= REPORTED_PERSON_IOU_THRESHOLD or dist <= dist_limit:
            return True
    return False

def get_genuinely_unreported_persons(
    person_detections,
    reported_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec,
    new_person_distance_frac,
):
    """
    Persons not yet reported. Ignores box jitter: an unmatched box only counts as
    new when its center is far from every active reported track.
    """
    persons = list(person_detections or [])
    if not persons:
        return []
    now = time.time()
    active = list(reported_list)
    if not active:
        return persons

    new_dist_min = new_person_distance_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    genuinely = []
    for person in persons:
        if _person_matches_tracked(
            person, active, frame_width, frame_height, threshold_frac, left_frame_sec, ignore_stale=True
        ):
            continue
        min_dist = min(_center_distance(person["box"], t["box"]) for t in active)
        if min_dist >= new_dist_min:
            genuinely.append(person)
    return genuinely

def refresh_reported_and_check_same(person_detection, reported_list, frame_width, frame_height, threshold_frac, left_frame_sec):
    """Legacy helper: refresh one person and return whether they match a reported track."""
    if person_detection is None:
        pruned = refresh_reported_persons([], reported_list, frame_width, frame_height, threshold_frac, left_frame_sec)
        return pruned, False
    updated = refresh_reported_persons(
        [person_detection], reported_list, frame_width, frame_height, threshold_frac, left_frame_sec
    )
    same_person = _person_matches_tracked(
        person_detection, updated, frame_width, frame_height, threshold_frac, left_frame_sec, ignore_stale=False
    )
    return updated, same_person

def get_unreported_persons(
    person_detections,
    reported_list,
    frame_width,
    frame_height,
    threshold_frac,
    left_frame_sec=None,
    new_person_distance_frac=None,
):
    """Persons in frame who are not yet in the reported list (each person counted once)."""
    unreported = []
    near_reported_dist = None
    if frame_width and frame_height and threshold_frac is not None:
        near_reported_dist = threshold_frac * min(frame_width, frame_height)
    new_dist_min = None
    if new_person_distance_frac and frame_width and frame_height:
        new_dist_min = new_person_distance_frac * min(frame_width, frame_height)
    for person in person_detections or []:
        if person_matches_saved_violation(
            person,
            reported_list,
            frame_width,
            frame_height,
        ):
            continue
        if _person_matches_tracked(
            person,
            reported_list,
            frame_width,
            frame_height,
            threshold_frac,
            left_frame_sec,
            ignore_stale=True,
        ):
            continue
        if _person_near_reported_violation(
            person, reported_list, frame_width, frame_height, threshold_frac
        ):
            continue
        if reported_list and near_reported_dist:
            min_dist = min(_center_distance(person["box"], t["box"]) for t in reported_list)
            if min_dist < near_reported_dist:
                continue
        if reported_list and new_dist_min:
            min_dist = min(_center_distance(person["box"], t["box"]) for t in reported_list)
            if min_dist < new_dist_min:
                continue
        unreported.append(person)
    return unreported

def expand_persons_near_anchors(anchor_persons, all_persons, frame_width, frame_height, threshold_frac):
    """Include extra person boxes that sit on/near an anchor (duplicate YOLO detections)."""
    anchors = list(anchor_persons or [])
    if not anchors:
        return anchors
    dist_limit = threshold_frac * min(frame_width, frame_height) if (frame_width and frame_height) else 100
    marked = list(anchors)
    for person in all_persons or []:
        if person in marked:
            continue
        if any(
            _box_iou(person["box"], a["box"]) >= REPORTED_PERSON_IOU_THRESHOLD
            or _center_distance(person["box"], a["box"]) <= dist_limit
            for a in anchors
        ):
            marked.append(person)
    return marked

def register_reported_persons(
    person_detections,
    reported_list,
    frame_width=None,
    frame_height=None,
    threshold_frac=None,
    left_frame_sec=None,
):
    """Mark persons as reported after a snapshot is saved (merge nearby tracks)."""
    now = time.time()
    dist_limit = None
    if frame_width and frame_height and threshold_frac is not None:
        dist_limit = threshold_frac * min(frame_width, frame_height)

    for person in person_detections or []:
        merged = False
        if dist_limit and dist_limit > 0:
            best_idx = None
            best_dist = float("inf")
            for idx, tracked in enumerate(reported_list):
                if left_frame_sec and now - tracked["last_seen"] > left_frame_sec:
                    continue
                dist = _center_distance(person["box"], tracked["box"])
                if dist < best_dist:
                    best_dist = dist
                    best_idx = idx
            merge_limit = dist_limit
            if best_idx is not None and reported_list[best_idx].get("violation_saved"):
                merge_limit = max(
                    merge_limit,
                    _match_distance_limit(
                        frame_width, frame_height, threshold_frac, violation_saved=True
                    ),
                )
            if best_idx is not None and best_dist <= merge_limit:
                reported_list[best_idx]["last_seen"] = now
                reported_list[best_idx]["box"] = person["box"]
                reported_list[best_idx]["confidence"] = person["confidence"]
                reported_list[best_idx]["violation_saved"] = True
                merged = True
        if not merged:
            reported_list.append({
                "last_seen": now,
                "box": person["box"],
                "confidence": person["confidence"],
                "violation_saved": True,
            })
    return reported_list

def _person_near_reported_violation(person, reported_list, frame_width, frame_height, threshold_frac):
    """True when this box is near someone who already received a violation snapshot."""
    return person_matches_saved_violation(
        person, reported_list, frame_width, frame_height, lock_frac=threshold_frac
    )

def prune_stale_reported_persons(reported_list, left_frame_sec, now=None):
    """Remove tracks for people who have left the frame long enough to report again."""
    if not reported_list or not left_frame_sec:
        return list(reported_list or [])
    ts = now if now is not None else time.time()
    kept = [t for t in reported_list if (ts - t.get("last_seen", 0)) <= left_frame_sec]
    return kept


def clear_reported_persons_if_zone_empty(reported_list, zone_empty_since, clear_after_sec, loop_now):
    """Drop all reported persons only after no one has been in a monitored zone long enough."""
    if not reported_list or zone_empty_since is None:
        return reported_list
    if (loop_now - zone_empty_since) >= clear_after_sec:
        return []
    return reported_list

