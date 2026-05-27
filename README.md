# AutoCrop Reels: The Director's Cut

## Overview
AutoCrop Reels is a modular, AI-powered command-line video editing application designed specifically to solve the "dance class occlusion" problem. It takes high-resolution, landscape video (16:9) and dynamically crops it into a perfectly framed, buttery-smooth 9:16 vertical video for social media (Instagram Reels/TikTok). 

Unlike standard "dumb" AI trackers that violently jerk the frame around or fail completely when a subject is blocked by another person, this app acts as an **Interactive Director**. It combines YOLOv8 AI tracking with a custom physics-based Virtual Camera and a manual frame-by-frame timeline scrubber. This guarantees 100% accuracy, even if the target dancer is hidden behind someone else for 10 seconds.

---

## Core Features

* **Smart Virtual Camera (Physics Engine):** The camera does not robotically lock onto the dancer. It uses a "Shock Absorber" to ignore sudden arm movements and a "Rubber Band" LERP (Linear Interpolation) algorithm to smoothly glide toward the dancer's center of mass.
* **Director's Scrubber Mode:** A frame-by-frame interactive UI that allows a human editor to catch AI mistakes, swap YOLO IDs, or plot manual mouse-click paths (Ghost Keyframes) to guide the camera when the AI goes completely blind.
* **Lossless FFmpeg Rendering:** Bypasses OpenCV's destructive compression. It pipes raw video arrays directly into FFmpeg, utilizing `libx264`, Lanczos scaling, and an Unsharp Mask to perfectly preserve video and audio quality, even when upscaling from compressed SMS videos.
* **AI Caching System:** The heavy YOLO tracking process runs exactly once. Coordinates are cached to a `.json` file, allowing instant scrubbing and re-rendering without frying your CPU/GPU.
* **Dynamic Zoom & Padding:** Automatically calculates the maximum possible 9:16 crop. Users can apply a zoom multiplier to widen the shot, dynamically generating cinematic black letterboxing to give the camera room to pan.

---

## Architecture & File Structure

The project is built on a strict modular architecture to separate the AI, the math, and the rendering logic. 

```text
auto-crop-reel/
├── main.py                   # The Conductor: Handles CLI, Timeline UI, and routing.
├── requirements.txt          # Dependencies (Ultralytics, OpenCV, FFmpeg-python)
│
├── core/                     
│   ├── virtual_camera.py     # The Math: LERP, shock absorbers, bounding box interpretation.
│   ├── tracker.py            # The AI: YOLOv8 + BoT-SORT wrapper.
│   └── renderer.py           # The Exporter: FFmpeg pipeline, upscaling, and audio sync.
│
└── media/                    
    ├── input/                # Place raw source videos here.
    ├── output/               # Final rendered .mp4 files.
    └── cache/                # Auto-generated tracking and timeline .json files.
```

---

## The Pipeline: How It Works

### Phase 1: AI Tracking & Caching
When a video is first processed, `tracker.py` feeds it through YOLOv8 using the `botsort.yaml` tracking configuration. It identifies every human in the video and assigns them a unique ID. It records the X/Y coordinates of every bounding box for every frame and saves this massive dictionary to `media/cache/{video_name}_tracking.json`. 

### Phase 2: The Director's Timeline (Preview Mode)
When run with the `-p` flag, the app reads the cached JSON and opens an interactive video player. The user scrubs through the video to identify when the AI makes a mistake (e.g., swapping IDs during a crossover). 
The user's corrections are saved to a timeline dictionary (e.g., `"At frame 215, start tracking ID 15"`) and written to `media/cache/{video_name}_timeline.json`.

### Phase 3: The Virtual Camera Math
During rendering, `virtual_camera.py` receives the target bounding box. 
1. It calculates the raw center point.
2. It feeds that point into a "Shock Absorber" coordinate to smooth out high-frequency jitter (like arm extensions).
3. It moves the actual Virtual Camera toward the Shock Absorber using a smooth velocity algorithm (`lerp_speed`).
4. It clamps the final crop box to ensure it never tries to render pixels outside the physical bounds of the video.

### Phase 4: FFmpeg Rendering
The raw, cropped Numpy arrays are sent frame-by-frame to `renderer.py`. The renderer applies a high-quality `lanczos` upscale to force the final output to exactly 1080x1920 (Instagram standard), applies a minor sharpening filter to recover lost detail, and stitches the original audio back onto the file.

---

## Command Line Interface (CLI) Usage

### Standard Render
If the AI tracking is flawless and you know the target ID, render immediately:
```bash
python main.py cli -i media/input/dance.mov -t 7
```

### Director's Scrubber (Interactive Edit)
To build a timeline and correct AI occlusion mistakes:
```bash
python main.py cli -i media/input/dance.mov -t 7 -p
```

### Visual Debugger
To render the final video with visible bounding boxes and the camera's internal targeting dot drawn over the footage:
```bash
python main.py cli -i media/input/dance.mov -t 7 -d
```

### Dynamic Zoom
To zoom the camera out by 30% (which automatically adds black cinematic padding to the top and bottom of the frame):
```bash
python main.py cli -i media/input/dance.mov -t 7
```

### Web App Mode
Run the same backend logic through a web UI:
```bash
python main.py web --host 127.0.0.1 --port 8000
```
Then open `http://127.0.0.1:8000`. Add source videos in `media/input/`, edit timeline keyframes in the browser, save to backend cache, and trigger render.

---

## Director's Scrubber Controls

When running in Preview/Scrubber Mode (`-p`), use the video window to build the perfect camera path.

| Input | Action | Description |
| :--- | :--- | :--- |
| `SPACE` | Play / Pause | Toggles real-time playback. |
| `A` | Rewind 1 Frame | Precise scrubbing (requires video to be paused). |
| `D` | Forward 1 Frame | Precise scrubbing (requires video to be paused). |
| `S` | Assign YOLO ID | Tells the timeline to start tracking a specific AI-generated ID starting at the current frame. |
| `Mouse Click` | Manual Anchor | Bypasses the AI entirely. Drops a fixed coordinate that the camera will glide to. Used to guide the camera when the subject is hidden for long periods. |
| `Q` | Save & Quit | Exits the scrubber and saves the timeline to the cache. |

## Technical Requirements
* Python 3.8+
* System-level installation of FFmpeg (e.g., `brew install ffmpeg`)
* Hardware acceleration is supported out-of-the-box (Metal Performance Shaders for Apple Silicon M-Series chips, CUDA for NVIDIA GPUs).
