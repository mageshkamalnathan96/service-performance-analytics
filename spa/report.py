"""Outputs: CSV extracts, a Power BI data pack, an interactive HTML dashboard and a written summary."""
import json
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from .config import OUT, POWERBI, load_kpis

COLORS = {"DLR": "#2563eb", "BRG": "#d97706", "SAA": "#059669", "CRS": "#7c3aed"}
RAG = {"Green": "#16a34a", "Amber": "#f59e0b", "Red": "#dc2626", "Grey": "#9ca3af"}
PCT = {"completion_rate", "error_rate", "digital_uptake", "csat"}


def fmt(kpi, v):
    if v is None or pd.isna(v):
        return "–"
    return f"{v:.1%}" if kpi in PCT else f"{v:.1f}"


def powerbi_pack(con):
    """Star schema as CSVs for Power BI (relationships and DAX measures are in powerbi/)."""
    POWERBI.mkdir(parents=True, exist_ok=True)
    for t in ["dim_date", "dim_service", "dim_channel", "dim_release", "fact_session", "fact_survey"]:
        con.execute(f"COPY {t} TO '{POWERBI / (t + '.csv')}' (HEADER, DELIMITER ',')")


def dashboard(monthly, score, impact, alerts, breaches, themes, path):
    months = sorted(monthly.year_month.unique())
    fig = make_subplots(rows=3, cols=2, vertical_spacing=0.11, horizontal_spacing=0.08,
                        subplot_titles=("Online completion rate (release dates marked)", "Customer satisfaction (4–5 out of 5)",
                                        "Time to decision, 90th percentile vs service standard",
                                        "System error rate", "Release impact on completion rate (95% interval)",
                                        "Negative comment themes, last 3 months"))
    for svc, g in monthly.groupby("service_code"):
        c = COLORS[svc]
        fig.add_trace(go.Scatter(x=g.year_month, y=g.completion_rate, name=svc, line=dict(color=c), legendgroup=svc), 1, 1)
        fig.add_trace(go.Scatter(x=g.year_month, y=g.csat, name=svc, line=dict(color=c), legendgroup=svc, showlegend=False), 1, 2)
        fig.add_trace(go.Scatter(x=g.year_month, y=g.p90_decision_days / g.service_standard_days, name=svc,
                                 line=dict(color=c), legendgroup=svc, showlegend=False,
                                 hovertemplate="%{x}: %{y:.2f}× standard<extra>" + svc + "</extra>"), 2, 1)
        fig.add_trace(go.Scatter(x=g.year_month, y=g.error_rate, name=svc, line=dict(color=c), legendgroup=svc, showlegend=False), 2, 2)
    fig.add_hline(y=1, line_dash="dot", line_color="#dc2626", row=2, col=1)
    imp = impact[impact.metric == "completion_rate"]
    for _, r in imp.iterrows():
        m = str(pd.Timestamp(r.release_date).to_period("M"))
        fig.add_trace(go.Scatter(x=[m], y=[monthly[(monthly.year_month == m) & (monthly.service_code == r.service_code)].completion_rate.iloc[0]],
                                 mode="markers", marker=dict(symbol="diamond", size=11, color=COLORS[r.service_code], line=dict(width=1, color="black")),
                                 showlegend=False, hovertext=f"{r.release_id} {r.description}"), 1, 1)
    fig.add_trace(go.Scatter(x=imp.effect, y=imp.release_id + " " + imp.service_code, mode="markers",
                             error_x=dict(type="data", symmetric=False, array=imp.ci_high - imp.effect, arrayminus=imp.effect - imp.ci_low),
                             marker=dict(size=10, color=[COLORS[s] for s in imp.service_code]), showlegend=False,
                             hovertext=imp.description + " – " + imp.verdict), 3, 1)
    fig.add_vline(x=0, line_dash="dot", row=3, col=1)
    recent = themes[themes.month.isin(months[-3:])].groupby("theme").negative.sum().sort_values()
    fig.add_trace(go.Bar(x=recent.values, y=[t.replace("_", " ") for t in recent.index], orientation="h", marker_color="#64748b", showlegend=False), 3, 2)
    for r, c, fmt_ in [(1, 1, ".0%"), (1, 2, ".0%"), (2, 2, ".1%"), (3, 1, "+.0%")]:
        (fig.update_yaxes if c != 1 or r != 3 else fig.update_xaxes)(tickformat=fmt_, row=r, col=c)
    fig.update_yaxes(title_text="× standard", row=2, col=1)
    fig.update_layout(height=1150, template="simple_white", margin=dict(t=60, l=60, r=30, b=40),
                      legend=dict(orientation="h", y=1.05, x=0), font=dict(size=12))

    latest = score.month.iloc[0]
    kpi_names = {k["id"]: k["name"] for k in load_kpis()}
    cards = []
    for kid, name in kpi_names.items():
        cells = "".join(
            f'<td style="border-left:5px solid {RAG[r.status]}"><b>{fmt(kid, r.value)}</b>'
            f'<br><small>target {fmt(kid, r.target)} · {r.status}</small></td>'
            for _, r in score[score.kpi == kid].sort_values("service_code").iterrows())
        cards.append(f"<tr><th>{name}</th>{cells}</tr>")
    svc_head = "".join(f"<th>{s}</th>" for s in sorted(score.service_code.unique()))
    alert_rows = "".join(f"<li><b>{a.service_code}</b> error spike {a.start} to {a.end}: up to {a.peak_rate:.1%} "
                         f"vs a {a.baseline:.1%} baseline</li>" for _, a in alerts.iterrows()) or "<li>None</li>"
    breach_rows = "".join(f"<li><b>{b.service_code}</b> {b.year_month}: {b.p90_decision_days:.1f} days vs a "
                          f"{b.service_standard_days}-day standard</li>" for _, b in breaches.iterrows()) or "<li>None</li>"
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Digital Service Performance</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#1f2937;max-width:1200px}}
table{{border-collapse:collapse;width:100%;margin:8px 0 18px}}th,td{{padding:7px 10px;border-bottom:1px solid #e5e7eb;text-align:left}}
small{{color:#6b7280}}.note{{color:#6b7280;font-size:13px}}h2{{margin-top:26px}}</style></head><body>
<h1>Digital Service Performance Dashboard</h1>
<p class="note">Synthetic data for four fictional services. Scorecard month: {latest}. Status compares each KPI with its target from kpis.yml.</p>
<h2>KPI scorecard</h2><table><tr><th>KPI</th>{svc_head}</tr>{''.join(cards)}</table>
<h2>Risks</h2><p><b>Error-rate alerts</b></p><ul>{alert_rows}</ul><p><b>Service standard breaches</b></p><ul>{breach_rows}</ul>
{fig.to_html(full_html=False, include_plotlyjs='https://cdn.jsdelivr.net/npm/plotly.js-dist-min@4.1.1/plotly.min.js')}
<p class="note">Service codes: DLR Driver Licence Renewal · BRG Business Name Registration · SAA Student Aid Application · CRS Campground Reservation.</p>
</body></html>"""
    path.write_text(html)


def summary(recon, counts, score, impact, placebo, alerts, breaches, themes, path):
    lines = ["# Digital Service Performance – Summary", "",
             "_Generated by `python -m spa.run`. All data is synthetic._", "",
             "## Data", "",
             f"- {recon['sessions_raw']:,} raw session rows: {recon['sessions_clean']:,} clean, "
             f"{recon['sessions_quarantined']:,} quarantined with a reason, {recon['sessions_duplicates']:,} duplicates removed.",
             f"- {recon['survey_raw']:,} survey responses: {recon['survey_clean']:,} clean, {recon['survey_quarantined']:,} quarantined.",
             f"- Star schema: {counts['fact_session']:,} sessions and {counts['fact_survey']:,} survey responses across "
             f"{counts['dim_service']} services and {counts['dim_date']} days.", "",
             f"## KPI scorecard ({score.month.iloc[0]})", "",
             "| Service | KPI | Value | Target | Status |", "|---|---|---|---|---|"]
    for _, r in score.sort_values(["service_code", "kpi"]).iterrows():
        lines.append(f"| {r.service_code} | {r.kpi_name} | {fmt(r.kpi, r.value)} | {fmt(r.kpi, r.target)} | {r.status} |")
    lines += ["", "## Release impact", "",
              "Difference-in-differences: 28 days before vs after each release, compared with other services over the same days.", "",
              "| Release | Service | Change | Completion rate | Error rate | Satisfaction* |", "|---|---|---|---|---|---|"]
    for rid, g in impact.groupby("release_id"):
        cell = {m: f"{r.effect * 100:+.1f} pts ({r.verdict})" for m, r in g.set_index("metric").iterrows()}
        lines.append(f"| {rid} | {g.service_code.iloc[0]} | {g.description.iloc[0]} | {cell['completion_rate']} | "
                     f"{cell['error_rate']} | {cell['csat']} |")
    bm = placebo["by_metric"]
    lines += ["", f"*Method check: on {placebo['placebo_tests']} placebo tests (fake release dates), the method wrongly "
              f"reported a change {bm['completion_rate']:.1%} of the time for completion rate, {bm['error_rate']:.1%} for error rate "
              f"and {bm['csat']:.1%} for satisfaction. Satisfaction rests on far fewer survey responses, so treat those verdicts "
              "as supporting evidence only.", "", "## Risks", ""]
    lines += [f"- Error-rate alert, {a.service_code}: {a.start} to {a.end}, up to {a.peak_rate:.1%} vs {a.baseline:.1%} baseline."
              for _, a in alerts.iterrows()] or ["- No error-rate alerts."]
    lines += [f"- Service standard missed, {b.service_code} {b.year_month}: 90th percentile {b.p90_decision_days:.1f} days "
              f"vs {b.service_standard_days}-day standard." for _, b in breaches.iterrows()]
    top = themes.groupby("theme").negative.sum().sort_values(ascending=False).head(4)
    lines += ["", "## What people say (survey comments)", ""] + \
             [f"- {t.replace('_', ' ').capitalize()}: {n:,} negative comments" for t, n in top.items()]
    path.write_text("\n".join(lines) + "\n")


def save_tables(**tables):
    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        if isinstance(df, pd.DataFrame):
            df.to_csv(OUT / f"{name}.csv", index=False)
        else:
            (OUT / f"{name}.json").write_text(json.dumps(df, indent=2, default=str))
