"""Lightweight, offline sentiment scoring.

Uses the VADER library if it is installed (`pip install vaderSentiment`), otherwise a
built-in review-tuned lexicon with negation, intensifier and "but" handling. Both return
a compound score in [-1, 1]. No model downloads, no GPU - fast on a 2015 MacBook Air.
"""
import math

from .text import tokenize, split_sentences

try:  # optional, better-calibrated lexicon
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer  # type: ignore

    _VADER = SentimentIntensityAnalyzer()
except Exception:  # pragma: no cover - depends on environment
    _VADER = None

_POS = {
    # strong
    "excellent": 3, "amazing": 3, "awesome": 3, "fantastic": 3, "outstanding": 3, "superb": 3,
    "perfect": 3, "brilliant": 3, "love": 3, "loved": 3, "loving": 2.5, "best": 3, "flawless": 3,
    "incredible": 3, "phenomenal": 3, "wonderful": 3, "exceptional": 3, "delighted": 3,
    # medium
    "great": 2.5, "good": 2, "nice": 1.8, "happy": 2, "satisfied": 2, "recommend": 2,
    "recommended": 2, "impressive": 2.5, "impressed": 2.5, "solid": 1.8, "reliable": 2,
    "comfortable": 2, "comfy": 2, "sturdy": 1.8, "durable": 1.8, "crisp": 1.8, "clear": 1.5,
    "fast": 1.5, "quick": 1.5, "smooth": 1.8, "easy": 1.5, "beautiful": 2.5, "stylish": 2,
    "premium": 2, "worth": 1.8, "value": 1, "affordable": 1.5, "helpful": 2, "polite": 1.8,
    "friendly": 1.8, "responsive": 1.5, "fresh": 1.5, "tasty": 2.2, "delicious": 2.8,
    "lightweight": 1.2, "punchy": 1.5, "rich": 1.5, "seamless": 2, "fine": 0.8, "decent": 1,
    "okay": 0.3, "ok": 0.3, "pleased": 2, "glad": 1.8, "enjoy": 2, "enjoyed": 2, "works": 1,
    "working": 0.5, "efficient": 1.8, "convenient": 1.5, "genuine": 1.5, "lasting": 1.2,
    "strong": 1.2, "quiet": 0.8, "soft": 1, "elegant": 2, "cool": 1.5, "super": 2,
    "thanks": 1.5, "thank": 1.5, "favourite": 2, "favorite": 2, "positive": 1.5, "wow": 2.5,
    "upgrade": 1.2, "lasts": 1.2, "holds": 0.8, "perfectly": 2.2, "neat": 1.5, "early": 1.2, "light": 0.8, "instant": 1.3,
    "stable": 1.3, "deep": 0.8, "clean": 1.2, "improved": 1.5, "refreshing": 1.5, "accurate": 1.5, "secure": 1.2,
}
_NEG = {
    # strong
    "terrible": -3, "horrible": -3, "awful": -3, "worst": -3.2, "useless": -3, "pathetic": -3,
    "garbage": -3, "trash": -3, "hate": -3, "hated": -3, "disgusting": -3, "scam": -3.2,
    "fraud": -3.2, "fake": -2.8, "dangerous": -3, "defective": -2.8, "broken": -2.5,
    "dead": -2.2, "waste": -2.8, "rubbish": -3, "nightmare": -3, "unusable": -3,
    # medium
    "bad": -2.5, "poor": -2.3, "disappointed": -2.5, "disappointing": -2.5, "disappointment": -2.5,
    "cheap": -1.2, "flimsy": -2, "broke": -2.3, "stopped": -1.5, "fails": -2, "failed": -2,
    "failure": -2.2, "issue": -1.2, "issues": -1.3, "problem": -1.5, "problems": -1.6,
    "faulty": -2.5, "late": -1.5, "delay": -1.5, "delayed": -1.6, "slow": -1.5, "lag": -1.6,
    "lags": -1.6, "laggy": -1.8, "drains": -1.8, "drain": -1.5, "disconnect": -1.8,
    "disconnects": -1.8, "disconnecting": -1.8, "overpriced": -2, "expensive": -1.2,
    "uncomfortable": -2, "hurts": -1.8, "painful": -2, "loose": -1, "tight": -0.8,
    "noisy": -1.5, "muffled": -1.8, "distorted": -1.8, "crackling": -1.8, "rude": -2.3,
    "unhelpful": -2.2, "ignored": -2, "annoying": -2, "frustrating": -2.3, "frustrated": -2.3,
    "angry": -2.5, "unhappy": -2.2, "regret": -2.3, "return": -0.6, "returned": -1,
    "refund": -0.8, "damaged": -2.3, "cracked": -2, "scratched": -1.6, "stale": -2, "bland": -1.6,
    "cold": -0.8, "spilled": -1.8, "leaked": -1.8, "leaking": -1.8, "missing": -1.5,
    "wrong": -1.8, "error": -1.5, "crash": -2, "crashes": -2, "buggy": -2, "bug": -1.5,
    "overheats": -2.3, "overheating": -2.3, "heats": -1.2, "weak": -1.5, "mediocre": -1.5,
    "average": -0.4, "meh": -1, "worse": -2.3, "difficult": -1.3, "hard": -0.5, "confusing": -1.5,
    "complicated": -1.2, "never": -0.5, "shrunk": -1.8, "faded": -1.6, "torn": -2, "smell": -1,
    "cheated": -3, "misleading": -2.3, "avoid": -2, "fragile": -1.6, "heavy": -0.6, "dull": -1.3,
    "fault": -1.6, "falling": -1.3, "dies": -2.2, "died": -2.2, "flat": -1.0, "hot": -1.0,
    "scary": -2.2, "waiting": -1.0, "falls": -1.3, "hurt": -1.8, "complaint": -1.5, "hassle": -1.6, "unreliable": -2.2, "inconsistent": -1.5,
}
LEXICON = {**_POS, **_NEG}

