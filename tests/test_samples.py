"""End-to-end check on the sample photos. Needs the model weights, so it's marked slow."""

from pathlib import Path

import pytest

SAMPLES = Path(__file__).resolve().parents[1] / "samples"

# The photo names carry the plate each one should read.
EXPECTED = {
    "cah-9805.jpg": "CAH-9805",
    "kr-5771.jpg": "KR-5771",
    "nw-kl-6036.jpg": "KL-6036",
    "wp-cai-0004.jpg": "CAI-0004",
    "wp-ki-7699.jpg": "KI-7699",
    "street-3.jpg": "CAN-7851",
}


@pytest.fixture(scope="module")
def pipeline():
    from expressway.pipeline import Pipeline

    return Pipeline()


@pytest.mark.models
@pytest.mark.parametrize("name, plate", EXPECTED.items())
def test_reads_sample_plate(pipeline, name, plate):
    import cv2

    result = pipeline.analyze(cv2.imread(str(SAMPLES / name)))
    read = [v.plate.plate.text for v in result.vehicles if v.plate and v.plate.plate]
    read += [p.plate.text for p in result.loose_plates]
    assert plate in read


@pytest.mark.models
def test_motorcycle_is_flagged(pipeline):
    import cv2

    result = pipeline.analyze(cv2.imread(str(SAMPLES / "street-3.jpg")))
    bikes = [v for v in result.vehicles if v.kind == "motorcycle"]
    assert bikes and not any(v.allowed for v in bikes)
