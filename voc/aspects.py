"""Aspect-based sentiment: which product attributes customers talk about, and how they feel."""
import re

import pandas as pd

from .sentiment import score_text, label
from .text import split_sentences, split_clauses


GENERIC_KEYWORDS = {"quality", "time", "use", "service"}


def parse_custom_aspects(spec: str) -> dict:
    """Parse lines like 'Battery: battery, charge, charging' into {aspect: [kw,...]}."""
    out = {}
    for line in (spec or "").splitlines():
        if ":" not in line:
            continue
        name, kws = line.split(":", 1)
        kws = [k.strip().lower() for k in kws.split(",") if k.strip()]
        if name.strip() and kws:
            out[name.strip()] = kws
    return out


def _compile(aspects: dict):
    return {
        a: re.compile(r"\b(?:" + "|".join(re.escape(k) for k in sorted(kws, key=len, reverse=True)) + r")\b", re.I)
        for a, kws in aspects.items()
    }


def extract_aspects(df: pd.DataFrame, aspects: dict, text_col: str = "clean_text", id_col: str = "review_id") -> pd.DataFrame:
    """Return one row per (review, aspect, clause) mention with clause-level sentiment."""
    patterns = _compile(aspects)
    rows = []
    for rid, text in zip(df[id_col], df[text_col]):
        for sent in split_sentences(text):
            for clause in split_clauses(sent):
                found = {a: {m.lower() for m in p.findall(clause)} for a, p in patterns.items()}
                found = {a: kws for a, kws in found.items() if kws}
                if not found:
                    continue
                # "sound quality is great" is about Sound, not Build Quality: drop aspects matched only
                # by a generic word when a more specific aspect is also present in the clause
                specific = [a for a, kws in found.items() if not kws <= GENERIC_KEYWORDS]
                hit = specific or list(found)
                s = score_text(clause)
                for a in hit:
                    rows.append({id_col: rid, "aspect": a, "snippet": clause, "aspect_score": s,
                                 "aspect_sentiment": label(s)})
    return pd.DataFrame(rows, columns=[id_col, "aspect", "snippet", "aspect_score", "aspect_sentiment"])


def summarize_aspects(mentions: pd.DataFrame, n_reviews: int) -> pd.DataFrame:
    if mentions.empty:
        return pd.DataFrame(columns=["aspect", "mentions", "share_of_reviews_%", "positive_%", "negative_%",
                                     "avg_score", "net_sentiment", "priority_score"])
    g = mentions.groupby("aspect")
    summ = pd.DataFrame({
        "mentions": g.size(),
        "reviews": g["review_id"].nunique(),
        "positive_%": g["aspect_sentiment"].apply(lambda s: (s == "Positive").mean() * 100),
        "negative_%": g["aspect_sentiment"].apply(lambda s: (s == "Negative").mean() * 100),
        "avg_score": g["aspect_score"].mean(),
    })
    summ["share_of_reviews_%"] = summ["reviews"] / max(n_reviews, 1) * 100
    summ["net_sentiment"] = summ["positive_%"] - summ["negative_%"]
    # Priority = how often it comes up x how negative it is (0-100 scale)
    summ["priority_score"] = (summ["share_of_reviews_%"] * summ["negative_%"] / 100).round(2)
    summ = summ.reset_index().sort_values("priority_score", ascending=False)
    cols = ["aspect", "mentions", "reviews", "share_of_reviews_%", "positive_%", "negative_%",
            "avg_score", "net_sentiment", "priority_score"]
    return summ[cols].round(2).reset_index(drop=True)
