"""The detection pipeline: vehicles, then plates, then OCR.

For one frame:

1. YOLO (COCO weights) finds cars, motorcycles, buses and trucks.
2. A second YOLO model, fine-tuned on number plates, finds the plates.
3. Each plate is paired with the vehicle it sits on.
4. Each plate crop is read by a small OCR model trained only on number plates
   (fast-plate-ocr), and the text is checked against the Sri Lankan plate format.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Any

from .plates import Plate, parse_plate
from .vehicles import NOT_ALLOWED, VEHICLE_CLASSES, Box, owner_of

if TYPE_CHECKING:
    import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Settings:
    vehicle_model: str = os.getenv("EXPRESSWAY_VEHICLE_MODEL", str(REPO_ROOT / "models" / "yolo11s.pt"))
    plate_model: str = os.getenv(
        "EXPRESSWAY_PLATE_MODEL", str(REPO_ROOT / "models" / "license_plate_detector.pt")
    )
    vehicle_conf: float = float(os.getenv("EXPRESSWAY_VEHICLE_CONF", "0.35"))
    plate_conf: float = float(os.getenv("EXPRESSWAY_PLATE_CONF", "0.40"))
    ocr_model: str = os.getenv("EXPRESSWAY_OCR_MODEL", "cct-s-v2-global-model")
    device: str = os.getenv("EXPRESSWAY_DEVICE", "cpu")


@dataclass
class PlateReading:
    box: Box
    confidence: float  # plate detector confidence
    plate: Plate | None = None
    raw_text: str = ""
    ocr_confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.plate.text if self.plate else None,
            "province": self.plate.province if self.plate else None,
            "full": self.plate.full if self.plate else None,
            "raw_text": self.raw_text,
            "ocr_confidence": round(self.ocr_confidence, 3),
            "detection_confidence": round(self.confidence, 3),
            "box": [round(v, 1) for v in (self.box.x1, self.box.y1, self.box.x2, self.box.y2)],
        }


@dataclass
class Vehicle:
    kind: str
    box: Box
    confidence: float
    track_id: int | None = None
    plate: PlateReading | None = None

    @property
    def allowed(self) -> bool:
        return self.kind not in NOT_ALLOWED

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.kind,
            "confidence": round(self.confidence, 3),
            "track_id": self.track_id,
            "allowed": self.allowed,
            "reason": NOT_ALLOWED.get(self.kind),
            "box": [round(v, 1) for v in (self.box.x1, self.box.y1, self.box.x2, self.box.y2)],
            "plate": self.plate.to_dict() if self.plate else None,
        }


@dataclass
class FrameResult:
    vehicles: list[Vehicle] = field(default_factory=list)
    # Plates we could read but couldn't pin to a vehicle (close-ups, cropped photos).
    loose_plates: list[PlateReading] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "vehicles": [v.to_dict() for v in self.vehicles],
            "loose_plates": [p.to_dict() for p in self.loose_plates],
        }


class Pipeline:
    """Loads the models once and analyses frames. Safe to share between threads."""

    def __init__(self, settings: Settings | None = None) -> None:
        import cv2
        from fast_plate_ocr import LicensePlateRecognizer
        from ultralytics import YOLO

        self.settings = settings or Settings()
        self._cv2 = cv2
        self.vehicle_model = YOLO(self.settings.vehicle_model)
        self.plate_model = YOLO(self.settings.plate_model)
        self.ocr = LicensePlateRecognizer(self.settings.ocr_model)
        self._lock = Lock()

    # -- public API ---------------------------------------------------------

    def analyze(
        self,
        frame: np.ndarray,
        *,
        track: bool = False,
        skip_tracks: set[int] | frozenset[int] = frozenset(),
    ) -> FrameResult:
        """Find vehicles and plates in a BGR frame.

        ``track=True`` keeps ByteTrack state between calls so the same vehicle
        keeps its ``track_id`` across video frames.
        Plates on vehicles whose track id is in ``skip_tracks`` are not read
        again, because OCR is the slow part and the caller already has them.
        """
        with self._lock:
            vehicles = self._detect_vehicles(frame, track)
            plates = self._detect_plates(frame)
            result = FrameResult(vehicles=vehicles)

            boxes = [v.box for v in vehicles]
            loose = []
            for plate in plates:
                idx = owner_of(plate.box, boxes)
                if idx is None:
                    loose.append(plate)
                    continue
                current = vehicles[idx].plate
                # Two plates on one vehicle (front and a sticker, say): keep the surer one.
                if current is None or plate.confidence > current.confidence:
                    vehicles[idx].plate = plate

            to_read = [v.plate for v in vehicles if v.plate and v.track_id not in skip_tracks]
            self._read(frame, to_read + loose)
            result.loose_plates = [p for p in loose if p.plate]
            return result

    def reset_tracking(self) -> None:
        """Forget tracked vehicles, e.g. before starting a new video."""
        predictor = getattr(self.vehicle_model, "predictor", None)
        if predictor is not None and getattr(predictor, "trackers", None):
            for tracker in predictor.trackers:
                tracker.reset()

    # -- detection ----------------------------------------------------------

    def _detect_vehicles(self, frame: np.ndarray, track: bool) -> list[Vehicle]:
        kwargs = dict(
            conf=self.settings.vehicle_conf,
            classes=list(VEHICLE_CLASSES),
            agnostic_nms=True,  # one box per vehicle, not a "car" and a "truck" on top of each other
            device=self.settings.device,
            verbose=False,
        )
        if track:
            result = self.vehicle_model.track(frame, persist=True, tracker="bytetrack.yaml", **kwargs)[0]
        else:
            result = self.vehicle_model(frame, **kwargs)[0]

        ids = result.boxes.id.tolist() if result.boxes.id is not None else [None] * len(result.boxes)
        vehicles = []
        boxes = result.boxes
        rows = zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist(), ids, strict=True)
        for (x1, y1, x2, y2), conf, cls, tid in rows:
            vehicles.append(
                Vehicle(
                    kind=VEHICLE_CLASSES[int(cls)],
                    box=Box(x1, y1, x2, y2),
                    confidence=conf,
                    track_id=int(tid) if tid is not None else None,
                )
            )
        return vehicles

    def _detect_plates(self, frame: np.ndarray) -> list[PlateReading]:
        result = self.plate_model(
            frame, conf=self.settings.plate_conf, device=self.settings.device, verbose=False
        )[0]
        boxes = result.boxes
        return [
            PlateReading(box=Box(x1, y1, x2, y2), confidence=conf)
            for (x1, y1, x2, y2), conf in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), strict=True)
        ]

    # -- OCR ----------------------------------------------------------------

    def _read(self, frame: np.ndarray, plates: list[PlateReading]) -> None:
        """Read plates in one batch. Fills in ``plate``, ``raw_text`` and ``ocr_confidence``."""
        if not plates:
            return
        cv2 = self._cv2
        crops = [cv2.cvtColor(self._crop(frame, p.box), cv2.COLOR_BGR2RGB) for p in plates]
        predictions = self.ocr.run(crops, return_confidence=True)
        for plate, pred in zip(plates, predictions, strict=True):
            plate.raw_text = pred.plate
            # The weakest character decides how far we trust the whole reading.
            plate.ocr_confidence = float(pred.char_probs[: len(pred.plate)].min()) if pred.plate else 0.0
            plate.plate = parse_plate(pred.plate)

    @staticmethod
    def _crop(frame: np.ndarray, box: Box) -> np.ndarray:
        h, w = frame.shape[:2]
        pad_x = (box.x2 - box.x1) * 0.04
        pad_y = (box.y2 - box.y1) * 0.08
        x1 = max(0, int(box.x1 - pad_x))
        y1 = max(0, int(box.y1 - pad_y))
        x2 = min(w, int(box.x2 + pad_x))
        y2 = min(h, int(box.y2 + pad_y))
        return frame[y1:y2, x1:x2]
