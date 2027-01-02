"""v1 regime, scores, hedges and track-record rendering."""
from __future__ import annotations

import csv
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def tag(label: str) -> str:
    return f'<span class="conf conf-{esc(label)}">{esc(label)}</span>'


def score_text(node: dict) -> str:
    if node.get("score") is None:
        return f'<span class="na">U</span>{tag("U")}'
    score = node["score"]
    shown = f"{score:+d}" if isinstance(score, int) else str(score)
    return f'<span class="sc">{esc(shown)}</span>{tag(node.get("tag") or "d")}'


def load_v1() -> dict:
    ideas = []
    log_path = DATA / "ideas_log.jsonl"
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                ideas.append(json.loads(line))
    return {
        "regime": load_json(DATA / "regime.json"),
        "scores": load_json(DATA / "scores.json"),
        "hedges": load_json(DATA / "hedges.json"),
        "desk": load_json(DATA / "desk_ideas.json"),
        "ideas": ideas,
    }


def regime_banner(v1: dict, prefix: str = "") -> str:
    r = v1["regime"]
    off = r["triggers"]["risk_off"]
    on = r["triggers"]["risk_on"]
    return f"""
<section id="regime" class="banner" data-field="regime_call">
<div class="kicker">Regime call · as of {esc(r["as_of"])}</div>
<div class="banner-call">{esc(r["call"])} {tag(r["call_tag"])}</div>
<div class="banner-tilt">Tilt: {esc(r["tilt"])}</div>
<p class="small">Risk-off: {esc(off["rule"])}. Status: <strong>{esc(off["overall"])}</strong> {tag(off["overall_tag"])}. Conditions-index leg: {esc(off["fci_below"]["status"])} (d). Volatility leg: {esc(off["move_above"]["status"])}. Widening leg: {esc(off["hy_widen"]["status"])}. High-yield threshold leg: {esc(off["hy_above"]["status"])} (d).</p>
<p class="small">Risk-on: {esc(on["rule"])}. Status: <strong>{esc(on["overall"])}</strong> {tag(on["overall_tag"])}. Conditions-index leg: {esc(on["fci_above"]["status"])} (d). Volatility leg: {esc(on["move_below"]["status"])}. High-yield threshold leg: {esc(on["hy_below"]["status"])} (d).</p>
<p class="small">Else NEUTRAL. Fear-greed is context only (contrarian), not a trigger. The conditions index is shown as the regime label only. The high-yield spread is shown as above or below the rule thresholds; the level is not published. <a href="{prefix + 'reasoning/regime.html' if prefix == '' else 'regime.html'}">Why? Regime</a></p>
</section>
"""


