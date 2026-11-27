"""Text cleaning, tokenising and sentence/clause splitting."""
import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# Keep negations out of the stopword list - they matter for sentiment / keywords
_NEGATIONS = {"no", "not", "nor", "never", "cannot"}
STOPWORDS = (set(ENGLISH_STOP_WORDS) - _NEGATIONS) | {
    "product", "item", "bought", "buy", "purchase", "purchased", "one", "also", "just", "got",
    "really", "would", "get", "use", "used", "using", "im", "ive", "its", "dont", "doesnt",
    "didnt", "amazon", "flipkart", "review", "star", "stars", "thing", "things", "u", "ur",
}

_URL = re.compile(r"https?://\S+|www\.\S+")
_HTML = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")
_TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?|[!?]")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+|;\s*")
_CLAUSE_SPLIT = re.compile(r",?\s+\b(?:but|however|although|though|whereas|yet)\b\s+", re.I)


def clean_text(text) -> str:
    """Normalise raw review text (handles NaN / numbers / HTML / URLs)."""
    if text is None:
        return ""
    text = str(text)
    if text.lower() == "nan":
        return ""
    text = _HTML.sub(" ", text)
    text = _URL.sub(" ", text)
    text = text.replace("’", "'").replace("‘", "'")
    return _SPACES.sub(" ", text).strip()


def tokenize(text: str):
    return _TOKEN.findall(text.lower())


def split_sentences(text: str):
    parts = [p.strip() for p in _SENT_SPLIT.split(text) if p and p.strip()]
    return parts or ([text] if text else [])


def split_clauses(sentence: str):
    """Split on contrast words so 'great sound but battery is poor' gives two opinions."""
    parts = [p.strip(" ,") for p in _CLAUSE_SPLIT.split(sentence) if p and p.strip(" ,")]
    return parts or [sentence]


def normalize_for_model(text: str) -> str:
    """Lowercase + stopword removal, used for TF-IDF topic modelling and keyword mining."""
    toks = [t for t in tokenize(text) if t.isalpha() and len(t) > 2 and t not in STOPWORDS]
    return " ".join(toks)
