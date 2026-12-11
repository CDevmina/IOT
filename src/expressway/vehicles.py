"""Vehicle classes the entrance cares about, and the box maths to pair plates with vehicles."""

from __future__ import annotations

from dataclasses import dataclass

# COCO class ids from the YOLO vehicle model.
VEHICLE_CLASSES: dict[int, str] = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

# Motorcycles (and three-wheelers, which COCO has no class for) aren't allowed
# on Sri Lankan expressways, so the entrance flags them instead of letting them in.
NOT_ALLOWED: dict[str, str] = {
    "motorcycle": "Motorcycles aren't allowed on the expressway",
}


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def area(self) -> float:
        return max(0.0, self.x2 - self.x1) * max(0.0, self.y2 - self.y1)

    @property
    def center(self) -> tuple[float, float]:
        return (self.x1 + self.x2) / 2, (self.y1 + self.y2) / 2

    def contains_point(self, x: float, y: float) -> bool:
        return self.x1 <= x <= self.x2 and self.y1 <= y <= self.y2

    def as_ints(self) -> tuple[int, int, int, int]:
        return int(self.x1), int(self.y1), int(self.x2), int(self.y2)


def owner_of(plate: Box, vehicles: list[Box]) -> int | None:
    """Index of the vehicle a plate belongs to, or ``None``.

    A plate belongs to a vehicle when the plate's centre sits inside the
    vehicle's box. When boxes overlap (a car in front of a bus), the smallest
    box wins, because the nearer vehicle is the one whose plate we can see.
    """
    cx, cy = plate.center
    inside = [i for i, v in enumerate(vehicles) if v.contains_point(cx, cy)]
    if not inside:
        return None
    return min(inside, key=lambda i: vehicles[i].area)
