#!/usr/bin/env python3
"""Render allocation.html and reasoning/allocation.html from committed data."""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def tag(conf: str) -> str:
    label = "d" if conf == "d" else conf
    return f'<span class="conf conf-{esc(label)}">{esc(label)}</span>'


def cell(field) -> str:
    if not isinstance(field, dict):
        return f"{esc(field)}"
    if field.get("tag") == "U" or field.get("value") is None:
        reason = field.get("reason") or "unpublished"
        return f'<span class="na">U</span>{tag("U")}<div class="meta">{esc(reason)}</div>'
    src = field.get("source") or ""
    as_of = field.get("as_of") or ""
    return f'{esc(field["value"])}{tag("V")}<div class="meta">{esc(as_of)} · {esc(src)}</div>'


def universe_table() -> str:
    doc = json.loads((DATA / "etf_universe.json").read_text(encoding="utf-8"))
    rows = []
    for fund in doc["funds"]:
        rows.append(
            "<tr>"
            f"<td>{esc(fund['ticker'])}</td>"
            f"<td>{cell(fund['isin'])}</td>"
            f"<td>{cell(fund['exchange'])}</td>"
            f"<td>{cell(fund['name'])}</td>"
            f"<td>{esc(fund['sleeve'])}</td>"
            f"<td>{cell(fund['currency'])}</td>"
            f"<td>{cell(fund['hedged'])}</td>"
            f"<td>{cell(fund['ter'])}</td>"
            f"<td>{cell(fund['duration'])}</td>"
            f"<td>{cell(fund['average_rating'])}</td>"
            f"<td>{cell(fund['aum'])}</td>"
            f"<td>{esc(fund['eligibility'])}</td>"
            f"<td><a href=\"{esc(fund['source_url'])}\">issuer</a><div class=\"meta\">{cell(fund['factsheet_date'])}</div></td>"
            "</tr>"
        )
    return (
        '<section class="table-scroll" id="universe">'
        "<table>"
        "<thead><tr>"
        "<th>Ticker</th><th>ISIN</th><th>Exchange</th><th>Name</th><th>Sleeve</th>"
        "<th>Currency</th><th>Hedged</th><th>TER</th><th>Duration</th><th>Average rating</th>"
        "<th>AUM / liquidity</th><th>Eligibility</th><th>Source and factsheet date</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></section>"
    )


def nav(current: str, prefix: str) -> str:
    items = [
        ("index.html", "Cockpit"),
        ("allocation.html", "Allocation"),
        ("index.html#regime", "Regime"),
        ("index.html#duration", "Duration"),
        ("index.html#curve", "Curve"),
        ("index.html#fx", "FX"),
        ("index.html#credit", "Credit"),
        ("index.html#risk", "Risk"),
        ("index.html#ideas", "Ideas"),
        ("reasoning/allocation.html", "Allocation note"),
        ("reasoning/regime.html", "Regime note"),
        ("reasoning/duration_us.html", "US duration"),
    ]
    links = []
    for href, label in items:
        if prefix == "reasoning/":
            target = "../" + href if not href.startswith("reasoning/") else href.split("/", 1)[1]
        else:
            target = href
        cur = href == current
        cls = ' class="cur" aria-current="page"' if cur else ""
        links.append(f'<a href="{esc(target)}"{cls}>{esc(label)}</a>')
    return '<nav class="topnav" aria-label="Site"><div class="wrap">' + "".join(links) + "</div></nav>"


