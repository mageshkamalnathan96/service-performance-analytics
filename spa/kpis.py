"""KPI framework: compute every KPI in kpis.yml by service and month, then rate it Red / Amber / Green."""
import pandas as pd
from .config import load_kpis

MONTHLY_SQL = """
WITH ses AS (
  SELECT d.year_month, s.service_code, s.service_standard_days, f.*
  FROM fact_session f JOIN dim_date d USING (date_key) JOIN dim_service s USING (service_key)
), online AS (
  SELECT year_month, service_code,
         count(*) AS online_started,
         avg(CASE WHEN is_submitted THEN 1.0 ELSE 0 END) AS completion_rate,
         avg(CASE WHEN is_error THEN 1.0 ELSE 0 END) AS error_rate,
         median(minutes_to_submit) AS median_minutes
  FROM ses WHERE channel_key = 1 GROUP BY ALL
), allch AS (
  SELECT year_month, service_code, any_value(service_standard_days) AS service_standard_days,
         count(*) FILTER (WHERE is_submitted) AS submissions,
         count(*) FILTER (WHERE is_submitted AND channel_key = 1) * 1.0
           / nullif(count(*) FILTER (WHERE is_submitted), 0) AS digital_uptake,
         quantile_cont(decision_days, 0.9) AS p90_decision_days
  FROM ses GROUP BY ALL
), sat AS (
  SELECT d.year_month, s.service_code, count(*) AS responses, avg(CASE WHEN is_satisfied THEN 1.0 ELSE 0 END) AS csat
  FROM fact_survey f JOIN dim_date d USING (date_key) JOIN dim_service s USING (service_key) GROUP BY ALL
)
SELECT a.year_month, a.service_code, a.service_standard_days, a.submissions, o.online_started,
       o.completion_rate, o.error_rate, o.median_minutes, a.p90_decision_days, a.digital_uptake,
       t.responses, t.csat
FROM allch a LEFT JOIN online o USING (year_month, service_code) LEFT JOIN sat t USING (year_month, service_code)
ORDER BY a.service_code, a.year_month
"""


def rag(value, target, direction, band):
    if pd.isna(value):
        return "Grey"
    gap = (value - target) if direction == "higher" else (target - value)
    return "Green" if gap >= 0 else "Amber" if gap >= -band else "Red"


def monthly(con) -> pd.DataFrame:
    return con.execute(MONTHLY_SQL).df()


def scorecard(monthly_df: pd.DataFrame, month: str | None = None) -> pd.DataFrame:
    """Long table: one row per service x KPI for the chosen month, with target, prior month and RAG."""
    month = month or monthly_df.year_month.max()
    months = sorted(monthly_df.year_month.unique())
    prev = months[months.index(month) - 1] if months.index(month) > 0 else None
    rows = []
    for k in load_kpis():
        for _, r in monthly_df[monthly_df.year_month == month].iterrows():
            target = r.service_standard_days if k.get("target_from_service") else k["target"]
            p = monthly_df[(monthly_df.year_month == prev) & (monthly_df.service_code == r.service_code)]
            prior = p[k["id"]].iloc[0] if len(p) else None
            rows.append({"month": month, "service_code": r.service_code, "kpi": k["id"], "kpi_name": k["name"],
                         "value": r[k["id"]], "target": target, "prior": prior,
                         "change": None if prior is None else r[k["id"]] - prior,
                         "status": rag(r[k["id"]], target, k["direction"], k["amber_band"])})
    return pd.DataFrame(rows)
