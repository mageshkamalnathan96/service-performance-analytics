# Digital Service Performance Analytics

A performance analytics framework for government digital services. It collects and cleanses
service data, models it as a star schema, tracks KPIs against targets, evaluates the impact of
each release, flags trends and risks, and codes what people say in a satisfaction survey. The
results go to an interactive dashboard, a Power BI data pack and a short written summary for
decision makers.

> All data is **synthetic**: four fictional services, about 314,000 applications and 24,000
> survey responses over 17 months. No real people or records are used.

| Service | Code | Published service standard |
|---|---|---|
| Driver Licence Renewal | DLR | decision within 3 days |
| Business Name Registration | BRG | 5 days |
| Student Aid Application | SAA | 15 days |
| Campground Reservation | CRS | 1 day |

## What it answers

1. **How is each service performing?** A KPI scorecard with Red / Amber / Green status against targets.
2. **Did a release help or hurt?** A before-and-after comparison against the other services, with a confidence interval.
3. **What is going wrong right now?** Automatic error-rate alerts and service-standard breaches.
4. **What are people telling us?** Survey comments coded into themes and sentiment.

## Pipeline

```
 raw extracts (CSV)          cleanse                star schema (DuckDB)            analysis                 outputs
 ┌──────────────┐     ┌───────────────────┐     ┌──────────────────────┐     ┌───────────────────┐     ┌──────────────────┐
 │ sessions     │ ──▶ │ deduplicate       │ ──▶ │ fact_session         │ ──▶ │ KPI framework     │ ──▶ │ dashboard.html   │
 │ survey       │     │ standardize       │     │ fact_survey          │     │ release impact    │     │ summary.md       │
 │ releases     │     │ quarantine + log  │     │ dim_date / service / │     │ anomaly alerts    │     │ Power BI pack    │
 └──────────────┘     │ reconcile counts  │     │ channel / release    │     │ comment themes    │     │ CSV extracts     │
                      └───────────────────┘     └──────────────────────┘     └───────────────────┘     └──────────────────┘
```

## Quick start

```bash
pip install -r requirements.txt
python -m spa.run          # about 10 seconds; writes output/ and powerbi/data/
python -m pytest -q        # 22 tests
```

Open `output/dashboard.html` in a browser. Read `output/summary.md` for the written findings.

## Key results (default run, seed 1)

**Data quality.** 314,264 raw session rows: 310,844 clean, 1,546 quarantined with a reason
(missing service, future dates, decided before submitted, unknown channel), 1,874 duplicates
removed and 3,097 channel labels standardized. Every row is accounted for:
raw = clean + quarantined + duplicates.

**Release impact on online completion rate** (difference-in-differences, 95% interval):

| Release | Change | Built-in truth | Measured | Verdict |
|---|---|---|---|---|
| R-101 SAA | Simplified income verification | +8 pts | +7.8 pts | improved |
| R-102 CRS | Visual refresh only | 0 | −1.4 pts | no clear change |
| R-103 BRG | New address lookup | −6 pts | −6.8 pts | worsened |
| R-104 BRG | Address lookup hotfix | +6 pts | +4.4 pts | improved |
| R-105 DLR | Photo upload redesign | +5 pts | +5.8 pts | improved |

The true effects are built into the synthetic data, so the method can be checked. All five
verdicts match the truth.

**Method check (placebo test).** The same analysis run on 40 fake release dates, where nothing
changed, wrongly reported a change 2.5% of the time for completion rate and error rate, but
17.5% of the time for satisfaction. Satisfaction rests on far fewer survey responses, so the
report treats satisfaction verdicts as supporting evidence only.

**Risks found automatically.**
- One error-rate alert: BRG, June 3–23, 2026, up to 8.0% against a 1.7% baseline (the address lookup defect). No false alerts on the other 2,000+ service-days.
- SAA missed its 15-day service standard every August and September (90th percentile about 29 days), during the fall intake.

## Methods

**KPI framework (`kpis.yml`).** Each KPI has a definition, unit, target, direction (higher or
lower is better), Amber band and a plain-language reason it matters. Adding a KPI means adding
an entry and a column in the monthly SQL.

| KPI | Definition | Target |
|---|---|---|
| Online completion rate | submitted ÷ started, online | ≥ 80% |
| System error rate | sessions ending in an error ÷ started, online | ≤ 2% |
| Median time to submit | median minutes, completed online applications | ≤ 15 min |
| Time to decision (p90) | 90th percentile days, submission to decision | ≤ service standard |
| Digital uptake | online submissions ÷ all submissions | ≥ 70% |
| Customer satisfaction | survey ratings of 4 or 5 out of 5 | ≥ 75% |

**Release impact (`spa/impact.py`).** Compares the 28 days before and after each release (or up
to the next release of the same service) with the other services over the same days, so
seasonality is not credited to the release. A service is not used as a control while it has its
own release or a known non-release event (from the operations calendar in `config.py`). A
verdict needs both a 95% interval that excludes zero and a change big enough to matter.

**Anomaly alerts (`spa/risk.py`).** A p-chart: each day's error rate (pooled over 3 days) is
tested against a 56-day baseline that ends 21 days earlier, using the exact binomial
probability. That keeps weekends and small services from raising false alarms, and keeps a
multi-week problem from hiding inside its own baseline. Nearby flagged days are merged into one
alert.

**Survey comments (`spa/themes.py`).** Transparent keyword rules assign themes and sentiment, so
the coding can be audited. A random sample is exported to `comment_review_sample.csv` for a
person to confirm or correct before results are shared.

## Power BI

`powerbi/data/` holds the star schema as CSV files. `powerbi/measures.dax` lists the
relationships and the DAX measures (completion rate, error rate, digital uptake, p90 decision
days, CSAT, RAG status, month-over-month change and fiscal year to date, with the Government
of Alberta fiscal year ending March 31).

## Project layout

```
spa/
  config.py     services, service standards, event calendar, paths
  generate.py   synthetic data with known release effects and injected data-quality issues
  cleanse.py    cleansing rules, quarantine with reasons, row-count reconciliation
  model.py      DuckDB star schema
  kpis.py       monthly KPIs (SQL) and RAG scorecard
  impact.py     release impact (difference-in-differences) and placebo check
  risk.py       error-rate alerts (p-chart) and service-standard breaches
  themes.py     survey comment themes and sentiment, human review sample
  report.py     dashboard, summary, Power BI pack, CSV extracts
  run.py        runs everything
kpis.yml        KPI definitions and targets
powerbi/        DAX measures (data/ is generated)
tests/          22 pytest tests
```

## Tests

- **Cleansing:** each rule and quarantine reason, and the row-count reconciliation.
- **Star schema:** no orphan keys, unique keys, and the fiscal-year boundary.
- **KPIs:** the SQL KPIs match an independent pandas calculation, and the RAG rules are checked.
- **Release impact:** all five built-in effects fall inside the measured intervals, verdicts match the truth, controls exclude busy services, and the placebo false-positive rate is bounded.
- **Risk:** the address lookup defect raises exactly one alert, and the only breaches are the SAA fall backlog.
- **Comment coding:** example comments are coded as expected.

GitHub Actions runs the tests and the pipeline on every push, and uploads the dashboard and
summary as build artifacts.
