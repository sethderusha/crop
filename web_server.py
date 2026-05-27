import os
import json
from pathlib import Path
from typing import Dict, List, Union

import cv2
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.workflow import (
    ensure_tracking_data,
    get_cache_paths,
    load_or_create_timeline,
    render_video,
    save_timeline,
)


BASE_DIR = Path(__file__).resolve().parent
MEDIA_INPUT_DIR = BASE_DIR / "media" / "input"
MEDIA_OUTPUT_DIR = BASE_DIR / "media" / "output"


class TimelinePayload(BaseModel):
    video_name: str
    timeline: Dict[str, Union[int, List[int]]]


class RenderPayload(BaseModel):
    video_name: str
    output_name: str = "final_reel.mp4"
    fallback_target: int | None = None
    debug: bool = False


def resolve_input_video(video_name: str) -> str:
    safe_name = os.path.basename(video_name)
    full_path = (MEDIA_INPUT_DIR / safe_name).resolve()
    if not str(full_path).startswith(str(MEDIA_INPUT_DIR.resolve())):
        raise HTTPException(status_code=400, detail="Invalid video path.")
    if not full_path.exists():
        raise HTTPException(status_code=404, detail=f"Video not found: {safe_name}")
    return str(full_path)


def create_app() -> FastAPI:
    app = FastAPI(title="AutoCrop Reels API")
    MEDIA_INPUT_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tracking_cache_by_video: Dict[str, Dict[str, list]] = {}

    app.mount("/ui", StaticFiles(directory=str(BASE_DIR / "web"), html=True), name="ui")
    app.mount("/media", StaticFiles(directory=str(BASE_DIR / "media")), name="media")

    @app.get("/")
    def root() -> RedirectResponse:
        return RedirectResponse(url="/ui/")

    @app.get("/api/videos")
    def list_videos() -> Dict[str, List[str]]:
        allowed = {".mp4", ".mov", ".m4v", ".avi", ".mkv"}
        files = sorted(
            [p.name for p in MEDIA_INPUT_DIR.iterdir() if p.is_file() and p.suffix.lower() in allowed]
        )
        return {"videos": files}

    @app.get("/api/project/{video_name}")
    def get_project(video_name: str) -> Dict[str, object]:
        input_video = resolve_input_video(video_name)
        tracking_data, _, timeline_cache = ensure_tracking_data(input_video)
        tracking_cache_by_video[video_name] = tracking_data
        cap = cv2.VideoCapture(input_video)
        source_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        source_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        source_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        cap.release()
        if os.path.exists(timeline_cache):
            with open(timeline_cache, "r") as f:
                timeline = json.load(f)
        else:
            timeline = {}
        return {
            "timeline": timeline,
            "tracking_frame_count": len(tracking_data),
            "source_width": source_w,
            "source_height": source_h,
            "source_fps": source_fps,
        }

    @app.get("/api/frame/{video_name}/{frame_idx}")
    def get_frame_tracking(video_name: str, frame_idx: int) -> Dict[str, object]:
        if frame_idx < 0:
            raise HTTPException(status_code=400, detail="Invalid frame index.")
        input_video = resolve_input_video(video_name)
        if video_name not in tracking_cache_by_video:
            tracking_data, _, _ = ensure_tracking_data(input_video)
            tracking_cache_by_video[video_name] = tracking_data
        frame_key = f"frame_{frame_idx}"
        detections = tracking_cache_by_video[video_name].get(frame_key, [])
        return {"frame": frame_idx, "detections": detections}

    @app.get("/api/frame-range/{video_name}")
    def get_frame_range_tracking(video_name: str, start: int, end: int) -> Dict[str, object]:
        if start < 0 or end < start:
            raise HTTPException(status_code=400, detail="Invalid frame range.")
        input_video = resolve_input_video(video_name)
        if video_name not in tracking_cache_by_video:
            tracking_data, _, _ = ensure_tracking_data(input_video)
            tracking_cache_by_video[video_name] = tracking_data

        frame_map: Dict[str, list] = {}
        tracking = tracking_cache_by_video[video_name]
        for frame_idx in range(start, end + 1):
            frame_key = f"frame_{frame_idx}"
            frame_map[str(frame_idx)] = tracking.get(frame_key, [])
        return {"start": start, "end": end, "frames": frame_map}

    @app.get("/api/tracking/{video_name}")
    def get_all_tracking(video_name: str) -> Dict[str, object]:
        input_video = resolve_input_video(video_name)
        if video_name not in tracking_cache_by_video:
            tracking_data, _, _ = ensure_tracking_data(input_video)
            tracking_cache_by_video[video_name] = tracking_data
        return {"tracking": tracking_cache_by_video[video_name]}

    @app.post("/api/timeline")
    def save_project_timeline(payload: TimelinePayload) -> Dict[str, object]:
        input_video = resolve_input_video(payload.video_name)
        _, timeline_cache = get_cache_paths(input_video)
        normalized = save_timeline(timeline_cache, payload.timeline)
        return {"timeline": normalized}

    @app.post("/api/render")
    def render_project(payload: RenderPayload) -> Dict[str, str]:
        input_video = resolve_input_video(payload.video_name)
        output_name = os.path.basename(payload.output_name)
        output_path = str(MEDIA_OUTPUT_DIR / output_name)
        tracking_data, _, timeline_cache = ensure_tracking_data(input_video)
        timeline = load_or_create_timeline(timeline_cache, target=payload.fallback_target)
        render_video(
            input_video=input_video,
            output_path=output_path,
            tracking_data=tracking_data,
            timeline=timeline,
            fallback_target=payload.fallback_target,
            debug=payload.debug,
        )
        return {"output_path": output_path}

    return app


app = create_app()
