#!/usr/bin/env python3
"""Render allocation.html and reasoning/allocation.html from committed data."""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys_path_ready = False


def regime_banner_html() -> str:
    import sys
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from render_v1 import load_v1, regime_banner
    return regime_banner(load_v1())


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


def fund_names() -> dict[str, str]:
    doc = json.loads((DATA / "etf_universe.json").read_text(encoding="utf-8"))
    return {fund["ticker"]: fund["name"]["value"] for fund in doc["funds"]}


def label_html(kind: str, key: str, names: dict[str, str]) -> str:
    if kind == "future":
        return 'US 10-Year Treasury Note future (TYH7)<div class="meta ticker">TYH7</div>'
    if key == "CHFUSD":
        return '1-month FX forward: long CHF vs USD<div class="meta ticker">CHFUSD</div>'
    if key == "JPYUSD":
        return '1-month FX forward: long JPY vs USD<div class="meta ticker">JPYUSD</div>'
    name = names.get(key, key)
    return f'{esc(name)}<div class="meta ticker">{esc(key)}</div>'


def duration_years(field) -> float | None:
    if not isinstance(field, dict) or field.get("tag") == "U" or not field.get("value"):
        return None
    text = str(field["value"]).split()[0]
    try:
        return float(text)
    except ValueError:
        return None


