# Expressway Automation

[![CI](https://github.com/CDevmina/IOT/actions/workflows/ci.yml/badge.svg)](https://github.com/CDevmina/IOT/actions/workflows/ci.yml)

A number plate reader for an expressway entrance gate. Point it at a photo or a camera feed and it finds each vehicle, reads its Sri Lankan plate, and decides whether the gate should open. Motorcycles get flagged, because they aren't allowed on Sri Lankan expressways.

It runs on a plain CPU. On a 4-core machine a whole frame takes about 150 to 250 ms, plates included.

![Annotated sample frames](docs/gate-demo.gif)

## How it works

```mermaid
flowchart LR
    Cam["Camera, video file<br/>or uploaded photo"]
    Veh["Vehicle detector<br/>YOLO11s (COCO)"]
    Plate["Plate detector<br/>YOLOv8, 1 class"]
    Match["Match plates<br/>to vehicles"]
    OCR["Plate OCR<br/>fast-plate-ocr (ONNX)"]
    Parse["Sri Lankan plate rules<br/>fix O/0, I/1, S/5"]
    Gate{"Gate decision"}
    Log[("entries.csv")]
    Web["Web demo<br/>FastAPI"]

    Cam --> Veh & Plate
    Veh --> Match
    Plate --> Match
    Match --> OCR --> Parse --> Gate
    Gate --> Log
    Gate --> Web
```

1. YOLO11s finds cars, buses, trucks and motorcycles in the frame. A second YOLOv8 model, trained only on number plates, finds the plates.
2. Each plate goes to the smallest vehicle box that contains its centre, so a car's plate doesn't get pinned on the truck behind it.
3. The plate crops go to fast-plate-ocr in one batch.
4. The raw text is checked against the Sri Lankan format: 2 or 3 letters, then 4 digits (like `CAB-1234`), or the older all-number plates like `65-4321`. OCR mix-ups are fixed by position, so an `O` in the number part becomes `0` and a `5` in the letter part becomes `S`. A province code like `WP` is split off when the OCR glues it on.
5. On video, ByteTrack keeps the same ID on a vehicle from frame to frame. An entry is logged once two reads agree, or after one read the OCR is very sure of, and that vehicle's plate isn't read again.

## What it reads

These are the photos in `samples/`, run through `expressway image samples`.

| Photo | Result |
| --- | --- |
| `cah-9805.jpg` | car, CAH-9805 |
| `kr-5771.jpg` | car, KR-5771 |
| `nw-kl-6036.jpg` | plate close-up, KL-6036 |
| `wp-cai-0004.jpg` | car, CAI-0004 |
| `wp-ki-7699.jpg` | car, KI-7699 |
| `street-1.jpg` | car KD-6968, plus a bus, cars and a motorcycle whose plates are too far away to read |
| `street-2.jpg` | car CAN-7851, truck DAH-3974 |
| `street-3.jpg` | car CAN-7851, motorcycle flagged as not allowed |

Every plate that's close enough to read comes out right. The street shots are the real test: plates further back are only a few pixels tall, so those vehicles show up as "no plate read" instead of a guess.

![Four annotated frames](docs/gate-samples.jpg)

## Run it locally

With Docker:

```bash
git clone https://github.com/CDevmina/IOT.git && cd IOT
docker compose up --build
```

Then open http://localhost:8000. The page runs the first sample straight away, and you can click the others or drop in your own photo. API docs are at http://localhost:8000/docs.

Without Docker (Python 3.10 or newer):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
expressway serve
```

The YOLO11s weights download on first run. The plate detector is already in `models/`.

### Command line

```bash
# Annotate photos and print what was read
expressway image samples --out output/

# Same, as JSON
expressway image samples/street-3.jpg --json

# Run a video or a camera (0 is the first webcam) and log each vehicle at the gate
expressway video traffic.mp4 --out output/traffic.mp4 --log entries.csv
expressway video 0 --show
```

The entry log has one row per vehicle: time, frame, track ID, vehicle type, plate, and whether the gate opens.

### API

| Method | Path | What it does |
| --- | --- | --- |
| `POST` | `/api/analyze` | Upload a photo (`file`, up to 10 MB) or name a sample (`?sample=street-3.jpg`). Returns the vehicles, plates, gate decision and an annotated image. |
| `GET` | `/api/samples` | Lists the sample photos. |
| `GET` | `/healthz` | Says whether the models have loaded. |

### Settings

All optional, set as environment variables.

| Variable | Default |
| --- | --- |
| `EXPRESSWAY_VEHICLE_MODEL` | `models/yolo11s.pt` |
| `EXPRESSWAY_PLATE_MODEL` | `models/license_plate_detector.pt` |
| `EXPRESSWAY_OCR_MODEL` | `cct-s-v2-global-model` |
| `EXPRESSWAY_VEHICLE_CONF` | `0.35` |
| `EXPRESSWAY_PLATE_CONF` | `0.40` |
| `EXPRESSWAY_DEVICE` | `cpu` (use `cuda` or `mps` if you have one) |

## Tests

```bash
pytest -m "not models"   # quick: plate rules, matching, entry log
pytest -m models         # loads the models and checks every sample photo
ruff check . && ruff format --check .
```

GitHub Actions runs both sets and builds the Docker image on every pull request.

## Project layout

```
src/expressway/
  pipeline.py    detection, plate matching and OCR
  plates.py      Sri Lankan plate format and OCR fixes
  vehicles.py    vehicle classes and box matching
  entrance.py    per-vehicle entry log for video
  draw.py        annotated output
  cli.py         the expressway command
  web/           FastAPI app and the demo page
models/          plate detector weights
samples/         test photos
tests/
```

## The 2024 version

This started as a two-person IoT project for an expressway toll system, built in 2023 and 2024. The other branches keep that version as it was:

- `Main-Raspi` is the entrance booth. A Raspberry Pi waits for an IR sensor to trip, takes a photo with the Pi camera, reads the plate and stores the entry in SQLite.
- `Main-PC` is the exit booth and admin side, a PyQt5 desktop app. It looks up the entry, works out the average speed between the two gates, flags speeding, shows the toll for the operator to confirm, and has charts for traffic by vehicle type, average speed and reported vehicles.
- `Database`, `Front-End` and `Hardware-Intergration` are earlier pieces of the same work.

The 2024 plate reader used YOLOv8 for vehicles and EasyOCR for the text. This version keeps the idea and the trained plate detector, and changes the rest:

- YOLO11s replaces YOLOv8n for vehicles, and the classes are mapped correctly now. The old map called motorcycles buses, buses trucks, and trucks vans.
- fast-plate-ocr replaces EasyOCR. It's trained on plates rather than general text, and on these samples it went from almost no valid reads to all of them.
- Plates are tied to the vehicle they belong to, and every plate in the frame gets read, not just the first.
- ByteTrack, which comes with Ultralytics, replaces the copied-in SORT tracker.
- It's a proper Python package now, with a CLI, a web demo, tests, CI and a Docker image.

## Stack

- Detection: Ultralytics YOLO11 and YOLOv8, PyTorch (CPU)
- OCR: fast-plate-ocr on ONNX Runtime
- Tracking: ByteTrack
- Web: FastAPI, Uvicorn, plain HTML, CSS and JavaScript
- Tooling: pytest, Ruff, Docker, GitHub Actions, Dependabot

## Licence

Apache 2.0, see [LICENSE](LICENSE). The sample photos are there for testing only.
