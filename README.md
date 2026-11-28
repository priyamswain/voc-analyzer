# VoC Lens: Product Review Intelligence & Voice of Customer Analysis

Upload customer reviews (CSV, Excel, JSON or plain text) and get back:

- **Sentiment**: positive / neutral / negative per review, net sentiment, CSAT proxy
- **Aspect-based sentiment**: *what* customers praise or complain about (battery, delivery, fit, taste…), scored clause by clause, so *"great sound but the battery dies"* counts as +Sound and −Battery
- **Priority matrix**: which aspects are both frequent *and* negative ("fix first")
- **Themes**: topics discovered automatically (TF-IDF + NMF), with example reviews
- **Praise vs complaint language**: the most distinctive words of each (log-odds ratio)
- **Trends & emerging issues**: monthly sentiment, plus aspects whose complaint rate recently jumped ≥1.5×
- **Product comparison**: net sentiment per product and an aspect × product heatmap
- **Follow-up queue**: negative reviews with risk words (refund, fraud, overheating…), and star-rating/text mismatches
- **Recommended actions**: an executive summary plus prioritised actions with evidence quotes
- **Live review check**: type one review and see its clause-by-clause breakdown instantly
- **Exports**: HTML report (with charts), Excel workbook (every table), scored-reviews CSV, JSON

Everything runs **offline on CPU** with classic NLP: no GPU, no model downloads, no API keys.
1,500 reviews are analysed in under a second, even on a 2015 MacBook Air.

---

## Architecture

```
frontend/  (HTML + CSS + vanilla JS, hand-written SVG charts, no build step)
    │  fetch() JSON
    ▼
backend/main.py      FastAPI routes  ──  /docs gives interactive Swagger UI
backend/service.py   dataset store, analysis runs, JSON serialisation, exports, live scoring
backend/schemas.py   request validation (pydantic)
    │
    ▼
voc/                 the NLP engine (pure Python + pandas + scikit-learn)
  text.py            cleaning, sentence & clause splitting
  sentiment.py       review-tuned lexicon scorer (negation, intensifiers, "but" weighting), blended 70/30 with stars
  aspects.py         keyword-based aspect detection + clause-level sentiment
  topics.py          TF-IDF + NMF themes; log-odds distinctive keywords
  pipeline.py        end-to-end analysis, KPIs, trends, emerging issues, narrative + recommendations
  report.py/charts.py  Excel + HTML report with matplotlib charts
```


---

## Setup on a 2015 Intel MacBook Air

### Apps to use (and to avoid)

| Need | Use | Why |
|---|---|---|
| Python | **Python 3.11 or 3.12** from python.org (macOS 64-bit universal2 installer) | Official installer, all packages here have Intel-Mac wheels |
| Editor | **VS Code** (you have it) + the *Python* extension by Microsoft | Lightweight enough; run/debug with one click |
| Browser | Chrome or Safari | Runs the dashboard |
| Open the Excel export | **Numbers** (free, preinstalled) or LibreOffice | No Office licence needed |
| Version control | `git` (comes with Xcode Command Line Tools: `xcode-select --install`) | For pushing to GitHub |
| ❌ Avoid | Anaconda, Docker Desktop, PyTorch/transformers | Several GB each and slow on 8 GB RAM; not needed here |

No Node.js or npm is needed: the frontend is plain files.

### Install and run

```bash
cd voc-analyzer
chmod +x run.sh
./run.sh            # first run: creates .venv and installs packages, then opens the browser
```

Or manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

https://voc-lens.onrender.com/

https://dashboard.render.com/web/srv-dc4kqac9v7es73fc7t4g


---

sample video --



https://github.com/user-attachments/assets/af779ba7-4105-4422-84b2-365f954de764


## Using it

1. **Reviews**: upload a file, load the sample (1,500 synthetic earbud reviews with a planted battery problem), or paste one review per line.
2. **Map columns**: only the review-text column is required. Rating, date, product and title are auto-detected and unlock extra outputs (CSAT, trends, emerging issues, product comparison, mismatches).
3. **Settings**:
   - *Brand / report name*: used in titles and file names
   - *Industry preset*: electronics, apparel, food delivery or general (decides which aspects are tracked)
   - *Custom aspects*: add your own, one per line, e.g. `Noise Cancellation: anc, noise cancelling`
   - *Themes to find*: number of topics (2–12)
   - *Rating scale max*: 5 for stars, 10 for 10-point scales
   - *Emerging-issue window*: how many recent days to compare against the 3× longer period before
   - *Product and date filters*
4. **Run analysis** → explore the tabs. Click aspects, themes, keywords or products to jump to the matching reviews.
5. **Export** the HTML report / Excel / CSV / JSON, or save everything into `outputs/<brand>_<timestamp>/`.

**Input formats:** `.csv .tsv .xlsx .xls .json .jsonl .txt` (≤ 50 MB). Works with Amazon/Flipkart review exports, Google Play / App Store reviews, survey free-text, support tickets. Free public datasets to try: *Amazon Fine Food Reviews*, *Flipkart Product Reviews*, *Women's E-Commerce Clothing Reviews* (all on Kaggle).

---

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Status + sentiment engine |
| GET | `/api/presets` | Industry presets and their aspect keywords |
| POST | `/api/datasets/upload` | Upload a file (multipart `file`) → columns, preview, guessed mapping |
| POST | `/api/datasets/sample` | Load the sample dataset |
| POST | `/api/datasets/text` | `{"text": "one review per line"}` |
| GET | `/api/datasets/{id}/columns/{col}` | Distinct values / date range (for filters) |
| POST | `/api/analyze` | Run the analysis (column mapping + settings) → full results |
| GET | `/api/analyses/{id}/reviews` | Search, filter (`sentiment, aspect, product, topic, q`), sort, paginate |
| GET | `/api/analyses/{id}/mentions?aspect=` | Distinct customer quotes about an aspect |
| GET | `/api/analyses/{id}/export/{html\|xlsx\|csv\|json}` | Download |
| POST | `/api/analyses/{id}/save` | Write all outputs to `outputs/` |
| POST | `/api/score` | Live analysis of a single review |

The server keeps the last 6 datasets and analyses in memory (light on RAM); restarting clears them.

---

## Other ways to run

- **Command line** (asks for every input, writes all outputs): `python cli.py`
- **Streamlit** all-in-one version: `pip install streamlit && streamlit run streamlit_app.py`

## Tests

```bash
python -m pytest -q
```

## Method notes and limitations

- Sentiment uses a review-tuned lexicon with negation ("not good"), intensifiers ("very"), contrast ("…but…") and exclamation handling. It's fast and explainable, but sarcasm and domain slang can fool it. The final score blends 70% text with 30% star rating when ratings exist.
- Aspects are keyword-based per industry preset; extend them with custom aspects for your product. A clause matched only by a generic word ("quality") yields to a more specific aspect in the same clause ("sound quality" → Sound).
- Themes come from NMF, so labels are the top terms, not human-written names; read the example reviews on each theme card.
- English only.

## Possible extensions

Swap in a transformer model (e.g. a DistilBERT sentiment model) on a stronger machine, add a SQLite history of runs, schedule a weekly re-run on fresh reviews, or add multilingual support.