def duration_block(model: dict, bench: dict, names: dict[str, str]) -> str:
    universe = {fund["ticker"]: fund for fund in json.loads((DATA / "etf_universe.json").read_text(encoding="utf-8"))["funds"]}
    bench_w = {row["ticker"]: float(row["weight"]) for row in bench["sleeves"]}
    active = {row["ticker"]: float(row["active_pct_nav"]) / 100.0 for row in model["funded_tilts"]}
    rows = []
    known_active = 0.0
    missing = []
    tickers = list(bench_w) + ["SJB", "XTC5.DE"]
    for ticker in tickers:
        fund = universe[ticker]
        bw = bench_w.get(ticker, 0.0)
        aw = active.get(ticker, 0.0)
        book_w = bw + aw
        dur = duration_years(fund.get("duration"))
        credit = fund.get("sleeve") in ("credit", "credit-short")
        if dur is None:
            missing.append(ticker)
            dur_cell = f'<span class="na">U</span>{tag("U")}'
            book_cell = bench_cell = active_cell = dur_cell
        else:
            dur_cell = f'{dur:.2f}{tag(fund["duration"].get("tag") or "V")}<div class="meta">{esc(fund["duration"].get("as_of"))}</div>'
            book_cell = f'{book_w * dur:.3f}{tag("d")}'
            bench_cell = f'{bw * dur:.3f}{tag("d")}'
            active_cell = f'{aw * dur:+.3f}{tag("d")}'
            known_active += aw * dur
        spread = fund.get("spread_duration") or {}
        if credit:
            spread_cell = f'<span class="na">U</span>{tag("U")}<div class="meta">{esc(spread.get("reason") or "unpublished")}</div>'
            dts_cell = f'<span class="na">U</span>{tag("U")}<div class="meta">DTS needs a public factsheet spread. None was published.</div>'
        else:
            spread_cell = f'<span class="na">n/a</span>{tag("d")}<div class="meta">Government sleeve. Spread duration is not the risk measure.</div>'
            dts_cell = spread_cell
        rows.append(
            "<tr>"
            f"<td>{label_html('etf', ticker, names)}</td>"
            f"<td class=\"num\">{book_w*100:.2f}%{tag('d')}</td>"
            f"<td class=\"num\">{bw*100:.2f}%{tag('d')}</td>"
            f"<td class=\"num\">{dur_cell}</td>"
            f"<td class=\"num\">{book_cell}</td>"
            f"<td class=\"num\">{bench_cell}</td>"
            f"<td class=\"num\">{active_cell}</td>"
            f"<td>{spread_cell}</td>"
            f"<td>{dts_cell}</td>"
            "</tr>"
        )
    fut = model["overlays"][0]
    rows.append(
        "<tr>"
        f"<td>{label_html('future', 'TYH7', names)}</td>"
        f"<td class=\"num\">{fut['notional_pct_nav']:+.2f}%{tag('d')}</td>"
        f"<td class=\"num\">0.00%{tag('d')}</td>"
        f"<td><span class=\"na\">U</span>{tag('U')}<div class=\"meta\">Futures DV01 needs the CTD DV01 and conversion factor. Those inputs were not retrieved.</div></td>"
        f"<td><span class=\"na\">U</span>{tag('U')}</td>"
        f"<td>0{tag('d')}</td>"
        f"<td><span class=\"na\">U</span>{tag('U')}</td>"
        f"<td><span class=\"na\">n/a</span>{tag('d')}</td>"
        f"<td><span class=\"na\">n/a</span>{tag('d')}</td>"
        "</tr>"
    )
    # The book total stays U while any duration input, including TYH7 DV01, is unpublished.
    total = f'<span class="na">U</span>{tag("U")}'
    partial = f'{known_active:+.3f} years {tag("d")}'
    missing_txt = ", ".join(missing) if missing else "none"
    bands = universe["VDTA.L"].get("maturity_bands") or {}
    band_rows = "".join(
        f"<tr><td>{esc(b['band'])}</td><td class=\"num\">{b['weight_pct']:.2f}%{tag('V')}</td></tr>"
        for b in bands.get("bands", [])
    )
    return f"""
<section id="duration-book">
<h3>Duration and spread duration</h3>
<p>Active duration total: {total}. Known ETF active duration, excluding unpublished lines and TYH7: {partial}. Contribution is weight times duration, in years {tag("d")}. Missing duration stays U and is not filled. Lines without a published duration: {esc(missing_txt)}. TYH7 duration is U because futures DV01 was not retrieved.</p>
<p>TYH7 duration uses contracts times futures DV01, divided by NAV. Futures DV01 is approximately CTD DV01 divided by the conversion factor {tag("d")}. The CTD DV01 was not retrieved, so the futures duration contribution is U. The contract is assigned to the 7-10 year bucket.</p>
<div class="scroll"><table>
<thead><tr><th>Sleeve</th><th class="num">Book weight</th><th class="num">Benchmark weight</th><th class="num">Duration</th><th class="num">Book duration</th><th class="num">Benchmark duration</th><th class="num">Active duration</th><th>Spread duration</th><th>DTS</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<h3>Key-rate and maturity buckets</h3>
<p>Published maturity bands are shown where the issuer page published them {tag("V")}. A 2y/5y/10y/30y key-rate split is U unless holdings or bands identify those tenors. TYH7 is placed in the 7-10 year bucket.</p>
<div class="scroll"><table>
<thead><tr><th>Vanguard USD Treasury Bond UCITS ETF maturity band</th><th class="num">Fund weight</th></tr></thead>
<tbody>{band_rows}<tr><td>US 10-Year Treasury Note future (TYH7)</td><td>7-10 year bucket {tag("d")}</td></tr></tbody></table></div>
<p>Key-rate buckets 2y, 5y, 10y and 30y: <span class="na">U</span>{tag("U")}. Published bands do not split the book at those tenors, and holdings-level key rates were not retrieved.</p>
<h3>FX forwards</h3>
<p>1-month FX forward: long CHF vs USD, +3.81% NAV {tag("d")}. 1-month FX forward: long JPY vs USD, +2.86% NAV {tag("d")}. FX forwards are shown separately from duration.</p>
</section>
"""


def tag_note(note: str) -> str:
    text = esc(note)
    replacements = [
        ("0.7978", f"0.7978 {tag('V')}"),
        ("1.003%", f"1.003% {tag('d')}"),
        ("1.00%", f"1.00% {tag('d')}"),
        ("0.90%", f"0.90% {tag('d')}"),
        ("0.80%", f"0.80% {tag('d')}"),
        ("0.60", f"0.60 {tag('d')}"),
        ("0.50%", f"0.50% {tag('d')}"),
        ("0.45%", f"0.45% {tag('d')}"),
        ("0.40%", f"0.40% {tag('d')}"),
    ]
    for raw, tagged in replacements:
        text = text.replace(raw, tagged)
    return text


