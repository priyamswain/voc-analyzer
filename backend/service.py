"""Business logic for the API: dataset store, analysis runs, JSON serialisation, live scoring.

Kept framework-free so it can be unit-tested without a web server.
"""
from __future__ import annotations

import io
import json
import math
import os
import threading
import uuid
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from voc import AnalysisConfig, Results, guess_mapping, load_file, reviews_from_text, run_analysis
from voc import sentiment as S
from voc.aspects import extract_aspects, parse_custom_aspects
from voc.config import ASPECT_PRESETS, URGENT_TERMS
from voc.pipeline import _URGENT_RE
from voc.report import excel_bytes, export_all, fig_to_png, html_report
from voc.charts import ALL_CHARTS
from voc.text import clean_text, split_clauses, split_sentences

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_FILE = ROOT / "data" / "sample_reviews.csv"
OUTPUT_DIR = ROOT / "outputs"
MAX_ITEMS = 6            # keep only the most recent datasets / analyses in RAM (old laptop friendly)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "50"))
ALLOWED_EXT = (".csv", ".tsv", ".xlsx", ".xls", ".json", ".jsonl", ".txt")


class NotFound(Exception):
    pass


class BadInput(Exception):
    pass


# --------------------------------------------------------------------------- JSON helpers
def _py(v):
    """Convert numpy / pandas scalars to plain JSON-safe Python values."""
    if v is None:
        return None
    if isinstance(v, (pd.Timestamp, datetime)):
        return None if pd.isna(v) else v.strftime("%Y-%m-%d")
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else round(f, 4)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if v is pd.NaT:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def records(df: pd.DataFrame | None, limit: int | None = None) -> list[dict]:
    if df is None or df.empty:
        return []
    d = df.head(limit) if limit else df
    cols = list(d.columns)
    return [{c: _py(v) for c, v in zip(cols, row)} for row in d.itertuples(index=False, name=None)]


# --------------------------------------------------------------------------- in-memory store
class _LRU(OrderedDict):
    def put(self, key, value):
        self[key] = value
        self.move_to_end(key)
        while len(self) > MAX_ITEMS:
            self.popitem(last=False)

    def need(self, key, what):
        if key not in self:
            raise NotFound(f"{what} '{key}' not found (the server keeps only the last {MAX_ITEMS}; re-upload or re-run).")
        self.move_to_end(key)
        return self[key]


DATASETS: _LRU = _LRU()   # id -> {"name", "df", "created"}
ANALYSES: _LRU = _LRU()   # id -> {"res", "dataset_id", "created", "payload"}
_EXPORT_LOCK = threading.Lock()  # matplotlib is not thread-safe


# --------------------------------------------------------------------------- datasets
def _register(df: pd.DataFrame, name: str) -> dict:
    if df is None or df.empty:
        raise BadInput("The file contains no rows.")
    df.columns = [str(c).strip() for c in df.columns]
    ds_id = uuid.uuid4().hex[:10]
    DATASETS.put(ds_id, {"name": name, "df": df, "created": datetime.now().isoformat(timespec="seconds")})
    return dataset_info(ds_id)


def add_upload(data: bytes, filename: str) -> dict:
    name = (filename or "upload.csv").strip()
    if not name.lower().endswith(ALLOWED_EXT):
        raise BadInput(f"Unsupported file type. Use one of: {', '.join(ALLOWED_EXT)}")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise BadInput(f"File is larger than {MAX_UPLOAD_MB} MB.")
    if not data:
        raise BadInput("The uploaded file is empty.")
    try:
        df = load_file(io.BytesIO(data), name)
    except Exception as e:  # pandas raises many different errors for malformed files
        raise BadInput(f"Could not read '{name}': {e}") from e
    return _register(df, name)


def add_sample() -> dict:
    if not SAMPLE_FILE.exists():
        from generate_sample_data import main as gen  # type: ignore
        gen(out=str(SAMPLE_FILE))
    return _register(load_file(str(SAMPLE_FILE)), "sample_reviews.csv (synthetic earbuds)")


def add_text(text: str) -> dict:
    df = reviews_from_text(text or "")
    if df.empty:
        raise BadInput("Paste at least one review (one per line).")
    return _register(df, f"pasted text ({len(df)} lines)")


