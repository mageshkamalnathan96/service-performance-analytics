"""Qualitative analysis of survey comments.

A transparent, rule-based coder: each theme has keyword patterns, each comment gets
zero or more themes and a simple lexicon sentiment. Rules are easy to audit and
re-run, and a sample is exported for a person to check the coding (see review_sample).
"""
import re
import pandas as pd

THEMES = {
    "ease_of_use": r"\b(easy|simple|simpler|clear|confusing|lost|steps|hard to know)\b",
    "speed": r"\b(quick|quickly|faster|long|waiting|weeks)\b",
    "technical_issue": r"\b(crash\w*|error|timing out|time\w* out|bug)\b",
    "verification": r"\b(verification|documents?|income)\b",
    "address_lookup": r"\b(address|postal code)\b",
    "photo_upload": r"\b(photo|picture)\b",
    "payment": r"\b(payment|paid|pay)\b",
    "staff": r"\b(staff|agent|phone wait)\b",
}
POSITIVE = r"\b(easy|simple|simpler|clear|quick|quickly|faster|painless|smooth|helpful|friendly|patient|first try)\b"
NEGATIVE = r"\b(confusing|lost|hard|too long|long|waiting|crash\w*|error|timing out|nightmare|don't have|could not|would not|kept|failed|rejecting|over an hour)\b"


def code_comment(text):
    if not isinstance(text, str) or not text.strip():
        return [], None
    t = text.lower()
    themes = [k for k, pat in THEMES.items() if re.search(pat, t)]
    pos, neg = len(re.findall(POSITIVE, t)), len(re.findall(NEGATIVE, t))
    sentiment = "positive" if pos > neg else "negative" if neg > pos else "neutral"
    return themes or ["other"], sentiment


def code_survey(survey: pd.DataFrame) -> pd.DataFrame:
    coded = survey.comment.map(code_comment)
    out = survey.copy()
    out["themes"] = coded.map(lambda x: "|".join(x[0]) if x[0] else None)
    out["sentiment"] = coded.map(lambda x: x[1])
    return out


def theme_trends(survey_coded: pd.DataFrame) -> pd.DataFrame:
    """Monthly count and share of negative comments by service and theme."""
    s = survey_coded.dropna(subset=["themes"]).copy()
    s["month"] = pd.to_datetime(s.responded_at).dt.to_period("M").astype(str)
    s = s.assign(theme=s.themes.str.split("|")).explode("theme")
    g = s.groupby(["service_code", "month", "theme"]).agg(
        comments=("response_id", "count"),
        negative=("sentiment", lambda x: int((x == "negative").sum()))).reset_index()
    g["negative_share"] = (g.negative / g.comments).round(3)
    return g


def review_sample(survey_coded: pd.DataFrame, n=60, seed=1) -> pd.DataFrame:
    """Random sample for a person to confirm or correct the coding (human review)."""
    s = survey_coded.dropna(subset=["themes"])
    return s.sample(min(n, len(s)), random_state=seed)[["response_id", "service_code", "comment", "themes", "sentiment"]] \
        .assign(reviewer_agrees="", reviewer_note="")
