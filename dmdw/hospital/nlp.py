"""Lightweight NLP for clinical notes and patient feedback.

Sentiment is scored with NLTK's VADER analyser. If the VADER lexicon cannot
be downloaded (e.g. offline), a small built-in clinical lexicon is used so
the dashboard still works.
"""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

import pandas as pd

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "in", "is", "it",
    "of", "on", "or", "the", "to", "with", "was", "were", "will", "this", "that", "patient",
    "patients", "i", "my", "me", "very", "about", "before", "current", "all", "no",
}

# Fallback lexicon (word -> polarity), used only when VADER is unavailable.
_FALLBACK_LEXICON = {
    "good": 1.0, "excellent": 1.5, "great": 1.5, "stable": 0.6, "improvement": 1.2,
    "recovery": 1.0, "well": 0.8, "comfortable": 1.0, "normal": 0.5, "friendly": 1.2,
    "professional": 1.0, "clean": 0.8, "recommend": 1.2, "quick": 0.6, "controlled": 0.6,
    "deteriorating": -1.5, "worsening": -1.5, "urgent": -0.8, "complications": -1.2,
    "unstable": -1.2, "critical": -1.0, "serious": -1.0, "poor": -1.2, "uncontrolled": -1.2,
    "concerns": -0.8, "pain": -0.6, "long": -0.3, "confusing": -1.0, "slow": -0.8,
    "noisy": -0.8, "uncomfortable": -1.0, "waiting": -0.4,
}


@lru_cache(maxsize=1)
def _vader():
    """Return a VADER analyser, downloading the lexicon once if needed (or None)."""
    try:
        import nltk
        from nltk.sentiment import SentimentIntensityAnalyzer

        try:
            nltk.data.find("sentiment/vader_lexicon.zip")
        except LookupError:
            nltk.download("vader_lexicon", quiet=True)
        return SentimentIntensityAnalyzer()
    except Exception:  # noqa: BLE001 - any failure means "use the fallback"
        return None


def sentiment_engine() -> str:
    return "VADER (NLTK)" if _vader() is not None else "Built-in clinical lexicon"


def _fallback_score(text: str) -> float:
    words = tokenize(text, drop_stopwords=False)
    score = sum(_FALLBACK_LEXICON.get(w, 0.0) for w in words)
    return max(-1.0, min(1.0, score / 3))


@lru_cache(maxsize=20_000)
def sentiment_score(text: str) -> float:
    """Compound sentiment in [-1, 1]. Cached because notes repeat a lot."""
    if not text:
        return 0.0
    analyser = _vader()
    if analyser is None:
        return _fallback_score(text)
    return float(analyser.polarity_scores(text)["compound"])


def sentiment_label(score: float, threshold: float = 0.05) -> str:
    if score > threshold:
        return "Positive"
    if score < -threshold:
        return "Negative"
    return "Neutral"


def add_sentiment(df: pd.DataFrame, column: str = "doctor_notes", prefix: str = "note") -> pd.DataFrame:
    """Return a copy of ``df`` with ``<prefix>_sentiment`` and ``<prefix>_label`` columns."""
    out = df.copy()
    out[f"{prefix}_sentiment"] = out[column].fillna("").map(sentiment_score)
    out[f"{prefix}_label"] = out[f"{prefix}_sentiment"].map(sentiment_label)
    return out


def tokenize(text: str, drop_stopwords: bool = True) -> list[str]:
    words = re.findall(r"[a-z']+", text.lower())
    return [w for w in words if len(w) > 2 and (not drop_stopwords or w not in STOPWORDS)]


def top_terms(texts: pd.Series, n: int = 15, ngram: int = 1) -> pd.DataFrame:
    """Most frequent words (ngram=1) or word pairs (ngram=2) across texts."""
    counter: Counter[str] = Counter()
    for text in texts.dropna():
        tokens = tokenize(text)
        grams = tokens if ngram == 1 else [" ".join(tokens[i : i + ngram]) for i in range(len(tokens) - ngram + 1)]
        counter.update(grams)
    return pd.DataFrame(counter.most_common(n), columns=["term", "count"])