def dataset_info(ds_id: str) -> dict:
    ds = DATASETS.need(ds_id, "Dataset")
    df: pd.DataFrame = ds["df"]
    cols = []
    for c in df.columns:
        s = df[c]
        cols.append({"name": c, "dtype": str(s.dtype), "unique": int(s.nunique(dropna=True)),
                     "missing": int(s.isna().sum()), "example": _py(s.dropna().iloc[0]) if s.notna().any() else None})
    return {"dataset_id": ds_id, "name": ds["name"], "rows": int(len(df)), "columns": cols,
            "mapping": guess_mapping(df), "preview": records(df.astype(object).where(df.notna(), None), 8)}


def column_values(ds_id: str, col: str) -> dict:
    df: pd.DataFrame = DATASETS.need(ds_id, "Dataset")["df"]
    if col not in df.columns:
        raise BadInput(f"Column '{col}' not in dataset.")
    s = df[col].dropna()
    out = {"column": col, "values": [], "date_min": None, "date_max": None}
    if s.nunique() <= 300:
        out["values"] = sorted(s.astype(str).unique().tolist())
    is_num = pd.api.types.is_numeric_dtype(s)
    d = pd.to_datetime(s, errors="coerce", format="mixed") if not is_num else pd.Series(dtype="datetime64[ns]")
    if len(d) and d.notna().mean() > 0.8:
        out["date_min"], out["date_max"] = _py(d.min()), _py(d.max())
    return out


def presets() -> dict:
    return {"domains": {k: {a: kws for a, kws in v.items()} for k, v in ASPECT_PRESETS.items()},
            "urgent_terms": URGENT_TERMS, "sentiment_engine": S.ENGINE}


# --------------------------------------------------------------------------- analysis
def _none(v):
    return None if v in (None, "", "(none)") else v


def build_config(req: dict) -> AnalysisConfig:
    custom = req.get("custom_aspects") or ""
    custom = parse_custom_aspects(custom) if isinstance(custom, str) else dict(custom)
    return AnalysisConfig(
        text_col=req["text_col"], rating_col=_none(req.get("rating_col")), date_col=_none(req.get("date_col")),
        product_col=_none(req.get("product_col")), title_col=_none(req.get("title_col")),
        domain=req.get("domain") or "general", custom_aspects=custom, n_topics=int(req.get("n_topics") or 6),
        max_rating=float(req.get("max_rating") or 5), products=req.get("products") or None,
        date_from=_none(req.get("date_from")), date_to=_none(req.get("date_to")),
        brand_name=req.get("brand_name") or "Our Product", recent_days=int(req.get("recent_days") or 30))


def analyze(req: dict) -> dict:
    ds = DATASETS.need(req["dataset_id"], "Dataset")
    df = ds["df"]
    cfg = build_config(req)
    for key in ("text_col", "rating_col", "date_col", "product_col", "title_col"):
        col = getattr(cfg, key)
        if col and col not in df.columns:
            raise BadInput(f"Column '{col}' (chosen for {key.replace('_col', '')}) is not in the dataset.")
    if cfg.domain not in ASPECT_PRESETS:
        raise BadInput(f"Unknown industry preset '{cfg.domain}'.")
    t0 = datetime.now()
    try:
        res = run_analysis(df, cfg)
    except ValueError as e:
        raise BadInput(str(e)) from e
    an_id = uuid.uuid4().hex[:10]
    payload = results_payload(res)
    payload.update({"analysis_id": an_id, "dataset_id": req["dataset_id"], "dataset_name": ds["name"],
                    "elapsed_sec": round((datetime.now() - t0).total_seconds(), 2)})
    ANALYSES.put(an_id, {"res": res, "dataset_id": req["dataset_id"], "payload": payload,
                         "created": datetime.now().isoformat(timespec="seconds")})
    return payload


def get_analysis(an_id: str) -> dict:
    return ANALYSES.need(an_id, "Analysis")["payload"]


def _res(an_id: str) -> Results:
    return ANALYSES.need(an_id, "Analysis")["res"]


def _aspect_product_matrix(res: Results) -> dict:
    m, rv = res.mentions, res.reviews
    if m.empty or rv["product"].nunique() < 2:
        return {"products": [], "aspects": [], "cells": []}
    j = m.merge(rv[["review_id", "product"]], on="review_id")
    g = j.groupby(["aspect", "product"])["aspect_sentiment"]
    net = (g.apply(lambda s: ((s == "Positive").mean() - (s == "Negative").mean()) * 100)).round(1)
    n = g.size()
    aspects = res.aspects["aspect"].tolist()
    products = rv["product"].value_counts().index.tolist()[:12]
    cells = [{"aspect": a, "product": p, "net": _py(net.get((a, p))), "n": int(n.get((a, p), 0))}
             for a in aspects for p in products]
    return {"products": products, "aspects": aspects, "cells": cells}


