#!/usr/bin/env python3
"""Render the cockpit and reasoning pages from data JSON."""
from __future__ import annotations

import html
import json
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REASONING = ROOT / "reasoning"
TEMPLATE = (REASONING / "template.html").read_text(encoding="utf-8")

NAV_ITEMS = [
    ("index.html", "Cockpit"),
    ("index.html#duration", "Duration"),
    ("index.html#curve", "Curve"),
    ("index.html#fx", "FX"),
    ("index.html#credit", "Credit"),
    ("index.html#risk", "Risk"),
    ("index.html#ideas", "Ideas"),
    ("reasoning/duration_us.html", "US duration"),
]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    return date.fromisoformat(s)


def is_stale(tile: dict, build_date: date) -> bool:
    if tile.get("status") != "live" or not tile.get("as_of"):
        return False
    age = (build_date - date.fromisoformat(tile["as_of"])).days
    return age > int(tile["max_age_days"])


def fmt_value(tile: dict) -> str:
    if tile["status"] == "coming":
        return '<span class="coming">COMING</span>'
    if tile["status"] != "live" or tile["value"] is None:
        return '<span class="na">n/a</span>'
    unit = tile.get("unit") or ""
    val = tile["value"]
    if isinstance(val, float):
        if unit in ("percent", "percent_saar"):
            text = f"{val:.2f}%"
        elif unit == "percentage_points":
            text = f"{val:.2f} pp"
        else:
            text = f"{val:g}"
    else:
        text = str(val)
    if tile.get("display"):
        text = tile["display"]
    return esc(text)


def badges(tile: dict, build_date: date) -> str:
    bits = [f'<span class="conf conf-{esc(tile["confidence"])}">{esc(tile["confidence"])}</span>']
    if is_stale(tile, build_date):
        bits.append('<span class="stale">STALE</span>')
    if tile["status"] == "coming":
        bits.append(f'<span class="coming">{esc(tile.get("coming_project") or "COMING")}</span>')
    return "".join(bits)


def tile_cell(tile: dict, build_date: date) -> str:
    stale_attr = "1" if is_stale(tile, build_date) else "0"
    live_cls = " live" if tile["status"] == "live" else ""
    as_of = tile["as_of"] or "n/a"
    src = tile["source"]
    owner = tile["owner"]
    reason = tile.get("missing_reason") or ""
    extra = f'<div class="meta">{esc(reason)}</div>' if tile["status"] != "live" and reason else ""
    return (
        f'<td class="num{live_cls}" data-tile="{esc(tile["id"])}" data-status="{esc(tile["status"])}" data-stale="{stale_attr}">'
        f"{fmt_value(tile)}{badges(tile, build_date)}"
        f'<div class="meta">as of {esc(as_of)} · {esc(src)} · {esc(owner)}</div>'
        f"{extra}</td>"
    )


def nav_html(current: str, prefix: str) -> str:
    items = list(NAV_ITEMS)
    if current.startswith("reasoning/") and current != "reasoning/duration_us.html":
        items.insert(1, (current, "This page"))
    elif current == "reasoning/duration_us.html":
        items = [NAV_ITEMS[0], ("reasoning/duration_us.html", "US duration")] + [it for it in NAV_ITEMS[1:] if it[0] != "reasoning/duration_us.html"]

    links = []
    for href, label in items:
        if prefix == "reasoning/":
            target = "../" + href if href.startswith("index.html") else href.split("/", 1)[-1]
        else:
            target = href
        is_cur = href == current or (current == "index.html" and href == "index.html")
        cls = ' class="cur" aria-current="page"' if is_cur else ""
        links.append(f'<a href="{esc(target)}"{cls}>{esc(label)}</a>')
    return '<nav class="topnav" aria-label="Site"><div class="wrap">' + "".join(links) + "</div></nav>"


def why(href: str, field_id: str) -> str:
    return f'<td class="why" data-field="{esc(field_id)}"><a href="{esc(href)}">Why?</a></td>'


def field_row(field: dict, cells: str) -> str:
    return f'<tr data-field="{esc(field["id"])}">{cells}{why(field["reasoning"], field["id"])}</tr>'


