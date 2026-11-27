"""Exports: CSVs, a multi-sheet Excel workbook, PNG charts and a self-contained HTML report."""
from __future__ import annotations

import base64
import html
import io
import json
from datetime import datetime
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from .charts import ALL_CHARTS


def fig_to_png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", dpi=130)
    plt.close(fig)
    return buf.getvalue()


def excel_bytes(res) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame({"Executive summary": res.summary}).to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame([res.kpis]).T.rename(columns={0: "value"}).to_excel(xw, sheet_name="KPIs")
        pd.DataFrame(res.recommendations).to_excel(xw, sheet_name="Recommendations", index=False)
        res.aspects.to_excel(xw, sheet_name="Aspects", index=False)
        res.topics.to_excel(xw, sheet_name="Topics", index=False)
        res.products.to_excel(xw, sheet_name="Products", index=False)
        res.trend.to_excel(xw, sheet_name="Monthly trend", index=False)
        res.emerging.to_excel(xw, sheet_name="Emerging issues", index=False)
        res.pos_terms.to_excel(xw, sheet_name="Praise keywords", index=False)
        res.neg_terms.to_excel(xw, sheet_name="Complaint keywords", index=False)
        res.urgent.to_excel(xw, sheet_name="Urgent reviews", index=False)
        res.mismatches.to_excel(xw, sheet_name="Rating mismatches", index=False)
        res.mentions.to_excel(xw, sheet_name="Aspect mentions", index=False)
        res.reviews.drop(columns=["clean_text"]).to_excel(xw, sheet_name="Scored reviews", index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in list(col)[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 70)
    return buf.getvalue()


def _table(df: pd.DataFrame, max_rows=15) -> str:
    if df is None or df.empty:
        return "<p class='muted'>Nothing to show.</p>"
    d = df.head(max_rows).copy()
    for c in d.columns:
        if pd.api.types.is_datetime64_any_dtype(d[c]):
            d[c] = d[c].dt.strftime("%Y-%m-%d")
    return d.to_html(index=False, classes="tbl", border=0, na_rep="", float_format=lambda x: f"{x:,.2f}")


def html_report(res, charts: dict[str, bytes]) -> str:
    k = res.kpis
    img = lambda name: (f"<img src='data:image/png;base64,{base64.b64encode(charts[name]).decode()}'/>"
                        if name in charts else "")
    cards = [("Reviews", f"{k['total_reviews']:,}"), ("Net sentiment", f"{k['net_sentiment']:+}"),
             ("Positive", f"{k['positive_pct']}%"), ("Negative", f"{k['negative_pct']}%")]
    if k.get("avg_rating") is not None:
        cards += [("Avg rating", f"{k['avg_rating']}"), ("CSAT (4-5★)", f"{k['csat_pct']}%")]
    card_html = "".join(f"<div class='card'><div class='v'>{v}</div><div class='l'>{l}</div></div>" for l, v in cards)
    summary = "".join(f"<li>{html.escape(s)}</li>" for s in res.summary)
    recs = "".join(
        f"<li><b>{html.escape(str(r['aspect']))}</b> — {html.escape(r['action'])}"
        + (f"<br><span class='muted'>Evidence: {html.escape(r['evidence'])}</span>" if r.get("evidence") else "")
        + "</li>" for r in res.recommendations)
    cfg = res.config
    urgent = res.urgent.copy()
    if not urgent.empty:
        urgent["review_text"] = urgent["review_text"].str.slice(0, 220)

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Voice of Customer Report - {html.escape(cfg.brand_name)}</title>
<style>
body{{font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#1f2933;max-width:1040px;margin:0 auto;padding:32px 24px;background:#fbfcfd;line-height:1.5}}
h1{{margin:0 0 4px;font-size:28px}} h2{{margin-top:40px;border-bottom:2px solid #e4e9ef;padding-bottom:6px;font-size:20px}}
.muted{{color:#6b7785;font-size:13px}} .cards{{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}}
.card{{background:#fff;border:1px solid #e4e9ef;border-radius:10px;padding:14px 18px;min-width:120px;flex:1}}
.card .v{{font-size:24px;font-weight:700}} .card .l{{color:#6b7785;font-size:12px;text-transform:uppercase;letter-spacing:.04em}}
img{{max-width:100%;background:#fff;border:1px solid #e4e9ef;border-radius:8px;margin:8px 0}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:12px}} @media(max-width:760px){{.grid{{grid-template-columns:1fr}}}}
.tbl{{border-collapse:collapse;width:100%;font-size:13px;background:#fff}} .tbl th{{background:#eef2f6;text-align:left;padding:6px 8px}}
.tbl td{{border-top:1px solid #eef2f6;padding:6px 8px;vertical-align:top}} li{{margin:6px 0}}
.box{{background:#fff;border:1px solid #e4e9ef;border-left:4px solid #3b6ea8;border-radius:8px;padding:8px 20px}}
</style></head><body>
<h1>Voice of Customer Report</h1>
<div class="muted">{html.escape(cfg.brand_name)} · domain preset: {html.escape(cfg.domain)} · sentiment engine: {html.escape(k['sentiment_engine'])}
 · generated {datetime.now():%d %b %Y %H:%M}{(' · ' + k['date_range']) if k.get('date_range') else ''}</div>
<div class="cards">{card_html}</div>
<h2>Executive summary</h2><div class="box"><ul>{summary}</ul></div>
<h2>Recommended actions</h2><div class="box"><ol>{recs or '<li>No major issues detected.</li>'}</ol></div>
<h2>Sentiment &amp; ratings</h2><div class="grid">{img('sentiment_distribution')}{img('rating_distribution')}</div>
<h2>Aspect analysis</h2>{img('aspect_sentiment')}{img('priority_matrix')}{_table(res.aspects, 20)}
<h2>Trends over time</h2>{img('trend')}<h3>Emerging issues (last {cfg.recent_days} days vs previous {cfg.recent_days * 3})</h3>{_table(res.emerging)}
<h2>Themes discovered (topic modelling)</h2>{img('topics')}{_table(res.topics[[c for c in ['topic_label', 'top_terms', 'reviews', 'avg_sentiment', 'negative_pct', 'avg_rating'] if c in res.topics.columns]] if not res.topics.empty else res.topics)}
<h2>Language of praise vs complaint</h2>{img('keywords')}
<h2>Product comparison</h2>{img('products')}{_table(res.products)}
<h2>Reviews needing follow-up</h2><p class="muted">Negative reviews containing risk keywords (refund, fraud, safety...).</p>{_table(urgent, 20)}
<h2>Rating / text mismatches</h2><p class="muted">High star rating but negative words (or the reverse) - often hidden issues or mis-clicks.</p>{_table(res.mismatches, 10)}
<p class="muted" style="margin-top:40px">Method: lexicon-based sentiment blended 70/30 with star rating; aspect sentiment scored per clause; themes via TF-IDF + NMF; distinctive terms via smoothed log-odds ratio.</p>
</body></html>"""


def export_all(res, out_dir: str | Path) -> dict:
    out = Path(out_dir)
    (out / "charts").mkdir(parents=True, exist_ok=True)
    charts = {}
    for name, fn in ALL_CHARTS.items():
        png = fig_to_png(fn(res))
        charts[name] = png
        (out / "charts" / f"{name}.png").write_bytes(png)
    files = {
        "html_report": out / "voc_report.html",
        "excel": out / "voc_analysis.xlsx",
        "scored_reviews": out / "scored_reviews.csv",
        "aspects": out / "aspect_summary.csv",
        "topics": out / "topics.csv",
        "urgent": out / "urgent_reviews.csv",
        "insights": out / "insights.json",
    }
    files["html_report"].write_text(html_report(res, charts), encoding="utf-8")
    files["excel"].write_bytes(excel_bytes(res))
    res.reviews.drop(columns=["clean_text"]).to_csv(files["scored_reviews"], index=False)
    res.aspects.to_csv(files["aspects"], index=False)
    res.topics.to_csv(files["topics"], index=False)
    res.urgent.to_csv(files["urgent"], index=False)
    files["insights"].write_text(json.dumps({"kpis": res.kpis, "summary": res.summary,
                                             "recommendations": res.recommendations}, indent=2, default=str))
    return {k: str(v) for k, v in files.items()}
