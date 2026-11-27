"""HTTP-level tests for the FastAPI app. Needs: pip install httpx"""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402

client = TestClient(app)


def test_health_and_frontend():
    assert client.get("/api/health").json()["status"] == "ok"
    assert "VoC Lens" in client.get("/").text


def test_full_flow_over_http():
    with open("data/sample_reviews.csv", "rb") as f:
        ds = client.post("/api/datasets/upload", files={"file": ("reviews.csv", f, "text/csv")}).json()
    body = {"dataset_id": ds["dataset_id"], "text_col": "review_text", "rating_col": "rating",
            "date_col": "review_date", "product_col": "product_name", "domain": "electronics"}
    res = client.post("/api/analyze", json=body)
    assert res.status_code == 200, res.text
    an = res.json()["analysis_id"]
    assert client.get(f"/api/analyses/{an}/reviews", params={"sentiment": "Negative"}).json()["total"] > 0
    r = client.get(f"/api/analyses/{an}/export/csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]


def test_errors_are_readable():
    assert client.get("/api/analyses/nope").status_code == 404
    r = client.post("/api/analyze", json={"dataset_id": "x", "text_col": "t", "n_topics": 99})
    assert r.status_code == 422
    r = client.post("/api/score", json={"text": "   "})
    assert r.status_code == 400 and "review" in r.json()["detail"].lower()
