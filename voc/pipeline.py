"""End-to-end Voice-of-Customer pipeline: load -> clean -> score -> aspects -> topics -> insights."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import sentiment as S
from .aspects import extract_aspects, summarize_aspects
from .config import ASPECT_PRESETS, URGENT_TERMS, RECOMMENDATION_TEMPLATES
from .text import clean_text, normalize_for_model
from .topics import discover_topics, distinctive_keywords

TEXT_HINTS = ["review_text", "review", "text", "comment", "comments", "feedback", "body", "content", "review_body"]
RATING_HINTS = ["rating", "stars", "star_rating", "score", "overall"]
DATE_HINTS = ["date", "review_date", "created_at", "timestamp", "time"]
PRODUCT_HINTS = ["product", "product_name", "asin", "item", "sku", "product_id", "brand"]
TITLE_HINTS = ["title", "summary", "headline", "review_title"]


# --------------------------------------------------------------------------- inputs
def load_file(path_or_buffer, name: str | None = None) -> pd.DataFrame:
    """Read CSV / TSV / Excel / JSON / plain-text (one review per line)."""
    name = (name or str(path_or_buffer)).lower()
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(path_or_buffer)
    if name.endswith(".json") or name.endswith(".jsonl"):
        return pd.read_json(path_or_buffer, lines=name.endswith(".jsonl"))
    if name.endswith(".txt"):
        raw = path_or_buffer.read().decode("utf-8", "ignore") if hasattr(path_or_buffer, "read") else Path(path_or_buffer).read_text("utf-8", "ignore")
        return reviews_from_text(raw)
    sep = "\t" if name.endswith(".tsv") else None
    try:
        return pd.read_csv(path_or_buffer, sep=sep, engine="python", encoding="utf-8")
    except UnicodeDecodeError:
        if hasattr(path_or_buffer, "seek"):
            path_or_buffer.seek(0)
        return pd.read_csv(path_or_buffer, sep=sep, engine="python", encoding="latin-1")


def reviews_from_text(raw: str) -> pd.DataFrame:
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    return pd.DataFrame({"review_text": lines})


def guess_column(columns, hints):
    lower = {c.lower().strip(): c for c in columns}
    for h in hints:
        if h in lower:
            return lower[h]
    for h in hints:
        for lc, c in lower.items():
            if h in lc:
                return c
    return None


def guess_mapping(df: pd.DataFrame) -> dict:
    cols = list(df.columns)
    text = guess_column(cols, TEXT_HINTS)
    if text is None:  # fall back to the column with the longest average strings
        obj = [c for c in cols if df[c].dtype == object or str(df[c].dtype).startswith("str")]
        if obj:
            text = max(obj, key=lambda c: df[c].astype(str).str.len().mean())
    return {
        "text": text,
        "rating": guess_column(cols, RATING_HINTS),
        "date": guess_column(cols, DATE_HINTS),
        "product": guess_column(cols, PRODUCT_HINTS),
        "title": guess_column(cols, TITLE_HINTS),
    }


@dataclass
class AnalysisConfig:
    text_col: str
    rating_col: str | None = None
    date_col: str | None = None
    product_col: str | None = None
    title_col: str | None = None
    domain: str = "electronics"
    custom_aspects: dict = field(default_factory=dict)
    n_topics: int = 6
    max_rating: float = 5.0
    products: list | None = None          # filter to these products
    date_from: str | None = None
    date_to: str | None = None
    brand_name: str = "Our Product"
    recent_days: int = 30                 # window for "emerging issues"

    def aspects(self) -> dict:
        base = dict(ASPECT_PRESETS.get(self.domain, ASPECT_PRESETS["general"]))
        base.update(self.custom_aspects or {})
        return base


@dataclass
class Results:
    reviews: pd.DataFrame
    mentions: pd.DataFrame
    aspects: pd.DataFrame
    topics: pd.DataFrame
    pos_terms: pd.DataFrame
    neg_terms: pd.DataFrame
    trend: pd.DataFrame
    products: pd.DataFrame
    emerging: pd.DataFrame
    urgent: pd.DataFrame
    mismatches: pd.DataFrame
    kpis: dict
    summary: list
    recommendations: list
    config: AnalysisConfig


# --------------------------------------------------------------------------- core
def prepare(df: pd.DataFrame, cfg: AnalysisConfig) -> pd.DataFrame:
    if cfg.text_col not in df.columns:
        raise ValueError(f"Text column '{cfg.text_col}' not found. Available: {list(df.columns)}")
    out = pd.DataFrame(index=df.index)
    text = df[cfg.text_col].map(clean_text)
    if cfg.title_col and cfg.title_col in df.columns:
        title = df[cfg.title_col].map(clean_text)
        # prepend the title unless the body already starts with it (common in exports)
        starts = [t.lower().strip(" .!?") != "" and b.lower().startswith(t.lower().strip(" .!?")) for t, b in zip(title, text)]
        text = np.where((title.str.len() > 0) & ~np.array(starts, dtype=bool), title + ". " + text, text)
        text = pd.Series(text, index=df.index)
    out["review_text"] = df[cfg.text_col].astype(str)
    out["clean_text"] = text
    out["rating"] = pd.to_numeric(df[cfg.rating_col], errors="coerce") if cfg.rating_col else np.nan
    if cfg.date_col:
        out["date"] = pd.to_datetime(df[cfg.date_col], errors="coerce", format="mixed", dayfirst=False)
    else:
        out["date"] = pd.NaT
    out["product"] = df[cfg.product_col].astype(str) if cfg.product_col else cfg.brand_name

    out = out[out["clean_text"].str.len() > 2]
    out = out.drop_duplicates(subset=["clean_text", "product"])
    if cfg.products:
        out = out[out["product"].isin([str(p) for p in cfg.products])]
    if cfg.date_from:
        out = out[out["date"] >= pd.Timestamp(cfg.date_from)]
    if cfg.date_to:
        out = out[out["date"] <= pd.Timestamp(cfg.date_to)]
    out = out.reset_index(drop=True)
    out.insert(0, "review_id", np.arange(1, len(out) + 1))
    return out


def run_analysis(df: pd.DataFrame, cfg: AnalysisConfig) -> Results:
    rv = prepare(df, cfg)
    if rv.empty:
        raise ValueError("No reviews left to analyse after cleaning / filtering.")

    # 1. Sentiment
    rv["text_sentiment"] = rv["clean_text"].map(S.score_text).round(4)
    rv["sentiment_score"] = [round(S.blend_with_rating(t, r, cfg.max_rating), 4)
                             for t, r in zip(rv["text_sentiment"], rv["rating"])]
    rv["sentiment"] = rv["sentiment_score"].map(S.label)
    rv["word_count"] = rv["clean_text"].str.split().str.len()

    # 2. Aspects
    mentions = extract_aspects(rv, cfg.aspects())
    aspects = summarize_aspects(mentions, len(rv))
    if not mentions.empty:
        per_review = mentions.groupby("review_id")["aspect"].apply(lambda s: ", ".join(sorted(set(s))))
        rv["aspects"] = rv["review_id"].map(per_review).fillna("")
    else:
        rv["aspects"] = ""

    # 3. Topics + keywords
    model_docs = rv["clean_text"].map(normalize_for_model).tolist()
    topics, assign = discover_topics(model_docs, cfg.n_topics)
    rv["topic_id"] = assign
    if not topics.empty:
        lbl = dict(zip(topics["topic_id"], topics["topic_label"]))
        rv["topic"] = rv["topic_id"].map(lbl).fillna("(unassigned)")
        tstats = rv[rv["topic_id"] >= 0].groupby("topic_id").agg(
            reviews=("review_id", "count"), avg_sentiment=("sentiment_score", "mean"),
            negative_pct=("sentiment", lambda s: (s == "Negative").mean() * 100),
            avg_rating=("rating", "mean"))
        topics = topics.merge(tstats.reset_index(), on="topic_id", how="left").round(3)
        topics = topics.sort_values("reviews", ascending=False).reset_index(drop=True)
    else:
        rv["topic"] = "(unassigned)"
    docs = pd.Series(model_docs)
    pos_terms, neg_terms = distinctive_keywords(docs[rv["sentiment"] == "Positive"].tolist(),
                                                docs[rv["sentiment"] == "Negative"].tolist())

    # 4. Trend, products, emerging issues, urgent, mismatches
    trend = _trend(rv)
    products = _products(rv, mentions)
    emerging = _emerging(rv, mentions, cfg.recent_days)
    urgent = _urgent(rv)
    mismatches = _mismatches(rv, cfg.max_rating)

    kpis = _kpis(rv, mentions)
    summary, recs = _narrative(kpis, aspects, mentions, emerging, urgent, products, cfg)
    return Results(rv, mentions, aspects, topics, pos_terms, neg_terms, trend, products, emerging,
                   urgent, mismatches, kpis, summary, recs, cfg)


# --------------------------------------------------------------------------- insight helpers
def _kpis(rv: pd.DataFrame, mentions: pd.DataFrame) -> dict:
    vc = rv["sentiment"].value_counts(normalize=True) * 100
    has_rating = rv["rating"].notna().any()
    k = {
        "total_reviews": int(len(rv)),
        "products": int(rv["product"].nunique()),
        "positive_pct": round(float(vc.get("Positive", 0)), 1),
        "neutral_pct": round(float(vc.get("Neutral", 0)), 1),
        "negative_pct": round(float(vc.get("Negative", 0)), 1),
        "avg_sentiment": round(float(rv["sentiment_score"].mean()), 3),
        "avg_rating": round(float(rv["rating"].mean()), 2) if has_rating else None,
        "csat_pct": round(float((rv["rating"] >= 4).sum() / rv["rating"].notna().sum() * 100), 1) if has_rating else None,
        "avg_words": round(float(rv["word_count"].mean()), 1),
        "aspect_coverage_pct": round(float(mentions["review_id"].nunique() / len(rv) * 100), 1) if not mentions.empty else 0.0,
        "sentiment_engine": S.ENGINE,
    }
    k["net_sentiment"] = round(k["positive_pct"] - k["negative_pct"], 1)
    if rv["date"].notna().any():
        k["date_range"] = f"{rv['date'].min():%d %b %Y} - {rv['date'].max():%d %b %Y}"
    return k


def _trend(rv: pd.DataFrame) -> pd.DataFrame:
    d = rv.dropna(subset=["date"])
    if d.empty:
        return pd.DataFrame(columns=["month", "reviews", "avg_sentiment", "avg_rating", "negative_pct"])
    d = d.assign(month=d["date"].dt.to_period("M").dt.to_timestamp())
    t = d.groupby("month").agg(reviews=("review_id", "count"), avg_sentiment=("sentiment_score", "mean"),
                               avg_rating=("rating", "mean"),
                               negative_pct=("sentiment", lambda s: (s == "Negative").mean() * 100))
    return t.round(3).reset_index()


def _products(rv: pd.DataFrame, mentions: pd.DataFrame) -> pd.DataFrame:
    p = rv.groupby("product").agg(
        reviews=("review_id", "count"), avg_rating=("rating", "mean"), avg_sentiment=("sentiment_score", "mean"),
        positive_pct=("sentiment", lambda s: (s == "Positive").mean() * 100),
        negative_pct=("sentiment", lambda s: (s == "Negative").mean() * 100))
    p["net_sentiment"] = p["positive_pct"] - p["negative_pct"]
    if not mentions.empty:
        m = mentions.merge(rv[["review_id", "product"]], on="review_id")
        neg = m[m["aspect_sentiment"] == "Negative"].groupby(["product", "aspect"]).size()
        pos = m[m["aspect_sentiment"] == "Positive"].groupby(["product", "aspect"]).size()
        p["top_complaint"] = neg.groupby(level=0).idxmax().map(lambda x: x[1]) if not neg.empty else ""
        p["top_praise"] = pos.groupby(level=0).idxmax().map(lambda x: x[1]) if not pos.empty else ""
    return p.reset_index().sort_values("reviews", ascending=False).round(2).fillna("")


def _emerging(rv: pd.DataFrame, mentions: pd.DataFrame, recent_days: int) -> pd.DataFrame:
    cols = ["aspect", "recent_neg_rate_%", "baseline_neg_rate_%", "change_x", "recent_neg_mentions"]
    d = rv.dropna(subset=["date"])
    if d.empty or mentions.empty:
        return pd.DataFrame(columns=cols)
    end = d["date"].max()
    cut = end - pd.Timedelta(days=recent_days)
    base_start = cut - pd.Timedelta(days=recent_days * 3)
    recent_ids = set(d.loc[d["date"] > cut, "review_id"])
    base_ids = set(d.loc[(d["date"] <= cut) & (d["date"] > base_start), "review_id"])
    if len(recent_ids) < 10 or len(base_ids) < 10:
        return pd.DataFrame(columns=cols)
    neg = mentions[mentions["aspect_sentiment"] == "Negative"].drop_duplicates(["review_id", "aspect"])
    rows = []
    for a, g in neg.groupby("aspect"):
        r = g["review_id"].isin(recent_ids).sum()
        b = g["review_id"].isin(base_ids).sum()
        rr, br = r / len(recent_ids) * 100, b / len(base_ids) * 100
        change = rr / br if br > 0 else (np.inf if rr > 0 else 0)
        if r >= 5 and change >= 1.5:
            rows.append({"aspect": a, "recent_neg_rate_%": round(rr, 1), "baseline_neg_rate_%": round(br, 1),
                         "change_x": round(change, 2) if np.isfinite(change) else 99.0, "recent_neg_mentions": int(r)})
    return pd.DataFrame(rows, columns=cols).sort_values("change_x", ascending=False).reset_index(drop=True)


_URGENT_RE = re.compile(r"\b(?:" + "|".join(re.escape(t) for t in URGENT_TERMS) + r")\b", re.I)


def _urgent(rv: pd.DataFrame) -> pd.DataFrame:
    hits = rv["clean_text"].str.findall(_URGENT_RE).map(lambda x: ", ".join(sorted({h.lower() for h in x})))
    mask = (hits.str.len() > 0) & (rv["sentiment_score"] < -0.05)
    u = rv.loc[mask, ["review_id", "product", "date", "rating", "sentiment_score", "review_text"]].copy()
    u.insert(1, "flags", hits[mask])
    return u.sort_values("sentiment_score").reset_index(drop=True)


def _mismatches(rv: pd.DataFrame, max_rating: float) -> pd.DataFrame:
    hi = rv["rating"] >= max_rating - 1
    lo = rv["rating"] <= 2
    m = (hi & (rv["text_sentiment"] <= -0.3)) | (lo & (rv["text_sentiment"] >= 0.5))
    cols = ["review_id", "product", "rating", "text_sentiment", "review_text"]
    return rv.loc[m, cols].reset_index(drop=True)


def _narrative(k, aspects, mentions, emerging, urgent, products, cfg):
    s = []
    s.append(f"Analysed {k['total_reviews']:,} reviews across {k['products']} product(s)"
             + (f" ({k['date_range']})." if k.get("date_range") else "."))
    tone = "positive" if k["net_sentiment"] > 20 else "mixed" if k["net_sentiment"] > -10 else "negative"
    s.append(f"Overall customer voice is {tone}: {k['positive_pct']}% positive, {k['neutral_pct']}% neutral, "
             f"{k['negative_pct']}% negative (net sentiment {k['net_sentiment']:+}).")
    if k.get("avg_rating") is not None:
        s.append(f"Average rating is {k['avg_rating']}/{cfg.max_rating:g}; {k['csat_pct']}% of reviewers gave 4+ stars (CSAT proxy).")
    recs = []
    if not aspects.empty:
        pains = aspects[aspects["negative_%"] >= 25].head(3)
        if not pains.empty:
            s.append("Biggest pain points: " + "; ".join(
                f"{r.aspect} ({r['negative_%']:.0f}% negative, mentioned in {r['share_of_reviews_%']:.0f}% of reviews)"
                for _, r in pains.iterrows()) + ".")
        delights = aspects.assign(pos_vol=aspects["reviews"] * aspects["positive_%"]).sort_values("pos_vol", ascending=False)
        # an aspect already flagged as a pain point should not also be "what customers love"
        delights = delights[(delights["positive_%"] >= 50) & ~delights["aspect"].isin(pains["aspect"])].head(3)
        if not delights.empty:
            s.append("What customers love: " + ", ".join(
                f"{r.aspect} ({r['positive_%']:.0f}% positive)" for _, r in delights.iterrows()) + ".")
        for _, r in pains.iterrows():
            tmpl = RECOMMENDATION_TEMPLATES.get(r.aspect, RECOMMENDATION_TEMPLATES["default"])
            ex = mentions[(mentions["aspect"] == r.aspect)].nsmallest(1, "aspect_score")["snippet"]
            recs.append({"priority": len(recs) + 1, "aspect": r.aspect, "priority_score": r.priority_score,
                         "action": tmpl.format(aspect=r.aspect),
                         "evidence": f"\"{ex.iloc[0][:160]}\"" if not ex.empty else ""})
        if not delights.empty:
            recs.append({"priority": len(recs) + 1, "aspect": delights.iloc[0].aspect, "priority_score": 0,
                         "action": f"Amplify '{delights.iloc[0].aspect}' in marketing copy, listings and ads - it is the strongest praise driver.",
                         "evidence": ""})
    if not emerging.empty:
        e = emerging.iloc[0]
        s.append(f"Emerging issue: negative '{e.aspect}' mentions rose {e.change_x}x in the last {cfg.recent_days} days "
                 f"({e['baseline_neg_rate_%']}% -> {e['recent_neg_rate_%']}% of reviews).")
        recs.insert(0, {"priority": 0, "aspect": e.aspect, "priority_score": float(e.change_x),
                        "action": f"URGENT trend: '{e.aspect}' complaints are accelerating - check recent batches, releases or vendor changes.",
                        "evidence": ""})
    if not urgent.empty:
        s.append(f"{len(urgent)} review(s) contain risk keywords (refund, fraud, safety, etc.) and need direct follow-up.")
        recs.append({"priority": len(recs) + 1, "aspect": "Escalations", "priority_score": len(urgent),
                     "action": f"Respond personally to the {len(urgent)} flagged high-risk reviews within 24-48h.",
                     "evidence": ""})
    if len(products) > 1 and "net_sentiment" in products:
        best = products.sort_values("net_sentiment", ascending=False).iloc[0]
        worst = products.sort_values("net_sentiment").iloc[0]
        s.append(f"Best-perceived product: {best['product']} (net {best.net_sentiment:+.0f}); "
                 f"weakest: {worst['product']} (net {worst.net_sentiment:+.0f}).")
    for i, r in enumerate(recs, 1):
        r["priority"] = i
    return s, recs
