import pandas as pd
import pytest
from spa import kpis
from spa.config import CLEAN


@pytest.mark.parametrize("value,target,direction,band,expected", [
    (0.81, 0.80, "higher", 0.05, "Green"), (0.77, 0.80, "higher", 0.05, "Amber"), (0.70, 0.80, "higher", 0.05, "Red"),
    (0.015, 0.02, "lower", 0.01, "Green"), (0.025, 0.02, "lower", 0.01, "Amber"), (0.05, 0.02, "lower", 0.01, "Red"),
    (None, 0.8, "higher", 0.05, "Grey")])
def test_rag(value, target, direction, band, expected):
    assert kpis.rag(value, target, direction, band) == expected


def test_sql_matches_independent_pandas(pipeline):
    m = kpis.monthly(pipeline["con"])
    s = pd.read_parquet(CLEAN / "sessions.parquet")
    s["ym"] = pd.to_datetime(s.started_at).dt.strftime("%Y-%m")
    on = s[(s.service_code == "SAA") & (s.ym == "2026-05") & (s.channel == "online")]
    row = m[(m.service_code == "SAA") & (m.year_month == "2026-05")].iloc[0]
    assert row.completion_rate == pytest.approx((on.status == "submitted").mean())
    assert row.error_rate == pytest.approx((on.status == "error").mean())
    sub = s[(s.service_code == "SAA") & (s.ym == "2026-05") & (s.status == "submitted")]
    assert row.digital_uptake == pytest.approx((sub.channel == "online").mean())


def test_scorecard_shape(pipeline):
    sc = kpis.scorecard(kpis.monthly(pipeline["con"]))
    assert len(sc) == 4 * 6
    assert set(sc.status) <= {"Green", "Amber", "Red", "Grey"}
