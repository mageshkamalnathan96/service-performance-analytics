"""Generate synthetic digital-service data (no real people or records).

Creates three raw extracts, the way they might arrive from separate systems:
  sessions.csv   one row per application started, on any channel
  survey.csv     post-service satisfaction survey, with free-text comments
  releases.csv   product release log

Known effects are built in so the analysis can be checked against the truth
(see TRUE_EFFECTS). A few kinds of dirty data are injected on purpose.
"""
import numpy as np
import pandas as pd
from .config import SERVICES, START, END, RAW, ensure_dirs

RELEASES = [
    ("R-101", "SAA", "2026-03-10", "Simplified income verification step", "feature"),
    ("R-102", "CRS", "2026-04-01", "Seasonal booking page refresh (visual only)", "content"),
    ("R-103", "BRG", "2026-06-02", "New address lookup component", "feature"),
    ("R-104", "BRG", "2026-06-23", "Address lookup hotfix", "fix"),
    ("R-105", "DLR", "2026-09-15", "Photo upload redesign", "feature"),
]
# The truth the release-impact analysis should recover (change in online completion rate, points).
TRUE_EFFECTS = {"R-101": +0.08, "R-102": 0.0, "R-103": -0.06, "R-104": +0.06, "R-105": +0.05}

BASE = {  # online behaviour before any release
    "DLR": dict(p_err=0.012, p_abandon=0.20, minutes=13, decision_mean=1.4),
    "BRG": dict(p_err=0.015, p_abandon=0.18, minutes=17, decision_mean=2.2),
    "SAA": dict(p_err=0.010, p_abandon=0.27, minutes=31, decision_mean=6.8),
    "CRS": dict(p_err=0.008, p_abandon=0.12, minutes=7, decision_mean=0.3),
}

COMMENTS = {
    "ease_of_use": (["Really easy to follow, done in minutes", "Clear steps and simple language", "Much simpler than last year"],
                    ["The form was confusing", "Too many steps, I got lost", "Hard to know what to enter in some fields"]),
    "speed": (["Got my decision quickly", "Faster than I expected"],
              ["Took far too long to hear back", "Still waiting on a decision after weeks"]),
    "technical_issue": ([], ["The page crashed when I hit submit", "Got an error and had to start over", "Site kept timing out"]),
    "verification": (["Income verification was painless this time"],
                     ["Uploading income documents was a nightmare", "Verification step asked for documents I don't have"]),
    "address_lookup": ([], ["Address lookup could not find my address", "Address field would not accept my postal code"]),
    "photo_upload": (["New photo upload worked first try"], ["Photo upload kept rejecting my picture", "Could not upload my photo from my phone"]),
    "payment": (["Payment was smooth"], ["Payment failed twice before it went through"]),
    "staff": (["Staff on the phone were very helpful", "Agent was friendly and patient"], ["Phone wait was over an hour"]),
}


def _season(service, dates):
    m = dates.month.values
    if service == "CRS":
        return np.where(np.isin(m, [4, 5, 6, 7]), 1.9, np.where(np.isin(m, [11, 12, 1, 2]), 0.45, 1.0))
    if service == "SAA":
        return np.where(np.isin(m, [8, 9]), 2.2, np.where(m == 1, 1.5, 0.8))
    return np.ones(len(m))


def _release_shift(service, day):
    """Per-day change to error and abandonment rates and minutes, from releases."""
    d_err = d_ab = d_min = 0.0
    if service == "SAA" and day >= pd.Timestamp("2026-03-10"):
        d_ab -= 0.08; d_min -= 7
    if service == "BRG" and pd.Timestamp("2026-06-02") <= day < pd.Timestamp("2026-06-23"):
        d_err += 0.05; d_ab += 0.01
    if service == "DLR" and day >= pd.Timestamp("2026-09-15"):
        d_ab -= 0.05; d_min -= 2
    return d_err, d_ab, d_min


def generate(seed=1, scale=1.0):
    ensure_dirs()
    rng = np.random.default_rng(seed)
    days = pd.date_range(START, END, freq="D")
    total_days = len(days)
    frames = []
    for svc in SERVICES:
        code = svc["service_code"]
        season = _season(code, days)
        weekday = np.where(days.dayofweek >= 5, 0.55, 1.0)
        if code == "CRS":
            weekday = np.where(days.dayofweek >= 5, 1.2, 1.0)
        counts = rng.poisson(svc["daily_volume"] * scale * season * weekday)
        for i, (day, n) in enumerate(zip(days, counts)):
            if n == 0:
                continue
            b = BASE[code]
            d_err, d_ab, d_min = _release_shift(code, day)
            online_share = svc["base_online_share"] + 0.06 * i / total_days
            channel = rng.choice(["online", "phone", "in_person"], size=n,
                                 p=[online_share, (1 - online_share) * 0.45, (1 - online_share) * 0.55])
            online = channel == "online"
            u = rng.random(n)
            p_err, p_ab = b["p_err"] + d_err, b["p_abandon"] + d_ab
            status = np.where(~online, "submitted",
                              np.where(u < p_err, "error", np.where(u < p_err + p_ab, "abandoned", "submitted")))
            start = day + pd.to_timedelta(rng.integers(6 * 60, 23 * 60, n), unit="m")
            minutes = np.where(online, rng.lognormal(np.log(max(b["minutes"] + d_min, 3)), 0.45, n),
                               rng.lognormal(np.log(12), 0.3, n))
            minutes = np.where(status == "abandoned", minutes * rng.uniform(0.1, 0.7, n), minutes)
            submitted = start + pd.to_timedelta(np.round(minutes, 2), unit="m")
            backlog = 2.2 if (code == "SAA" and day.month in (8, 9)) else 1.0
            ddays = rng.gamma(2.0, b["decision_mean"] * backlog / 2.0, n)
            decided = submitted + pd.to_timedelta(np.round(ddays * 24, 2), unit="h")
            outcome = np.where(rng.random(n) < 0.92, "approved", "refused")
            frames.append(pd.DataFrame({
                "service_code": code, "channel": channel, "status": status,
                "started_at": start,
                "submitted_at": np.where(status == "submitted", submitted, pd.NaT),
                "decided_at": np.where(status == "submitted", decided, pd.NaT),
                "outcome": np.where(status == "submitted", outcome, None),
                "device": np.where(online, rng.choice(["mobile", "desktop", "tablet"], n, p=[0.55, 0.4, 0.05]), None),
            }))
    sessions = pd.concat(frames, ignore_index=True)
    sessions.insert(0, "session_id", [f"S{i:07d}" for i in range(1, len(sessions) + 1)])
    for c in ("submitted_at", "decided_at"):
        sessions[c] = pd.to_datetime(sessions[c])

    survey = _survey(sessions, rng)
    sessions = _make_dirty(sessions, rng)
    survey = _make_dirty_survey(survey, rng)
    releases = pd.DataFrame(RELEASES, columns=["release_id", "service_code", "release_date", "description", "release_type"])

    sessions.to_csv(RAW / "sessions.csv", index=False)
    survey.to_csv(RAW / "survey.csv", index=False)
    releases.to_csv(RAW / "releases.csv", index=False)
    return {"sessions": len(sessions), "survey": len(survey), "releases": len(releases)}