def results_payload(res: Results) -> dict:
    rv = res.reviews
    sent_counts = rv["sentiment"].value_counts()
    rating_dist = []
    if rv["rating"].notna().any():
        rc = rv["rating"].dropna().round().astype(int).value_counts().sort_index()
        rating_dist = [{"rating": int(k), "count": int(v)} for k, v in rc.items()]
    hist, edges = np.histogram(rv["sentiment_score"], bins=20, range=(-1, 1))
    aspects = res.aspects.copy()
    if not aspects.empty:
        aspects["neutral_%"] = (100 - aspects["positive_%"] - aspects["negative_%"]).clip(lower=0).round(2)
    topics = res.topics.copy()
    if not topics.empty:  # add 2 example reviews per theme
        ex = (rv[rv["topic_id"] >= 0].sort_values("sentiment_score")
              .groupby("topic_id")["review_text"].apply(lambda s: [s.iloc[0][:200], s.iloc[-1][:200]] if len(s) > 1 else [s.iloc[0][:200]]))
        topics["examples"] = topics["topic_id"].map(ex)
    cfg = res.config
    return {
        "kpis": {k: _py(v) for k, v in res.kpis.items()},
        "summary": res.summary,
        "recommendations": [{k: _py(v) for k, v in r.items()} for r in res.recommendations],
        "sentiment_counts": {s: int(sent_counts.get(s, 0)) for s in ("Positive", "Neutral", "Negative")},
        "rating_distribution": rating_dist,
        "score_histogram": [{"from": round(float(edges[i]), 2), "to": round(float(edges[i + 1]), 2), "count": int(c)}
                            for i, c in enumerate(hist)],
        "aspects": records(aspects),
        "topics": records(topics),
        "pos_terms": records(res.pos_terms),
        "neg_terms": records(res.neg_terms),
        "trend": records(res.trend),
        "products": records(res.products),
        "aspect_product": _aspect_product_matrix(res),
        "emerging": records(res.emerging),
        "urgent": records(res.urgent, 200),
        "urgent_total": int(len(res.urgent)),
        "mismatches": records(res.mismatches, 200),
        "mismatch_total": int(len(res.mismatches)),
        "config": {"brand_name": cfg.brand_name, "domain": cfg.domain, "n_topics": cfg.n_topics,
                   "max_rating": cfg.max_rating, "recent_days": cfg.recent_days,
                   "aspects_used": list(cfg.aspects().keys()), "has_rating": bool(rv["rating"].notna().any()),
                   "has_date": bool(rv["date"].notna().any()), "has_product": rv["product"].nunique() > 1},
    }


REVIEW_COLS = ["review_id", "date", "product", "rating", "sentiment", "sentiment_score", "text_sentiment",
               "aspects", "topic", "review_text"]


def query_reviews(an_id: str, q: str = "", sentiment: str = "", product: str = "", aspect: str = "",
                  topic: str = "", sort: str = "score_asc", page: int = 1, page_size: int = 25) -> dict:
    rv = _res(an_id).reviews
    v = rv
    if sentiment:
        v = v[v["sentiment"].isin([s.strip().title() for s in sentiment.split(",") if s.strip()])]
    if product:
        v = v[v["product"] == product]
    if aspect:
        v = v[v["aspects"].str.split(", ").map(lambda xs: aspect in xs)]
    if topic not in ("", None):
        v = v[v["topic"] == topic]
    if q:
        v = v[v["clean_text"].str.contains(q, case=False, regex=False)]
    order = {"score_asc": ("sentiment_score", True), "score_desc": ("sentiment_score", False),
             "date_desc": ("date", False), "date_asc": ("date", True), "rating_asc": ("rating", True),
             "rating_desc": ("rating", False)}.get(sort, ("sentiment_score", True))
    v = v.sort_values(order[0], ascending=order[1], na_position="last")
    page_size = max(5, min(int(page_size), 200))
    total = int(len(v))
    pages = max(1, math.ceil(total / page_size))
    page = max(1, min(int(page), pages))
    chunk = v.iloc[(page - 1) * page_size: page * page_size][REVIEW_COLS]
    return {"total": total, "page": page, "pages": pages, "page_size": page_size, "rows": records(chunk)}