def allocation_page(generated_at: str) -> str:
    snap = json.loads((DATA / "allocation" / "snapshot.json").read_text(encoding="utf-8"))
    model = json.loads((DATA / "portfolio" / "model_weights.json").read_text(encoding="utf-8"))
    risk = snap["risk"]
    log_rows = []
    for line in (DATA / "portfolio" / "rebalance_log.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        model_id = row.get("model_id")
        status = row.get("status") or ""
        if model_id in ("GAC-0001", "GAC-0002") and row.get("event_type") != "MODEL_SUPERSEDE":
            status = "superseded before effective, never counted"
        elif model_id == "GAC-0002":
            status = "superseded before effective, never counted"
        elif model_id == "GAC-0003" and row.get("event_type") == "MODEL_OPEN":
            status = "superseded, never scored. Reason: ex-ante TE 1.003% > 1.00% cap"
        elif model_id == "GAC-0003":
            status = "superseded, never scored. Reason: ex-ante TE 1.003% > 1.00% cap"
        log_rows.append(
            "<tr>"
            f"<td>{esc(row.get('timestamp_utc'))}{tag('V')}</td>"
            f"<td>{esc(row.get('event_type'))}</td>"
            f"<td>{esc(model_id or row.get('weights_file'))} · {esc(status)}</td>"
            f"<td>{esc(row.get('price_source'))}</td>"
            f"<td>{esc(row.get('note'))}</td>"
            "</tr>"
        )
    ideas = (DATA / "ideas_log.jsonl").read_text(encoding="utf-8").strip()
    if not ideas:
        log_rows.append('<tr><td colspan="5">No CIO ideas issued yet. The ideas log is empty.</td></tr>')

    weight_rows = []
    for row in model["funded_tilts"]:
        weight_rows.append(
            f"<tr><td>{esc(row['ticker'])}</td><td>funded tilt</td>"
            f"<td class=\"num\">{row['active_pct_nav']:+.2f}%{tag('V')}</td></tr>"
        )
    for row in model["overlays"]:
        weight_rows.append(
            f"<tr><td>{esc(row['id'])}</td><td>unfunded overlay</td>"
            f"<td class=\"num\">{row['notional_pct_nav']:+.2f}%{tag('d')}</td></tr>"
        )
    sleeve_rows = []
    for row in risk["sleeves"]:
        sleeve_rows.append(
            f"<tr><td>{esc(row['sleeve'])}</td><td class=\"num\">{row['rc_pct']}%{tag('d')}</td></tr>"
        )
    pos_rows = []
    for row in risk["positions"]:
        pos_rows.append(
            f"<tr><td>{esc(row['id'])}</td><td class=\"num\">{row['active_pct_nav']:+.2f}%{tag('d')}</td>"
            f"<td class=\"num\">{row['rc_pct']}%{tag('d')}</td></tr>"
        )

    body = f"""
<div class="note"><strong>Live record starts 2027-01-04.</strong> No live TWR, active return, realised tracking error or information ratio is shown before that close. {tag("V")} Views, not advice.</div>
<section id="live">
<h2>1 · Live cumulative TWR</h2>
<p>Live record starts 2027-01-04. {tag("V")} Model and benchmark live series are n/a until the first close on that date.</p>
<p class="muted">Chart library: Apache ECharts via CDN. If the library does not load, the tables on this page remain the record.</p>
<div id="chart-live" class="chartbox" role="img" aria-label="Live TWR chart placeholder"></div>
</section>
<section id="backtest">
<h2>2 · Illustrative backtest (not track record)</h2>
<p>{esc(snap["illustrative"]["note"])} {tag("d")}</p>
<p>Window {esc(snap["illustrative"]["start"])} to {esc(snap["illustrative"]["end"])}. Chart days used: {snap["illustrative"]["n_chart_days"]} {tag("d")}. Days omitted for missing FX carry: {snap["illustrative"]["fx_carry_omitted_days"]} {tag("d")}.</p>
<div id="chart-backtest" class="chartbox" role="img" aria-label="Illustrative backtest chart"></div>
<p class="small muted">Static fallback: the illustrative series is stored in data/allocation/charts.json and is not part of live TWR.</p>
</section>
<section id="risk-control">
<h2>3a · Risk-control status</h2>
<p>Live record starts 2027-01-04. {tag("V")} YTD cumulative active return and drawdown from peak active are n/a until live daily TWR exists. {tag("U")}</p>
<div class="scroll"><table>
<thead><tr><th>Metric</th><th>Value</th><th>Halve risk</th><th>Flat to benchmark for rest of month</th><th>Hard floor</th></tr></thead>
<tbody>
<tr><td>YTD cumulative active return</td><td>n/a {tag("U")}</td><td>-50 bp {tag("d")}</td><td>-80 bp {tag("d")}</td><td>-100 bp {tag("d")}</td></tr>
<tr><td>Drawdown from peak active</td><td>n/a {tag("U")}</td><td>-50 bp {tag("d")}</td><td>-80 bp {tag("d")}</td><td>-100 bp {tag("d")}</td></tr>
</tbody></table></div>
<p>Status: Live record starts 2027-01-04. {tag("V")} Breach flag: no live breach to flag. {tag("d")} The daily job only flags breaches and does not change allocations. {tag("d")}</p>
</section>
<section id="performance">
<h2>3 · Performance table</h2>
<div class="scroll"><table>
<thead><tr><th>Period</th><th>Model TWR</th><th>Benchmark TWR</th><th>Active arithmetic</th><th>Active geometric</th><th>Realised TE</th><th>Information ratio</th></tr></thead>
<tbody>
<tr><td>MTD</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
<tr><td>QTD</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
<tr><td>YTD</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
<tr><td>Since inception</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
</tbody></table></div>
<p>Live record starts 2027-01-04. {tag("V")}</p>
</section>
<section id="weights">
<h2>4 · Active weights</h2>
<p>GAC-0004 versus the frozen benchmark. NAV USD 100 million {tag("V")}. GAC-0004 equals GAC-0003 times 0.7978 {tag("V")}. GAC-0003 was superseded before the effective close and is never scored. Reason: ex-ante TE 1.003% &gt; 1.00% cap {tag("d")}. GAC-0001 and GAC-0002 never counted. GAC-0004 is open from the first close on 2027-01-04. {tag("V")} Funded tilts net to zero. TYH7 is -76 contracts, face USD 100,000 each, equal to -7.60% NAV {tag("d")}. Pricing uses ZN=F continuous. Roll to TYM7 is 5 business days before first notice {tag("d")}; the first-notice date is U. FX 1-month forwards: long CHF/USD USD 3.81 million {tag("V")}, long JPY/USD USD 2.86 million {tag("V")}.</p>
<div class="scroll"><table>
<thead><tr><th>Position</th><th>Kind</th><th class="num">Active % NAV</th></tr></thead>
<tbody>{''.join(weight_rows)}</tbody></table></div>
<div id="chart-weights" class="chartbox"></div>
</section>
<section id="te">
<h2>5 · Ex-ante tracking error</h2>
<p>EWMA half-life 60 days: {risk["ex_ante_te_ewma60_pct"]:.3f}% {tag("d")}. One-year sample check: {risk["ex_ante_te_1y_pct"]:.3f}% {tag("d")}. Cap {risk["te_cap_pct"]:.2f}% {tag("d")}. Target {risk["te_target_pct"]:.2f}% {tag("d")}. Amber above {risk["te_amber_pct"]:.2f}% {tag("d")}.</p>
<p>Active-return target +50 to +100 bp per year {tag("d")}.</p>
<p>As of {esc(risk["as_of"])} {tag("V")}. Method: {esc(risk["method"])} {tag("d")}.</p>
<p>Breach flag: {"yes" if risk["breach"] else "no"} {tag("d")}. Amber flag: {"yes" if risk["amber"] else "no"} {tag("d")}.</p>
<div id="chart-te" class="chartbox"></div>
<p class="small muted">Realised TE history starts with the live record on 2027-01-04. Before that date the realised series is n/a. {tag("U")}</p>
</section>
<section id="riskcontrib">
<h2>6 · Risk contribution by sleeve</h2>
<div class="scroll"><table>
<thead><tr><th>Sleeve</th><th class="num">Share of ex-ante TE</th></tr></thead>
<tbody>{''.join(sleeve_rows)}</tbody></table></div>
<h3>Position contributions</h3>
<div class="scroll"><table>
<thead><tr><th>Position</th><th class="num">Active weight</th><th class="num">Risk share</th></tr></thead>
<tbody>{''.join(pos_rows)}</tbody></table></div>
<div id="chart-sleeve" class="chartbox"></div>
</section>
<section id="allocation-mix">
<h2>7 · Currency and sector allocation</h2>
<p>Currency and sector bars compare the model book with the benchmark using the frozen sleeve map. {tag("d")} Figures are in the table below.</p>
<div class="scroll"><table>
<thead><tr><th>Sleeve</th><th>Benchmark ticker</th><th class="num">Benchmark weight</th></tr></thead>
<tbody>
{''.join(f"<tr><td>{esc(s['sleeve'])}</td><td>{esc(s['ticker'])}</td><td class='num'>{s['weight']*100:.4f}% {tag('d')}</td></tr>" for s in json.loads((DATA/'benchmark'/'weights_2026-12.json').read_text())['sleeves'])}
</tbody></table></div>
<div id="chart-mix" class="chartbox"></div>
</section>
<section id="track">
<h2>8 · Track record log</h2>
<div class="scroll"><table>
<thead><tr><th>Timestamp UTC</th><th>Event</th><th>Id</th><th>Price source</th><th>Note</th></tr></thead>
<tbody>{''.join(log_rows)}</tbody></table></div>
</section>
<section id="universe-block">
<h2>9 · Eligible ETF universe</h2>
<p>One row per allowed ETF. Unpublished fields are U. The table scrolls sideways on a narrow screen. {tag("d")}</p>
{universe_table()}
</section>
<p><a href="reasoning/allocation.html">Why? Allocation method</a></p>
"""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Allocation · Global Agg Cockpit</title>
<link rel="stylesheet" href="assets/cockpit.css">
</head>
<body>
{nav("allocation.html", "")}
<header class="top"><div class="wrap alloc-wrap">
<div class="kicker">Global aggregate fixed income · allocation</div>
<h1>Allocation</h1>
<div class="sub">Shadow benchmark and GAC-0004 · built {esc(generated_at)} · public sources only</div>
<span class="draft">LIVE RECORD STARTS 2027-01-04</span>
</div></header>
<div class="wrap alloc-wrap">
{body}
<footer>
Allocation · data generated {esc(generated_at)} · Views, not advice. Public sources only.
</footer>
</div>
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
<script src="assets/allocation.js"></script>
</body>
</html>
"""


def reasoning_page(generated_at: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reasoning: allocation</title>
<link rel="stylesheet" href="../assets/cockpit.css">
</head>
<body>
{nav("reasoning/allocation.html", "reasoning/")}
<header class="top"><div class="wrap">
<div class="kicker">Global Agg Cockpit · reasoning page</div>
<h1>Allocation method</h1>
<div class="sub">built {esc(generated_at)} · public sources only</div>
<span class="draft">METHOD NOTE</span>
</div></header>
<div class="wrap">
<a class="back" href="../allocation.html">← Back to allocation</a>
<div class="note">Every number on this page follows the data contract. Missing data is U. Confidence labels: V verified, U unavailable, d derived. Views, not advice.</div>
<section>
<h2>1 · Benchmark</h2>
<div class="card">
<p>The benchmark is the frozen USD unhedged ETF basket. Weights are read from data/benchmark/weights_YYYY-MM.json by effective date. The December 2026 file hash is b39508bd08cee7e0f7f7483ab8d5c0e801421695a4a4bd6716b8abdf6c268afa. {tag("V")}</p>
<p>Total return uses the accumulating close, or Yahoo adjusted close for distributing lines, converted to USD at the same-day FX close. Missing prints are omitted. They are not filled. {tag("d")}</p>
<p>Weights drift daily and reset to target at the month-end close. {tag("d")}</p>
</div>
</section>
<section>
<h2>2 · Model portfolio</h2>
<div class="card">
<p>GAC-0004 supersedes GAC-0003, GAC-0002 and GAC-0001. GAC-0003 is never scored. Reason: ex-ante TE 1.003% &gt; 1.00% cap {tag("d")}. GAC-0001 and GAC-0002 never counted. GAC-0004 is open from the first close on 2027-01-04. {tag("V")}</p>
<p>Funded tilts net to zero. Futures and FX forwards are unfunded overlays. FX forwards are marked spot plus covered-interest carry from SOFR, SARON and TONA. If a carry input is missing, that forward return is U. {tag("d")}</p>
<p>Live out-of-sample TWR starts at the first close on 2027-01-04. The 2022-01-05 to 2026-12-30 history is an illustrative backtest and is not a track record. {tag("d")}</p>
</div>
</section>
<section>
<h2>3 · Risk</h2>
<div class="card">
<p>Ex-ante tracking error uses the covariance of daily USD returns. The primary estimate is EWMA with a 60-day half-life. The check is a one-year sample covariance. Cap 1.00%, target 0.80%, amber above 0.90%. {tag("d")}</p>
<p>Active-return risk controls watch YTD cumulative active return and drawdown from peak active on daily TWR. Thresholds are -50 bp to halve risk, -80 bp to go flat to the benchmark, and -100 bp as the hard floor. The active-return target is +50 to +100 bp per year. The daily job only flags a breach. {tag("d")}</p>
<p>Risk contributions use the Euler split by position and by sleeve. {tag("d")}</p>
</div>
</section>
<footer>Reasoning page · Allocation method · data generated {esc(generated_at)} · Views, not advice.</footer>
</div>
</body>
</html>
"""
