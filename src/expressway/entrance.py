"""The entrance log: one entry per vehicle that comes through, from a video or camera feed.

Each vehicle gets a track id from ByteTrack. We keep reading its plate on
later frames until two readings agree (or one is very confident), then log the
entry once and stop spending OCR time on that vehicle.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .pipeline import FrameResult, Vehicle

CONFIDENT = 0.85  # one reading at or above this is enough on its own


@dataclass
class Entry:
    track_id: int
    vehicle: str
    plate: str | None
    allowed: bool
    first_seen_frame: int
    time: str

    def as_row(self) -> dict[str, object]:
        return {
            "time": self.time,
            "frame": self.first_seen_frame,
            "track_id": self.track_id,
            "vehicle": self.vehicle,
            "plate": self.plate or "",
            "allowed": "yes" if self.allowed else "no",
        }


@dataclass
class EntranceLog:
    entries: dict[int, Entry] = field(default_factory=dict)
    _readings: dict[int, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    _first_frame: dict[int, int] = field(default_factory=dict)
    _kind: dict[int, Vehicle] = field(default_factory=dict)

    def update(self, result: FrameResult, frame_no: int) -> list[Entry]:
        """Feed one frame's result. Returns entries confirmed on this frame."""
        new: list[Entry] = []
        for v in result.vehicles:
            if v.track_id is None or v.track_id in self.entries:
                continue
            self._first_frame.setdefault(v.track_id, frame_no)
            self._kind[v.track_id] = v
            if not (v.plate and v.plate.plate):
                continue
            text = v.plate.plate.full
            self._readings[v.track_id][text] += 1
            count = self._readings[v.track_id][text]
            if count >= 2 or v.plate.ocr_confidence >= CONFIDENT:
                new.append(self._confirm(v.track_id, text))
        return new

    def finish(self) -> list[Entry]:
        """At the end of the feed, log vehicles that never got a confirmed plate."""
        new = []
        for track_id in self._kind:
            if track_id in self.entries:
                continue
            readings = self._readings.get(track_id)
            best = readings.most_common(1)[0][0] if readings else None
            new.append(self._confirm(track_id, best))
        return new

    def write_csv(self, path: str | Path) -> None:
        rows = sorted(self.entries.values(), key=lambda e: e.first_seen_frame)
        with open(path, "w", newline="") as fh:
            fields = ["time", "frame", "track_id", "vehicle", "plate", "allowed"]
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(e.as_row() for e in rows)

    def _confirm(self, track_id: int, plate: str | None) -> Entry:
        v = self._kind[track_id]
        entry = Entry(
            track_id=track_id,
            vehicle=v.kind,
            plate=plate,
            allowed=v.allowed,
            first_seen_frame=self._first_frame[track_id],
            time=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        self.entries[track_id] = entry
        return entry