def query_mentions(an_id: str, aspect: str, sentiment: str = "", limit: int = 30) -> dict:
    res = _res(an_id)
    m = res.mentions
    if m.empty:
        return {"aspect": aspect, "total": 0, "rows": []}
    m = m[m["aspect"] == aspect]
    if sentiment:
        m = m[m["aspect_sentiment"] == sentiment.title()]
    m = m.merge(res.reviews[["review_id", "product", "rating", "date"]], on="review_id", how="left")
    asc = sentiment.title() != "Positive"
    total = int(len(m))
    # collapse identical quotes so the list shows distinct opinions, with how often each was said
    key = m["snippet"].str.lower().str.strip(" .!?")
    m = m.assign(times=key.map(key.value_counts())).loc[~key.duplicated()]
    m = m.sort_values(["aspect_score", "times"], ascending=[asc, False])
    return {"aspect": aspect, "total": total, "distinct": int(len(m)), "rows": records(m, max(1, min(int(limit), 300)))}


# --------------------------------------------------------------------------- exports
def _slug(s: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in s).strip("_").lower() or "voc"


def export(an_id: str, fmt: str) -> tuple[bytes, str, str]:
    """Return (bytes, media_type, filename)."""
    res = _res(an_id)
    base = f"voc_{_slug(res.config.brand_name)}_{datetime.now():%Y%m%d_%H%M}"
    if fmt == "html":
        with _EXPORT_LOCK:
            charts = {n: fig_to_png(fn(res)) for n, fn in ALL_CHARTS.items()}
        return html_report(res, charts).encode("utf-8"), "text/html; charset=utf-8", base + "_report.html"
    if fmt == "xlsx":
        return excel_bytes(res), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", base + ".xlsx"
    if fmt == "csv":
        csv = res.reviews.drop(columns=["clean_text"]).to_csv(index=False)
        return csv.encode("utf-8"), "text/csv; charset=utf-8", base + "_scored_reviews.csv"
    if fmt == "json":
        p = dict(get_analysis(an_id))
        return json.dumps(p, indent=2, default=str).encode("utf-8"), "application/json", base + "_insights.json"
    raise BadInput("Format must be one of: html, xlsx, csv, json")


def save_to_disk(an_id: str) -> dict:
    res = _res(an_id)
    out = OUTPUT_DIR / f"{_slug(res.config.brand_name)}_{datetime.now():%Y%m%d_%H%M%S}"
    with _EXPORT_LOCK:
        files = export_all(res, out)
    return {"folder": str(out), "files": files}


# --------------------------------------------------------------------------- live single-review scorer
def score_single(text: str, domain: str = "general", custom_aspects: str = "", rating: float | None = None,
                 max_rating: float = 5.0) -> dict:
    text = clean_text(text)
    if not text:
        raise BadInput("Type a review to analyse.")
    aspects = dict(ASPECT_PRESETS.get(domain, ASPECT_PRESETS["general"]))
    aspects.update(parse_custom_aspects(custom_aspects))
    ts = S.score_text(text)
    final = S.blend_with_rating(ts, rating, max_rating) if rating is not None else ts
    one = pd.DataFrame({"review_id": [1], "clean_text": [text]})
    m = extract_aspects(one, aspects)
    clauses = []
    for sent in split_sentences(text):
        for cl in split_clauses(sent):
            sc = S.score_text(cl)
            hits = m.loc[m["snippet"] == cl, "aspect"].unique().tolist() if not m.empty else []
            clauses.append({"text": cl, "score": round(sc, 3), "sentiment": S.label(sc), "aspects": hits})
    flags = sorted({h.lower() for h in _URGENT_RE.findall(text)})
    by_aspect = []
    if not m.empty:
        for a, g in m.groupby("aspect"):
            sc = float(g["aspect_score"].mean())
            by_aspect.append({"aspect": a, "score": round(sc, 3), "sentiment": S.label(sc)})
    return {"text_sentiment": round(ts, 3), "sentiment_score": round(final, 3), "sentiment": S.label(final),
            "clauses": clauses, "aspects": by_aspect, "urgent_flags": flags,
            "needs_follow_up": bool(flags) and final < -0.05, "engine": S.ENGINE}
