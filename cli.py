"""Interactive / scriptable command-line runner.

Interactive (asks you for every input):
    python cli.py

Non-interactive (all inputs as flags):
    python cli.py --file data/sample_reviews.csv --text review_text --rating rating \
        --date review_date --product product_name --domain electronics --topics 6 \
        --brand "SonicPods" --out outputs/my_run --yes
"""
import argparse
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from voc import AnalysisConfig, export_all, guess_mapping, load_file, reviews_from_text, run_analysis
from voc.aspects import parse_custom_aspects
from voc.config import ASPECT_PRESETS


def ask(prompt, default=None, choices=None):
    hint = f" [{default}]" if default not in (None, "") else ""
    while True:
        val = input(f"{prompt}{hint}: ").strip()
        if not val and default is not None:
            return default
        if choices is None or val in choices:
            return val
        print(f"  Please choose one of: {', '.join(choices)}")


def ask_column(label, columns, guess, required=False):
    print(f"\n{label} column  (0 = none)")
    for i, c in enumerate(columns, 1):
        print(f"  {i:>2}. {c}{'   <- suggested' if c == guess else ''}")
    default = str(columns.index(guess) + 1) if guess in columns else ("1" if required else "0")
    valid = [str(i) for i in range(0 if not required else 1, len(columns) + 1)]
    pick = ask("  Choose number", default, valid)
    return None if pick == "0" else columns[int(pick) - 1]


def interactive(args):
    print("\n=== Product Review Intelligence & Voice of Customer Analyzer ===\n")
    print("Input source:\n  1. CSV / Excel / JSON / TXT file\n  2. Use bundled sample data (synthetic earbuds reviews)\n  3. Paste reviews (one per line)")
    src = ask("Choose", "2", ["1", "2", "3"])
    if src == "1":
        path = ask("Path to file")
        df = load_file(path.strip("'\""))
    elif src == "2":
        path = Path(__file__).parent / "data" / "sample_reviews.csv"
        if not path.exists():
            from generate_sample_data import main as gen
            gen(out=str(path))
        df = load_file(path)
    else:
        print("Paste reviews, one per line. Finish with an empty line:")
        lines = []
        while True:
            line = input()
            if not line.strip():
                break
            lines.append(line)
        df = reviews_from_text("\n".join(lines))
    print(f"\nLoaded {len(df):,} rows, columns: {list(df.columns)}")

    cols = list(df.columns)
    g = guess_mapping(df)
    text = ask_column("Review TEXT", cols, g["text"], required=True)
    rating = ask_column("Star RATING", cols, g["rating"]) if len(cols) > 1 else None
    date = ask_column("DATE", cols, g["date"]) if len(cols) > 1 else None
    product = ask_column("PRODUCT / brand", cols, g["product"]) if len(cols) > 1 else None
    title = ask_column("Review TITLE (merged into text)", cols, g["title"]) if len(cols) > 1 else None

    print(f"\nIndustry preset for aspects: {', '.join(ASPECT_PRESETS)}")
    domain = ask("Domain", "electronics", list(ASPECT_PRESETS))
    print("Add custom aspects? Format 'Aspect: kw1, kw2' one per line, empty line to finish.")
    spec = []
    while True:
        line = input("  > ").strip()
        if not line:
            break
        spec.append(line)
    max_rating = float(ask("Rating scale max (e.g. 5 or 10)", "5")) if rating else 5.0
    n_topics = int(ask("Number of themes to discover", "6"))
    products = None
    if product:
        uniq = sorted(df[product].astype(str).unique())
        print(f"Products found ({len(uniq)}): {', '.join(uniq[:15])}{' ...' if len(uniq) > 15 else ''}")
        pick = ask("Analyse which products? comma-separated, blank = all", "")
        products = [p.strip() for p in pick.split(",") if p.strip()] or None
    date_from = ask("Start date YYYY-MM-DD (blank = all)", "") if date else ""
    date_to = ask("End date YYYY-MM-DD (blank = all)", "") if date else ""
    brand = ask("Brand / report name", "Our Product")
    out = ask("Output folder", f"outputs/run_{datetime.now():%Y%m%d_%H%M%S}")

    cfg = AnalysisConfig(text_col=text, rating_col=rating, date_col=date, product_col=product, title_col=title,
                         domain=domain, custom_aspects=parse_custom_aspects("\n".join(spec)), n_topics=n_topics,
                         max_rating=max_rating, products=products, date_from=date_from or None,
                         date_to=date_to or None, brand_name=brand)
    return df, cfg, out


def from_flags(args):
    df = load_file(args.file)
    g = guess_mapping(df)
    pick = lambda v, k: None if v == "none" else (v or g[k])
    cfg = AnalysisConfig(text_col=pick(args.text, "text"), rating_col=pick(args.rating, "rating"),
                         date_col=pick(args.date, "date"), product_col=pick(args.product, "product"),
                         title_col=pick(args.title, "title"), domain=args.domain,
                         custom_aspects=parse_custom_aspects((args.aspects or "").replace(";", "\n")),
                         n_topics=args.topics, max_rating=args.max_rating,
                         products=[p.strip() for p in args.products.split(",")] if args.products else None,
                         date_from=args.date_from, date_to=args.date_to, brand_name=args.brand)
    return df, cfg, args.out or f"outputs/run_{datetime.now():%Y%m%d_%H%M%S}"


def main():
    ap = argparse.ArgumentParser(description="Voice of Customer analyzer")
    ap.add_argument("--file"); ap.add_argument("--text"); ap.add_argument("--rating"); ap.add_argument("--date")
    ap.add_argument("--product"); ap.add_argument("--title")
    ap.add_argument("--domain", default="electronics", choices=list(ASPECT_PRESETS))
    ap.add_argument("--aspects", help="custom aspects 'Name: kw1, kw2; Other: kw3'")
    ap.add_argument("--topics", type=int, default=6); ap.add_argument("--max-rating", type=float, default=5.0)
    ap.add_argument("--products", help="comma-separated product filter"); ap.add_argument("--date-from"); ap.add_argument("--date-to")
    ap.add_argument("--brand", default="Our Product"); ap.add_argument("--out")
    ap.add_argument("--yes", action="store_true", help="don't open the report in a browser")
    args = ap.parse_args()

    df, cfg, out = from_flags(args) if args.file else interactive(args)
    t0 = time.time()
    print("\nAnalysing...")
    res = run_analysis(df, cfg)
    files = export_all(res, out)
    print(f"Done in {time.time() - t0:.1f}s\n")
    print("─" * 70)
    for s in res.summary:
        print(" •", s)
    print("\nTop actions:")
    for r in res.recommendations[:5]:
        print(f" {r['priority']}. [{r['aspect']}] {r['action']}")
    print("─" * 70)
    print("Outputs:")
    for k, v in files.items():
        print(f"  {k:<15} {v}")
    print(f"  {'charts':<15} {Path(out) / 'charts'}/*.png")
    if not args.yes and sys.stdin.isatty():
        if ask("\nOpen HTML report in browser? (y/n)", "y", ["y", "n"]) == "y":
            webbrowser.open(Path(files["html_report"]).resolve().as_uri())


if __name__ == "__main__":
    main()
