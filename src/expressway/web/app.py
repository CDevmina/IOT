"""Web demo: upload a photo (or pick a sample) and see what the entrance sees."""

from __future__ import annotations

import base64
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ..draw import annotate
from ..pipeline import REPO_ROOT, Pipeline

STATIC = Path(__file__).parent / "static"
SAMPLES = Path(os.getenv("EXPRESSWAY_SAMPLES", REPO_ROOT / "samples"))
MAX_UPLOAD = 10 * 1024 * 1024
MAX_SIDE = 1600  # big phone photos are scaled down before detection

state: dict[str, Pipeline] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    state["pipeline"] = await run_in_threadpool(Pipeline)
    yield
    state.clear()


app = FastAPI(title="Expressway entrance", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
if SAMPLES.is_dir():
    app.mount("/samples", StaticFiles(directory=SAMPLES), name="samples")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok" if "pipeline" in state else "loading"}


@app.get("/api/samples")
def samples() -> list[str]:
    if not SAMPLES.is_dir():
        return []
    return sorted(p.name for p in SAMPLES.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})


@app.post("/api/analyze")
async def analyze(
    file: Annotated[UploadFile | None, File()] = None,
    sample: Annotated[str | None, Query(description="name of a file from /api/samples")] = None,
) -> dict:
    if file is not None:
        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "Images up to 10 MB, please")
    elif sample is not None:
        if sample not in samples():
            raise HTTPException(404, "No such sample")
        data = (SAMPLES / sample).read_bytes()
    else:
        raise HTTPException(400, "Send an image file or pick a sample")

    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(415, "That file isn't an image I can read")
    frame = _limit_size(frame)

    pipeline = state.get("pipeline")
    if pipeline is None:
        raise HTTPException(503, "Models are still loading, try again in a few seconds")
    result = await run_in_threadpool(pipeline.analyze, frame)
    annotated = annotate(frame, result)
    ok, jpg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return {
        **result.to_dict(),
        "image": "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode() if ok else None,
    }


def _limit_size(frame: np.ndarray) -> np.ndarray:
    h, w = frame.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale >= 1:
        return frame
    return cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
