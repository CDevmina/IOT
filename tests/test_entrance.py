import csv

from expressway.entrance import EntranceLog
from expressway.pipeline import FrameResult, PlateReading, Vehicle
from expressway.plates import parse_plate
from expressway.vehicles import Box


def frame(*vehicles):
    return FrameResult(vehicles=list(vehicles))


def car(track_id, text=None, ocr=0.5, kind="car"):
    plate = None
    if text is not None:
        plate = PlateReading(Box(0, 0, 1, 1), 0.9, parse_plate(text), text, ocr)
    return Vehicle(kind, Box(0, 0, 10, 10), 0.9, track_id, plate)


def test_two_matching_reads_confirm_an_entry():
    log = EntranceLog()
    assert log.update(frame(car(1, "CAB1234")), 1) == []
    [entry] = log.update(frame(car(1, "CAB1234")), 2)
    assert (entry.track_id, entry.plate, entry.first_seen_frame) == (1, "CAB-1234", 1)
    # once logged, the same vehicle isn't logged again
    assert log.update(frame(car(1, "CAB1234")), 3) == []


def test_one_very_confident_read_is_enough():
    [entry] = EntranceLog().update(frame(car(7, "KL6036", ocr=0.97)), 1)
    assert entry.plate == "KL-6036"


def test_vehicles_without_a_plate_are_logged_at_the_end():
    log = EntranceLog()
    log.update(frame(car(3, kind="motorcycle")), 5)
    [entry] = log.finish()
    assert entry.plate is None
    assert entry.allowed is False


def test_best_guess_used_when_never_confirmed():
    log = EntranceLog()
    log.update(frame(car(4, "CAB1234")), 1)
    log.update(frame(car(4, "CAB1284")), 2)
    log.update(frame(car(4, "CAB1234")), 3)  # confirms
    log.update(frame(car(5, "KR5771")), 4)
    entries = {e.track_id: e.plate for e in log.finish()}
    assert entries == {5: "KR-5771"}
    assert log.entries[4].plate == "CAB-1234"


def test_csv(tmp_path):
    log = EntranceLog()
    log.update(frame(car(1, "CAB1234", ocr=0.99)), 1)
    out = tmp_path / "entries.csv"
    log.write_csv(out)
    rows = list(csv.DictReader(out.open()))
    assert rows[0]["plate"] == "CAB-1234"
    assert rows[0]["allowed"] == "yes"
