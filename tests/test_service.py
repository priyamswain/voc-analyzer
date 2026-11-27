"""Backend logic tests (no web server needed):  python -m pytest -q"""
import json

import pytest

from backend import service as svc
from voc.aspects import extract_aspects
from voc.config import ASPECT_PRESETS
import pandas as pd

FULL = dict(text_col="review_text", rating_col="rating", date_col="review_date", product_col="product_name",
            title_col="review_title", domain="electronics")


@pytest.fixture(scope="module")
def sample():
    ds = svc.add_sample()
    res = svc.analyze({"dataset_id": ds["dataset_id"], **FULL})
    return ds, res


def test_dataset_info_guesses_columns(sample):
    ds, _ = sample
    assert ds["rows"] == 1500
    assert ds["mapping"]["text"] == "review_text" and ds["mapping"]["rating"] == "rating"
    assert len(ds["preview"]) == 8


def test_payload_is_strict_json(sample):
    _, res = sample
    json.dumps(res, allow_nan=False)  # NaN / numpy types would raise here
    for key in ("kpis", "summary", "recommendations", "aspects", "topics", "trend", "products", "urgent"):
        assert res[key], key


def test_kpis_are_consistent(sample):
    _, res = sample
    k = res["kpis"]
    assert abs(k["positive_pct"] + k["neutral_pct"] + k["negative_pct"] - 100) < 0.5
    assert sum(res["sentiment_counts"].values()) == k["total_reviews"]


def test_finds_planted_battery_issue(sample):
    _, res = sample
    assert any(e["aspect"] == "Battery" for e in res["emerging"])
    pains = [r["aspect"] for r in res["recommendations"][:3]]
    assert "Battery" in pains


def test_pain_point_not_also_praised(sample):
    _, res = sample
    love = next(s for s in res["summary"] if s.startswith("What customers love"))
    pain = next(s for s in res["summary"] if s.startswith("Biggest pain points"))
    for aspect in ("Battery", "Build Quality", "Price / Value"):
        assert not (aspect in pain and aspect in love)


def test_review_query_filters_and_pages(sample):
    _, res = sample
    r = svc.query_reviews(res["analysis_id"], q="battery", sentiment="Negative", page=1, page_size=10)
    assert r["total"] > 0 and len(r["rows"]) <= 10
    assert all(row["sentiment"] == "Negative" for row in r["rows"])
    assert all("battery" in row["review_text"].lower() for row in r["rows"])
    last = svc.query_reviews(res["analysis_id"], page=10_000)
    assert last["page"] == last["pages"]


def test_mentions_are_deduplicated(sample):
    _, res = sample
    m = svc.query_mentions(res["analysis_id"], "Battery", "Negative", 50)
    snippets = [r["snippet"].lower().strip(" .!?") for r in m["rows"]]
    assert len(snippets) == len(set(snippets))
    assert m["total"] >= sum(r["times"] for r in m["rows"])


def test_filters_by_product_and_date(sample):
    ds, _ = sample
    res = svc.analyze({"dataset_id": ds["dataset_id"], **FULL, "products": ["SonicPods Pro"], "date_from": "2026-06-01"})
    assert res["kpis"]["products"] == 1
    assert res["kpis"]["date_range"].startswith("01 Jun 2026") or "Jun 2026" in res["kpis"]["date_range"]


@pytest.mark.parametrize("fmt", ["csv", "json", "xlsx", "html"])
def test_exports(sample, fmt):
    _, res = sample
    data, media, name = svc.export(res["analysis_id"], fmt)
    assert len(data) > 1000 and name.endswith({"csv": ".csv", "json": ".json", "xlsx": ".xlsx", "html": ".html"}[fmt])


def test_text_only_input_works():
    ds = svc.add_text("great sound\nbattery is bad and I want a refund\nokay product, delivery late")
    res = svc.analyze({"dataset_id": ds["dataset_id"], "text_col": "review_text"})
    assert res["kpis"]["total_reviews"] == 3 and res["kpis"]["avg_rating"] is None
    assert res["urgent_total"] == 1


def test_upload_csv_and_bad_inputs():
    ds = svc.add_upload(b"comment,stars\nlove it\t,5\nbroke after a day,1\n", "mine.csv")
    assert ds["mapping"]["text"] == "comment" and ds["mapping"]["rating"] == "stars"
    with pytest.raises(svc.BadInput):
        svc.add_upload(b"x", "file.pdf")
    with pytest.raises(svc.BadInput):
        svc.analyze({"dataset_id": ds["dataset_id"], "text_col": "missing"})
    with pytest.raises(svc.NotFound):
        svc.get_analysis("does-not-exist")


def test_live_score_splits_clauses():
    r = svc.score_single("Sound quality is superb but the battery drains in 2 hours and I want a refund", "electronics")
    aspects = {a["aspect"]: a["sentiment"] for a in r["aspects"]}
    assert aspects["Sound / Audio"] == "Positive" and aspects["Battery"] == "Negative"
    assert "Build Quality" not in aspects          # "sound quality" is about sound
    assert r["needs_follow_up"] and "refund" in r["urgent_flags"]


def test_generic_keyword_still_counts_alone():
    df = pd.DataFrame({"review_id": [1], "clean_text": ["The quality is poor"]})
    m = extract_aspects(df, ASPECT_PRESETS["electronics"])
    assert list(m["aspect"]) == ["Build Quality"]