def universe_table() -> str:
    doc = json.loads((DATA / "etf_universe.json").read_text(encoding="utf-8"))
    rows = []
    for fund in doc["funds"]:
        rows.append(
            "<tr>"
            f"<td>{esc(fund['name']['value'])}<div class=\"meta ticker\">{esc(fund['ticker'])}</div></td>"
            f"<td>{cell(fund['isin'])}</td>"
            f"<td>{cell(fund['exchange'])}</td>"
            f"<td>{cell(fund['name'])}</td>"
            f"<td>{esc(fund['sleeve'])}</td>"
            f"<td>{cell(fund['currency'])}</td>"
            f"<td>{cell(fund['hedged'])}</td>"
            f"<td>{cell(fund['ter'])}</td>"
            f"<td>{cell(fund['duration'])}</td>"
            f"<td>{cell(fund.get('spread_duration'))}</td>"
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
        "<th>Fund</th><th>ISIN</th><th>Exchange</th><th>Name</th><th>Sleeve</th>"
        "<th>Currency</th><th>Hedged</th><th>TER</th><th>Duration</th><th>Spread duration</th><th>Average rating</th>"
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
            f"<td>{tag_note(row.get('note') or '')}</td>"
            "</tr>"
        )
    ideas = (DATA / "ideas_log.jsonl").read_text(encoding="utf-8").strip()
    if not ideas:
        log_rows.append('<tr><td colspan="5">No CIO ideas issued yet. The ideas log is empty.</td></tr>')

    names = fund_names()
    bench_doc = json.loads((DATA / "benchmark" / "weights_2026-12.json").read_text(encoding="utf-8"))
    weight_rows = []
    for row in model["funded_tilts"]:
        weight_rows.append(
            f"<tr><td>{label_html('etf', row['ticker'], names)}</td><td>funded tilt</td><td></td>"
            f"<td class=\"num\">{row['active_pct_nav']:+.2f}%{tag('V')}</td></tr>"
        )
    for row in model["overlays"]:
        detail = ""
        if row.get("contracts") is not None:
            detail = f"{row['contracts']} contracts{tag('V')}"
        elif row.get("notional_usd") is not None:
            detail = f"USD {row['notional_usd']:,.0f}{tag('V')}"
        kind = "future" if row.get("contract") else "fx"
        weight_rows.append(
            f"<tr><td>{label_html(kind, row['id'], names)}</td><td>unfunded overlay</td><td>{detail}</td>"
            f"<td class=\"num\">{row['notional_pct_nav']:+.2f}%{tag('d')}</td></tr>"
        )
    for row in risk["positions"]:
        pass
    sleeve_rows = []
    for row in risk["sleeves"]:
        sleeve_rows.append(
            f"<tr><td>{esc(row['sleeve'])}</td><td class=\"num\">{row['rc_pct']}%{tag('d')}</td></tr>"
        )
    pos_rows = []
    for row in risk["positions"]:
        pos_rows.append(
            f"<tr><td>{label_html('future' if row['id']=='ZN=F' else 'etf', row['id'], names)}</td><td class=\"num\">{row['active_pct_nav']:+.2f}%{tag('d')}</td>"
            f"<td class=\"num\">{row['rc_pct']}%{tag('d')}</td></tr>"
        )

    te = float(risk["ex_ante_te_ewma60_pct"])
    cap = float(risk["te_cap_pct"])
    gauge_pct = max(0.0, min(100.0, te / cap * 100.0))
    body = f"""
{regime_banner_html()}
<div class="note"><strong>Live record starts 2027-01-04.</strong> No live TWR, active return, realised tracking error or information ratio is shown before that close. {tag("V")} Views, not advice.</div>
<section id="positioning">
<h2>Positioning</h2>
{duration_block(model, bench_doc, names)}
<section id="benchmark-basket">
<h3>Benchmark basket</h3>
<div class="scroll"><table>
<thead><tr><th>Sleeve</th><th>Fund</th><th class="num">Benchmark weight</th></tr></thead>
<tbody>
{''.join(f"<tr><td>{esc(s['sleeve'])}</td><td>{label_html('etf', s['ticker'], names)}</td><td class='num'>{s['weight']*100:.4f}% {tag('d')}</td></tr>" for s in bench_doc['sleeves'])}
</tbody></table></div>
</section>
<p>GAC-0004 versus the frozen benchmark. NAV USD 100 million {tag("V")}. GAC-0004 equals GAC-0003 times 0.7978 {tag("V")}. GAC-0003 was superseded before the effective close and is never scored. Reason: ex-ante TE 1.003% &gt; 1.00% cap {tag("d")}. GAC-0001 and GAC-0002 never counted. GAC-0004 is open from the first close on 2027-01-04. {tag("V")}</p>
<section id="weights">
<h3>Current positions</h3>
<p>Funded tilts net to zero. TYH7 is -76 contracts {tag("V")}, face USD 100,000 each {tag("V")}, equal to -7.60% NAV {tag("d")}. Pricing uses ZN=F continuous. Roll to TYM7 is 5 business days before first notice {tag("d")}; the first-notice date is U. FX 1-month forwards: long CHF/USD USD 3.81 million {tag("V")}, long JPY/USD USD 2.86 million {tag("V")}.</p>
<div class="scroll"><table>
<thead><tr><th>Position</th><th>Kind</th><th>Size</th><th class="num">Active % NAV</th></tr></thead>
<tbody>{''.join(weight_rows)}</tbody></table></div>
<div id="chart-weights" class="chartbox"></div>
</section>
<section id="te">
<h3>Tracking-error gauge</h3>
<p>EWMA half-life 60 days: {risk["ex_ante_te_ewma60_pct"]:.3f}% {tag("d")}. One-year sample check: {risk["ex_ante_te_1y_pct"]:.3f}% {tag("d")}. Cap {risk["te_cap_pct"]:.2f}% {tag("d")}. Target {risk["te_target_pct"]:.2f}% {tag("d")}. Amber above {risk["te_amber_pct"]:.2f}% {tag("d")}.</p>
<div class="te-gauge" role="img" aria-label="Ex-ante tracking error versus the 1.00 percent cap">
<div class="te-gauge-fill" style="width:{gauge_pct:.1f}%"></div>
</div>
<p class="small muted">Gauge marks EWMA tracking error against the 1.00% cap {tag("d")}. As of {esc(risk["as_of"])} {tag("V")}. Method: {esc(risk["method"])} {tag("d")}.</p>
<p>Breach flag: {"yes" if risk["breach"] else "no"} {tag("d")}. Amber flag: {"yes" if risk["amber"] else "no"} {tag("d")}. Active-return target +50 to +100 bp per year {tag("d")}.</p>
<p class="small muted">Realised TE history starts with the live record on 2027-01-04. Before that date the realised series is n/a. {tag("U")}</p>
</section>
<section id="riskcontrib">
<h3>Risk contribution by sleeve</h3>
<div class="scroll"><table>
<thead><tr><th>Sleeve</th><th class="num">Share of ex-ante TE</th></tr></thead>
<tbody>{''.join(sleeve_rows)}</tbody></table></div>
<h3>Position contributions</h3>
<div class="scroll"><table>
<thead><tr><th>Position</th><th class="num">Active weight</th><th class="num">Risk share</th></tr></thead>
<tbody>{''.join(pos_rows)}</tbody></table></div>
<div id="chart-sleeve" class="chartbox"></div>
</section>
<section id="arguments">
<h3>Position arguments</h3>
<p>Each line is tagged Fundamental, Technical or Political. A tag is omitted when the committed record does not support it. Views, not advice.</p>
<div class="card">
<h3>Duration short: US via TYH7</h3>
<p><span class="argtag">[Fundamental]</span> US duration is scored -1 {tag("d")}, a short bias until the January FOMC. The latest Treasury 10-year par yield is 5.21% {tag("V")} on 2026-12-31. The ACM 10-year term premium is 0.712% {tag("V")} on 2026-12-30. Research: <a href="reasoning/duration_us.html">US duration</a>, <a href="reasoning/term_premium.html">term premium</a>.</p>
<p><span class="argtag">[Technical]</span> The invalidation is a UST 10-year close below 4.85% {tag("d")}, a chosen rule level, not a Treasury print. The US 2s10s slope is 23.0 bp {tag("d")} with a one-year percentile of 9.6 {tag("d")} on 2026-12-31, and the US curve score is 0 {tag("d")}. Research: <a href="reasoning/curve_us.html">US curve</a>, <a href="reasoning/curve_percentiles.html">curve percentiles</a>.</p>
<p><span class="argtag">[Political]</span> The Fed Staff Desk January call is +25 bp at about 68% {tag("d")}, reaffirmed 2027-01-02. Research: <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-fed/">Fed Staff Desk</a>, <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/cb-diffusion/">central-bank diffusion</a>, <a href="reasoning/regime.html">regime note</a>.</p>
</div>
<div class="card">
<h3>EUR duration and curve</h3>
<p><span class="argtag">[Fundamental]</span> Euro-area duration is scored +1 {tag("d")}, a modest long. The euro-area AAA 10-year spot rate is 3.34% {tag("V")} on 2026-12-29. Japan duration is scored -1 {tag("d")}; the book is underweight XJSE.DE. Research: <a href="reasoning/duration_ea.html">euro-area duration</a>, <a href="reasoning/duration_jp.html">Japan duration</a>.</p>
<p><span class="argtag">[Technical]</span> EUR 2s10s is scored +1 {tag("d")}, a steepener. The slope is 31.2 bp {tag("d")} with a one-year percentile of 11.3 {tag("d")} on 2026-12-29. Research: <a href="reasoning/curve_ea.html">euro-area curve</a>, <a href="reasoning/curve_percentiles.html">curve percentiles</a>.</p>
<p><span class="argtag">[Political]</span> The ECB Staff Desk February call is a hold at about 80% {tag("d")}. Research: <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-ecb/">ECB Staff Desk</a>, <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boj/">BoJ Staff Desk</a>, <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/regimes/">market regimes</a>.</p>
</div>
<div class="card">
<h3>Credit: lower-rated underweight and higher-rated underweight</h3>
<p><span class="argtag">[Fundamental]</span> USD lower-rated credit is scored -2 {tag("d")}, an underweight of credit beta in size. The licensed level is withheld. Higher-rated credit is scored 0 {tag("d")}. Government over corporate is scored +1 {tag("d")}, expressed in the front end rather than as long duration. The book underweights LQDA.L and IEAA.L and holds SJB and XTC5.DE. Research: <a href="reasoning/credit_usd_hy.html">USD lower-rated versus governments</a>, <a href="reasoning/credit_usd_ig.html">USD higher-rated versus governments</a>, <a href="reasoning/credit_eur_ig.html">EUR higher-rated versus governments</a>.</p>
<p><span class="argtag">[Technical]</span> The lower-rated market is above the risk-on rule threshold and below the risk-off rule threshold {tag("d")}. Only that status is published. Research: <a href="reasoning/regime.html">regime note</a>, <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/fci/">financial conditions</a>.</p>
<p><span class="argtag">[Political]</span> The regime call is NEUTRAL {tag("d")}, with a tilt toward bear-rates and credit-beta risk. Research: <a href="reasoning/regime.html">regime note</a>, <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/fear-greed/">fear and greed</a>.</p>
</div>
<div class="card">
<h3>FX risk-off hedge: CHF and JPY versus USD</h3>
<p><span class="argtag">[Fundamental]</span> The book is long CHF/USD USD 3.81 million {tag("V")} and long JPY/USD USD 2.86 million {tag("V")} in one-month forwards. On the valuation page, JPY is cheap versus USD, with a composite score of -2.43 {tag("d")} as of 2026-11-30. CHF versus USD is near fair value on that same page. Research: <a href="reasoning/fx_valuation.html">FX valuation</a>, <a href="reasoning/fx_jpy.html">JPY versus CHF</a>, <a href="reasoning/fx_usd.html">USD FX</a>.</p>
<p><span class="argtag">[Political]</span> Japan duration stays short on carry and policy-normalisation risk {tag("d")}. Swiss duration is scored 0 {tag("d")}. Research: <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boj/">BoJ Staff Desk</a>, <a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-snb/">SNB Staff Desk</a>, <a href="reasoning/duration_jp.html">Japan duration</a>.</p>
</div>
</section>
</section>
<section id="performance">
<h2>Performance</h2>
<section id="live">
<h3>TWR versus the shadow benchmark</h3>
<p>Live record starts 2027-01-04. {tag("V")} Model and benchmark live series are n/a until the first close on that date.</p>
<p class="muted">Chart library: Apache ECharts via CDN. If the library does not load, the tables on this page remain the record.</p>
<div id="chart-live" class="chartbox" role="img" aria-label="Live TWR chart placeholder"></div>
<div class="scroll"><table>
<thead><tr><th>Period</th><th>Model TWR</th><th>Benchmark TWR</th><th>Active arithmetic</th><th>Active geometric</th><th>Realised TE</th><th>Information ratio</th></tr></thead>
<tbody>
<tr><td>MTD</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
<tr><td>QTD</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
<tr><td>YTD</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
<tr><td>Since inception</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td><td>n/a {tag("U")}</td></tr>
</tbody></table></div>
</section>
<section id="backtest">
<h3>Illustrative backtest (not track record)</h3>
<p>{esc(snap["illustrative"]["note"])} {tag("d")}</p>
<p>Window {esc(snap["illustrative"]["start"])} to {esc(snap["illustrative"]["end"])}. Chart days used: {snap["illustrative"]["n_chart_days"]} {tag("d")}. Days omitted for missing FX carry: {snap["illustrative"]["fx_carry_omitted_days"]} {tag("d")}.</p>
<div id="chart-backtest" class="chartbox" role="img" aria-label="Illustrative backtest chart"></div>
<p class="small muted">Static fallback: the illustrative series is stored in data/allocation/charts.json and is not part of live TWR.</p>
</section>
<section id="risk-control">
<h3>Risk-control status</h3>
<p>Live record starts 2027-01-04. {tag("V")} YTD cumulative active return and drawdown from peak active are n/a until live daily TWR exists. {tag("U")}</p>
<div class="scroll"><table>
<thead><tr><th>Metric</th><th>Value</th><th>Halve risk</th><th>Flat to benchmark for rest of month</th><th>Hard floor</th></tr></thead>
<tbody>
<tr><td>YTD cumulative active return</td><td>n/a {tag("U")}</td><td>-50 bp {tag("d")}</td><td>-80 bp {tag("d")}</td><td>-100 bp {tag("d")}</td></tr>
<tr><td>Drawdown from peak active</td><td>n/a {tag("U")}</td><td>-50 bp {tag("d")}</td><td>-80 bp {tag("d")}</td><td>-100 bp {tag("d")}</td></tr>
</tbody></table></div>
<p>Status: Live record starts 2027-01-04. {tag("V")} Breach flag: no live breach to flag. {tag("d")} The daily job only flags breaches and does not change allocations. {tag("d")}</p>
</section>
<section id="track">
<h3>Call log</h3>
<div class="scroll"><table>
<thead><tr><th>Timestamp UTC</th><th>Event</th><th>Id</th><th>Price source</th><th>Note</th></tr></thead>
<tbody>{''.join(log_rows)}</tbody></table></div>
</section>
<section id="universe-block">
<h3>Eligible ETF universe</h3>
<p>One row per allowed ETF. Unpublished fields are U. The table scrolls sideways on a narrow screen. {tag("d")}</p>
{universe_table()}
</section>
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
<p>Book pages put positioning first and performance second. Positioning starts with the positions table, chart and tracking-error gauge, then a short argument for each main position. Each argument line is tagged [Fundamental], [Technical] or [Political] when the committed record supports that tag. A tag is omitted rather than forced. Technical lines use trend, levels and invalidation. Political lines cover policy, fiscal or election risk. Links go only to pages that exist. Views, not advice. {tag("d")}</p>
</div>
</section>
<footer>Reasoning page · Allocation method · data generated {esc(generated_at)} · Views, not advice.</footer>
</div>
</body>
</html>
"""
