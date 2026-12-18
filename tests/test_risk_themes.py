from spa import risk, kpis
from spa.themes import code_comment


def test_error_alert_finds_the_address_lookup_issue_only(pipeline):
    alerts = risk.episodes(risk.anomalies(pipeline["con"]))
    assert len(alerts) == 1
    a = alerts.iloc[0]
    assert a.service_code == "BRG" and str(a.start) >= "2026-06-02" and str(a.start) <= "2026-06-09"


def test_standard_breaches_are_the_fall_backlog(pipeline):
    b = risk.standard_breaches(kpis.monthly(pipeline["con"]))
    assert set(zip(b.service_code, b.year_month)) == {("SAA", "2025-08"), ("SAA", "2025-09"),
                                                      ("SAA", "2026-08"), ("SAA", "2026-09")}


def test_comment_coding():
    assert code_comment("The page crashed when I hit submit") == (["technical_issue"], "negative")
    assert code_comment("Really easy to follow, done in minutes") == (["ease_of_use"], "positive")
    themes, s = code_comment("Address lookup could not find my address")
    assert themes == ["address_lookup"] and s == "negative"
    assert code_comment(None) == ([], None)
