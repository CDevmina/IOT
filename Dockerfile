FROM python:3.13-slim

# OpenCV needs these even in headless use (ultralytics pulls in the full build)
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    YOLO_CONFIG_DIR=/tmp/ultralytics \
    HOME=/app

WORKDIR /app

# CPU-only PyTorch keeps the image a few GB smaller than the default CUDA build
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

COPY pyproject.toml README.md ./
COPY src ./src
COPY models ./models
COPY samples ./samples
RUN pip install -e .

# Download the vehicle and OCR weights at build time so the container starts fast
RUN python -c "from expressway.pipeline import Pipeline; Pipeline()" \
 && useradd --no-create-home --home-dir /app app \
 && chown -R app /app

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["expressway", "serve", "--host", "0.0.0.0", "--port", "8000"]
