"""Run the whole pipeline: python -m spa.run [--seed N] [--skip-generate]"""
import argparse
import time
import pandas as pd
from . import generate, cleanse, model, kpis, impact, risk, themes, report
from .config import OUT, CLEAN


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--skip-generate", action="store_true", help="use the raw files already in data/raw")
    a = ap.parse_args(argv)
    t = time.time()
    if not a.skip_generate:
        print("generate:", generate.generate(seed=a.seed))
    recon, log = cleanse.run()
    print("cleanse:", recon)
    con = model.build()
    counts = model.table_counts(con)
    print("model:", counts)

    monthly = kpis.monthly(con)
    score = kpis.scorecard(monthly)
    releases = pd.read_parquet(CLEAN / "releases.parquet")
    imp = impact.evaluate(con, releases)
    plc = impact.placebo(con, releases)
    alerts = risk.episodes(risk.anomalies(con))
    breaches = risk.standard_breaches(monthly)
    coded = con.execute("SELECT f.*, s.service_code, d.date AS responded_at FROM fact_survey f "
                        "JOIN dim_service s USING (service_key) JOIN dim_date d USING (date_key)").df()
    trends = themes.theme_trends(coded)

    report.save_tables(kpi_monthly=monthly, kpi_scorecard=score, release_impact=imp, placebo_check=plc,
                       error_alerts=alerts, standard_breaches=breaches, theme_trends=trends,
                       comment_review_sample=themes.review_sample(coded), cleansing_log=log, reconciliation=recon)
    report.powerbi_pack(con)
    report.dashboard(monthly, score, imp, alerts, breaches, trends, OUT / "dashboard.html")
    report.summary(recon, counts, score, imp, plc, alerts, breaches, trends, OUT / "summary.md")
    print(f"done in {time.time() - t:.1f}s -> {OUT}")


if __name__ == "__main__":
    main()
