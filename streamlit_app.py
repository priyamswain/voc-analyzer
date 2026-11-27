"""Optional all-in-one Streamlit version:  pip install streamlit && streamlit run streamlit_app.py
(The main app is the FastAPI backend + web frontend: see README.)"""
import io
from pathlib import Path

import pandas as pd
import streamlit as st

from voc import AnalysisConfig, guess_mapping, load_file, reviews_from_text, run_analysis
from voc.aspects import parse_custom_aspects
from voc.charts import (aspect_sentiment, keywords_chart, priority_matrix, product_chart, rating_distribution,
                        sentiment_distribution, topics_chart, trend_chart, ALL_CHARTS)
from voc.config import ASPECT_PRESETS
from voc.report import excel_bytes, fig_to_png, html_report

st.set_page_config(page_title="Voice of Customer Analyzer", page_icon="🗣️", layout="wide")
SAMPLE = Path(__file__).parent / "data" / "sample_reviews.csv"


@st.cache_data(show_spinner=False)
def _load(data: bytes, name: str) -> pd.DataFrame:
    return load_file(io.BytesIO(data), name)


@st.cache_data(show_spinner="Analysing reviews...")
def _analyse(df: pd.DataFrame, cfg_dict: dict):
    return run_analysis(df, AnalysisConfig(**cfg_dict))


st.title("🗣️ Product Review Intelligence & Voice of Customer")
st.caption("Upload reviews → map columns → get sentiment, aspect pain points, themes, trends and actions.")

# ------------------------------------------------------------------ 1. INPUT
with st.sidebar:
    st.header("1 · Data")
    source = st.radio("Source", ["Upload file", "Sample data", "Paste text"], index=1)
    df = None
    if source == "Upload file":
        up = st.file_uploader("CSV, Excel, JSON or TXT", type=["csv", "tsv", "xlsx", "xls", "json", "jsonl", "txt"])
        if up:
            df = _load(up.getvalue(), up.name)
    elif source == "Sample data":
        if not SAMPLE.exists():
            from generate_sample_data import main as gen
            gen(out=str(SAMPLE))
        df = _load(SAMPLE.read_bytes(), SAMPLE.name)
        st.caption("Synthetic earbuds reviews (3 models, 12 months).")
    else:
        txt = st.text_area("One review per line", height=200,
                           placeholder="Battery life is amazing but the case feels cheap\nDelivery was late and support was rude")
        if txt.strip():
            df = reviews_from_text(txt)

if df is None or df.empty:
    st.info("👈 Choose a data source in the sidebar to begin. Any CSV with a review-text column works "
            "(Amazon/Flipkart exports, survey comments, app-store reviews, support tickets).")
    st.stop()

cols = list(df.columns)
g = guess_mapping(df)
opt = lambda key: ["(none)"] + cols if key != "text" else cols
idx = lambda key: (opt(key).index(g[key]) if g[key] in opt(key) else 0)

with st.sidebar:
    st.header("2 · Columns")
    text_col = st.selectbox("Review text *", opt("text"), index=idx("text"))
    rating_col = st.selectbox("Star rating", opt("rating"), index=idx("rating"))
    date_col = st.selectbox("Date", opt("date"), index=idx("date"))
    product_col = st.selectbox("Product / brand", opt("product"), index=idx("product"))
    title_col = st.selectbox("Review title", opt("title"), index=idx("title"))
    none = lambda v: None if v == "(none)" else v

    st.header("3 · Settings")
    brand = st.text_input("Brand / report name", "Our Product")
    domain = st.selectbox("Industry preset", list(ASPECT_PRESETS), index=0)
    with st.expander("Aspects used (edit / add your own)"):
        st.caption("Preset: " + ", ".join(ASPECT_PRESETS[domain]))
        custom = st.text_area("Custom aspects", placeholder="Noise Cancellation: anc, noise cancelling, cancellation\nWarranty: warranty, guarantee")
    n_topics = st.slider("Themes to discover", 3, 12, 6)
    max_rating = st.number_input("Rating scale max", 1.0, 10.0, 5.0, 1.0)
    recent_days = st.slider("'Emerging issue' window (days)", 7, 90, 30)
    products = None
    if none(product_col):
        all_p = sorted(df[product_col].astype(str).unique())
        products = st.multiselect("Products to include (blank = all)", all_p) or None
    date_from = date_to = None
    if none(date_col):
        d = pd.to_datetime(df[date_col], errors="coerce", format="mixed").dropna()
        if not d.empty:
            rng = st.date_input("Date range", (d.min().date(), d.max().date()))
            if isinstance(rng, (list, tuple)) and len(rng) == 2:
                date_from, date_to = str(rng[0]), str(rng[1])
    go = st.button("▶ Run analysis", type="primary", use_container_width=True)

with st.expander(f"Preview data ({len(df):,} rows)", expanded=False):
    st.dataframe(df.head(50), use_container_width=True)

