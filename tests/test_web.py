import pytest

pytestmark = pytest.mark.models


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from expressway.web.app import app

    with TestClient(app) as c:
        yield c


def test_index_and_samples(client):
    assert client.get("/").status_code == 200
    assert "kr-5771.jpg" in client.get("/api/samples").json()


def test_analyze_sample(client):
    data = client.post("/api/analyze", params={"sample": "kr-5771.jpg"}).json()
    assert data["image"].startswith("data:image/jpeg;base64,")
    assert data["vehicles"][0]["plate"]["text"] == "KR-5771"


def test_analyze_upload(client):
    with open("samples/cah-9805.jpg", "rb") as fh:
        data = client.post("/api/analyze", files={"file": ("car.jpg", fh, "image/jpeg")}).json()
    assert data["vehicles"][0]["plate"]["text"] == "CAH-9805"


def test_rejects_bad_input(client):
    assert client.post("/api/analyze").status_code == 400
    assert client.post("/api/analyze", params={"sample": "../pyproject.toml"}).status_code == 404
    assert client.post("/api/analyze", files={"file": ("x.jpg", b"not an image")}).status_code == 415