def numbers_table(tiles: dict, ids: list[str], build_date: date) -> str:
    rows = []
    for tid in ids:
        t = tiles[tid]
        src = t["source_url"]
        src_html = f'<a href="{esc(src)}">{esc(t["source"])}</a>' if src else esc(t["source"])
        rows.append(
            "<tr>"
            f"<td>{esc(t['label'])}</td>"
            f"{tile_cell(t, build_date)}"
            f"<td>{esc(t['as_of'] or 'n/a')}</td>"
            f"<td>{src_html}</td>"
            f"<td>{esc(t['owner'])}</td>"
            "</tr>"
        )
    return (
        '<div class="scroll stacktbl"><table>'
        "<thead><tr><th>Input</th><th class=\"num\">Value</th><th>Data date</th><th>Source</th><th>Owner</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def ust_chart(history: list[dict]) -> str:
    pts = history[-90:] if history else []
    if len(pts) < 2:
        return '<p class="muted">Chart n/a: Treasury 10Y history was not available.</p>'
    vals = [p["ust_10y"] for p in pts]
    lo, hi = min(vals), max(vals)
    pad = max(0.05, (hi - lo) * 0.15)
    lo, hi = lo - pad, hi + pad
    w, h = 720, 280
    left, right, top, bot = 46, 704, 20, 240

    def xy(i, v):
        x = left + (right - left) * (i / (len(pts) - 1))
        y = bot - (bot - top) * ((v - lo) / (hi - lo))
        return x, y

    poly = " ".join(f"{xy(i, p['ust_10y'])[0]:.1f},{xy(i, p['ust_10y'])[1]:.1f}" for i, p in enumerate(pts))
    last = pts[-1]
    lx, ly = xy(len(pts) - 1, last["ust_10y"])
    y_ticks = []
    for frac in (0, 0.5, 1):
        v = lo + (hi - lo) * frac
        y = bot - (bot - top) * frac
        y_ticks.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#e3e7ec"/>')
        y_ticks.append(f'<text x="40" y="{y + 4:.1f}" font-size="12" text-anchor="end" fill="#5b6673">{v:.2f}</text>')
    return f'''<div class="chartbox">
<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="US 10Y Treasury par yield, last {len(pts)} published sessions" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif">
{''.join(y_ticks)}
<polyline fill="none" stroke="#1f3a5f" stroke-width="2.2" points="{poly}"/>
<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="#1f3a5f"/>
<text x="{lx - 8:.1f}" y="{ly - 10:.1f}" font-size="12" text-anchor="end" fill="#1f3a5f">{esc(last["date"])}: {last["ust_10y"]:.2f}%</text>
<text x="46" y="268" font-size="12" fill="#5b6673">Source: US Treasury Daily Treasury Par Yield Curve, public CSV. Last {len(pts)} sessions in the 2026 file.</text>
</svg>
</div>
<p class="small muted">US 10Y Treasury par yield. Drawn from the public Treasury CSV stored in data/history_ust10y.json. No score is inferred from the chart.</p>'''


def render_template(mapping: dict) -> str:
    out = TEMPLATE
    for key, val in mapping.items():
        out = out.replace("{{" + key + "}}", val)
    return out


def page_shell_index(body: str, build_date: date, generated_at: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Global Agg Cockpit</title>
<link rel="stylesheet" href="assets/cockpit.css">
</head>
<body>
{nav_html("index.html", "")}
<header class="top"><div class="wrap">
<div class="kicker">Global aggregate fixed income · decision support</div>
<h1>Global Agg Cockpit</h1>
<div class="sub">P0 foundation · built {esc(build_date.isoformat())} · public sources only</div>
<span class="draft">SCORES NOT COMPUTED · MISSING DATA IS n/a</span>
</div></header>
<div class="wrap">
{body}
<footer>
Global Agg Cockpit P0 · data generated {esc(generated_at)} · research only, not investment advice. Public sources only: no ICE, Bloomberg or ISM data.
</footer>
</div>
</body>
</html>
"""


def build_index(tiles: dict, fields: list[dict], build_date: date, generated_at: str) -> str:
    field = {f["id"]: f for f in fields}

    def t(id_):
        return tiles[id_]

    coming_cards = []
    for fid, title, blurb in (
        ("p1_term_premium", "P1 · Term premium", "US ACM and Kim-Wright 10Y term premium, level and 3-month change. Slot reserved. No number is shown."),
        ("p3_curve_percentiles", "P3 · Curve percentiles", "2s10s, 5s30s, 10s30s and 2s5s10s fly percentiles for five markets. Slot reserved. No number is shown."),
    ):
        tile = t(fid)
        coming_cards.append(
            f'<div class="coming-card" data-field="{fid}" data-tile="{fid}" data-status="coming">'
            f"<h3>{esc(title)} <span class=\"coming\">COMING</span></h3>"
            f"<p>{esc(blurb)}</p>"
            f'<p class="why"><a href="{esc(field[fid]["reasoning"])}">Why?</a></p>'
            f'<p class="meta">{esc(tile["missing_reason"])}</p>'
            "</div>"
        )

    duration_rows = []
    for fid, market, yid, score_id in (
        ("duration_us", "US", "ust_10y", "score_duration_us"),
        ("duration_ea", "Euro area", "ea_10y", "score_duration_ea"),
        ("duration_uk", "UK", "uk_10y", "score_duration_uk"),
        ("duration_jp", "Japan", "jp_10y", "score_duration_jp"),
        ("duration_ch", "Switzerland", "ch_10y", "score_duration_ch"),
    ):
        duration_rows.append(
            field_row(
                field[fid],
                f"<td>{esc(market)}</td><td>10Y yield</td>{tile_cell(t(yid), build_date)}{tile_cell(t(score_id), build_date)}",
            )
        )

    curve_rows = []
    for fid, market, sid, score_id in (
        ("curve_us", "US", "us_2s10s", "score_curve_us"),
        ("curve_ea", "Euro area", "ea_2s10s", "score_curve_ea"),
        ("curve_uk", "UK", "uk_5s10s", "score_curve_uk"),
        ("curve_jp", "Japan", "jp_2s10s", "score_curve_jp"),
        ("curve_ch", "Switzerland", "ch_2s10s", "score_curve_ch"),
    ):
        slope_label = "5s10s slope" if fid == "curve_uk" else "2s10s slope"
        curve_rows.append(
            field_row(
                field[fid],
                f"<td>{esc(market)}</td><td>{slope_label}</td>{tile_cell(t(sid), build_date)}{tile_cell(t(score_id), build_date)}",
            )
        )

    fx_rows = []
    for fid, ccy, xid, score_id in (
        ("fx_usd", "USD", "usdchf", "score_fx_usd"),
        ("fx_eur", "EUR", "eurchf", "score_fx_eur"),
        ("fx_gbp", "GBP", "gbpchf", "score_fx_gbp"),
        ("fx_jpy", "JPY", "chfjpy", "score_fx_jpy"),
    ):
        fx_rows.append(
            field_row(
                field[fid],
                f"<td>{esc(ccy)}</td><td>Spot vs CHF</td>{tile_cell(t(xid), build_date)}{tile_cell(t(score_id), build_date)}",
            )
        )

    val_rows = []
    for ccy in ("USD", "EUR", "JPY", "GBP", "CHF", "AUD", "NZD", "CAD", "NOK", "SEK"):
        low = ccy.lower()
        val_rows.append(
            "<tr>"
            f"<td>{ccy}</td>"
            f"{tile_cell(t(f'fxval_{low}_composite_chf'), build_date)}"
            f"{tile_cell(t(f'fxval_{low}_composite_usd'), build_date)}"
            "</tr>"
        )

    credit_rows = []
    for fid, seg, oid, score_id in (
        ("credit_usd_ig", "USD IG", "oas_usd_ig", "score_credit_usd_ig"),
        ("credit_usd_hy", "USD HY", "oas_usd_hy", "score_credit_usd_hy"),
        ("credit_eur_ig", "EUR IG", "oas_eur_ig", "score_credit_eur_ig"),
        ("credit_eur_hy", "EUR HY", "oas_eur_hy", "score_credit_eur_hy"),
    ):
        credit_rows.append(
            field_row(
                field[fid],
                f"<td>{esc(seg)}</td><td>OAS / score</td>{tile_cell(t(oid), build_date)}{tile_cell(t(score_id), build_date)}",
            )
        )

    body = f"""
<div class="note"><strong>Read this first.</strong> Market levels are wired to public sources and carry value, unit, as-of date, source, confidence (V / U / d) and owner desk. Decision scores are <strong>n/a</strong>: they are not computed yet. Missing data is n/a and is never imputed. A value older than its max-age shows a <span class="stale">STALE</span> badge. P1 and P3 tiles are marked COMING and contain no numbers. P2 FX valuation is live. ICE, Bloomberg and ISM data are excluded.</div>

<section id="scorecard">
<h2>1 · Decision summary</h2>
<p class="muted small">One line per decision. Stances stay n/a until scores are computed. Tap a card to jump to its detail.</p>
<div class="stances">
<div class="st"><div class="lbl">Duration</div><div class="val"><a href="#duration">n/a</a></div><div class="det">Scores not computed in P0. Live 10Y yields are in the duration table.</div><div class="why"><a href="reasoning/duration_us.html">Why? US duration</a></div></div>
<div class="st"><div class="lbl">Curve</div><div class="val"><a href="#curve">n/a</a></div><div class="det">Live slopes where public curves exist. Percentiles are P3 COMING.</div><div class="why"><a href="reasoning/curve_us.html">Why? US curve</a></div></div>
<div class="st"><div class="lbl">FX &amp; hedging</div><div class="val"><a href="#fx">n/a</a></div><div class="det">Base currency CHF. Live spots vs CHF. Valuation composite z is live: positive = rich.</div><div class="why"><a href="reasoning/fx_valuation.html">Why? FX valuation</a></div></div>
<div class="st"><div class="lbl">Govt vs Credit</div><div class="val"><a href="#credit">n/a</a></div><div class="det">OAS is licensed (ICE) and is not shown. Credit stays n/a.</div><div class="why"><a href="reasoning/credit_usd_ig.html">Why? USD IG</a></div></div>
<div class="st" style="grid-column:1/-1;border-top-color:#7a8696"><div class="lbl">Risk &amp; regime overlay</div><div class="val"><a href="#risk">n/a</a></div><div class="det">Published FCI uses licensed inputs and is not copied here.</div><div class="why"><a href="reasoning/risk_overlay.html">Why? Risk overlay</a></div></div>
</div>
</section>

<section id="coming">
<h2>2 · Upcoming tiles</h2>
<p class="small muted">P1 and P3 stay empty until those projects land. P2 FX valuation is in the FX section.</p>
<div class="coming-grid">
{''.join(coming_cards)}
</div>
</section>

<section id="duration">
<h2>3 · Duration, by market</h2>
<p class="small muted">Sign convention for later scores: + = long duration. P0 shows the live 10Y yield and leaves the score as n/a.</p>
<div class="scroll"><table>
<thead><tr><th>Market</th><th>Reading</th><th class="num">10Y yield</th><th class="num">Score</th><th>Why?</th></tr></thead>
<tbody>
{''.join(duration_rows)}
</tbody></table></div>
<h3>3a · US duration inputs</h3>
{numbers_table(tiles, ["ust_2y","ust_10y","ust_30y","tips_10y","be_10y","fred_t10y2y","fred_t10y3m","fed_lower","fed_upper","unrate","core_pce_yy","gdpnow"], build_date)}
</section>

<section id="curve">
<h2>4 · Curve</h2>
<p class="small muted">Live public slopes only. UK 2Y is n/a, so the UK row shows 5s10s. Percentiles and flies are the P3 COMING tile above.</p>
<div class="scroll"><table>
<thead><tr><th>Market</th><th>Reading</th><th class="num">Slope</th><th class="num">Score</th><th>Why?</th></tr></thead>
<tbody>
{''.join(curve_rows)}
</tbody></table></div>
</section>

<section id="fx">
<h2>5 · FX &amp; hedging (vs CHF base)</h2>
<p class="small muted">Spot levels only. Hedge-ratio mapping, carry scores and valuation are later projects. JPY vs CHF is shown as CHFJPY.</p>
<div class="scroll"><table>
<thead><tr><th>Currency</th><th>Reading</th><th class="num">Spot</th><th class="num">Score</th><th>Why?</th></tr></thead>
<tbody>
{''.join(fx_rows)}
</tbody></table></div>

<h3 id="fxval">5a · FX valuation, composite z</h3>
<p class="small muted">Positive = rich (overvalued); negative = cheap (undervalued). Composite = equal-weight average of relative BIS REER z and OECD PPP z vs the same base. PPP z uses 5 annual points (2020–2024) and is indicative only. REER through November 2026; PPP 2024; spot 30 December 2026. <a href="reasoning/fx_valuation.html">Why? FX valuation</a></p>
<div class="scroll" data-field="p2_fx_valuation"><table>
<thead><tr><th>Currency</th><th class="num">Composite z vs CHF</th><th class="num">Composite z vs USD</th></tr></thead>
<tbody>
{''.join(val_rows)}
</tbody></table></div>
<p class="meta">Sources: BIS effective exchange rates WS_EER; OECD PPP DSD_PPP@DF_PPP; ECB euro reference rates. Attribution is on the FX valuation reasoning page.</p>
</section>

<section id="credit">
<h2>6 · Government vs corporate bonds</h2>
<p class="small muted">ICE BofA OAS is licensed and is not used on this public site. Every credit reading is n/a until a public source is approved (P12).</p>
<div class="scroll"><table>
<thead><tr><th>Segment</th><th>Reading</th><th class="num">OAS</th><th class="num">Score</th><th>Why?</th></tr></thead>
<tbody>
{''.join(credit_rows)}
</tbody></table></div>
</section>

<section id="risk">
<h2>7 · Risk &amp; regime overlay</h2>
<div class="scroll"><table>
<thead><tr><th>Indicator</th><th>Reading</th><th>Why?</th></tr></thead>
<tbody>
{field_row(field["risk_overlay"], f"<td>Financial conditions / regime overlay</td>{tile_cell(t('fci'), build_date)}")}
</tbody></table></div>
</section>

<section id="rules">
<h2>8 · Data contract</h2>
<ol class="rules small">
<li>Every value carries value, unit, as-of date, source, source URL, confidence (V verified / U unverified / d derived) and owner desk.</li>
<li>Missing data is n/a. It is never imputed, interpolated or filled from the mockup.</li>
<li>Rates and FX max-age is 7 days. A live value older than its max-age must show a STALE badge.</li>
<li>Every cockpit field links to an existing reasoning page.</li>
<li>P1 and P3 tiles stay COMING until those projects publish real numbers. P2 FX valuation is live.</li>
</ol>
<p class="legend small"><span><span class="conf conf-V">V</span> verified</span><span><span class="conf conf-U">U</span> unverified</span><span><span class="conf conf-d">d</span> derived</span><span><span class="stale">STALE</span> past max-age</span><span><span class="coming">COMING</span> later project</span><span><span class="na">n/a</span> missing</span></p>
</section>

<section id="ideas">
<h2>9 · Expert trade ideas and track record</h2>
<div class="card" data-field="trade_ideas">
<p>No ideas are logged in this repository yet. The append-only tracker is P8. Internal workspace logs are not copied onto this public site.</p>
<p class="why"><a href="{esc(field['trade_ideas']['reasoning'])}">Why? Trade ideas</a></p>
</div>
</section>

<section id="links">
<h2>10 · Detail layer</h2>
<p class="small">Existing inflation-nowcast pages stay the detail layer. This cockpit does not rebuild them.</p>
<ul class="small">
<li><a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-fed/">Fed Staff Desk</a></li>
<li><a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-ecb/">ECB Staff Desk</a></li>
<li><a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boe/">BoE Staff Desk</a></li>
<li><a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boj/">BoJ Staff Desk</a></li>
<li><a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-snb/">SNB Staff Desk</a></li>
<li><a href="https://tkirchmair1077-cell.github.io/inflation-nowcast/">Inflation nowcasts</a></li>
</ul>
</section>
"""
    return page_shell_index(body, build_date, generated_at)


REASONING_PAGES = {
    "duration_us": {
        "file": "duration_us.html",
        "title": "Reasoning: US duration",
        "heading": "US duration: what the live inputs show",
        "badge": "SCORE n/a · LIVE PUBLIC INPUTS",
        "tiles": ["ust_2y", "ust_10y", "ust_30y", "tips_10y", "be_10y", "fred_t10y2y", "fred_t10y3m", "fed_lower", "fed_upper", "unrate", "core_pce_yy", "gdpnow", "score_duration_us", "p1_term_premium"],
        "chart": True,
        "links": [
            ("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-fed/", "Fed Staff Desk"),
            ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve", "US Treasury par yields"),
            ("https://fred.stlouisfed.org/series/T10Y2Y", "FRED T10Y2Y"),
        ],
    },
    "duration_ea": {
        "file": "duration_ea.html",
        "title": "Reasoning: Euro area duration",
        "heading": "Euro area duration",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["ea_2y", "ea_10y", "ea_3m", "ea_2s10s", "ecb_dfr", "score_duration_ea"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-ecb/", "ECB Staff Desk")],
    },
    "duration_uk": {
        "file": "duration_uk.html",
        "title": "Reasoning: UK duration",
        "heading": "UK duration",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["uk_5y", "uk_10y", "uk_2y", "boe_bank_rate", "score_duration_uk"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boe/", "BoE Staff Desk")],
    },
    "duration_jp": {
        "file": "duration_jp.html",
        "title": "Reasoning: Japan duration",
        "heading": "Japan duration",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["jp_2y", "jp_10y", "jp_2s10s", "score_duration_jp"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boj/", "BoJ Staff Desk")],
    },
    "duration_ch": {
        "file": "duration_ch.html",
        "title": "Reasoning: Switzerland duration",
        "heading": "Switzerland duration",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["ch_2y", "ch_10y", "ch_2s10s", "snb_policy", "score_duration_ch"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-snb/", "SNB Staff Desk")],
    },
    "curve_us": {
        "file": "curve_us.html",
        "title": "Reasoning: US curve",
        "heading": "US curve",
        "badge": "SCORE n/a · P3 PERCENTILES COMING",
        "tiles": ["ust_2y", "ust_10y", "ust_30y", "us_2s10s", "fred_t10y2y", "fred_t10y3m", "score_curve_us", "p3_curve_percentiles"],
        "links": [("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve", "US Treasury")],
    },
    "curve_ea": {
        "file": "curve_ea.html",
        "title": "Reasoning: Euro area curve",
        "heading": "Euro area curve",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["ea_2y", "ea_10y", "ea_2s10s", "score_curve_ea", "p3_curve_percentiles"],
        "links": [("https://data.ecb.europa.eu/data/datasets/YC", "ECB yield curve")],
    },
    "curve_uk": {
        "file": "curve_uk.html",
        "title": "Reasoning: UK curve",
        "heading": "UK curve",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["uk_2y", "uk_5y", "uk_10y", "uk_2s10s", "uk_5s10s", "score_curve_uk"],
        "links": [("https://www.bankofengland.co.uk/statistics/yield-curves", "BoE yield curves")],
    },
    "curve_jp": {
        "file": "curve_jp.html",
        "title": "Reasoning: Japan curve",
        "heading": "Japan curve",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["jp_2y", "jp_10y", "jp_2s10s", "score_curve_jp"],
        "links": [("https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm", "Japan MoF JGB yields")],
    },
    "curve_ch": {
        "file": "curve_ch.html",
        "title": "Reasoning: Switzerland curve",
        "heading": "Switzerland curve",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["ch_2y", "ch_10y", "ch_2s10s", "score_curve_ch"],
        "links": [("https://data.snb.ch/en/warehouse/SNB1A/cube/SNB1A@SNB.NSS.KZS.EID", "SNB Confederation curve")],
    },
    "fx_usd": {
        "file": "fx_usd.html",
        "title": "Reasoning: USD vs CHF",
        "heading": "USD vs CHF",
        "badge": "SCORE n/a · VALUATION LIVE",
        "tiles": ["usdchf", "fxval_usd_composite_chf", "fxval_usd_composite_usd", "score_fx_usd"],
        "links": [("https://fred.stlouisfed.org/series/DEXSZUS", "FRED DEXSZUS")],
    },
    "fx_eur": {
        "file": "fx_eur.html",
        "title": "Reasoning: EUR vs CHF",
        "heading": "EUR vs CHF",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["eurusd", "usdchf", "eurchf", "fxval_eur_composite_chf", "fxval_eur_composite_usd", "score_fx_eur"],
        "links": [("https://fred.stlouisfed.org/series/DEXUSEU", "FRED DEXUSEU")],
    },
    "fx_gbp": {
        "file": "fx_gbp.html",
        "title": "Reasoning: GBP vs CHF",
        "heading": "GBP vs CHF",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["gbpusd", "usdchf", "gbpchf", "fxval_gbp_composite_chf", "fxval_gbp_composite_usd", "score_fx_gbp"],
        "links": [("https://fred.stlouisfed.org/series/DEXUSUK", "FRED DEXUSUK")],
    },
    "fx_jpy": {
        "file": "fx_jpy.html",
        "title": "Reasoning: JPY vs CHF",
        "heading": "JPY vs CHF",
        "badge": "SCORE n/a · P0 STUB",
        "tiles": ["usdjpy", "usdchf", "chfjpy", "fxval_jpy_composite_chf", "fxval_jpy_composite_usd", "score_fx_jpy"],
        "links": [("https://fred.stlouisfed.org/series/DEXJPUS", "FRED DEXJPUS")],
    },
    "credit_usd_ig": {
        "file": "credit_usd_ig.html",
        "title": "Reasoning: USD IG vs governments",
        "heading": "USD IG vs governments",
        "badge": "n/a · LICENSED OAS EXCLUDED",
        "tiles": ["oas_usd_ig", "score_credit_usd_ig"],
        "links": [],
    },
    "credit_usd_hy": {
        "file": "credit_usd_hy.html",
        "title": "Reasoning: USD HY vs governments",
        "heading": "USD HY vs governments",
        "badge": "n/a · LICENSED OAS EXCLUDED",
        "tiles": ["oas_usd_hy", "score_credit_usd_hy"],
        "links": [],
    },
    "credit_eur_ig": {
        "file": "credit_eur_ig.html",
        "title": "Reasoning: EUR IG vs governments",
        "heading": "EUR IG vs governments",
        "badge": "n/a · NO PUBLIC SERIES IN P0",
        "tiles": ["oas_eur_ig", "score_credit_eur_ig"],
        "links": [],
    },
    "credit_eur_hy": {
        "file": "credit_eur_hy.html",
        "title": "Reasoning: EUR HY vs governments",
        "heading": "EUR HY vs governments",
        "badge": "n/a · NO PUBLIC SERIES IN P0",
        "tiles": ["oas_eur_hy", "score_credit_eur_hy"],
        "links": [],
    },
    "risk_overlay": {
        "file": "risk_overlay.html",
        "title": "Reasoning: risk overlay",
        "heading": "Risk and regime overlay",
        "badge": "n/a · LICENSED FCI INPUTS EXCLUDED",
        "tiles": ["fci"],
        "links": [],
    },
    "term_premium": {
        "file": "term_premium.html",
        "title": "Reasoning: term premium (P1 coming)",
        "heading": "Term premium",
        "badge": "COMING · P1",
        "tiles": ["p1_term_premium"],
        "links": [("https://www.newyorkfed.org/research/data_indicators/term-premia-tabs", "NY Fed ACM term premia")],
    },
    "fx_valuation": {
        "file": "fx_valuation.html",
        "title": "Reasoning: FX valuation",
        "heading": "FX valuation: G10 z-scores vs CHF and vs USD",
        "badge": "P2 · POSITIVE = RICH · PPP z INDICATIVE",
        "tiles": ["p2_fx_valuation"],
        "links": [
            ("https://data.bis.org/topics/EER", "BIS effective exchange rates"),
            ("https://www.oecd.org/en/data/datasets/purchasing-power-parities.html", "OECD purchasing power parities"),
            ("https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html", "ECB euro reference rates"),
        ],
    },
    "curve_percentiles": {
        "file": "curve_percentiles.html",
        "title": "Reasoning: curve percentiles (P3 coming)",
        "heading": "Curve percentiles",
        "badge": "COMING · P3",
        "tiles": ["p3_curve_percentiles"],
        "links": [],
    },
    "trade_ideas": {
        "file": "trade_ideas.html",
        "title": "Reasoning: trade ideas",
        "heading": "Trade ideas and track record",
        "badge": "P8 NOT BUILT · NO IDEAS LOGGED",
        "tiles": [],
        "links": [],
    },
}


def fx_valuation_table(tiles: dict, build_date: date) -> str:
    rows = []
    for ccy in ("USD", "EUR", "JPY", "GBP", "CHF", "AUD", "NZD", "CAD", "NOK", "SEK"):
        low = ccy.lower()
        rows.append(
            "<tr>"
            f"<td>{ccy}</td>"
            f"{tile_cell(tiles[f'fxval_{low}_reer_z'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_reer_rel_chf'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_reer_rel_usd'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_ppp_mis_usd'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_ppp_mis_chf'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_ppp_z_usd'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_ppp_z_chf'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_composite_chf'], build_date)}"
            f"{tile_cell(tiles[f'fxval_{low}_composite_usd'], build_date)}"
            "</tr>"
        )
    return (
        '<div class="scroll valtbl"><table>'
        "<thead><tr><th>Ccy</th><th>REER z</th><th>REER rel. vs CHF</th><th>REER rel. vs USD</th>"
        "<th>PPP mis. vs USD</th><th>PPP mis. vs CHF</th><th>PPP z vs USD</th><th>PPP z vs CHF</th>"
        "<th>Composite vs CHF</th><th>Composite vs USD</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def fx_valuation_reasoning(tiles: dict, build_date: date) -> str:
    return """<div class="card">
<p>Positive = rich (overvalued); negative = cheap (undervalued).</p>
<p>BIS REER is the monthly real broad index, CPI-based. REER z = (ln latest − mean ln REER) / sample standard deviation, January 1995 to November 2026 (383 months). Relative z vs a base = REER z(currency) − REER z(base): a difference of multilateral z-scores, not a bilateral real rate. EUR = euro area.</p>
<p>OECD PPP is GDP PPP, national currency per USD, latest 2024. Misalignment = (PPP / spot − 1) × 100; spot = ECB reference rates, 30 December 2026, crossed via EUR. Vs CHF, PPP and spot are crossed via USD. PPP z compares the current misalignment with the 2020–2024 annual misalignments. Only five years are published.</p>
<p>The spec defines no composite, so the composite is the equal-weight average of the relative REER z and the PPP z vs the same base. n/a components are excluded, never filled.</p>
<p><strong>Vs CHF:</strong> cheapest JPY (−2.33), then EUR (−2.02) and SEK (−1.94). Richest is USD (+0.31); GBP (−0.37) is the least cheap of the rest.</p>
<p><strong>Vs USD:</strong> cheapest CAD (−2.44), then JPY (−2.43) and NZD (−2.09). Richest non-USD currency is CHF (−0.33), then GBP (−0.70).</p>
<p>JPY, CAD, SEK, NZD and EUR are cheap on both anchors. NOK is cheap on REER but near its PPP norm. GBP is near fair value.</p>
<p>PPP is a slow anchor: 2024 PPP against December 2026 spot. PPP z rests on n=5 annual observations (2020–2024), so it is indicative only. The current point uses 2024 PPP against the 30 Dec 2026 spot, while the history uses same-year PPP against the annual-average spot, so the two are timed differently. REER is multilateral, so relative REER z is not a bilateral valuation. Lags differ: REER November 2026, spot 30 December 2026, PPP 2024. A currency against itself is an identity: PPP z is n/a (zero dispersion).</p>
<p>Sources: BIS, effective exchange rates, dataset WS_EER, monthly real broad REER (CPI-based), bulk download, file dated 22 Dec 2026, retrieved 31 Dec 2026. OECD, purchasing power parities, dataset DSD_PPP@DF_PPP, retrieved 31 Dec 2026. ECB, euro foreign exchange reference rates, retrieved 31 Dec 2026. Labels: V verified, d derived, U unavailable (n/a).</p>
</div>"""


def reasoning_text(page_id: str, tiles: dict, build_date: date) -> str:
    if page_id == "duration_us":
        t10 = tiles["ust_10y"]
        real = tiles["tips_10y"]
        be = tiles["be_10y"]
        slope = tiles["us_2s10s"]
        ff = tiles["fed_upper"]
        u = tiles["unrate"]
        pce = tiles["core_pce_yy"]
        bits = []
        bits.append("<div class=\"card\">")
        bits.append("<p>This page is the first real reasoning page. It quotes live public inputs. It does not publish a duration score: P0 does not compute one, and the mockup example score of −1 is not used.</p>")
        if t10["status"] == "live":
            bits.append(f"<p>The US 10Y Treasury par yield was {t10['value']:.2f}% on {t10['as_of']} (V, US Treasury). That is the long-rate level a duration call has to start from.</p>")
        else:
            bits.append("<p>The US 10Y Treasury par yield is n/a on this build, so no duration conclusion is drawn from it.</p>")
        if real["status"] == "live" and be["status"] == "live":
            bits.append(f"<p>The 10Y real yield was {real['value']:.2f}% on {real['as_of']} (V). The staff breakeven, nominal minus real on the same date, was {be['value']:.2f}% (d). Breakeven is inflation compensation, not a pure expected-inflation reading.</p>")
        if slope["status"] == "live":
            bits.append(f"<p>The Treasury 2s10s slope was {slope['value']:.2f} pp on {slope['as_of']} (d). Curve percentiles are not on this page; they are the P3 COMING tile.</p>")
        if ff["status"] == "live":
            bits.append(f"<p>The fed funds target range upper bound was {ff['value']:.2f}% on {ff['as_of']} (V, FRED). Desk-call probabilities from the mockup are not repeated here because they were not re-fetched as a scored input.</p>")
        if u["status"] == "live":
            bits.append(f"<p>Unemployment was {u['value']:.1f}% in the {u['as_of'][:7]} print (V, BLS via FRED).</p>")
        if pce["status"] == "live":
            bits.append(f"<p>Core PCE inflation was {pce['value']:.1f}% year on year in the {pce['as_of'][:7]} print (d, from the BEA index via FRED).</p>")
        bits.append("<p>Term premium is a P1 tile and is shown as COMING, with no ACM or Kim-Wright number filled in. Taken together, the live inputs describe the level of US rates. They do not yet add up to a published duration stance.</p>")
        bits.append("</div>")
        return "".join(bits)
    if page_id == "fx_valuation":
        return fx_valuation_reasoning(tiles, build_date)
    if page_id in ("term_premium", "curve_percentiles"):
        proj = {"term_premium": "P1", "fx_valuation": "P2", "curve_percentiles": "P3"}[page_id]
        return f'<div class="card"><p>This tile is reserved for {proj}. The page exists so the cockpit link resolves. No placeholder number is shown.</p></div>'
    if page_id.startswith("credit_") or page_id == "risk_overlay":
        return '<div class="card"><p>This field is n/a on the public P0 site. Licensed ICE, Bloomberg or ISM inputs are excluded, and no substitute number is invented.</p></div>'
    if page_id == "trade_ideas":
        return '<div class="card"><p>The trade-ideas tracker is P8. This repository has no append-only ideas log yet, so the track record is empty rather than filled with example rows.</p></div>'
    return '<div class="card"><p>P0 stub. Live public inputs for this field are in the table above. The composite score is n/a because P0 does not compute scores. A full write-up is P4.</p></div>'


def build_reasoning(page_id: str, spec: dict, tiles: dict, history: list[dict], build_date: date, generated_at: str) -> str:
    current = f"reasoning/{spec['file']}"
    note = (
        '<div class="note">Every number on this page follows the data contract. '
        "Missing data is n/a. Coming tiles have no numbers. Confidence labels: V verified, U unverified, d derived.</div>"
    )
    if page_id == "fx_valuation":
        numbers = fx_valuation_table(tiles, build_date)
    else:
        numbers = numbers_table(tiles, spec["tiles"], build_date) if spec["tiles"] else '<p class="muted">No numeric tiles on this page.</p>'
    if spec.get("chart"):
        chart = ust_chart(history)
    elif page_id == "fx_valuation":
        chart = '<p class="muted">No chart. The valuation table above is the reading.</p>'
    else:
        chart = '<p class="muted">No chart on this page.</p>'
    score = numbers_table(tiles, [tid for tid in spec["tiles"] if tid.startswith("score_")], build_date) if any(tid.startswith("score_") for tid in spec["tiles"]) else '<p>Score: <span class="na">n/a</span>. P0 does not compute composite scores.</p>'
    links = spec.get("links") or []
    link_html = "<ul class=\"small\">" + "".join(f'<li><a href="{esc(h)}">{esc(lab)}</a></li>' for h, lab in links)
    link_html += '<li><a href="../index.html">Cockpit</a></li></ul>'
    return render_template(
        {
            "TITLE": esc(spec["title"]),
            "CSS_HREF": "../assets/cockpit.css",
            "NAV": nav_html(current, "reasoning/"),
            "HEADING": esc(spec["heading"]),
            "SUBTITLE": f"P0 · built {esc(build_date.isoformat())} · public sources only",
            "BADGE": esc(spec["badge"]),
            "BACK_HREF": "../index.html",
            "NOTE": note,
            "NUMBERS": numbers,
            "CHART": chart,
            "REASONING": reasoning_text(page_id, tiles, build_date),
            "SCORE": score,
            "LINKS": link_html,
            "FOOTER": f"Reasoning page · {esc(spec['heading'])} · data generated {esc(generated_at)} · research only, not investment advice.",
        }
    )


def main() -> None:
    payload = load_json(DATA / "tiles.json")
    fields = load_json(DATA / "fields.json")["fields"]
    history = load_json(DATA / "history_ust10y.json").get("series", [])
    tiles = payload["tiles"]
    build_date = date.fromisoformat(payload["build_date"])
    generated_at = payload["generated_at"]

    index = build_index(tiles, fields, build_date, generated_at)
    (ROOT / "index.html").write_text(index, encoding="utf-8")

    REASONING.mkdir(exist_ok=True)
    for page_id, spec in REASONING_PAGES.items():
        html_out = build_reasoning(page_id, spec, tiles, history, build_date, generated_at)
        (REASONING / spec["file"]).write_text(html_out, encoding="utf-8")
    print(f"built index.html and {len(REASONING_PAGES)} reasoning pages")


if __name__ == "__main__":
    main()
