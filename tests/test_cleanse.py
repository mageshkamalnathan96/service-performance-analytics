import pandas as pd
from spa.cleanse import cleanse_sessions, cleanse_survey


def _raw():
    return pd.DataFrame({
        "session_id": ["S1", "S1", "S2", "S3", "S4", "S5"],
        "service_code": ["DLR", "DLR", "BRG", None, "SAA", "CRS"],
        "channel": ["online", "online", "Online ", "phone", "In-Person", "fax"],
        "status": ["submitted"] * 6,
        "started_at": ["2026-01-01 09:00"] * 4 + ["2031-01-01 09:00", "2026-01-01 09:00"],
        "submitted_at": ["2026-01-01 09:10"] * 6,
        "decided_at": ["2026-01-02 09:00", "2026-01-02 09:00", "2025-12-30 09:00", "2026-01-02 09:00",
                       "2026-01-02 09:00", "2026-01-02 09:00"],
        "outcome": ["approved"] * 6, "device": [None] * 6})


def test_rules_and_reasons():
    clean, q, dupes, log = cleanse_sessions(_raw())
    assert dupes == 1
    assert list(clean.session_id) == ["S1"]
    reasons = dict(zip(q.session_id, q.reason))
    assert reasons == {"S2": "decided before submitted", "S3": "missing or unknown service_code",
                       "S4": "start date in the future", "S5": "unknown channel"}


def test_channel_labels_standardized():
    clean, q, _, _ = cleanse_sessions(_raw())
    assert set(pd.concat([clean, q]).channel.dropna()) <= {"online", "phone", "in_person"}


def test_survey_rules():
    v = pd.DataFrame({"response_id": ["R1", "R2", "R3"], "session_id": ["S1", "S1", "SX"],
                      "service_code": ["DLR"] * 3, "responded_at": ["2026-01-01"] * 3,
                      "csat": [4, 9, 3], "comment": [None, "x", "y"]})
    clean, q, _ = cleanse_survey(v, pd.Series(["S1"]))
    assert list(clean.response_id) == ["R1"]
    assert dict(zip(q.response_id, q.reason)) == {"R2": "csat outside 1-5", "R3": "no matching session"}


def test_full_run_reconciles(pipeline):
    r = pipeline["recon"]
    assert r["sessions_raw"] == r["sessions_clean"] + r["sessions_quarantined"] + r["sessions_duplicates"]
    assert r["survey_raw"] == r["survey_clean"] + r["survey_quarantined"]
    assert r["sessions_quarantined"] > 0 and r["sessions_duplicates"] > 0