cfg = dict(text_col=text_col, rating_col=none(rating_col), date_col=none(date_col), product_col=none(product_col),
           title_col=none(title_col), domain=domain, custom_aspects=parse_custom_aspects(custom), n_topics=n_topics,
           max_rating=max_rating, products=products, date_from=date_from, date_to=date_to, brand_name=brand,
           recent_days=recent_days)

if go:
    st.session_state["cfg"] = cfg
if "cfg" not in st.session_state:
    st.info("Check the column mapping and settings, then press **Run analysis**.")
    st.stop()

try:
    res = _analyse(df, st.session_state["cfg"])
except Exception as e:  # show friendly error instead of a stack trace
    st.error(f"Analysis failed: {e}")
    st.stop()

# ------------------------------------------------------------------ 2. OUTPUT
k = res.kpis
c = st.columns(6)
c[0].metric("Reviews", f"{k['total_reviews']:,}")
c[1].metric("Net sentiment", f"{k['net_sentiment']:+}")
c[2].metric("Positive", f"{k['positive_pct']}%")
c[3].metric("Negative", f"{k['negative_pct']}%")
c[4].metric("Avg rating", k["avg_rating"] if k["avg_rating"] is not None else "–")
c[5].metric("CSAT (4-5★)", f"{k['csat_pct']}%" if k["csat_pct"] is not None else "–")

tabs = st.tabs(["📋 Summary", "😊 Sentiment", "🧩 Aspects", "📈 Trends", "🗂️ Themes", "🔑 Keywords",
                "🏷️ Products", "🚨 Follow-up", "🔍 Explore", "⬇️ Export"])

with tabs[0]:
    st.subheader("Executive summary")
    for s in res.summary:
        st.markdown(f"- {s}")
    st.subheader("Recommended actions")
    for r in res.recommendations:
        st.markdown(f"**{r['priority']}. {r['aspect']}** — {r['action']}" + (f"  \n<small>{r['evidence']}</small>" if r["evidence"] else ""),
                    unsafe_allow_html=False)
with tabs[1]:
    a, b = st.columns(2)
    a.pyplot(sentiment_distribution(res.reviews))
    b.pyplot(rating_distribution(res.reviews))
    st.caption(f"Engine: {k['sentiment_engine']}. Score = 70% text sentiment + 30% star rating (when available).")
    st.subheader("Rating vs text mismatches")
    st.dataframe(res.mismatches, use_container_width=True)
with tabs[2]:
    st.pyplot(aspect_sentiment(res.aspects))
    st.pyplot(priority_matrix(res.aspects))
    st.dataframe(res.aspects, use_container_width=True)
    if not res.mentions.empty:
        asp = st.selectbox("Read what customers say about…", res.aspects["aspect"])
        sent = st.radio("Sentiment", ["Negative", "Positive", "Neutral"], horizontal=True)
        m = res.mentions[(res.mentions.aspect == asp) & (res.mentions.aspect_sentiment == sent)]
        st.dataframe(m.sort_values("aspect_score", ascending=sent != "Positive").head(50)[["review_id", "snippet", "aspect_score"]],
                     use_container_width=True)
with tabs[3]:
    st.pyplot(trend_chart(res.trend))
    st.subheader(f"Emerging issues (last {cfg['recent_days']} days vs previous {cfg['recent_days'] * 3})")
    st.dataframe(res.emerging, use_container_width=True) if not res.emerging.empty else st.success("No accelerating complaint themes.")
with tabs[4]:
    st.pyplot(topics_chart(res.topics))
    st.dataframe(res.topics, use_container_width=True)
with tabs[5]:
    st.pyplot(keywords_chart(res.pos_terms, res.neg_terms))
    a, b = st.columns(2)
    a.dataframe(res.pos_terms, use_container_width=True)
    b.dataframe(res.neg_terms, use_container_width=True)
with tabs[6]:
    st.pyplot(product_chart(res.products))
    st.dataframe(res.products, use_container_width=True)
with tabs[7]:
    st.caption("Negative reviews containing risk words (refund, fraud, fire, overheating, fake...). Reply to these first.")
    st.dataframe(res.urgent, use_container_width=True)
with tabs[8]:
    q = st.text_input("Search reviews", "")
    fs = st.multiselect("Sentiment", ["Positive", "Neutral", "Negative"], ["Negative"])
    v = res.reviews[res.reviews.sentiment.isin(fs)]
    if q:
        v = v[v.clean_text.str.contains(q, case=False, regex=False)]
    st.write(f"{len(v):,} reviews")
    st.dataframe(v.drop(columns=["clean_text"]).head(500), use_container_width=True)
with tabs[9]:
    charts = {n: fig_to_png(fn(res)) for n, fn in ALL_CHARTS.items()}
    st.download_button("📄 HTML report", html_report(res, charts), "voc_report.html", "text/html", use_container_width=True)
    st.download_button("📊 Excel workbook (all tables)", excel_bytes(res), "voc_analysis.xlsx", use_container_width=True)
    st.download_button("🧾 Scored reviews (CSV)", res.reviews.drop(columns=["clean_text"]).to_csv(index=False),
                       "scored_reviews.csv", "text/csv", use_container_width=True)
