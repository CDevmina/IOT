"""Drawing results onto frames."""

from __future__ import annotations

from typing import TYPE_CHECKING

import cv2

if TYPE_CHECKING:
    import numpy as np

    from .pipeline import FrameResult, PlateReading
    from .vehicles import Box

GREEN = (80, 200, 60)
RED = (60, 60, 230)
AMBER = (0, 190, 255)
DARK = (25, 25, 25)


def annotate(frame: np.ndarray, result: FrameResult) -> np.ndarray:
    """Return a copy of ``frame`` with vehicles and plates drawn on it."""
    out = frame.copy()
    scale = max(out.shape[:2]) / 1000
    thickness = max(2, round(2 * scale))

    for vehicle in result.vehicles:
        colour = GREEN if vehicle.allowed else RED
        _box(out, vehicle.box, colour, thickness)
        label = vehicle.kind.upper()
        if vehicle.track_id is not None:
            label = f"#{vehicle.track_id} {label}"
        if vehicle.plate and vehicle.plate.plate:
            label += f"  {vehicle.plate.plate.full}"
        if not vehicle.allowed:
            label += "  NOT ALLOWED"
        _label(out, label, vehicle.box, colour, scale)
        if vehicle.plate:
            _plate(out, vehicle.plate, thickness)

    for plate in result.loose_plates:
        _plate(out, plate, thickness)
        if plate.plate:
            _label(out, plate.plate.full, plate.box, AMBER, scale)
    return out


def _plate(img: np.ndarray, plate: PlateReading, thickness: int) -> None:
    _box(img, plate.box, AMBER, thickness)


def _box(img: np.ndarray, box: Box, colour: tuple[int, int, int], thickness: int) -> None:
    x1, y1, x2, y2 = box.as_ints()
    cv2.rectangle(img, (x1, y1), (x2, y2), colour, thickness, cv2.LINE_AA)


def _label(img: np.ndarray, text: str, box: Box, colour: tuple[int, int, int], scale: float) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = max(0.5, 0.7 * scale)
    weight = max(1, round(1.6 * scale))
    (tw, th), base = cv2.getTextSize(text, font, font_scale, weight)
    x1, y1, _, _ = box.as_ints()
    pad = max(4, round(5 * scale))
    top = y1 - th - base - 2 * pad
    if top < 0:  # no room above the box, so draw inside it
        top = y1
    x1 = max(0, min(x1, img.shape[1] - tw - 2 * pad))
    cv2.rectangle(img, (x1, top), (x1 + tw + 2 * pad, top + th + base + 2 * pad), colour, -1)
    cv2.putText(img, text, (x1 + pad, top + pad + th), font, font_scale, DARK, weight, cv2.LINE_AA)
