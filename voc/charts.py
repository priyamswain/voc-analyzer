"""Matplotlib charts (shared by the Streamlit app, CLI and HTML report)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

POS, NEU, NEG, INK, MUTED, ACCENT = "#2a9d6f", "#9aa5b1", "#d1495b", "#1f2933", "#6b7785", "#3b6ea8"
SENT_COLORS = {"Positive": POS, "Neutral": NEU, "Negative": NEG}

plt.rcParams.update({
    "font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#c9d1d9",
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.titleweight": "bold",
    "axes.titlesize": 12, "axes.titlelocation": "left", "figure.dpi": 110,
})


def _empty(msg="Not enough data"):
    fig, ax = plt.subplots(figsize=(7, 2.5))
    ax.text(0.5, 0.5, msg, ha="center", va="center", color=MUTED)
    ax.axis("off")
    return fig


def sentiment_distribution(rv: pd.DataFrame):
    vc = rv["sentiment"].value_counts().reindex(["Positive", "Neutral", "Negative"]).fillna(0)
    fig, ax = plt.subplots(figsize=(6, 3.2))
    bars = ax.bar(vc.index, vc.values, color=[SENT_COLORS[i] for i in vc.index], width=0.6)
    total = vc.sum() or 1
    for b, v in zip(bars, vc.values):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v / total:.0%}", ha="center", va="bottom", color=INK)
    ax.set_title("Sentiment distribution")
    ax.set_ylabel("Reviews")
    fig.tight_layout()
    return fig


def rating_distribution(rv: pd.DataFrame):
    r = rv["rating"].dropna()
    if r.empty:
        return _empty("No rating column provided")
    vc = r.round().value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(6, 3.2))
    cmap = {1: NEG, 2: "#e07a5f", 3: NEU, 4: "#7cc4a4", 5: POS}
    ax.bar([f"{int(i)}★" for i in vc.index], vc.values, color=[cmap.get(int(i), ACCENT) for i in vc.index], width=0.6)
    ax.set_title("Star rating distribution")
    ax.set_ylabel("Reviews")
    fig.tight_layout()
    return fig


def aspect_sentiment(aspects: pd.DataFrame, top=12):
    if aspects.empty:
        return _empty("No aspects detected")
    a = aspects.sort_values("mentions", ascending=True).tail(top)
    fig, ax = plt.subplots(figsize=(7.5, 0.42 * len(a) + 1.2))
    ax.barh(a["aspect"], -a["negative_%"], color=NEG, label="Negative %")
    ax.barh(a["aspect"], a["positive_%"], color=POS, label="Positive %")
    for y, (p, n, m) in enumerate(zip(a["positive_%"], a["negative_%"], a["mentions"])):
        ax.text(p + 1.5, y, f"{p:.0f}%", va="center", fontsize=8, color=INK)
        ax.text(-n - 1.5, y, f"{n:.0f}%", va="center", ha="right", fontsize=8, color=INK)
    ax.axvline(0, color="#c9d1d9", lw=1)
    ax.set_xlim(-105, 115)
    ax.set_xticks([-100, -50, 0, 50, 100], ["100%", "50%", "0", "50%", "100%"])
    ax.set_title("Aspect sentiment (negative ◀ ▶ positive)")
    ax.legend(loc="lower right", frameon=False, fontsize=8)
    fig.tight_layout()
    return fig


def priority_matrix(aspects: pd.DataFrame):
    if aspects.empty:
        return _empty("No aspects detected")
    fig, ax = plt.subplots(figsize=(7, 4.2))
    x, y = aspects["share_of_reviews_%"], aspects["negative_%"]
    ax.scatter(x, y, s=aspects["mentions"] / aspects["mentions"].max() * 600 + 40,
               c=[NEG if v >= 30 else ACCENT for v in y], alpha=0.6, edgecolor="white")
    for _, r in aspects.iterrows():
        ax.annotate(r["aspect"], (r["share_of_reviews_%"], r["negative_%"]), fontsize=8, color=INK,
                    xytext=(5, 4), textcoords="offset points")
    ax.axhline(30, color=NEG, ls="--", lw=0.8, alpha=0.6)
    ax.axvline(x.median(), color=MUTED, ls="--", lw=0.8, alpha=0.6)
    ax.set_xlabel("Share of reviews mentioning aspect (%)")
    ax.set_ylabel("Negative mentions (%)")
    ax.set_title("Priority matrix: fix top-right first")
    fig.tight_layout()
    return fig


def trend_chart(trend: pd.DataFrame):
    if trend.empty or len(trend) < 2:
        return _empty("No dates provided (or a single month)")
    fig, ax1 = plt.subplots(figsize=(8, 3.6))
    ax1.bar(trend["month"], trend["reviews"], width=20, color="#dbe4ee", label="Reviews")
    ax1.set_ylabel("Reviews / month")
    ax2 = ax1.twinx()
    ax2.plot(trend["month"], trend["avg_sentiment"], color=ACCENT, marker="o", lw=2, label="Avg sentiment")
    ax2.plot(trend["month"], trend["negative_pct"] / 100, color=NEG, marker="s", lw=1.5, ls="--", label="Negative share")
    ax2.set_ylabel("Score / share")
    ax2.spines["right"].set_visible(True)
    ax1.set_title("Monthly volume and sentiment")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", frameon=False, fontsize=8, ncol=3)
    fig.autofmt_xdate()
    fig.tight_layout()
    return fig


def keywords_chart(pos_terms: pd.DataFrame, neg_terms: pd.DataFrame, top=10):
    if pos_terms.empty or neg_terms.empty:
        return _empty("Need both positive and negative reviews")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.8))
    p, n = pos_terms.head(top).iloc[::-1], neg_terms.head(top).iloc[::-1]
    a1.barh(p["term"], p["log_odds"], color=POS)
    a1.set_title("Words that signal praise")
    a2.barh(n["term"], n["log_odds"], color=NEG)
    a2.set_title("Words that signal complaints")
    for a in (a1, a2):
        a.set_xlabel("Distinctiveness (log-odds)")
    fig.tight_layout()
    return fig


def topics_chart(topics: pd.DataFrame):
    if topics.empty:
        return _empty("Not enough text for topic modelling")
    t = topics.sort_values("reviews")
    fig, ax = plt.subplots(figsize=(7.5, 0.5 * len(t) + 1.2))
    colors = [NEG if v < 0 else POS if v > 0.2 else NEU for v in t["avg_sentiment"]]
    ax.barh(t["topic_label"], t["reviews"], color=colors)
    for y, (v, s) in enumerate(zip(t["reviews"], t["avg_sentiment"])):
        ax.text(v, y, f"  {int(v)}  (sent {s:+.2f})", va="center", fontsize=8, color=INK)
    ax.set_title("Discovered themes (colour = sentiment)")
    ax.set_xlabel("Reviews")
    ax.set_xlim(0, t["reviews"].max() * 1.35)
    fig.tight_layout()
    return fig


def product_chart(products: pd.DataFrame):
    if products.empty or len(products) < 2:
        return _empty("Single product - no comparison")
    p = products.sort_values("net_sentiment")
    fig, ax = plt.subplots(figsize=(7, 0.5 * len(p) + 1.2))
    ax.barh(p["product"], p["net_sentiment"], color=[POS if v >= 0 else NEG for v in p["net_sentiment"]])
    ax.axvline(0, color="#c9d1d9")
    ax.set_title("Net sentiment by product (% pos − % neg)")
    fig.tight_layout()
    return fig


ALL_CHARTS = {
    "sentiment_distribution": lambda r: sentiment_distribution(r.reviews),
    "rating_distribution": lambda r: rating_distribution(r.reviews),
    "aspect_sentiment": lambda r: aspect_sentiment(r.aspects),
    "priority_matrix": lambda r: priority_matrix(r.aspects),
    "trend": lambda r: trend_chart(r.trend),
    "keywords": lambda r: keywords_chart(r.pos_terms, r.neg_terms),
    "topics": lambda r: topics_chart(r.topics),
    "products": lambda r: product_chart(r.products),
}
