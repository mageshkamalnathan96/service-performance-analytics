"""Collect and cleanse the raw extracts.

Every rule is logged, and rows that cannot be fixed are quarantined with a reason
rather than dropped silently, so row counts always reconcile:
    raw rows = clean rows + quarantined rows + duplicates removed
"""
import pandas as pd
from .config import RAW, CLEAN, SERVICES, ensure_dirs

CHANNEL_MAP = {"online": "online", "phone": "phone", "in_person": "in_person", "in-person": "in_person"}
VALID_SERVICES = {s["service_code"] for s in SERVICES}
AS_OF = pd.Timestamp("2026-12-01")


def cleanse_sessions(raw: pd.DataFrame):
    log = []
    df = raw.copy()
    for c in ("started_at", "submitted_at", "decided_at"):
        df[c] = pd.to_datetime(df[c], errors="coerce")

    before = len(df)
    df = df.drop_duplicates(subset="session_id", keep="first")
    dupes = before - len(df)
    log.append(("sessions", "duplicate session_id removed", dupes))

    norm = df["channel"].astype(str).str.strip().str.lower()
    fixed = int((norm != df["channel"]).sum())
    df["channel"] = norm.map(CHANNEL_MAP)
    log.append(("sessions", "channel label standardized", fixed))

    reasons = pd.Series(None, index=df.index, dtype=object)
    reasons[~df.service_code.isin(VALID_SERVICES)] = "missing or unknown service_code"
    reasons[reasons.isna() & df.channel.isna()] = "unknown channel"
    reasons[reasons.isna() & (df.started_at >= AS_OF)] = "start date in the future"
    reasons[reasons.isna() & (df.decided_at < df.submitted_at)] = "decided before submitted"
    q = df[reasons.notna()].assign(reason=reasons[reasons.notna()])
    clean = df[reasons.isna()].copy()
    for r, n in q.reason.value_counts().items():
        log.append(("sessions", f"quarantined: {r}", int(n)))
    return clean, q, dupes, log


def cleanse_survey(raw: pd.DataFrame, valid_sessions: pd.Series):
    log = []
    v = raw.copy()
    v["responded_at"] = pd.to_datetime(v["responded_at"], errors="coerce")
    v["comment"] = v["comment"].where(v["comment"].notna(), None)
    reasons = pd.Series(None, index=v.index, dtype=object)
    reasons[~v.csat.between(1, 5)] = "csat outside 1-5"
    reasons[reasons.isna() & ~v.session_id.isin(valid_sessions)] = "no matching session"
    q = v[reasons.notna()].assign(reason=reasons[reasons.notna()])
    clean = v[reasons.isna()].copy()
    for r, n in q.reason.value_counts().items():
        log.append(("survey", f"quarantined: {r}", int(n)))
    return clean, q, log


def run():
    ensure_dirs()
    raw_s = pd.read_csv(RAW / "sessions.csv")
    raw_v = pd.read_csv(RAW / "survey.csv")
    rel = pd.read_csv(RAW / "releases.csv", parse_dates=["release_date"])
    s, qs, dupes, log1 = cleanse_sessions(raw_s)
    v, qv, log2 = cleanse_survey(raw_v, s.session_id)
    s.to_parquet(CLEAN / "sessions.parquet", index=False)
    v.to_parquet(CLEAN / "survey.parquet", index=False)
    rel.to_parquet(CLEAN / "releases.parquet", index=False)
    pd.concat([qs, qv], ignore_index=True).astype(str).to_csv(CLEAN / "quarantine.csv", index=False)
    log = pd.DataFrame(log1 + log2, columns=["table", "rule", "rows"])
    log.to_csv(CLEAN / "cleansing_log.csv", index=False)
    recon = {
        "sessions_raw": len(raw_s), "sessions_clean": len(s), "sessions_quarantined": len(qs), "sessions_duplicates": dupes,
        "survey_raw": len(raw_v), "survey_clean": len(v), "survey_quarantined": len(qv),
    }
    assert recon["sessions_raw"] == recon["sessions_clean"] + recon["sessions_quarantined"] + dupes
    assert recon["survey_raw"] == recon["survey_clean"] + recon["survey_quarantined"]
    return recon, log
