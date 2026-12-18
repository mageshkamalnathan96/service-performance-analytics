"""Evaluate the impact of each release.

For each release: compare the 28 days before with the 28 days after (or until the next
release of the same service), as a difference-in-differences against the other services
over the same days, so seasonality and Alberta-wide effects are not credited to the release.
The verdict only says "improved" or "worsened" when the 95% interval excludes zero AND the
change is big enough to matter (MIN_EFFECT). placebo() measures how often this misfires.
"""
import numpy as np
import pandas as pd
from .config import EVENTS

DAILY_SQL = """
SELECT d.date, s.service_code,
       count(*) AS n,
       sum(CASE WHEN f.is_submitted THEN 1 ELSE 0 END) AS completion_rate,
       sum(CASE WHEN f.is_error THEN 1 ELSE 0 END) AS error_rate
FROM fact_session f JOIN dim_date d USING (date_key) JOIN dim_service s USING (service_key)
WHERE f.channel_key = 1
GROUP BY ALL ORDER BY d.date
"""
SAT_SQL = """
SELECT d.date, s.service_code, count(*) AS n, sum(CASE WHEN f.is_satisfied THEN 1 ELSE 0 END) AS csat
FROM fact_survey f JOIN dim_date d USING (date_key) JOIN dim_service s USING (service_key) GROUP BY ALL
"""
# Smallest change worth reporting, so tiny but "significant" wobbles are not called wins or losses.
MIN_EFFECT = {"completion_rate": 0.02, "error_rate": 0.01, "csat": 0.05}


def _windows(rel, all_rel, days=28):
    d = pd.Timestamp(rel.release_date)
    later = all_rel[(all_rel.service_code == rel.service_code) & (pd.to_datetime(all_rel.release_date) > d)]
    end = d + pd.Timedelta(days=days)
    if len(later):
        end = min(end, pd.to_datetime(later.release_date).min() - pd.Timedelta(days=1))
    return (d - pd.Timedelta(days=days), d - pd.Timedelta(days=1)), (d + pd.Timedelta(days=1), end)


def _did(daily, svc, controls, pre, post, metric):
    """Difference-in-differences of pooled proportions with a normal-approximation 95% interval.
    Control services are weighted equally (each one's own rate), so a big service cannot dominate."""
    def cell(lo, hi, services):
        w = daily[(daily.date >= lo) & (daily.date <= hi) & daily.service_code.isin(services)]
        g = w.groupby("service_code")[[metric, "n"]].sum()
        g = g[g.n > 0]
        if g.empty:
            return np.nan, np.nan, 0
        p = g[metric] / g.n
        var = (p * (1 - p) / g.n).sum() / len(g) ** 2
        days = w.date.nunique()
        return p.mean(), var, days
    t0, v1, d0 = cell(*pre, [svc]); t1, v2, d1 = cell(*post, [svc])
    c0, v3, _ = cell(*pre, controls); c1, v4, _ = cell(*post, controls)
    if min(d0, d1) < 7 or np.isnan(c0) or np.isnan(c1):
        return np.nan, np.nan, np.nan, d0, d1
    est = (t1 - t0) - (c1 - c0)
    se = np.sqrt(v1 + v2 + v3 + v4)
    return est, est - 1.96 * se, est + 1.96 * se, d0, d1


def _event_services(lo, hi):
    """Services with a known non-release event overlapping [lo, hi]."""
    return {e["service_code"] for e in EVENTS
            if pd.Timestamp(e["start"]) <= hi and pd.Timestamp(e["end"]) >= lo}


def _daily(con):
    daily = con.execute(DAILY_SQL).df()
    daily["date"] = pd.to_datetime(daily.date)
    sat = con.execute(SAT_SQL).df()
    sat["date"] = pd.to_datetime(sat.date)
    return daily, sat


def evaluate(con, releases: pd.DataFrame, only=None, data=None) -> pd.DataFrame:
    """only: evaluate just these release_ids (the others still shape windows and controls)."""
    daily, sat = data or _daily(con)
    rows = []
    for _, r in releases.iterrows():
        if only is not None and r.release_id not in only:
            continue
        pre, post = _windows(r, releases)
        busy = releases[(releases.service_code != r.service_code) &
                        (pd.to_datetime(releases.release_date).between(pre[0], post[1]))].service_code
        events = _event_services(pre[0], post[1])
        controls = [s for s in sorted(daily.service_code.unique())
                    if s != r.service_code and s not in set(busy) and s not in events]
        for metric, data in (("completion_rate", daily), ("error_rate", daily), ("csat", sat)):
            est, lo, hi, n_pre, n_post = _did(data, r.service_code, controls, pre, post, metric)
            good = est > 0 if metric != "error_rate" else est < 0
            if np.isnan(est):
                verdict = "insufficient data"
            else:
                clear = not (lo <= 0 <= hi) and abs(est) >= MIN_EFFECT[metric]
                verdict = ("improved" if good else "worsened") if clear else "no clear change"
            rows.append({"release_id": r.release_id, "service_code": r.service_code,
                         "release_date": pd.Timestamp(r.release_date).date(), "description": r.description,
                         "metric": metric, "effect": round(est, 4), "ci_low": round(lo, 4), "ci_high": round(hi, 4),
                         "days_before": n_pre, "days_after": n_post, "controls": ",".join(controls),
                         "verdict": verdict})
    return pd.DataFrame(rows)


def placebo(con, releases: pd.DataFrame, n=40, seed=5) -> dict:
    """Check the method on fake 'releases' placed where nothing changed.
    The share flagged as improved/worsened is the method's real false-positive rate."""
    rng = np.random.default_rng(seed)
    days = pd.date_range("2025-09-01", "2026-10-15", freq="D")
    real = releases.assign(release_date=pd.to_datetime(releases.release_date))
    fakes = []
    while len(fakes) < n:
        svc = rng.choice(["DLR", "BRG", "SAA", "CRS"])
        d = pd.Timestamp(rng.choice(days))
        near = real[(abs((real.release_date - d).dt.days) <= 60)]
        if svc in set(near.service_code) or svc in _event_services(d - pd.Timedelta(days=28), d + pd.Timedelta(days=28)):
            continue
        fakes.append((f"P-{len(fakes):02d}", svc, d, "placebo", "none"))
    fake = pd.DataFrame(fakes, columns=["release_id", "service_code", "release_date", "description", "release_type"])
    data = _daily(con)
    res = pd.concat([evaluate(con, pd.concat([fake.iloc[[i]], real], ignore_index=True), only={fake.release_id[i]}, data=data) for i in range(len(fake))], ignore_index=True)
    res = res[res.verdict != "insufficient data"]
    by_metric = res.groupby("metric").apply(lambda g: round((g.verdict != "no clear change").mean(), 3),
                                            include_groups=False)
    return {"placebo_tests": len(res), "false_positive_rate": round((res.verdict != "no clear change").mean(), 3),
            "by_metric": by_metric.to_dict()}
