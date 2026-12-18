"""Load cleansed data into a DuckDB star schema.

Facts:      fact_session (one row per application started), fact_survey (one row per response)
Dimensions: dim_date, dim_service, dim_channel, dim_release
"""
import duckdb
import pandas as pd
from .config import CLEAN, DB_PATH, SERVICES
from .themes import code_survey


def build(db_path=DB_PATH):
    s = pd.read_parquet(CLEAN / "sessions.parquet")
    v = code_survey(pd.read_parquet(CLEAN / "survey.parquet"))
    rel = pd.read_parquet(CLEAN / "releases.parquet")
    if db_path != ":memory:":
        db_path.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))

    con.register("svc", pd.DataFrame(SERVICES))
    con.execute("""
      CREATE TABLE dim_service AS
      SELECT row_number() OVER (ORDER BY service_code) AS service_key, service_code, service_name, ministry,
             service_standard_days
      FROM svc""")
    con.execute("""
      CREATE TABLE dim_channel AS SELECT * FROM (VALUES (1,'online','Online'),(2,'phone','Phone'),
             (3,'in_person','In person')) t(channel_key, channel_code, channel_name)""")
    con.execute("""
      CREATE TABLE dim_date AS
      SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_key, CAST(d AS DATE) AS date,
             year(d) AS year, month(d) AS month, strftime(d, '%Y-%m') AS year_month,
             'Q' || quarter(d) AS quarter,
             CASE WHEN month(d) >= 4 THEN year(d) + 1 ELSE year(d) END AS fiscal_year,  -- GoA fiscal year ends Mar 31
             dayname(d) AS weekday, isodow(d) >= 6 AS is_weekend
      FROM range(DATE '2025-07-01', DATE '2026-12-31', INTERVAL 1 DAY) r(d)""")
    con.register("rel", rel)
    con.execute("""
      CREATE TABLE dim_release AS
      SELECT r.release_id, s.service_key, CAST(r.release_date AS DATE) AS release_date,
             CAST(strftime(r.release_date, '%Y%m%d') AS INTEGER) AS date_key, r.description, r.release_type
      FROM rel r JOIN dim_service s USING (service_code)""")

    con.register("ses", s)
    con.execute("""
      CREATE TABLE fact_session AS
      SELECT x.session_id,
             CAST(strftime(x.started_at, '%Y%m%d') AS INTEGER) AS date_key,
             s.service_key, c.channel_key, x.status, x.device, x.outcome,
             x.status = 'submitted' AS is_submitted,
             x.status = 'error' AS is_error,
             x.status = 'abandoned' AS is_abandoned,
             CASE WHEN x.status = 'submitted' THEN date_diff('second', x.started_at, x.submitted_at) / 60.0 END
               AS minutes_to_submit,
             CASE WHEN x.status = 'submitted' THEN date_diff('second', x.submitted_at, x.decided_at) / 86400.0 END
               AS decision_days
      FROM ses x JOIN dim_service s USING (service_code) JOIN dim_channel c ON c.channel_code = x.channel""")
    con.register("srv", v)
    con.execute("""
      CREATE TABLE fact_survey AS
      SELECT v.response_id, v.session_id, CAST(strftime(v.responded_at, '%Y%m%d') AS INTEGER) AS date_key,
             s.service_key, v.csat, v.csat >= 4 AS is_satisfied, v.comment, v.themes, v.sentiment
      FROM srv v JOIN dim_service s USING (service_code)""")
    return con


def table_counts(con):
    names = ["dim_date", "dim_service", "dim_channel", "dim_release", "fact_session", "fact_survey"]
    return {n: con.execute(f"SELECT count(*) FROM {n}").fetchone()[0] for n in names}
