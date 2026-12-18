def test_counts_and_keys(pipeline):
    con = pipeline["con"]
    assert con.execute("SELECT count(*) FROM fact_session").fetchone()[0] == pipeline["recon"]["sessions_clean"]
    assert con.execute("SELECT count(*) FROM fact_survey").fetchone()[0] == pipeline["recon"]["survey_clean"]
    for fact, dim, key in [("fact_session", "dim_date", "date_key"), ("fact_session", "dim_service", "service_key"),
                           ("fact_session", "dim_channel", "channel_key"), ("fact_survey", "dim_date", "date_key"),
                           ("fact_survey", "dim_service", "service_key")]:
        orphans = con.execute(f"SELECT count(*) FROM {fact} f ANTI JOIN {dim} d USING ({key})").fetchone()[0]
        assert orphans == 0, f"{fact}.{key} has rows with no {dim}"


def test_unique_keys(pipeline):
    con = pipeline["con"]
    for t, k in [("dim_date", "date_key"), ("fact_session", "session_id"), ("fact_survey", "response_id")]:
        dup = con.execute(f"SELECT count(*) - count(DISTINCT {k}) FROM {t}").fetchone()[0]
        assert dup == 0


def test_fiscal_year(pipeline):
    con = pipeline["con"]
    fy = dict(con.execute("SELECT date_key, fiscal_year FROM dim_date WHERE date_key IN (20260331, 20260401)").fetchall())
    assert fy == {20260331: 2026, 20260401: 2027}
