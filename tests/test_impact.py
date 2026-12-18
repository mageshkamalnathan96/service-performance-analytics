from spa import impact
from spa.generate import TRUE_EFFECTS


def test_recovers_known_release_effects(pipeline):
    res = impact.evaluate(pipeline["con"], pipeline["releases"])
    comp = res[res.metric == "completion_rate"].set_index("release_id")
    for rid, truth in TRUE_EFFECTS.items():
        r = comp.loc[rid]
        assert r.ci_low <= truth <= r.ci_high, f"{rid}: true {truth} outside [{r.ci_low}, {r.ci_high}]"
    assert comp.verdict.to_dict() == {"R-101": "improved", "R-102": "no clear change", "R-103": "worsened",
                                      "R-104": "improved", "R-105": "improved"}


def test_controls_exclude_busy_services(pipeline):
    res = impact.evaluate(pipeline["con"], pipeline["releases"])
    r101 = res[res.release_id == "R-101"].controls.iloc[0].split(",")
    assert "CRS" not in r101  # CRS had its own release inside R-101's window


def test_placebo_false_positive_rate(pipeline):
    p = impact.placebo(pipeline["con"], pipeline["releases"])
    assert p["placebo_tests"] >= 100
    assert p["by_metric"]["completion_rate"] <= 0.10
    assert p["by_metric"]["error_rate"] <= 0.10
