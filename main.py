import argparse
import os

import cv2
import uvicorn

from backend.workflow import (
    ensure_tracking_data,
    get_current_target_from_timeline,
    load_or_create_timeline,
    normalize_timeline,
    render_video,
    save_timeline,
)


def preview_mode(input_video, tracking_data, timeline, timeline_cache, starting_target):
    print("\n--- DIRECTOR'S SCRUBBER MODE ---")
    print("Controls:")
    print("  [SPACE] Play / Pause")
    print("  [ A ]   Rewind 1 Frame (Must be paused)")
    print("  [ D ]   Forward 1 Frame (Must be paused)")
    print("  [ S ]   Assign YOLO ID (When AI works)")
    print("  [CLICK] Mouse Click on Video to Force Manual Tracking")
    print("  [ Q ]   Quit & Save Timeline\n")

    cap = cv2.VideoCapture(input_video)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    frame_idx = 0
    paused = False
    should_seek = True

    cv2.namedWindow("Director's Scrubber")
    click_data = {"clicked": False, "x": 0, "y": 0}

    def mouse_callback(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            param["clicked"] = True
            param["x"] = x
            param["y"] = y

    cv2.setMouseCallback("Director's Scrubber", mouse_callback, param=click_data)

    while True:
        if should_seek:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            should_seek = False

        ret, frame = cap.read()
        if not ret:
            frame_idx = max(0, total_frames - 1)
            paused = True
            should_seek = True
            continue

        frame_key = f"frame_{frame_idx}"
        current_target = get_current_target_from_timeline(timeline, frame_idx)
        if current_target is None:
            current_target = starting_target

        if click_data["clicked"]:
            click_data["clicked"] = False
            orig_x = int(click_data["x"] * (frame_w / 1280))
            orig_y = int(click_data["y"] * (frame_h / 720))
            timeline[str(frame_idx)] = [orig_x, orig_y]
            timeline = save_timeline(timeline_cache, timeline)
            print(f"-> MANUAL KEYFRAME SAVED at frame {frame_idx}.")
            current_target = [orig_x, orig_y]
            paused = True
            should_seek = True

        if isinstance(current_target, list):
            cx, cy = current_target
            cv2.circle(frame, (cx, cy), 30, (255, 0, 0), -1)
            cv2.putText(frame, "MANUAL OVERRIDE", (cx - 150, cy - 50), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 0, 0), 6)
        else:
            if frame_key in tracking_data:
                for person in tracking_data[frame_key]:
                    obj_id = person["id"]
                    x1, y1, x2, y2 = map(int, person["box"])
                    if obj_id == current_target:
                        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 4)
                        cv2.putText(frame, f"TARGET: {obj_id}", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 255), 4)
                    else:
                        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                        cv2.putText(frame, f"ID: {obj_id}", (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)

        status = "PAUSED" if paused else "PLAYING"
        cv2.putText(frame, f"Frame: {frame_idx} | {status}", (30, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 255), 3)

        view_frame = cv2.resize(frame, (1280, 720))
        cv2.imshow("Director's Scrubber", view_frame)
        key = cv2.waitKey(0 if paused else 30) & 0xFF

        if key == ord("q"):
            break
        elif key == ord(" "):
            paused = not paused
            should_seek = True
        elif key == ord("a") and paused:
            frame_idx = max(0, frame_idx - 1)
            should_seek = True
        elif key == ord("d") and paused:
            frame_idx = min(total_frames - 1, frame_idx + 1)
            should_seek = True
        elif key == ord("s"):
            paused = True
            print(f"\n[!] PAUSED AT FRAME {frame_idx} [!]")
            while True:
                try:
                    new_id = int(input("Enter YOLO ID number to resume AI Tracking: ").strip())
                    break
                except ValueError:
                    print("Please enter a valid number.")
            timeline[str(frame_idx)] = new_id
            timeline = save_timeline(timeline_cache, timeline)
            print(f"-> Saved! AI will track ID {new_id} starting at frame {frame_idx}.")
            should_seek = True

        if not paused:
            frame_idx += 1
            if frame_idx >= total_frames:
                frame_idx = total_frames - 1
                paused = True
                should_seek = True

    cap.release()
    cv2.destroyAllWindows()
    cv2.waitKey(1)


def run_cli(args):
    if not os.path.exists(args.input):
        print(f"Error: Could not find video at {args.input}")
        return

    tracking_data, _, timeline_cache = ensure_tracking_data(args.input)
    timeline = normalize_timeline(load_or_create_timeline(timeline_cache, target=args.target))

    if args.preview:
        preview_mode(args.input, tracking_data, timeline, timeline_cache, args.target)
        print("\nEdit complete! Run without --preview to render.")
        return

    expected = get_current_target_from_timeline(timeline, 0)
    if args.target is None and (expected is None or expected == 0):
        print("Error: Please provide a starting target ID with --target <ID>.")
        return

    print("\nStarting final render.")
    render_video(
        input_video=args.input,
        output_path=args.output,
        tracking_data=tracking_data,
        timeline=timeline,
        fallback_target=args.target,
        debug=args.debug,
    )
    print(f"\nSuccess! Video saved to {args.output}")


def run_web(args):
    uvicorn.run("web_server:app", host=args.host, port=args.port, reload=False)


def build_parser():
    parser = argparse.ArgumentParser(description="AutoCrop Reels - CLI and Web")
    subparsers = parser.add_subparsers(dest="mode")

    cli = subparsers.add_parser("cli", help="Run command-line workflow")
    cli.add_argument("-i", "--input", required=True)
    cli.add_argument("-o", "--output", default="media/output/final_reel.mp4")
    cli.add_argument("-t", "--target", type=int)
    cli.add_argument("-p", "--preview", action="store_true")
    cli.add_argument("-d", "--debug", action="store_true")

    web = subparsers.add_parser("web", help="Run web server")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", default=8000, type=int)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    if args.mode == "web":
        run_web(args)
    else:
        if args.mode is None:
            parser.print_help()
            return
        run_cli(args)

if __name__ == "__main__":
    main()
