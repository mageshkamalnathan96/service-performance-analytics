"""Trend and risk detection: daily anomalies (p-chart) and service-standard breaches."""
import numpy as np
import pandas as pd
from scipy.stats import binom

DAILY_SQL = """
SELECT d.date, s.service_code, count(*) AS started,
       sum(CASE WHEN f.is_error THEN 1 ELSE 0 END) AS errors,
       sum(CASE WHEN f.is_submitted THEN 1 ELSE 0 END) AS submitted
FROM fact_session f JOIN dim_date d USING (date_key) JOIN dim_service s USING (service_key)
WHERE f.channel_key = 1 GROUP BY ALL ORDER BY s.service_code, d.date
"""


def anomalies(con, count_col="errors", window=56, lag=21, span=3, alpha=0.001) -> pd.DataFrame:
    """p-chart: compare each day's rate with a trailing baseline that ends `lag` days earlier
    (the gap keeps a problem that lasts a few weeks from hiding itself in its own baseline).
    Each day is tested on the last `span` days pooled, with the exact binomial tail probability,
    so low-volume services and weekends neither hide a real problem nor raise false alarms. Returns every day with its z-score and p-value."""
    d = con.execute(DAILY_SQL).df()
    out = []
    for _, g in d.groupby("service_code"):
        g = g.sort_values("date").copy()
        num = g[count_col].shift(lag).rolling(window, min_periods=28).sum()
        den = g["started"].shift(lag).rolling(window, min_periods=28).sum()
        p0 = num / den
        k = g[count_col].rolling(span, min_periods=1).sum()
        n = g["started"].rolling(span, min_periods=1).sum()
        g["rate"] = k / n
        g["baseline"] = p0
        g["z"] = (g.rate - p0) / np.sqrt(p0 * (1 - p0) / n)
        g["p_value"] = binom.sf(k - 1, n, p0.fillna(0.5))
        g["flag"] = (g.p_value < alpha) & (g.rate > p0)
        out.append(g)
    res = pd.concat(out)
    res["date"] = pd.to_datetime(res.date)
    return res[["date", "service_code", "started", "rate", "baseline", "z", "p_value", "flag"]].reset_index(drop=True)


def episodes(daily: pd.DataFrame, gap_days=10, min_days=2, single_day_p=1e-6) -> pd.DataFrame:
    """Alerts: runs of flagged days (at least `min_days` within `gap_days` of each other),
    or one extremely unlikely day. Single noisy days do not raise an alert."""
    rows = []
    f = daily[daily.flag]
    for svc, g in f.sort_values("date").groupby("service_code"):
        ep = (g.date.diff().dt.days > gap_days).cumsum()
        for _, e in g.assign(ep=ep.values).groupby("ep"):
            if len(e) >= min_days or e.p_value.min() < single_day_p:
                rows.append({"service_code": svc, "start": e.date.min().date(), "end": e.date.max().date(),
                             "days_flagged": len(e), "peak_rate": round(e.rate.max(), 4),
                             "baseline": round(e.baseline.mean(), 4), "max_z": round(e.z.max(), 1)})
    return pd.DataFrame(rows, columns=["service_code", "start", "end", "days_flagged", "peak_rate", "baseline", "max_z"])


def standard_breaches(monthly: pd.DataFrame) -> pd.DataFrame:
    m = monthly[monthly.p90_decision_days > monthly.service_standard_days]
    return m[["year_month", "service_code", "p90_decision_days", "service_standard_days", "submissions"]].round(2)
