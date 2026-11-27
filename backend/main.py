"""FastAPI backend for Product Review Intelligence & Voice-of-Customer analysis.

Run from the project folder:
    uvicorn backend.main:app --reload
Then open http://127.0.0.1:8000  (dashboard)  or  http://127.0.0.1:8000/docs  (API explorer).
"""
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from . import service as svc
from .schemas import AnalyzeRequest, ScoreIn, TextIn

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="Review Intelligence & VoC API", version="2.0.0",
              description="Upload product reviews, get sentiment, aspect pain points, themes, trends and actions.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _call(fn, *args, **kwargs):
    """Translate service errors into HTTP errors with a readable message."""
    try:
        return fn(*args, **kwargs)
    except svc.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except svc.BadInput as e:
        raise HTTPException(status_code=400, detail=str(e))


# ----------------------------------------------------------------------------- meta
@app.get("/api/health")
def health():
    return {"status": "ok", "sentiment_engine": svc.S.ENGINE, "datasets": len(svc.DATASETS), "analyses": len(svc.ANALYSES)}


@app.get("/api/presets")
def presets():
    return svc.presets()


# ----------------------------------------------------------------------------- inputs
@app.post("/api/datasets/upload")
def upload(file: UploadFile = File(...)):
    data = file.file.read()
    return _call(svc.add_upload, data, file.filename)


@app.post("/api/datasets/sample")
def sample():
    return _call(svc.add_sample)


@app.post("/api/datasets/text")
def paste(body: TextIn):
    return _call(svc.add_text, body.text)


@app.get("/api/datasets/{dataset_id}")
def dataset(dataset_id: str):
    return _call(svc.dataset_info, dataset_id)


@app.get("/api/datasets/{dataset_id}/columns/{column}")
def column(dataset_id: str, column: str):
    return _call(svc.column_values, dataset_id, column)


# ----------------------------------------------------------------------------- analysis
@app.post("/api/analyze")
def analyze(body: AnalyzeRequest):
    return _call(svc.analyze, body.model_dump())


@app.get("/api/analyses/{analysis_id}")
def analysis(analysis_id: str):
    return _call(svc.get_analysis, analysis_id)


@app.get("/api/analyses/{analysis_id}/reviews")
def reviews(analysis_id: str, q: str = "", sentiment: str = "", product: str = "", aspect: str = "",
            topic: str = "", sort: str = "score_asc", page: int = 1, page_size: int = 25):
    return _call(svc.query_reviews, analysis_id, q, sentiment, product, aspect, topic, sort, page, page_size)


@app.get("/api/analyses/{analysis_id}/mentions")
def mentions(analysis_id: str, aspect: str, sentiment: str = "", limit: int = 30):
    return _call(svc.query_mentions, analysis_id, aspect, sentiment, limit)


@app.get("/api/analyses/{analysis_id}/export/{fmt}")
def export(analysis_id: str, fmt: str):
    data, media, filename = _call(svc.export, analysis_id, fmt)
    return Response(content=data, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.post("/api/analyses/{analysis_id}/save")
def save(analysis_id: str):
    return _call(svc.save_to_disk, analysis_id)


@app.post("/api/score")
def score(body: ScoreIn):
    return _call(svc.score_single, body.text, body.domain, body.custom_aspects, body.rating, body.max_rating)


# ----------------------------------------------------------------------------- frontend (same origin)
app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="frontend")
