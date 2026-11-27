"""Unsupervised theme discovery with TF-IDF + NMF (fast, CPU-only, scikit-learn)."""
import numpy as np
import pandas as pd
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer, CountVectorizer

_NEG_WORDS = {"not", "no", "nor", "never", "cannot"}


def discover_topics(docs, n_topics: int = 6, n_terms: int = 8, random_state: int = 42):
    """Return (topic_table, per-document topic id array). Handles small datasets gracefully."""
    docs = [d if isinstance(d, str) else "" for d in docs]
    non_empty = sum(1 for d in docs if d.strip())
    if non_empty < 10:
        return pd.DataFrame(columns=["topic_id", "topic_label", "top_terms"]), np.full(len(docs), -1)

    min_df = 2 if non_empty >= 50 else 1
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=min_df, max_df=0.6, max_features=5000, sublinear_tf=True)
    try:
        X = vec.fit_transform(docs)
    except ValueError:
        return pd.DataFrame(columns=["topic_id", "topic_label", "top_terms"]), np.full(len(docs), -1)

    n_topics = max(2, min(n_topics, X.shape[1] - 1, non_empty // 5 or 2))
    model = NMF(n_components=n_topics, init="nndsvda", random_state=random_state, max_iter=400)
    W = model.fit_transform(X)
    terms = np.array(vec.get_feature_names_out())

    rows = []
    for k, comp in enumerate(model.components_):
        top = terms[comp.argsort()[::-1][:n_terms]]
        label = []
        for t in top:  # skip terms that overlap ones already chosen ("build" vs "build quality")
            if t in _NEG_WORDS:  # a bare "not" says nothing about the theme ("not happy" is fine)
                continue
            if not any(t in l or l in t for l in label):
                label.append(t)
            if len(label) == 3:
                break
        rows.append({"topic_id": k, "topic_label": " / ".join(label), "top_terms": ", ".join(top)})
    assign = np.where(W.max(axis=1) > 1e-6, W.argmax(axis=1), -1)
    return pd.DataFrame(rows), assign


def distinctive_keywords(pos_docs, neg_docs, top_n: int = 15, ngram=(1, 2)):
    """Terms most characteristic of positive vs negative reviews (smoothed log-odds ratio)."""
    pos_docs = [d for d in pos_docs if d.strip()]
    neg_docs = [d for d in neg_docs if d.strip()]
    if not pos_docs or not neg_docs:
        return pd.DataFrame(columns=["term", "count", "log_odds"]), pd.DataFrame(columns=["term", "count", "log_odds"])
    min_df = 3 if len(pos_docs) + len(neg_docs) > 200 else 1
    cv = CountVectorizer(ngram_range=ngram, min_df=min_df)
    cv.fit(pos_docs + neg_docs)
    terms = cv.get_feature_names_out()
    p = np.asarray(cv.transform(pos_docs).sum(axis=0)).ravel() + 0.5
    n = np.asarray(cv.transform(neg_docs).sum(axis=0)).ravel() + 0.5
    lo = np.log(p / p.sum()) - np.log(n / n.sum())
    df = pd.DataFrame({"term": terms, "pos_count": p - 0.5, "neg_count": n - 0.5, "log_odds": lo})
    pos = df.sort_values("log_odds", ascending=False).head(top_n)
    neg = df.sort_values("log_odds").head(top_n)
    pos = pos.assign(count=pos["pos_count"].astype(int), log_odds=pos["log_odds"].round(3))[["term", "count", "log_odds"]]
    neg = neg.assign(count=neg["neg_count"].astype(int), log_odds=(-neg["log_odds"]).round(3))[["term", "count", "log_odds"]]
    return pos.reset_index(drop=True), neg.reset_index(drop=True)
