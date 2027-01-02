#!/usr/bin/env python3
"""Wire audited P1 and P3 files into data/tiles.json.

P1 audited inputs stay byte-identical. The P3 curve tables are the public
subset of audited d49afb43/b83450a8, with UK rows removed. ACM is refreshed
from the committed acm_refresh.json record (NY Fed file fetched 1 Jan 2027).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TILES = ROOT / "data" / "tiles.json"
P1 = ROOT / "data" / "p1_term_premium"
P3 = ROOT / "data" / "p3_curve"

EXPECTED = {
    P1 / "tile.json": "cf43e5216ade906d2b4cf4ab67e7457d7a87fb5dcd484c81da5c4e872bddc23d",
    P1 / "writeup.md": "865ab87fbd5b2f8d7ab882dfb7809b608d3568a78f0e3c8314a99520a2cf511a",
    P1 / "term_premium_acm_kw_2y.png": "19ed07031b289e4f949f89c28aa7c88f839c99661d2c8ec7b7864f645f9aa31c",
    P1 / "term_premium_acm_kw_2y.svg": "1eacacfc4079a4d572d2817a88f971d679f87af08ef227bd18b0e2d6232bc033",
    P3 / "curve_table.csv": "3ec2b2845ad93f2cc87f158986664d023cdb05975266e4f81c98c9aec8e32fed",
    P3 / "curve_table.json": "1649a9009b5df9618357afe5aac4d6b6f5d64b44a090a9432fd36fc4929acb15",
}

PUBLIC_MARKETS = ("US", "EA", "JP", "CH")
MEASURES = ("2s10s", "5s30s", "10s30s", "fly_2s5s10s")
MARKET_SLUG = {"US": "us", "EA": "ea", "JP": "jp", "CH": "ch"}
MEASURE_SLUG = {"2s10s": "2s10s", "5s30s": "5s30s", "10s30s": "10s30s", "fly_2s5s10s": "fly"}
SOURCE_URL = {
    "US": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve",
    "EA": "https://data.ecb.europa.eu/data/datasets/YC",
    "JP": "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm",
    "CH": "https://data.snb.ch/",
}
CH_ATTR = "Source: SNB (data.snb.ch), non-commercial use"
OWNERS = {"US": "Fed Staff Desk", "EA": "ECB Staff Desk", "JP": "BoJ Staff Desk", "CH": "SNB Staff Desk"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tile(**kwargs) -> dict:
    base = {
        "coming_project": None,
        "missing_reason": None,
        "notes": None,
        "display": None,
    }
    base.update(kwargs)
    return base


def live(**kwargs) -> dict:
    kwargs.setdefault("status", "live")
    kwargs.setdefault("max_age_days", 7)
    return tile(**kwargs)


def missing(**kwargs) -> dict:
    kwargs.update(status="missing", value=None, as_of=None, confidence=kwargs.get("confidence", "U"))
    return tile(**kwargs)


def fmt_bp(value: float) -> str:
    return f"{value:.1f} bp"


def main() -> None:
    for path, expected in EXPECTED.items():
        got = sha256(path)
        if got != expected:
            raise SystemExit(f"{path.name} sha256 {got} != audited {expected}")

    payload = json.loads(TILES.read_text(encoding="utf-8"))
    tiles = payload["tiles"]
    audited = json.loads((P1 / "tile.json").read_text(encoding="utf-8"))["tiles"]
    refresh = json.loads((P1 / "acm_refresh.json").read_text(encoding="utf-8"))
    curve = json.loads((P3 / "curve_table.json").read_text(encoding="utf-8"))

    # Drop previously ingested detail tiles so a rerun stays exact.
    for tid in list(tiles):
        if tid.startswith(("p1_", "p3_")) and tid not in ("p1_term_premium", "p3_curve_percentiles"):
            del tiles[tid]

    acm_level = refresh["display"]
    acm_as_of = refresh["as_of"]
    acm_src = "Federal Reserve Bank of New York (ACM)"
    acm_url = refresh["source_url"]
    kw = audited["p1_kw_tp10_level"]
    kw_chg = audited["p1_kw_tp10_3m_change"]

    tiles["p1_acm_tp10_level"] = live(
        id="p1_acm_tp10_level",
        label="ACM 10Y term premium, level",
        value=round(refresh["acm_tp10"], 3),
        unit="percent",
        as_of=acm_as_of,
        source=acm_src,
        source_url=acm_url,
        confidence="V",
        owner="Fed Staff Desk",
        display=acm_level,
        notes=(
            f"Refreshed NY Fed ACMTP10 {refresh['acm_tp10']:.6f} on {acm_as_of}. "
            f"Audited package ended {refresh['audited_package']['as_of']} at {refresh['audited_package']['level_display']}."
        ),
    )
    tiles["p1_acm_tp10_3m_change"] = live(
        id="p1_acm_tp10_3m_change",
        label="ACM 10Y term premium, 3-month change",
        value=refresh["window_3m"]["change_bp"] / 100.0,
        unit="percentage_points",
        as_of=acm_as_of,
        source="Derived from Federal Reserve Bank of New York (ACM)",
        source_url=acm_url,
        confidence="d",
        owner="Fed Staff Desk",
        display=refresh["window_3m"]["display"],
        notes=(
            f"3M window {refresh['window_3m']['base_date']} to {acm_as_of}. "
            f"Full-precision change {refresh['window_3m']['change_pp']:.6f} percentage points."
        ),
    )
    tiles["p1_kw_tp10_level"] = live(
        id="p1_kw_tp10_level",
        label=kw["label"],
        value=kw["value"],
        unit=kw["unit"],
        as_of=kw["as_of"],
        source="Federal Reserve Board (Kim-Wright)",
        source_url=kw["source_url"],
        confidence="V",
        owner="Fed Staff Desk",
        display=kw["display"],
        notes=kw["notes"],
    )
    tiles["p1_kw_tp10_3m_change"] = live(
        id="p1_kw_tp10_3m_change",
        label=kw_chg["label"],
        value=kw_chg["value"],
        unit=kw_chg["unit"],
        as_of=kw_chg["as_of"],
        source="Derived from Federal Reserve Board (Kim-Wright)",
        source_url=kw_chg["source_url"],
        confidence="d",
        owner="Fed Staff Desk",
        display=kw_chg["display"],
        notes=(
            "3M window: 2026-09-24 to 2026-12-24 (latest Kim-Wright observation minus 3 calendar months). "
            "Change -12.9 bp. Base level 1.026% on 2026-09-24. "
            "Not the same window as the ACM 3-month change (to 2026-12-30)."
        ),
    )
    tiles["p1_exus_proxy"] = missing(
        id="p1_exus_proxy",
        label="Ex-US term premium proxy",
        unit=None,
        source="No spec defines an ex-US term premium proxy",
        source_url=None,
        owner="Fed Staff Desk",
        max_age_days=7,
        missing_reason="Ex-US proxy is n/a. No spec defines the markets or the method.",
        notes="Shown as n/a (U). Not imputed.",
        display=None,
    )
    tiles["p1_term_premium"] = live(
        id="p1_term_premium",
        label="US ACM and Kim-Wright 10Y term premium",
        value=round(refresh["acm_tp10"], 3),
        unit="percent",
        as_of=acm_as_of,
        source=acm_src,
        source_url=acm_url,
        confidence="V",
        owner="Fed Staff Desk",
        display=acm_level,
        notes="ACM and Kim-Wright are shown separately and never averaged. Ex-US proxy is n/a (U).",
    )

    for market in PUBLIC_MARKETS:
        block = curve["markets"][market]
        slug = MARKET_SLUG[market]
        source = {
            "US": "U.S. Treasury par yield curve",
            "EA": "ECB AAA yield curve",
            "JP": "Japan MoF JGB yields",
            "CH": CH_ATTR,
        }[market]
        for measure in MEASURES:
            row = block["measures"][measure]
            mslug = MEASURE_SLUG[measure]
            as_of = row["as_of"]
            level_id = f"p3_{slug}_{mslug}_bp"
            tiles[level_id] = live(
                id=level_id,
                label=f"{market} {measure} slope" if measure != "fly_2s5s10s" else f"{market} 2s5s10s fly",
                value=row["level_bp"],
                unit="bp",
                as_of=as_of,
                source=source,
                source_url=SOURCE_URL[market],
                confidence="d",
                owner=OWNERS[market],
                display=fmt_bp(row["level_bp"]),
                notes=block["curve_object"],
            )
            for window, key in (("1y", "pct1y"), ("5y", "pct5y"), ("full", "pctfull")):
                pct = row["percentiles"][window]
                tid = f"p3_{slug}_{mslug}_{key}"
                tiles[tid] = live(
                    id=tid,
                    label=f"{market} {measure} {window} percentile",
                    value=pct["percentile"],
                    unit="percentile",
                    as_of=as_of,
                    source=source,
                    source_url=SOURCE_URL[market],
                    confidence="d",
                    owner=OWNERS[market],
                    display=f"{pct['percentile']:.1f}",
                    notes=f"n={pct['n_obs']}; window {pct['window_start']} to {pct['window_end']}.",
                )

    tiles["p3_uk_curve"] = missing(
        id="p3_uk_curve",
        label="UK curve percentiles",
        unit=None,
        source="UK curve inputs are third-party and internal",
        source_url=None,
        owner="Rates Strategist",
        max_age_days=7,
        missing_reason="UK curve percentiles are n/a on the public site because the inputs are third-party and internal.",
        notes="Not published.",
    )
    us_2s10s = curve["markets"]["US"]["measures"]["2s10s"]
    tiles["p3_curve_percentiles"] = live(
        id="p3_curve_percentiles",
        label="Curve slope and fly percentiles, public markets",
        value=us_2s10s["level_bp"],
        unit="bp",
        as_of=us_2s10s["as_of"],
        source="US Treasury, ECB, Japan MoF and SNB public curves",
        source_url=SOURCE_URL["US"],
        confidence="d",
        owner="Rates Strategist",
        display="US 2s10s 23.0 bp",
        notes="Public markets: US, EA, JP, CH. UK is n/a.",
    )

    payload["generated_at"] = "2027-01-01T06:20:00+00:00"
    payload["notes"] = (
        "Public sources only. Missing values are null. P1 term premium and P3 curve percentiles are live. "
        "UK P3 curve is n/a. Composite scores are not computed."
    )
    TILES.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wired P1 and P3 into {TILES} ({len(tiles)} tiles)")


if __name__ == "__main__":
    main()