def scores_table(v1: dict) -> str:
    s = v1["scores"]["neutral"]
    rows = []

    def add(field, name, node, detail):
        rows.append(
            "<tr>"
            f"<td>{esc(field)}</td><td>{esc(name)}</td>"
            f'<td class="num">{score_text(node)}</td>'
            f"<td>{esc(detail)}</td>"
            "</tr>"
        )

    for mkt in ("US", "EUR", "JP", "CH", "UK"):
        node = s["duration"][mkt]
        add("Duration", mkt, node, node.get("stance") or node.get("reason") or "")
    for key, label in (
        ("US_2s10s", "US 2s10s"),
        ("EUR_2s10s", "EUR 2s10s"),
        ("JP_5s30s", "JP 5s30s"),
        ("CH", "CH"),
    ):
        node = s["curve"][key]
        add("Curve", label, node, node.get("stance") or "")
    for key, label in (
        ("govt_over_corp", "Govt over corp"),
        ("IG", "USD IG"),
        ("HY", "USD HY"),
        ("IG_over_HY", "IG over HY"),
        ("EUR_IG", "EUR IG"),
        ("EUR_HY", "EUR HY"),
        ("CDX", "CDX"),
        ("iTraxx", "iTraxx"),
    ):
        node = s["credit"][key]
        add("Credit", label, node, node.get("stance") or node.get("reason") or "")
    fx = s["fx"]["vs_chf"]
    add("FX", "vs CHF", fx, fx.get("stance") or "")
    return (
        '<div class="scroll"><table>'
        "<thead><tr><th>Field</th><th>Market</th><th class=\"num\">Score</th><th>Stance / note</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def hedges_table(v1: dict) -> str:
    rows = []
    for regime, items in v1["hedges"]["regimes"].items():
        for item in items:
            rows.append(
                "<tr>"
                f"<td>{esc(regime)}</td>"
                f"<td>{esc(item['field'])}</td>"
                f"<td>{esc(item['instrument'])}</td>"
                f"<td>{esc(item['purpose'])}</td>"
                f"<td>{esc(item['sizing_logic'])}</td>"
                f"<td>{esc(item['cost'])} {tag(item['cost_tag'])}</td>"
                f"<td>{esc(item['invalidation'])}</td>"
                "</tr>"
            )
    return (
        '<div class="scroll"><table>'
        "<thead><tr><th>Regime</th><th>Field</th><th>Instrument</th><th>Purpose</th>"
        "<th>Sizing logic</th><th>Cost</th><th>Invalidation</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def track_record_block(v1: dict, prefix: str = "") -> str:
    if v1["ideas"]:
        body = "<p>CIO ideas are logged.</p>"
    else:
        body = "<p>No CIO ideas issued yet.</p>"
    desk_rows = []
    for idea in v1["desk"]["ideas"]:
        if idea["id"] == "desk-ust-2s10s-steepener":
            detail = (
                f"{idea['instrument']}: {idea['status']}; first target {idea['first_target']} "
                f"({idea['first_target_tag']}); trailing stop {idea['trailing_stop']} "
                f"(desk's mark, unverified (U)); "
                f"+{idea['pnl_price_bp']} bp price / +{idea['pnl_with_carry_bp']} bp with carry "
                f"(desk's mark, unverified (U))."
            )
        else:
            detail = (
                f"{idea['instrument']}: {idea['status']}; {idea['level_bp']} bp on {idea['level_as_of']} "
                f"({idea['level_tag']}, {idea['level_source']})."
            )
        desk_rows.append(f"<li>{esc(detail)}</li>")
    return f"""
<div class="card" data-field="trade_ideas">
{body}
<p class="why"><a href="{prefix}reasoning/track-record.html">Why? Track record</a> · <a href="{prefix}reasoning/trade_ideas.html">Why? Trade ideas</a></p>
</div>
<h3>Desk ideas referenced</h3>
<p class="small muted">These are Rates Strategist desk ideas, not the CIO track record. Cited 2026-12-31.</p>
<ul class="small">{''.join(desk_rows)}</ul>
"""


def counter_case_box(v1: dict) -> str:
    cc = v1["regime"]["counter_case"]
    points = "".join(f"<li>{esc(p)}</li>" for p in cc["text"])
    rebut = "".join(f"<li>{esc(p)}</li>" for p in cc["rebuttal"])
    return f"""
<section id="countercase">
<h2>Counter-case</h2>
<div class="card">
<p><strong>{esc(cc["status"])}</strong></p>
<ol class="small">{points}</ol>
<p><strong>Rebuttal and revisions</strong></p>
<ol class="small">{rebut}</ol>
</div>
</section>
"""


def score_cell(node: dict) -> str:
    return f'<td class="num">{score_text(node)}</td>'


def line_chart(points: list[tuple[str, float]], title: str, source: str) -> str:
    if len(points) < 2:
        return '<p class="muted">Chart n/a: history was not available.</p>'
    vals = [v for _, v in points]
    lo, hi = min(vals), max(vals)
    pad = max(0.05, (hi - lo) * 0.15)
    lo, hi = lo - pad, hi + pad
    w, h = 720, 280
    left, right, top, bot = 46, 704, 20, 240

    def xy(i, v):
        x = left + (right - left) * (i / (len(points) - 1))
        y = bot - (bot - top) * ((v - lo) / (hi - lo) if hi != lo else 0.5)
        return x, y

    poly = " ".join(f"{xy(i, v)[0]:.1f},{xy(i, v)[1]:.1f}" for i, (_, v) in enumerate(points))
    last_d, last_v = points[-1]
    lx, ly = xy(len(points) - 1, last_v)
    ticks = []
    for frac in (0, 0.5, 1):
        v = lo + (hi - lo) * frac
        y = bot - (bot - top) * frac
        ticks.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#e3e7ec"/>')
        ticks.append(f'<text x="40" y="{y + 4:.1f}" font-size="12" text-anchor="end" fill="#5b6673">{v:.2f}</text>')
    return f'''<div class="chartbox">
<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{esc(title)}" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif">
{''.join(ticks)}
<polyline fill="none" stroke="#1f3a5f" stroke-width="2.2" points="{poly}"/>
<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="#1f3a5f"/>
<text x="{lx - 8:.1f}" y="{ly - 10:.1f}" font-size="12" text-anchor="end" fill="#1f3a5f">{esc(last_d)}: {last_v:.2f}</text>
<text x="46" y="268" font-size="12" fill="#5b6673">{esc(source)}</text>
</svg>
</div>
<p class="small muted">{esc(title)}. Drawn from existing repo data. No score is inferred from the chart alone.</p>'''


def treasury_10y_points() -> list[tuple[str, float]]:
    path = DATA / "snapshot" / "treasury_par_2026.csv"
    rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    pts = []
    for row in reversed(rows):
        pts.append((row["Date"], float(row["10 Yr"])))
    return pts[-90:]


def treasury_2s10s_points() -> list[tuple[str, float]]:
    path = DATA / "snapshot" / "treasury_par_2026.csv"
    rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    pts = []
    for row in reversed(rows):
        pts.append((row["Date"], round((float(row["10 Yr"]) - float(row["2 Yr"])) * 100, 1)))
    return pts[-90:]


def ecb_10y_points() -> list[tuple[str, float]]:
    path = DATA / "snapshot" / "ea_10y.csv"
    rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    pts = [(r["TIME_PERIOD"], float(r["OBS_VALUE"])) for r in rows if r.get("OBS_VALUE")]
    return pts[-90:]


def jgb_10y_points() -> list[tuple[str, float]]:
    path = DATA / "snapshot" / "mof_jgb.csv"
    lines = path.read_text(encoding="cp932", errors="replace").splitlines()
    pts = []
    for line in lines:
        parts = line.split(",")
        if len(parts) < 11 or parts[0] in ("Date", "") or parts[0].startswith("Interest"):
            continue
        try:
            pts.append((parts[0].replace("/", "-"), float(parts[10])))
        except ValueError:
            continue
    return pts[-90:]


def chf_10y_points() -> list[tuple[str, float]]:
    path = DATA / "snapshot" / "snb_confederation.csv"
    pts = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if "J10M0" not in line:
            continue
        parts = [p.strip('"') for p in line.split(";")]
        if len(parts) >= 6:
            try:
                pts.append((parts[0], float(parts[5])))
            except ValueError:
                continue
    return pts[-90:]


def fx_z_chart(v1: dict) -> str:
    rows = v1["scores"]["neutral"]["fx"]["vs_chf"]["valuation_z_vs_chf"]
    w, h = 720, 280
    left, right, top, bot = 46, 704, 20, 230
    n = len(rows)
    gap = (right - left) / n
    zero_y = bot - (bot - top) * ((0 - (-2.6)) / (0.6 - (-2.6)))
    bars = []
    for i, row in enumerate(rows):
        z = row["z"]
        x = left + i * gap + 8
        y = bot - (bot - top) * ((z - (-2.6)) / (0.6 - (-2.6)))
        top_y, height = (y, zero_y - y) if z >= 0 else (zero_y, y - zero_y)
        bars.append(f'<rect x="{x:.1f}" y="{top_y:.1f}" width="{gap - 14:.1f}" height="{max(height, 1):.1f}" fill="#1f3a5f"/>')
        bars.append(f'<text x="{x + (gap - 14) / 2:.1f}" y="252" font-size="11" text-anchor="middle" fill="#5b6673">{esc(row["ccy"])}</text>')
    return f'''<div class="chartbox">
<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="P2 composite valuation z versus CHF" xmlns="http://www.w3.org/2000/svg">
<line x1="{left}" y1="{zero_y:.1f}" x2="{right}" y2="{zero_y:.1f}" stroke="#8a96a3"/>
{''.join(bars)}
<text x="46" y="272" font-size="12" fill="#5b6673">Source: committed P2 FX valuation table. Positive = rich vs CHF. Tag d.</text>
</svg>
</div>
<p class="small muted">Composite z versus CHF from existing P2 data (d). Neutral-regime FX score is 0 (d): no directional pair.</p>'''


WRITEUPS = {
    "duration_us": "US duration is scored -1 (d) until the January FOMC. The Fed Staff Desk puts a January +25 bp hike at about 68% (d, 2027-01-02), and the refreshed Treasury 10Y par yield is 5.21% on 2026-12-31 (V). ACM 10Y term premium is 0.712% on 2026-12-30 (V), with a 3-month change of -17.3 bp (d). The short is invalidated if the UST 10Y close is back below 4.85% (d, chosen rule level); that invalidation is not met. This is a discretionary mark, not a fitted model.",
    "duration_ea": "Euro-area duration is scored +1 (d). The ECB Staff Desk February call is about 80% hold (d). The AAA 10Y spot rate in the committed snapshot is 3.34% on 2026-12-29 (V). The long is modest and is the offset to the US short, not a claim that euro yields cannot rise. No licensed spread is used.",
    "duration_uk": "UK duration is U. The latest committed UK 10Y is 5.00% on 2026-12-17 (V, Bank of England) and is stale. UK curve inputs are third-party and internal, so no UK duration score is published. The missing score is left unavailable rather than filled from another market.",
    "duration_jp": "Japan duration is scored -1 (d). The committed JGB 10Y is 2.77% on 2026-12-25 (V, MoF; tile value 2.765 displayed as 2.77%). Policy-normalisation risk keeps the score short. The JGB 2s5s10s fly cited by the desk is watch-only and is not a duration score.",
    "duration_ch": "Swiss duration is scored 0 (d). The committed 10Y Confederation spot rate is 0.64% on 2026-12-29 (V, SNB). The neutral regime does not take a Swiss duration view. Source: SNB (data.snb.ch), non-commercial use.",
    "curve_us": "US 2s10s is scored 0 (d), revised from +1. The refreshed slope is 23.0 bp with a 1y percentile of 9.6 on 2026-12-31 (d). US 5s30s is 55.0 bp, 10s30s is 38.0 bp, and the 2s5s10s fly is -11.0 bp on the same date (d). The steepener stays off until Fed pricing stops rising, because a hiking Fed tends to bear-flatten.",
    "curve_ea": "EUR 2s10s is scored +1 (d), a steepener. The committed slope is 31.2 bp with a 1y percentile of 11.3 on 2026-12-29 (d). The ECB Staff Desk hold probability is about 80% (d), so the steepener is kept even after the US curve score was cut to 0. Curve objects differ across markets, so the level is not compared one-for-one with the US slope.",
    "curve_uk": "UK curve score is U. P3 percentiles stay n/a because the inputs are third-party and internal. The public 5s10s reading, where shown, is the earlier BoE slope and is stale. No UK steepener or flattener is scored.",
    "curve_jp": "Japan 5s30s is scored 0 (d). The committed 5s30s slope is 186.8 bp on 2026-12-25 (d). The desk's JGB 2s5s10s fly at -32.9 bp on 2026-12-25 is watch-only and is not a CIO score. No directional Japan curve position is taken in the neutral regime.",
    "curve_ch": "Swiss curve is scored 0 (d). The committed 2s10s slope is 28.0 bp on 2026-12-29 (d). The neutral regime takes no Swiss curve view. Source: SNB (data.snb.ch), non-commercial use.",
    "fx_usd": "The neutral-regime FX score versus CHF is 0 (d): no directional pair. USD composite z versus CHF is +0.31 (d, P2, REER 2026-11). Valuation is context, not a hedge, while the call is NEUTRAL. Risk-off FX, if triggered, is long CHF/USD and long JPY/USD, with option premium U.",
    "fx_eur": "The neutral-regime FX score versus CHF is 0 (d). EUR composite z versus CHF is -2.02 (d, P2), which is cheap on that scale, but cheapness alone does not open a pair while the regime score is 0. Risk-on and risk-off menus are listed on the hedges table and are not active.",
    "fx_gbp": "The neutral-regime FX score versus CHF is 0 (d). GBP composite z versus CHF is -0.37 (d, P2), near fair on that scale. No GBP pair is scored in the neutral regime.",
    "fx_jpy": "The neutral-regime FX score versus CHF is 0 (d). JPY composite z versus CHF is -2.33 (d, P2), the cheapest on that scale. The risk-off menu uses long JPY/USD, not a CHF cross, and that menu is not active while the call is NEUTRAL.",
    "credit_usd_ig": "USD higher-rated credit is scored 0 (d). Government over corporate is +1 (d), expressed in the front end, not as long duration. The licensed level is not shown. CDX higher-rated is U.",
    "credit_usd_hy": "USD lower-rated credit is scored -2 (d), revised from -1 (d), an underweight of credit beta in size. That market is above the risk-on threshold and below the risk-off threshold (d, status only). The licensed level is not published. Higher-rated over lower-rated is +1 (d).",
    "credit_eur_ig": "EUR higher-rated credit is U. No public EUR higher-rated level is committed, and the licensed level is excluded. No substitute level is invented. The government-over-corporate score is a USD expression and is not copied onto EUR higher-rated credit.",
    "credit_eur_hy": "EUR lower-rated credit is U. No public EUR lower-rated series is committed, and the licensed level is excluded. iTraxx is U. The USD lower-rated score of -2 (d) is not copied onto EUR lower-rated credit without a public series.",
}


def writeup_html(page_id: str) -> str:
    text = WRITEUPS.get(page_id)
    if not text:
        return '<div class="card"><p>No v1 write-up for this page.</p></div>'
    return f'<div class="card"><p>{esc(text)}</p></div>'


def chart_for(page_id: str, v1: dict) -> str:
    if page_id == "duration_us":
        return line_chart(treasury_10y_points(), "US 10Y Treasury par yield", "Source: committed Treasury par yield CSV, refreshed through 2026-12-31. Tag V.")
    if page_id == "duration_ea":
        return line_chart(ecb_10y_points(), "Euro area AAA 10Y spot rate", "Source: committed ECB AAA 10Y snapshot. Tag V.")
    if page_id == "duration_jp":
        return line_chart(jgb_10y_points(), "Japan 10Y JGB yield", "Source: committed MoF JGB snapshot. Tag V.")
    if page_id == "duration_ch":
        return line_chart(chf_10y_points(), "Swiss 10Y Confederation spot rate", "Source: committed SNB snapshot. Tag V.")
    if page_id == "duration_uk":
        return '<p class="muted">Chart n/a: a fresh UK history is not used because the committed UK inputs are stale and the P3 curve is internal.</p>'
    if page_id == "curve_us":
        return line_chart(treasury_2s10s_points(), "US 2s10s, bp", "Source: derived from the committed Treasury par yield CSV. Tag d.")
    if page_id.startswith("curve_"):
        return '<p class="muted">Curve chart uses the committed percentile table on the curve pages; a separate history file is not committed for this market beyond the snapshot yields.</p>'
    if page_id.startswith("fx_"):
        return fx_z_chart(v1)
    if page_id.startswith("credit_"):
        return '<p class="muted">Chart n/a: licensed credit-level history is not stored in this public repo.</p>'
    return '<p class="muted">No chart on this page.</p>'


def regime_page_body(v1: dict) -> str:
    r = v1["regime"]
    rows = []
    for item in r["readings"]:
        if "display" in item:
            val = item["display"]
        elif "value" in item:
            val = item["value"]
        elif "value_bp" in item:
            val = f"{item['value_bp']} bp; 1y pct {item['pct_1y']}"
        elif "level_pct" in item:
            val = f"{item['level_pct']}% {item['level_tag']}; 3m {item['change_3m_bp']} bp {item['change_tag']}"
        elif "value_pct" in item:
            val = item.get("display") or f"{item['value_pct']}%"
        else:
            val = "U"
        tag_bits = item.get("tag") or item.get("value_tag") or item.get("level_tag") or "d"
        shown = esc(val) if "level_pct" not in item else f"{esc(item['level_pct'])}% {tag(item['level_tag'])}; 3m {esc(item['change_3m_bp'])} bp {tag(item['change_tag'])}"
        rows.append(
            "<tr>"
            f"<td>{esc(item['label'])}</td>"
            f"<td>{shown if 'level_pct' in item else esc(val) + ' ' + tag(tag_bits)}</td>"
            f"<td>{esc(item.get('as_of') or '')}</td>"
            f"<td>{esc(item.get('source') or '')}</td>"
            "</tr>"
        )
    note = r["data_note"]["text"]
    return f"""
{regime_banner(v1, prefix="../")}
<div class="note">{esc(note)}</div>
<div class="scroll"><table>
<thead><tr><th>Reading</th><th>Value</th><th>As of</th><th>Source</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
{counter_case_box(v1)}
<div class="card"><p>The call is NEUTRAL with a tilt of bear-rates / credit-beta risk. Risk-off is not triggered because the conditions-index regime label is Tight, which is not the Stressed band. Risk-on is not triggered because Tight is not above the risk-on conditions threshold and the lower-rated market is not below its risk-on threshold (d). Fear-greed at 34.8 Fear (V, 2026-12-31 close) is context only. The sixth counter-case point is accepted as the reason the call stays NEUTRAL rather than risk-off. Licensed scores and spread levels are not published.</p></div>
"""


def track_record_page_body(v1: dict) -> str:
    return track_record_block(v1, prefix="../") + '<div class="card"><p>The CIO ideas log is append-only. It starts empty because no CIO idea has been issued. Desk ideas above are referenced and are not scored as CIO hits or stops. Entry, target, stop and P&amp;L for a CIO idea will be written only when an idea is issued; none are invented here.</p></div>'