_NEGATORS = {"not", "no", "never", "nothing", "hardly", "barely", "without", "neither", "nor",
             "cannot", "cant", "dont", "doesnt", "didnt", "isnt", "wasnt", "arent", "wont"}
_BOOST = {"very": 0.3, "really": 0.3, "extremely": 0.45, "super": 0.3, "so": 0.25, "too": 0.2,
          "totally": 0.35, "absolutely": 0.4, "highly": 0.35, "incredibly": 0.45, "quite": 0.15,
          "most": 0.3, "completely": 0.4, "utterly": 0.45}
_DAMP = {"slightly": -0.4, "somewhat": -0.35, "bit": -0.35, "little": -0.3, "kinda": -0.3,
         "fairly": -0.2, "barely": -0.4}
_ALPHA = 15.0


def _is_negator(tok: str) -> bool:
    return tok in _NEGATORS or tok.endswith("n't")


def _builtin_score(text: str) -> float:
    toks = tokenize(text)
    if not toks:
        return 0.0
    total, but_idx = 0.0, None
    scores = []
    for i, tok in enumerate(toks):
        if tok in ("but", "however"):
            but_idx = len(scores)
        val = LEXICON.get(tok)
        if val is None:
            continue
        window = toks[max(0, i - 3):i]
        if val > 0 and "too" in toks[max(0, i - 2):i]:  # "drains too fast", "too loud" = complaint
            scores.append(-0.6 * val)
            continue
        mult = 1.0
        for w in window:
            if w in _BOOST:
                mult += _BOOST[w]
            elif w in _DAMP:
                mult += _DAMP[w]
        if any(_is_negator(w) for w in window):
            mult *= -0.74  # "not good" is mildly negative, "not bad" mildly positive
        scores.append(val * mult)
    if not scores:
        return 0.0
    if but_idx is not None:  # opinion after "but" dominates
        scores = [s * 0.5 for s in scores[:but_idx]] + [s * 1.5 for s in scores[but_idx:]]
    total = sum(scores)
    excl = min(toks.count("!"), 3) * 0.29
    total += excl if total > 0 else -excl if total < 0 else 0
    return max(-1.0, min(1.0, total / math.sqrt(total * total + _ALPHA)))


def score_text(text: str) -> float:
    """Compound sentiment in [-1, 1]."""
    if not text:
        return 0.0
    if _VADER is not None:
        return float(_VADER.polarity_scores(text)["compound"])
    # average over sentences keeps long reviews from saturating
    sents = split_sentences(text)
    vals = [_builtin_score(s) for s in sents]
    vals = [v for v in vals if v != 0] or [0.0]
    return float(sum(vals) / len(vals))


def label(score: float, pos_th: float = 0.05, neg_th: float = -0.05) -> str:
    if score >= pos_th:
        return "Positive"
    if score <= neg_th:
        return "Negative"
    return "Neutral"


def blend_with_rating(text_score: float, rating, max_rating: float = 5.0, w_text: float = 0.7) -> float:
    """Combine text sentiment with the star rating (if present) for a more robust score."""
    try:
        r = float(rating)
    except (TypeError, ValueError):
        return text_score
    if math.isnan(r):
        return text_score
    rating_score = (r - (max_rating + 1) / 2) / ((max_rating - 1) / 2)  # 1..5 -> -1..1
    return w_text * text_score + (1 - w_text) * rating_score


ENGINE = "VADER" if _VADER is not None else "built-in lexicon"
