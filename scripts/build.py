#!/usr/bin/env python3
"""Render the cockpit and reasoning pages from data JSON."""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_v1 import (
    chart_for,
    counter_case_box,
    hedges_table,
    load_v1,
    regime_banner,
    regime_page_body,
    score_cell,
    score_text,
    scores_table,
    track_record_block,
    track_record_page_body,
    writeup_html,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REASONING = ROOT / "reasoning"
TEMPLATE = (REASONING / "template.html").read_text(encoding="utf-8")

NAV_ITEMS = [
    ("index.html", "Cockpit"),
    ("allocation.html", "Allocation"),
    ("index.html#regime", "Regime"),
    ("index.html#duration", "Duration"),
    ("index.html#curve", "Curve"),
    ("index.html#fx", "FX"),
    ("index.html#credit", "Credit"),
    ("index.html#risk", "Risk"),
    ("index.html#ideas", "Ideas"),
    ("reasoning/regime.html", "Regime note"),
    ("reasoning/duration_us.html", "US duration"),
]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def inline_md(text: str) -> str:
    text = esc(text)
    text = re_sub_bold(text)
    return text


def re_sub_bold(text: str) -> str:
    out = []
    i = 0
    while True:
        start = text.find("**", i)
        if start < 0:
            out.append(text[i:])
            break
        end = text.find("**", start + 2)
        if end < 0:
            out.append(text[i:])
            break
        out.append(text[i:start])
        out.append("<strong>")
        out.append(text[start + 2 : end])
        out.append("</strong>")
        i = end + 2
    return "".join(out)


def scrub_public(text: str) -> str:
    """Keep public pages free of internal box paths. Audited source files stay unchanged."""
    replacements = (
        ("staff-fed/data/desk.json", "internal data run"),
        ("staff-fed desk.json", "internal data run"),
        ("desk.json", "internal data run"),
        ("raw/ch_fix/", "internal data run"),
        ("this box", "the internal data run"),
        ("/workspace/research/ust10y_decomposition/tidy/ACM_DAILY_FULL.csv", "https://www.newyorkfed.org/research/data_indicators/term-premia-tabs"),
        ("/workspace/research/rates_ideas_refresh/2026-12-28/jpy/jgb_par_unified.csv", "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme_all.csv"),
        ("/workspace/research/market_regimes/curve_by_regime/data/", "https://fred.stlouisfed.org/"),
    )
    for old, new in replacements:
        text = text.replace(old, new)
    while "/workspace/" in text:
        start = text.find("/workspace/")
        end = start + len("/workspace/")
        while end < len(text) and text[end] not in " \t\n,;)`'\"":
            end += 1
        text = text[:start] + "internal data run" + text[end:]
    return text


def md_to_html(path: Path) -> str:
    """Render the audited write-up subset: headings, paragraphs, lists, tables, bold."""
    lines = scrub_public(path.read_text(encoding="utf-8")).splitlines()
    html_bits: list[str] = ['<div class="card writeup">']
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("# "):
            html_bits.append(f"<h3>{inline_md(line[2:].strip())}</h3>")
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            body_rows = [r for r in rows if not set(r.replace("|", "").strip()) <= set("-: ")]
            if body_rows:
                html_bits.append('<div class="scroll"><table>')
                for n, row in enumerate(body_rows):
                    cells = [c.strip() for c in row.strip("|").split("|")]
                    tag = "th" if n == 0 else "td"
                    html_bits.append("<tr>" + "".join(f"<{tag}>{inline_md(c)}</{tag}>" for c in cells) + "</tr>")
                html_bits.append("</table></div>")
            continue
        if line.startswith("> "):
            quote = []
            while i < len(lines) and (lines[i].startswith("> ") or lines[i].startswith(">")):
                quote.append(lines[i][2:] if lines[i].startswith("> ") else lines[i][1:])
                i += 1
            html_bits.append("<blockquote>" + "".join(f"<p>{inline_md(q)}</p>" for q in quote if q.strip()) + "</blockquote>")
            continue
        if line.startswith("- "):
            html_bits.append("<ul>")
            while i < len(lines) and lines[i].startswith("- "):
                html_bits.append(f"<li>{inline_md(lines[i][2:])}</li>")
                i += 1
            html_bits.append("</ul>")
            continue
        para = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", ">", "- ")):
            para.append(lines[i])
            i += 1
        html_bits.append(f"<p>{inline_md(' '.join(para))}</p>")
    html_bits.append("</div>")
    return "".join(html_bits)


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


BOOK_NAV = [
    ("index.html", "Cockpit"),
    ("allocation.html", "Global Agg allocation"),
    ("treasury/index.html", "Global Treasury"),
]


def nav_html(current: str, prefix: str) -> str:
    if current == "index.html":
        links = []
        for href, label in BOOK_NAV:
            cls = ' class="cur" aria-current="page"' if href == current else ""
            links.append(f'<a href="{esc(href)}"{cls}>{esc(label)}</a>')
        return '<nav class="topnav" aria-label="Site"><div class="wrap">' + "".join(links) + "</div></nav>"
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
<div class="sub">v1 decision cockpit · built {esc(generated_at)} · public sources only</div>
<span class="draft">V1 SCORES · MISSING DATA IS n/a OR U</span>
</div></header>
<div class="wrap">
{body}
<footer>
Global Agg Cockpit v1 · data generated {esc(generated_at)} · Views, not advice. Public sources only: no licensed spread levels, FCI scores, or survey data.
</footer>
</div>
</body>
</html>
"""


PUBLIC_CURVE_MARKETS = (
    ("US", "us", "curve_us", "US"),
    ("EA", "ea", "curve_ea", "Euro area"),
    ("JP", "jp", "curve_jp", "Japan"),
    ("CH", "ch", "curve_ch", "Switzerland"),
)
CURVE_MEASURES = (
    ("2s10s", "2s10s"),
    ("5s30s", "5s30s"),
    ("10s30s", "10s30s"),
    ("fly", "2s5s10s fly"),
)


def curve_cell(tile: dict, build_date: date) -> str:
    stale_attr = "1" if is_stale(tile, build_date) else "0"
    live_cls = " live" if tile["status"] == "live" else ""
    as_of = tile["as_of"] or "n/a"
    return (
        f'<td class="num{live_cls}" data-tile="{esc(tile["id"])}" data-status="{esc(tile["status"])}" data-stale="{stale_attr}">'
        f"{fmt_value(tile)}{badges(tile, build_date)}"
        f'<div class="meta">as of {esc(as_of)}</div></td>'
    )


def curve_percentile_table(tiles: dict, build_date: date, prefix: str, markets: tuple | None = None) -> str:
    rows = []
    chosen = markets or PUBLIC_CURVE_MARKETS
    for _code, slug, field_id, label in chosen:
        for mslug, mlabel in CURVE_MEASURES:
            level = tiles[f"p3_{slug}_{mslug}_bp"]
            rows.append(
                "<tr>"
                f"<td>{esc(label)}</td>"
                f"<td>{esc(mlabel)}</td>"
                f"{curve_cell(level, build_date)}"
                f"{curve_cell(tiles[f'p3_{slug}_{mslug}_pct1y'], build_date)}"
                f"{curve_cell(tiles[f'p3_{slug}_{mslug}_pct5y'], build_date)}"
                f"{curve_cell(tiles[f'p3_{slug}_{mslug}_pctfull'], build_date)}"
                f'<td class="why"><a href="{esc(prefix + "reasoning/" + field_id + ".html" if prefix == "" else field_id + ".html")}">Why?</a></td>'
                "</tr>"
            )
    if markets is None:
        uk = tiles["p3_uk_curve"]
        rows.append(
            "<tr>"
            "<td>UK</td><td>curve percentiles</td>"
            f"{curve_cell(uk, build_date)}"
            '<td class="num"><span class="na">n/a</span></td>'
            '<td class="num"><span class="na">n/a</span></td>'
            '<td class="num"><span class="na">n/a</span></td>'
            f'<td class="why" data-field="curve_uk"><a href="{esc(prefix + "reasoning/curve_uk.html" if prefix == "" else "curve_uk.html")}">Why?</a></td>'
            "</tr>"
        )
    return (
        '<div class="scroll curvetbl"><table>'
        "<thead><tr><th>Market</th><th>Measure</th><th class=\"num\">Level</th>"
        "<th class=\"num\">1y pct</th><th class=\"num\">5y pct</th><th class=\"num\">Full pct</th><th>Why?</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def v1_score_node(scores: dict, field_id: str) -> dict | None:
    n = scores["neutral"]
    mapping = {
        "duration_us": n["duration"]["US"],
        "duration_ea": n["duration"]["EUR"],
        "duration_uk": n["duration"]["UK"],
        "duration_jp": n["duration"]["JP"],
        "duration_ch": n["duration"]["CH"],
        "curve_us": n["curve"]["US_2s10s"],
        "curve_ea": n["curve"]["EUR_2s10s"],
        "curve_uk": {"score": None, "tag": "U"},
        "curve_jp": n["curve"]["JP_5s30s"],
        "curve_ch": n["curve"]["CH"],
        "fx_usd": n["fx"]["vs_chf"],
        "fx_eur": n["fx"]["vs_chf"],
        "fx_gbp": n["fx"]["vs_chf"],
        "fx_jpy": n["fx"]["vs_chf"],
        "credit_usd_ig": n["credit"]["IG"],
        "credit_usd_hy": n["credit"]["HY"],
        "credit_eur_ig": n["credit"]["EUR_IG"],
        "credit_eur_hy": n["credit"]["EUR_HY"],
    }
    return mapping.get(field_id)


def build_index(tiles: dict, fields: list[dict], build_date: date, generated_at: str) -> str:
    field = {f["id"]: f for f in fields}
    v1 = load_v1()
    scores = v1["scores"]

    def t(id_):
        return tiles[id_]

    p1_ids = [
        "p1_acm_tp10_level",
        "p1_acm_tp10_3m_change",
        "p1_kw_tp10_level",
        "p1_kw_tp10_3m_change",
        "p1_exus_proxy",
    ]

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
                f"<td>{esc(market)}</td><td>10Y yield</td>{tile_cell(t(yid), build_date)}{score_cell(v1_score_node(scores, fid))}",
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
                f"<td>{esc(market)}</td><td>{slope_label}</td>{tile_cell(t(sid), build_date)}{score_cell(v1_score_node(scores, fid))}",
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
                f"<td>{esc(ccy)}</td><td>Spot vs CHF</td>{tile_cell(t(xid), build_date)}{score_cell(v1_score_node(scores, fid))}",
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
                f"<td>{esc(seg)}</td><td>Spread / score</td>{tile_cell(t(oid), build_date)}{score_cell(v1_score_node(scores, fid))}",
            )
        )

    body = f"""
{regime_banner(v1)}
<div class="note"><strong>Read this first.</strong> Market levels are wired to public sources and carry value, unit, as-of date, source, confidence (V / U / d) and owner desk. v1 scores are discretionary marks on -2..+2. Missing data is n/a or U and is never imputed. A value older than its max-age shows a <span class="stale">STALE</span> badge. FCI is shown as a regime label only. Licensed spread levels are not shown; HY appears only as above or below the rule thresholds. Views, not advice.</div>

<section id="scorecard">
<h2>1 · Decision summary</h2>
<p class="muted small">Active regime is NEUTRAL. Scores below are the neutral-regime marks. Tap a card to jump to its detail.</p>
<div class="stances">
<div class="st"><div class="lbl">Duration</div><div class="val"><a href="#duration">US -1 · EUR +1</a> <span class="conf conf-d">d</span></div><div class="det">US short until the January FOMC. UK duration is U.</div><div class="why"><a href="reasoning/duration_us.html">Why? US duration</a></div></div>
<div class="st"><div class="lbl">Curve</div><div class="val"><a href="#curve">US 0 · EUR +1</a> <span class="conf conf-d">d</span></div><div class="det">US 2s10s steepener is off until Fed pricing stops rising. EUR steepener kept.</div><div class="why"><a href="reasoning/curve_us.html">Why? US curve</a></div></div>
<div class="st"><div class="lbl">FX &amp; hedging</div><div class="val"><a href="#fx">0</a> <span class="conf conf-d">d</span></div><div class="det">Neutral regime: no directional pair vs CHF. Valuation z is context.</div><div class="why"><a href="reasoning/fx_valuation.html">Why? FX valuation</a></div></div>
<div class="st"><div class="lbl">Govt vs Credit</div><div class="val"><a href="#credit">Govt +1 · lower-rated -2</a> <span class="conf conf-d">d</span></div><div class="det">Govt over corp in the front end. IG score is zero. Licensed spread levels are not shown.</div><div class="why"><a href="reasoning/credit_usd_hy.html">Why? USD HY</a></div></div>
<div class="st" style="grid-column:1/-1;border-top-color:#7a8696"><div class="lbl">Risk &amp; regime overlay</div><div class="val"><a href="#regime">NEUTRAL</a> <span class="conf conf-d">d</span></div><div class="det">Tilt: bear-rates / credit-beta risk. FCI regime label Tight. FCI score is not published.</div><div class="why"><a href="reasoning/regime.html">Why? Regime</a></div></div>
</div>
</section>

<section id="scores">
<h2>1a · Computed scores</h2>
<p class="small muted">Neutral regime is active. Scores are discretionary (d) unless marked U. <a href="reasoning/regime.html">Why? Regime</a></p>
{scores_table(v1)}
</section>

<section id="termprem">
<h2>2 · Term premium</h2>
<p class="small muted">ACM and Kim-Wright are shown separately and never averaged. The ex-US proxy is n/a. <a href="reasoning/term_premium.html">Why? Term premium</a></p>
<div data-field="p1_term_premium">{numbers_table(tiles, p1_ids, build_date)}</div>
<p class="meta">Attribution: Federal Reserve Bank of New York (ACM); Federal Reserve Board (Kim-Wright).</p>
</section>

<section id="duration">
<h2>3 · Duration, by market</h2>
<p class="small muted">Sign convention: + = long duration. US Treasury yields are the latest refreshed par print.</p>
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
<p class="small muted">Live public slopes only. UK 2Y is n/a, so the UK row shows 5s10s. Percentiles are in the table below.</p>
<div class="scroll"><table>
<thead><tr><th>Market</th><th>Reading</th><th class="num">Slope</th><th class="num">Score</th><th>Why?</th></tr></thead>
<tbody>
{''.join(curve_rows)}
</tbody></table></div>
<h3 id="curvepct">4a · Curve percentiles</h3>
<p class="small muted">Levels and percentiles are derived (d) from published yields (V). US rows are refreshed to 2026-12-31 from the committed yield history. Euro area, Japan and Switzerland stay on the audited P3 dates. The UK slot is n/a because its inputs are third-party and internal. <a href="reasoning/curve_percentiles.html">Why? Curve percentiles</a></p>
<div data-field="p3_curve_percentiles">{curve_percentile_table(tiles, build_date, prefix="")}</div>
<p class="meta">Source: SNB (data.snb.ch), non-commercial use.</p>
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
<p class="small muted">Positive = rich (overvalued); negative = cheap (undervalued). Composite = equal-weight average of relative BIS REER z and OECD PPP z vs the same base. PPP z uses 5 annual points (2020–2024) and is indicative only (d). REER through November 2026; PPP 2024; spot 30 December 2026 (V). <a href="reasoning/fx_valuation.html">Why? FX valuation</a></p>
<div class="scroll" data-field="p2_fx_valuation"><table>
<thead><tr><th>Currency</th><th class="num">Composite z vs CHF</th><th class="num">Composite z vs USD</th></tr></thead>
<tbody>
{''.join(val_rows)}
</tbody></table></div>
<p class="meta">Sources: BIS effective exchange rates WS_EER; OECD PPP DSD_PPP@DF_PPP; ECB euro reference rates. Attribution is on the FX valuation reasoning page.</p>
</section>

<section id="credit">
<h2>6 · Government vs corporate bonds</h2>
<p class="small muted">Licensed credit spreads are not used on this public site. Every credit spread reading stays n/a until a public source is approved.</p>
<div class="scroll"><table>
<thead><tr><th>Segment</th><th>Reading</th><th class="num">Spread</th><th class="num">Score</th><th>Why?</th></tr></thead>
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
<li>Rates and FX max-age is 7 days (d). A live value older than its max-age must show a STALE badge.</li>
<li>Every cockpit field links to an existing reasoning page.</li>
<li>P1 term premium and P3 curve percentiles are live. The UK P3 slot is n/a. P2 FX valuation is live.</li>
</ol>
<p class="legend small"><span><span class="conf conf-V">V</span> verified</span><span><span class="conf conf-U">U</span> unverified</span><span><span class="conf conf-d">d</span> derived</span><span><span class="stale">STALE</span> past max-age</span><span><span class="na">n/a</span> missing</span></p>
</section>

<section id="hedges">
<h2>9 · Hedges by regime</h2>
<p class="small muted">Cost and premium are U unless sourced. No premium is invented. The active regime is NEUTRAL.</p>
{hedges_table(v1)}
</section>

<section id="ideas">
<h2>10 · Expert trade ideas and track record</h2>
<div data-field="track_record">{track_record_block(v1)}</div>
</section>

{counter_case_box(v1)}

<section id="links">
<h2>11 · Detail layer</h2>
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
        "badge": "SCORE -1 (d) · LIVE PUBLIC INPUTS",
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
        "badge": "SCORE +1 (d) · V1",
        "tiles": ["ea_2y", "ea_10y", "ea_3m", "ea_2s10s", "ecb_dfr", "score_duration_ea"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-ecb/", "ECB Staff Desk")],
    },
    "duration_uk": {
        "file": "duration_uk.html",
        "title": "Reasoning: UK duration",
        "heading": "UK duration",
        "badge": "SCORE U · STALE INPUTS",
        "tiles": ["uk_5y", "uk_10y", "uk_2y", "boe_bank_rate", "score_duration_uk"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boe/", "BoE Staff Desk")],
    },
    "duration_jp": {
        "file": "duration_jp.html",
        "title": "Reasoning: Japan duration",
        "heading": "Japan duration",
        "badge": "SCORE -1 (d) · V1",
        "tiles": ["jp_2y", "jp_10y", "jp_2s10s", "score_duration_jp"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-boj/", "BoJ Staff Desk")],
    },
    "duration_ch": {
        "file": "duration_ch.html",
        "title": "Reasoning: Switzerland duration",
        "heading": "Switzerland duration",
        "badge": "SCORE 0 (d) · V1",
        "tiles": ["ch_2y", "ch_10y", "ch_2s10s", "snb_policy", "score_duration_ch"],
        "links": [("https://tkirchmair1077-cell.github.io/inflation-nowcast/staff-snb/", "SNB Staff Desk")],
    },
    "curve_us": {
        "file": "curve_us.html",
        "title": "Reasoning: US curve",
        "heading": "US curve",
        "badge": "SCORE 0 (d) · P3 PERCENTILES LIVE",
        "tiles": ["ust_2y", "ust_10y", "ust_30y", "us_2s10s", "fred_t10y2y", "fred_t10y3m", "score_curve_us", "p3_us_2s10s_bp", "p3_us_2s10s_pct1y", "p3_us_5s30s_bp", "p3_us_10s30s_bp", "p3_us_fly_bp"],
        "links": [("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve", "US Treasury")],
    },
    "curve_ea": {
        "file": "curve_ea.html",
        "title": "Reasoning: Euro area curve",
        "heading": "Euro area curve",
        "badge": "SCORE +1 (d) · P3 PERCENTILES LIVE",
        "tiles": ["ea_2y", "ea_10y", "ea_2s10s", "score_curve_ea", "p3_ea_2s10s_bp", "p3_ea_2s10s_pct1y", "p3_ea_5s30s_bp", "p3_ea_10s30s_bp", "p3_ea_fly_bp"],
        "links": [("https://data.ecb.europa.eu/data/datasets/YC", "ECB yield curve")],
    },
    "curve_uk": {
        "file": "curve_uk.html",
        "title": "Reasoning: UK curve",
        "heading": "UK curve",
        "badge": "P3 n/a · THIRD-PARTY INPUTS",
        "tiles": ["uk_2y", "uk_5y", "uk_10y", "uk_2s10s", "uk_5s10s", "score_curve_uk", "p3_uk_curve"],
        "links": [("https://www.bankofengland.co.uk/statistics/yield-curves", "BoE yield curves")],
    },
    "curve_jp": {
        "file": "curve_jp.html",
        "title": "Reasoning: Japan curve",
        "heading": "Japan curve",
        "badge": "SCORE 0 (d) · P3 PERCENTILES LIVE",
        "tiles": ["jp_2y", "jp_10y", "jp_2s10s", "score_curve_jp", "p3_jp_2s10s_bp", "p3_jp_2s10s_pct1y", "p3_jp_5s30s_bp", "p3_jp_10s30s_bp", "p3_jp_fly_bp"],
        "links": [("https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm", "Japan MoF JGB yields")],
    },
    "curve_ch": {
        "file": "curve_ch.html",
        "title": "Reasoning: Switzerland curve",
        "heading": "Switzerland curve",
        "badge": "SCORE 0 (d) · P3 PERCENTILES LIVE",
        "tiles": ["ch_2y", "ch_10y", "ch_2s10s", "score_curve_ch", "p3_ch_2s10s_bp", "p3_ch_2s10s_pct1y", "p3_ch_5s30s_bp", "p3_ch_10s30s_bp", "p3_ch_fly_bp"],
        "links": [("https://data.snb.ch/en/warehouse/SNB1A/cube/SNB1A@SNB.NSS.KZS.EID", "SNB Confederation curve")],
    },
    "fx_usd": {
        "file": "fx_usd.html",
        "title": "Reasoning: USD vs CHF",
        "heading": "USD vs CHF",
        "badge": "SCORE 0 (d) · VALUATION LIVE",
        "tiles": ["usdchf", "fxval_usd_composite_chf", "fxval_usd_composite_usd", "score_fx_usd"],
        "links": [("https://fred.stlouisfed.org/series/DEXSZUS", "FRED DEXSZUS")],
    },
    "fx_eur": {
        "file": "fx_eur.html",
        "title": "Reasoning: EUR vs CHF",
        "heading": "EUR vs CHF",
        "badge": "SCORE 0 (d) · V1",
        "tiles": ["eurusd", "usdchf", "eurchf", "fxval_eur_composite_chf", "fxval_eur_composite_usd", "score_fx_eur"],
        "links": [("https://fred.stlouisfed.org/series/DEXUSEU", "FRED DEXUSEU")],
    },
    "fx_gbp": {
        "file": "fx_gbp.html",
        "title": "Reasoning: GBP vs CHF",
        "heading": "GBP vs CHF",
        "badge": "SCORE 0 (d) · V1",
        "tiles": ["gbpusd", "usdchf", "gbpchf", "fxval_gbp_composite_chf", "fxval_gbp_composite_usd", "score_fx_gbp"],
        "links": [("https://fred.stlouisfed.org/series/DEXUSUK", "FRED DEXUSUK")],
    },
    "fx_jpy": {
        "file": "fx_jpy.html",
        "title": "Reasoning: JPY vs CHF",
        "heading": "JPY vs CHF",
        "badge": "SCORE 0 (d) · V1",
        "tiles": ["usdjpy", "usdchf", "chfjpy", "fxval_jpy_composite_chf", "fxval_jpy_composite_usd", "score_fx_jpy"],
        "links": [("https://fred.stlouisfed.org/series/DEXJPUS", "FRED DEXJPUS")],
    },
    "credit_usd_ig": {
        "file": "credit_usd_ig.html",
        "title": "Reasoning: USD higher-rated vs governments",
        "heading": "USD higher-rated vs governments",
        "badge": "SCORE 0 (d) · LEVEL WITHHELD",
        "tiles": ["oas_usd_ig", "score_credit_usd_ig"],
        "links": [],
    },
    "credit_usd_hy": {
        "file": "credit_usd_hy.html",
        "title": "Reasoning: USD lower-rated vs governments",
        "heading": "USD lower-rated vs governments",
        "badge": "SCORE -2 (d) · LEVEL WITHHELD",
        "tiles": ["oas_usd_hy", "score_credit_usd_hy"],
        "links": [],
    },
    "credit_eur_ig": {
        "file": "credit_eur_ig.html",
        "title": "Reasoning: EUR higher-rated vs governments",
        "heading": "EUR higher-rated vs governments",
        "badge": "SCORE U · NO PUBLIC SERIES",
        "tiles": ["oas_eur_ig", "score_credit_eur_ig"],
        "links": [],
    },
    "credit_eur_hy": {
        "file": "credit_eur_hy.html",
        "title": "Reasoning: EUR lower-rated vs governments",
        "heading": "EUR lower-rated vs governments",
        "badge": "SCORE U · NO PUBLIC SERIES",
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
        "title": "Reasoning: term premium",
        "heading": "Term premium",
        "badge": "P1 · ACM AND KIM-WRIGHT · NEVER AVERAGED",
        "tiles": ["p1_acm_tp10_level", "p1_acm_tp10_3m_change", "p1_kw_tp10_level", "p1_kw_tp10_3m_change", "p1_exus_proxy", "p1_term_premium"],
        "links": [
            ("https://www.newyorkfed.org/research/data_indicators/term-premia-tabs", "NY Fed ACM term premia"),
            ("https://www.federalreserve.gov/data/yield-curve-tables/feds200533.csv", "Federal Reserve Board Kim-Wright file"),
        ],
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
        "title": "Reasoning: curve percentiles",
        "heading": "Curve percentiles",
        "badge": "P3 · US EA JP CH · UK n/a",
        "tiles": ["p3_curve_percentiles", "p3_uk_curve"],
        "links": [
            ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve", "US Treasury"),
            ("https://data.ecb.europa.eu/data/datasets/YC", "ECB yield curve"),
            ("https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm", "Japan MoF JGB yields"),
            ("https://data.snb.ch/", "SNB data portal"),
        ],
    },
    "trade_ideas": {
        "file": "trade_ideas.html",
        "title": "Reasoning: trade ideas",
        "heading": "Trade ideas and track record",
        "badge": "NO CIO IDEAS ISSUED YET",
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
<p>Valuation figures on this page are derived (d). Positive = rich (overvalued); negative = cheap (undervalued).</p>
<p>BIS REER is the monthly real broad index, CPI-based. REER z = (ln latest − mean ln REER) / sample standard deviation, January 1995 to November 2026 (383 months). Relative z vs a base = REER z(currency) − REER z(base): a difference of multilateral z-scores, not a bilateral real rate. EUR = euro area.</p>
<p>OECD PPP is GDP PPP, national currency per USD, latest 2024. Misalignment = (PPP / spot − 1) × 100; spot = ECB reference rates, 30 December 2026, crossed via EUR. Vs CHF, PPP and spot are crossed via USD. PPP z compares the current misalignment with the 2020–2024 annual misalignments. Only five years are published.</p>
<p>The spec defines no composite, so the composite is the equal-weight average of the relative REER z and the PPP z vs the same base. n/a components are excluded, never filled.</p>
<p><strong>Vs CHF:</strong> cheapest JPY (−2.33), then EUR (−2.02) and SEK (−1.94). Richest is USD (+0.31); GBP (−0.37) is the least cheap of the rest.</p>
<p><strong>Vs USD:</strong> cheapest CAD (−2.44), then JPY (−2.43) and NZD (−2.09). Richest non-USD currency is CHF (−0.33), then GBP (−0.70).</p>
<p>JPY, CAD, SEK, NZD and EUR are cheap on both anchors. NOK is cheap on REER but near its PPP norm. GBP is near fair value.</p>
<p>PPP is a slow anchor: 2024 PPP against December 2026 spot. PPP z rests on n=5 annual observations (2020–2024), so it is indicative only. The current point uses 2024 PPP against the 30 Dec 2026 spot, while the history uses same-year PPP against the annual-average spot, so the two are timed differently. REER is multilateral, so relative REER z is not a bilateral valuation. Lags differ: REER November 2026, spot 30 December 2026, PPP 2024. A currency against itself is an identity: PPP z is n/a (zero dispersion).</p>
<p>Sources: BIS, effective exchange rates, dataset WS_EER, monthly real broad REER (CPI-based), bulk download, file dated 22 Dec 2026, retrieved 31 Dec 2026. OECD, purchasing power parities, dataset DSD_PPP@DF_PPP, retrieved 31 Dec 2026. ECB, euro foreign exchange reference rates, retrieved 31 Dec 2026. Labels: V verified, d derived, U unavailable (n/a).</p>
</div>"""


def term_premium_reasoning(tiles: dict) -> str:
    acm = tiles["p1_acm_tp10_level"]
    chg = tiles["p1_acm_tp10_3m_change"]
    return (
        '<div class="card">'
        f"<p>The NY Fed ACM 10-year term premium was {esc(acm['display'])} on {esc(acm['as_of'])} (V). "
        f"Over three months it changed {esc(chg['display'])} (d). "
        "The audited package ended on 29 Dec 2026 at 0.703% (V), with a 3-month change of −14.2 bp (d). "
        "This page uses the later NY Fed observation of 30 Dec 2026 and recomputes the 3-month change from that date.</p>"
        "<p>Kim-Wright stays at the audited observation: 0.897% on 24 Dec 2026 (V), 3-month change −12.9 bp (d). "
        "The two models are shown separately and never averaged. The ex-US proxy is n/a (U).</p>"
        "<p>Attribution: Federal Reserve Bank of New York (ACM); Federal Reserve Board (Kim-Wright).</p>"
        "<p>The chart is the audited two-year chart and ends on the audited ACM date of 29 Dec 2026. The level tile above is the 30 Dec refresh.</p>"
        "</div>"
        "<p><strong>Audited commentary as of 29 Dec 2026 (ACM 0.703%, −14.2bp); the level tile above uses the 30 Dec refresh (0.712%, −17.3bp (d))</strong></p>"
        + md_to_html(DATA / "p1_term_premium" / "writeup.md")
    )


ACM_CURVE_NOTE = (
    '<div class="card"><p>ACM 10Y term premium is 0.712% (V, 30 Dec). '
    "The earlier ACM figure was 0.703% (V) as of 29 Dec 2026.</p></div>"
)


def curve_percentiles_reasoning() -> str:
    bits = [
        '<div class="card"><p>Percentiles are empirical ranks of 2s10s, 5s30s, 10s30s and the 2s5s10s fly. '
        "Public markets are the United States, the euro area, Japan and Switzerland. "
        "The UK slot is n/a because its inputs are third-party and internal.</p>"
        "<p>Curve objects differ across markets, so cross-market level comparisons are approximate. "
        "Source: SNB (data.snb.ch), non-commercial use.</p></div>",
        ACM_CURVE_NOTE,
    ]
    bits.append(us_curve_writeup())
    for name in ("ea", "jp", "ch"):
        bits.append(tag_curve_writeup(md_to_html(DATA / "p3_curve" / "writeups" / f"{name}.md")))
    return "".join(bits)


def market_curve_reasoning(page_id: str) -> str:
    name = page_id.split("_", 1)[1]
    extra = ""
    if name == "ch":
        extra = "<p>Source: SNB (data.snb.ch), non-commercial use.</p>"
    if name == "us":
        extra += "<p>ACM 10Y term premium is 0.712% (V, 30 Dec). The US curve table below is rendered from the 2026-12-31 refresh.</p>"
        return f'<div class="card">{extra}<p>Percentiles are also on the <a href="curve_percentiles.html">curve percentiles</a> page.</p></div>' + us_curve_writeup()
    return f'<div class="card">{extra}<p>Full curve write-up follows. Percentiles are also on the <a href="curve_percentiles.html">curve percentiles</a> page.</p></div>' + tag_curve_writeup(
        md_to_html(DATA / "p3_curve" / "writeups" / f"{name}.md")
    )


def tag_curve_writeup(html_text: str) -> str:
    def repl(match: re.Match) -> str:
        cell = match.group(1)
        if re.search(r"\d", cell) and "(d)" not in cell and "(V)" not in cell and "(U)" not in cell:
            return f"<td>{cell} (d)</td>"
        return match.group(0)
    import re as _re
    return _re.sub(r"<td>([^<]*)</td>", repl, html_text)


def us_curve_writeup() -> str:
    import csv
    refresh = load_json(DATA / "us_curve_refresh.json")
    rows = []
    labels = (("2s10s", "2s10s"), ("5s30s", "5s30s"), ("10s30s", "10s30s"), ("fly", "2s5s10s fly"))
    for key, label in labels:
        m = refresh["measures"][key]
        chg = m["change_3m_bp"]
        chg_txt = f"{chg:+.1f}" if chg is not None else "U"
        rows.append(
            "<tr>"
            f"<td>{label}</td>"
            f"<td>{m['level_bp']:.1f} (d)</td>"
            f"<td>{m['pct_1y']:.1f} ({m['pct_1y_n']}) (d)</td>"
            f"<td>{m['pct_5y']:.1f} ({m['pct_5y_n']}) (d)</td>"
            f"<td>{m['pct_full']:.1f} ({m['pct_full_n']}) (d)</td>"
            f"<td>{chg_txt} (d)</td>"
            "</tr>"
        )
    latest = None
    with (DATA / "snapshot" / "treasury_par_2026.csv").open(encoding="utf-8") as fh:
        latest = next(csv.DictReader(fh))
    return (
        '<div class="card writeup"><h3>US Treasury curve: slopes and butterfly percentiles</h3>'
        f"<p><strong>As of {refresh['as_of']} close.</strong> Rendered from data/us_curve_refresh.json, "
        "which is recomputed from the committed yield history. Slopes and percentiles (d).</p>"
        '<div class="scroll"><table><tr><th>Measure</th><th>Level bp (d)</th><th>1y pct (d)</th>'
        "<th>5y pct (d)</th><th>Full pct (d)</th><th>3m change bp (d)</th></tr>"
        + "".join(rows)
        + "</table></div>"
        f"<p>Yields {latest['Date']}: 2y {latest['2 Yr']} (V), 5y {latest['5 Yr']} (V), "
        f"10y {latest['10 Yr']} (V), 30y {latest['30 Yr']} (V).</p>"
        "<p>Source: U.S. Treasury daily par yield curve, with FRED DGS history before 1990. "
        "3-month changes use the last business day on or before 30 Sep 2026.</p></div>"
    )


def reasoning_text(page_id: str, tiles: dict, build_date: date) -> str:
    if page_id in (
        "duration_us",
        "duration_ea",
        "duration_uk",
        "duration_jp",
        "duration_ch",
        "curve_us",
        "curve_ea",
        "curve_uk",
        "curve_jp",
        "curve_ch",
        "fx_usd",
        "fx_eur",
        "fx_gbp",
        "fx_jpy",
        "credit_usd_ig",
        "credit_usd_hy",
        "credit_eur_ig",
        "credit_eur_hy",
    ):
        extra = ""
        if page_id == "duration_us":
            extra = (
                "<p>The US 10Y Treasury par yield was "
                f"{tiles['ust_10y']['value']:.2f}% on {tiles['ust_10y']['as_of']} (V, US Treasury). "
                "The prior repo snapshot was 5.06% on 2026-12-30 (V).</p>"
            )
        if page_id.startswith("curve_") and page_id != "curve_uk":
            extra = market_curve_reasoning(page_id)
        return writeup_html(page_id) + extra
    if page_id == "duration_us_legacy":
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
            bits.append(f"<p>The Treasury 2s10s slope was {slope['value']:.2f} pp on {slope['as_of']} (d). Curve percentiles are on the <a href=\"curve_percentiles.html\">curve percentiles</a> page.</p>")
        if ff["status"] == "live":
            bits.append(f"<p>The fed funds target range upper bound was {ff['value']:.2f}% on {ff['as_of']} (V, FRED). Desk-call probabilities from the mockup are not repeated here because they were not re-fetched as a scored input.</p>")
        if u["status"] == "live":
            bits.append(f"<p>Unemployment was {u['value']:.1f}% in the {u['as_of'][:7]} print (V, BLS via FRED).</p>")
        if pce["status"] == "live":
            bits.append(f"<p>Core PCE inflation was {pce['value']:.1f}% year on year in the {pce['as_of'][:7]} print (d, from the BEA index via FRED).</p>")
        acm = tiles["p1_acm_tp10_level"]
        kw = tiles["p1_kw_tp10_level"]
        bits.append(
            f"<p>The ACM 10Y term premium was {acm['display']} on {acm['as_of']} (V). "
            f"The Kim-Wright 10Y term premium was {kw['display']} on {kw['as_of']} (V). "
            "The two models are shown separately and never averaged. "
            'See <a href="term_premium.html">term premium</a>. '
            "Taken together, the live inputs describe the level of US rates. They do not yet add up to a published duration stance.</p>"
        )
        bits.append("</div>")
        return "".join(bits)
    if page_id == "fx_valuation":
        return fx_valuation_reasoning(tiles, build_date)
    if page_id == "term_premium":
        return term_premium_reasoning(tiles)
    if page_id == "curve_percentiles":
        return curve_percentiles_reasoning()
    if page_id in ("curve_us", "curve_ea", "curve_jp", "curve_ch"):
        return market_curve_reasoning(page_id)
    if page_id == "curve_uk":
        return (
            '<div class="card"><p>UK curve percentiles are <span class="na">n/a</span> on this public site. '
            "The inputs are third-party and internal, so no UK slope, fly or percentile is shown.</p>"
            "<p>The public UK 5s10s reading above, where present, is the earlier BoE par-yield slope. It is not a P3 percentile.</p></div>"
        )
    if page_id == "risk_overlay":
        return '<div class="card"><p>The public site shows the conditions-index regime label only. The conditions-index score and its inputs are not published. See <a href="regime.html">regime</a>.</p></div>'
    if page_id == "trade_ideas":
        return track_record_page_body(load_v1())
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
    v1 = load_v1()
    if page_id.startswith(("duration_", "curve_", "fx_", "credit_")) and page_id != "fx_valuation":
        chart = chart_for(page_id, v1)
    elif spec.get("chart"):
        chart = ust_chart(history)
    elif page_id == "fx_valuation":
        chart = '<p class="muted">No chart. The valuation table above is the reading.</p>'
    elif page_id == "term_premium":
        chart = (
            '<div class="chartbox"><img src="../data/p1_term_premium/term_premium_acm_kw_2y.svg" '
            'alt="ACM and Kim-Wright 10-year term premium over two years"></div>'
            '<p class="meta">Audited chart. ACM line ends 29 Dec 2026. The level tile uses the 30 Dec 2026 refresh.</p>'
        )
    elif page_id == "curve_percentiles":
        chart = curve_percentile_table(tiles, build_date, prefix="reasoning")
    else:
        chart = '<p class="muted">No chart on this page.</p>'
    node = v1_score_node(v1["scores"], page_id)
    if node is not None:
        score = f'<div class="card"><p>Score: {score_text(node)}</p><p class="small muted">{esc(node.get("stance") or node.get("reason") or node.get("method") or "")}</p></div>'
    elif any(tid.startswith("score_") for tid in spec["tiles"]):
        score = numbers_table(tiles, [tid for tid in spec["tiles"] if tid.startswith("score_")], build_date)
    else:
        score = '<p>Score: <span class="na">n/a</span>. This page is not a scored cockpit field.</p>'
    links = spec.get("links") or []
    link_html = "<ul class=\"small\">" + "".join(f'<li><a href="{esc(h)}">{esc(lab)}</a></li>' for h, lab in links)
    link_html += '<li><a href="../index.html">Cockpit</a></li></ul>'
    return render_template(
        {
            "TITLE": esc(spec["title"]),
            "CSS_HREF": "../assets/cockpit.css",
            "NAV": nav_html(current, "reasoning/"),
            "HEADING": esc(spec["heading"]),
            "SUBTITLE": f"v1 · built {esc(generated_at)} · public sources only",
            "BADGE": esc(spec["badge"]),
            "BACK_HREF": "../index.html",
            "NOTE": note,
            "NUMBERS": numbers,
            "CHART": chart,
            "REASONING": reasoning_text(page_id, tiles, build_date),
            "SCORE": score,
            "LINKS": link_html,
            "FOOTER": f"Reasoning page · {esc(spec['heading'])} · data generated {esc(generated_at)} · Views, not advice.",
        }
    )


def main() -> None:
    payload = load_json(DATA / "tiles.json")
    fields = load_json(DATA / "fields.json")["fields"]
    history = load_json(DATA / "history_ust10y.json").get("series", [])
    tiles = payload["tiles"]
    build_date = date.fromisoformat(payload["build_date"])
    generated_at = load_json(DATA / "build_stamp.json")["built_at"]

    index = build_index(tiles, fields, build_date, generated_at)
    (ROOT / "index.html").write_text(index, encoding="utf-8")

    REASONING.mkdir(exist_ok=True)
    for page_id, spec in REASONING_PAGES.items():
        html_out = build_reasoning(page_id, spec, tiles, history, build_date, generated_at)
        (REASONING / spec["file"]).write_text(html_out, encoding="utf-8")
    v1 = load_v1()
    extra_pages = {
        "regime.html": (
            "Reasoning: regime",
            "Regime call and triggers",
            "NEUTRAL · BEAR-RATES / CREDIT-BETA RISK",
            regime_page_body(v1),
        ),
        "track-record.html": (
            "Reasoning: track record",
            "CIO track record",
            "NO CIO IDEAS ISSUED YET",
            track_record_page_body(v1),
        ),
    }
    for filename, (title, heading, badge, body) in extra_pages.items():
        html_out = render_template(
            {
                "TITLE": esc(title),
                "CSS_HREF": "../assets/cockpit.css",
                "NAV": nav_html(f"reasoning/{filename}", "reasoning/"),
                "HEADING": esc(heading),
                "SUBTITLE": f"v1 · built {esc(generated_at)} · public sources only",
                "BADGE": esc(badge),
                "BACK_HREF": "../index.html",
                "NOTE": '<div class="note">Every number on this page follows the data contract. Missing data is U. Confidence labels: V verified, U unavailable, d derived. Views, not advice.</div>',
                "NUMBERS": body,
                "CHART": chart_for("curve_us", v1) if filename == "regime.html" else '<p class="muted">No chart. The track record is empty.</p>',
                "REASONING": '<div class="card"><p>See the readings and the counter-case above. No backtest is shown.</p></div>',
                "SCORE": scores_table(v1) if filename == "regime.html" else "<p>No CIO score is logged, because no CIO idea has been issued.</p>",
                "LINKS": '<ul class="small"><li><a href="../index.html">Cockpit</a></li><li><a href="regime.html">Regime</a></li><li><a href="track-record.html">Track record</a></li></ul>',
                "FOOTER": f"Reasoning page · {esc(heading)} · data generated {esc(generated_at)} · Views, not advice.",
            }
        )
        (REASONING / filename).write_text(html_out, encoding="utf-8")
    from render_allocation import allocation_page, reasoning_page
    snap_path = DATA / "allocation" / "snapshot.json"
    if snap_path.exists():
        (ROOT / "allocation.html").write_text(allocation_page(generated_at), encoding="utf-8")
        (REASONING / "allocation.html").write_text(reasoning_page(generated_at), encoding="utf-8")
    print(f"built index.html and {len(REASONING_PAGES) + 2} reasoning pages")


if __name__ == "__main__":
    main()
