"""Command line: ``expressway image``, ``expressway video`` and ``expressway serve``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="expressway",
        description="Vehicle and number plate recognition for an expressway entrance.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    img = sub.add_parser("image", help="analyse one or more photos (files or folders)")
    img.add_argument("paths", nargs="+", type=Path)
    img.add_argument("--out", type=Path, default=Path("output"), help="folder for annotated images")
    img.add_argument("--json", action="store_true", help="print results as JSON")
    img.add_argument("--show", action="store_true", help="open each annotated image in a window")

    vid = sub.add_parser("video", help="run the entrance on a video file or a camera")
    vid.add_argument("source", help="video file, stream URL, or camera index such as 0")
    vid.add_argument("--out", type=Path, help="save the annotated video here (.mp4)")
    vid.add_argument("--log", type=Path, default=Path("entries.csv"), help="entrance log CSV")
    vid.add_argument("--show", action="store_true", help="show the feed in a window (q to quit)")

    srv = sub.add_parser("serve", help="start the web demo")
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)
    if args.command == "image":
        return run_images(args)
    if args.command == "video":
        return run_video(args)
    return run_server(args)


def run_images(args: argparse.Namespace) -> int:
    import cv2

    from .draw import annotate
    from .pipeline import Pipeline

    files = _collect_images(args.paths)
    if not files:
        print("No images found.", file=sys.stderr)
        return 1

    pipeline = Pipeline()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {}
    for path in files:
        frame = cv2.imread(str(path))
        if frame is None:
            print(f"Skipping {path}: not an image OpenCV can read", file=sys.stderr)
            continue
        result = pipeline.analyze(frame)
        annotated = annotate(frame, result)
        cv2.imwrite(str(args.out / path.name), annotated)
        report[str(path)] = result.to_dict()

        if not args.json:
            print(_summary(path, result))
        if args.show:
            cv2.imshow("expressway", annotated)
            cv2.waitKey(0)

    if args.json:
        print(json.dumps(report, indent=2))
    if args.show:
        cv2.destroyAllWindows()
    return 0


def run_video(args: argparse.Namespace) -> int:
    import cv2

    from .draw import annotate
    from .entrance import EntranceLog
    from .pipeline import Pipeline

    source = int(args.source) if args.source.isdigit() else args.source
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"Couldn't open {args.source}", file=sys.stderr)
        return 1

    pipeline = Pipeline()
    log = EntranceLog()
    writer = None
    frame_no = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame_no += 1
            result = pipeline.analyze(frame, track=True, skip_tracks=set(log.entries))
            for entry in log.update(result, frame_no):
                status = "allowed" if entry.allowed else "NOT ALLOWED"
                print(f"[frame {frame_no}] #{entry.track_id} {entry.vehicle} {entry.plate or '?'} {status}")

            annotated = annotate(frame, result)
            if args.out:
                if writer is None:
                    fps = cap.get(cv2.CAP_PROP_FPS) or 25
                    h, w = annotated.shape[:2]
                    writer = cv2.VideoWriter(str(args.out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                writer.write(annotated)
            if args.show:
                cv2.imshow("expressway", annotated)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        if args.show:
            cv2.destroyAllWindows()

    for entry in log.finish():
        print(f"[end] #{entry.track_id} {entry.vehicle} {entry.plate or 'plate not read'}")
    log.write_csv(args.log)
    print(f"{len(log.entries)} vehicles logged to {args.log}")
    return 0


def run_server(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("expressway.web.app:app", host=args.host, port=args.port)
    return 0


def _collect_images(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(sorted(f for f in p.iterdir() if f.suffix.lower() in IMAGE_TYPES))
        elif p.suffix.lower() in IMAGE_TYPES:
            files.append(p)
    return files


def _summary(path: Path, result) -> str:
    lines = [f"{path.name}:"]
    for v in result.vehicles:
        plate = v.plate.plate.full if v.plate and v.plate.plate else "no plate read"
        flag = "" if v.allowed else "  (not allowed)"
        lines.append(f"  {v.kind:<10} {plate}{flag}")
    for p in result.loose_plates:
        lines.append(f"  {'plate':<10} {p.plate.full}")
    if len(lines) == 1:
        lines.append("  nothing found")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