def _survey(s, rng):
    respond = ((s.status == "submitted") & (rng.random(len(s)) < 0.09)) | \
              ((s.status == "error") & (rng.random(len(s)) < 0.15))
    r = s[respond].copy()
    when = r.submitted_at.fillna(r.started_at)
    day = when.dt.normalize()
    mins = (r.submitted_at - r.started_at).dt.total_seconds() / 60
    score = 4.3 - 0.025 * mins.fillna(20).clip(0, 60) + rng.normal(0, 0.8, len(r))
    score -= np.where(r.status == "error", 2.2, 0)
    score += np.where((r.service_code == "SAA") & (day >= "2026-03-10"), 0.5, 0)
    score -= np.where((r.service_code == "BRG") & (day >= "2026-06-02") & (day < "2026-06-23"), 0.9, 0)
    score += np.where((r.service_code == "DLR") & (day >= "2026-09-15"), 0.35, 0)
    score -= np.where((r.service_code == "SAA") & day.dt.month.isin([8, 9]), 0.6, 0)
    r["csat"] = np.clip(np.round(score), 1, 5).astype(int)

    comments = []
    for code, st, sc, d in zip(r.service_code, r.status, r.csat, day):
        if rng.random() > 0.45:
            comments.append(None); continue
        pos = sc >= 4
        if st == "error":
            theme = "technical_issue"
        elif code == "BRG" and pd.Timestamp("2026-06-02") <= d < pd.Timestamp("2026-06-23") and rng.random() < 0.6:
            theme = "address_lookup"
        elif code == "SAA" and rng.random() < 0.35:
            theme = "verification" if not (pos and d < pd.Timestamp("2026-03-10")) else "ease_of_use"
        elif code == "DLR" and d >= pd.Timestamp("2026-09-15") and rng.random() < 0.3:
            theme = "photo_upload"
        elif code == "SAA" and d.month in (8, 9) and not pos and rng.random() < 0.5:
            theme = "speed"
        else:
            theme = rng.choice(["ease_of_use", "speed", "payment", "staff"])
        good, bad = COMMENTS[theme]
        pool = good if (pos and good) else (bad or good)
        comments.append(rng.choice(pool))
    r["comment"] = comments
    out = pd.DataFrame({"response_id": [f"R{i:06d}" for i in range(1, len(r) + 1)], "session_id": r.session_id.values,
                        "service_code": r.service_code.values, "responded_at": (when + pd.Timedelta(hours=2)).values,
                        "csat": r.csat.values, "comment": r.comment.values})
    return out


def _make_dirty(s, rng):
    n = len(s)
    dup = s.sample(frac=0.006, random_state=1)                            # duplicate extracts
    s = pd.concat([s, dup], ignore_index=True)
    idx = rng.choice(len(s), int(n * 0.01), replace=False)                # inconsistent channel labels
    s.loc[idx, "channel"] = s.loc[idx, "channel"].map({"online": "Online ", "phone": "PHONE", "in_person": "In-Person"})
    idx = rng.choice(len(s), int(n * 0.002), replace=False)               # missing service code
    s.loc[idx, "service_code"] = None
    sub = s.index[s.submitted_at.notna()]
    idx = rng.choice(sub, int(n * 0.002), replace=False)                  # decided before submitted
    s.loc[idx, "decided_at"] = s.loc[idx, "submitted_at"] - pd.Timedelta(days=3)
    idx = rng.choice(len(s), int(n * 0.001), replace=False)               # future-dated start
    s.loc[idx, "started_at"] = pd.Timestamp("2031-01-01")
    return s


def _make_dirty_survey(v, rng):
    idx = rng.choice(len(v), max(1, int(len(v) * 0.004)), replace=False)  # out-of-range scores
    v.loc[idx, "csat"] = rng.choice([0, 6, 9], len(idx))
    idx = rng.choice(len(v), max(1, int(len(v) * 0.003)), replace=False)  # orphan responses
    v.loc[idx, "session_id"] = "S9999999"
    return v


if __name__ == "__main__":
    print(generate())
