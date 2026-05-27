import json
import os
from typing import Dict, List, Tuple, Union, Optional

import cv2

from core.renderer import Renderer, RendererError
from core.tracker import Tracker
from core.virtual_camera import VirtualCamera

TimelineValue = Union[int, List[int]]


def get_cache_paths(input_video: str) -> Tuple[str, str]:
    base_name = os.path.splitext(os.path.basename(input_video))[0]
    os.makedirs("media/cache", exist_ok=True)
    tracking_cache = f"media/cache/{base_name}_tracking.json"
    timeline_cache = f"media/cache/{base_name}_timeline.json"
    return tracking_cache, timeline_cache


def run_tracker_and_cache(input_video: str, cache_path: str) -> Dict[str, list]:
    tracker = Tracker()
    results = tracker.track_video(input_video)
    tracking_data: Dict[str, list] = {}

    for frame_idx, result in enumerate(results):
        frame_data = []
        if result.boxes is not None and result.boxes.id is not None:
            boxes = result.boxes.xyxy.cpu().numpy().tolist()
            ids = result.boxes.id.cpu().numpy().tolist()
            for i, obj_id in enumerate(ids):
                frame_data.append({"id": int(obj_id), "box": boxes[i]})

        tracking_data[f"frame_{frame_idx}"] = frame_data

    with open(cache_path, "w") as f:
        json.dump(tracking_data, f)
    return tracking_data


def normalize_timeline(timeline: Dict[str, TimelineValue]) -> Dict[str, TimelineValue]:
    normalized: Dict[str, TimelineValue] = {}
    for key in sorted(timeline.keys(), key=lambda x: int(x)):
        value = timeline[key]
        if isinstance(value, list) and len(value) >= 2:
            normalized[str(int(key))] = [int(value[0]), int(value[1])]
        elif isinstance(value, int):
            normalized[str(int(key))] = int(value)
    if "0" not in normalized:
        normalized["0"] = 0
    return normalized


def load_or_create_timeline(
    timeline_cache: str, target: Optional[int] = None
) -> Dict[str, TimelineValue]:
    if os.path.exists(timeline_cache):
        with open(timeline_cache, "r") as f:
            data = json.load(f)
        return normalize_timeline(data)

    timeline = {"0": target if target is not None else 0}
    with open(timeline_cache, "w") as f:
        json.dump(timeline, f, indent=2)
    return timeline


def save_timeline(timeline_cache: str, timeline: Dict[str, TimelineValue]) -> Dict[str, TimelineValue]:
    normalized = normalize_timeline(timeline)
    with open(timeline_cache, "w") as f:
        json.dump(normalized, f, indent=2)
    return normalized


def get_current_target_from_timeline(
    timeline: Dict[str, TimelineValue], current_frame: int
) -> Optional[TimelineValue]:
    active: Optional[TimelineValue] = None
    for frame_str in sorted(timeline.keys(), key=int):
        if int(frame_str) <= current_frame:
            active = timeline[frame_str]
    return active


def ensure_tracking_data(input_video: str) -> Tuple[Dict[str, list], str, str]:
    tracking_cache, timeline_cache = get_cache_paths(input_video)
    if os.path.exists(tracking_cache):
        with open(tracking_cache, "r") as f:
            tracking_data = json.load(f)
    else:
        tracking_data = run_tracker_and_cache(input_video, tracking_cache)
    return tracking_data, tracking_cache, timeline_cache


def render_video(
    input_video: str,
    output_path: str,
    tracking_data: Dict[str, list],
    timeline: Dict[str, TimelineValue],
    fallback_target: Optional[int] = None,
    debug: bool = False,
) -> None:
    cap = cv2.VideoCapture(input_video)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if fps <= 0:
        raise RuntimeError("Failed to read video FPS. Is the input video valid?")

    target_aspect = 9 / 16
    video_aspect = frame_w / frame_h
    if video_aspect > target_aspect:
        crop_h = frame_h
        crop_w = int(crop_h * target_aspect)
    else:
        crop_w = frame_w
        crop_h = int(crop_w / target_aspect)
    crop_w, crop_h = crop_w - (crop_w % 2), crop_h - (crop_h % 2)

    v_cam = VirtualCamera(output_width=crop_w, output_height=crop_h, lerp_speed=0.12)
    renderer = Renderer(input_video, output_path, fps=fps, crop_w=crop_w, crop_h=crop_h)

    last_known_box = None
    frame_idx = 0
    timeline = normalize_timeline(timeline)

    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            frame_key = f"frame_{frame_idx}"
            target_box = None
            expected_target = get_current_target_from_timeline(timeline, frame_idx)
            if expected_target is None:
                expected_target = fallback_target

            if isinstance(expected_target, int):
                if expected_target != 0 and frame_key in tracking_data:
                    for person in tracking_data[frame_key]:
                        if person["id"] == expected_target:
                            target_box = person["box"]
                            break
            elif isinstance(expected_target, list) and len(expected_target) >= 2:
                cx, cy = expected_target
                target_box = [cx - 50, cy - 50, cx + 50, cy + 50]

            if target_box is not None:
                last_known_box = target_box

            if last_known_box is not None:
                x1, y1, x2, y2 = v_cam.update(last_known_box, frame_w, frame_h)
                cropped_frame = frame[y1:y2, x1:x2]
                if debug:
                    bx1, by1, bx2, by2 = map(int, last_known_box)
                    cv2.rectangle(cropped_frame, (bx1 - x1, by1 - y1), (bx2 - x1, by2 - y1), (0, 0, 255), 3)
                    cv2.circle(
                        cropped_frame,
                        (int(v_cam.smooth_target_x - x1), int(v_cam.smooth_target_y - y1)),
                        8,
                        (0, 255, 0),
                        -1,
                    )
                renderer.write_frame(cropped_frame)

            frame_idx += 1
    except RendererError as exc:
        raise RuntimeError(f"FFmpeg renderer failed: {exc}") from exc
    finally:
        cap.release()
        renderer.close()
