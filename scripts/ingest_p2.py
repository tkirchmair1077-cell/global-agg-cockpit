#!/usr/bin/env python3
"""Wire audited P2 FX valuation files into data/tiles.json.

The four files in data/p2_fx_valuation/ are copied unchanged from the audited
package. This script reads table.json and writes contract tiles. It does not
edit the audited files.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P2 = ROOT / "data" / "p2_fx_valuation"
TILES = ROOT / "data" / "tiles.json"

EXPECTED = {
    "table.json": "af52a13c3cfc6ae516471346d9c24ad44d6b41d10d09b6cabf347b00e33f0c46",
    "table.csv": "545a49afa649dd4ae1f66d57cc5ecde421951b5c5ddbb7fbabfce9a6c4081619",
    "writeup.md": "dd3e699a701b997e52eafad4f379b92832ac9fa80fc77d0c78f03a0d4a1bb60c",
}

# Published write-up figures, positive = rich. JSON keeps the 4-decimal values.
WRITEUP_COMPOSITE = {
    "USD": ("+0.31", "+0.00"),
    "EUR": ("-2.02", "-1.41"),
    "JPY": ("-2.33", "-2.43"),
    "GBP": ("-0.37", "-0.70"),
    "CHF": ("+0.00", "-0.33"),
    "AUD": ("-0.71", "-0.91"),
    "NZD": ("-1.91", "-2.09"),
    "CAD": ("-1.79", "-2.44"),
    "NOK": ("-1.06", "-1.35"),
    "SEK": ("-1.94", "-1.98"),
}

SOURCE_URL = {
    "bis": "https://data.bis.org/topics/EER",
    "oecd": "https://www.oecd.org/en/data/datasets/purchasing-power-parities.html",
    "ecb": "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html",
    "composite": "https://data.bis.org/topics/EER",
}

PPP_CAVEAT = (
    "PPP z rests on n=5 annual observations (2020-2024), so it is indicative only. "
    "The current point uses 2024 PPP against the 30 Dec 2026 spot, while the history "
    "uses same-year PPP against the annual-average spot."
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def month_end(ym: str) -> str:
    year, month = ym.split("-")
    if month == "12":
        return f"{year}-12-31"
    nxt = int(month) + 1
    # November -> 30 November is enough for the contract date; use calendar month-end.
    import datetime as dt
    first_next = dt.date(int(year), nxt, 1)
    return (first_next - dt.timedelta(days=1)).isoformat()


def tile(**kwargs) -> dict:
    base = {
        "coming_project": None,
        "missing_reason": None,
        "notes": None,
        "display": None,
    }
    base.update(kwargs)
    return base


def live(id_, label, value, unit, as_of, source, source_url, confidence, display, notes, max_age):
    return tile(
        id=id_,
        label=label,
        value=value,
        unit=unit,
        as_of=as_of,
        source=source,
        source_url=source_url,
        confidence=confidence,
        owner="FX Strategist",
        max_age_days=max_age,
        status="live",
        display=display,
        notes=notes,
    )


def missing(id_, label, unit, source, source_url, reason, notes):
    return tile(
        id=id_,
        label=label,
        value=None,
        unit=unit,
        as_of=None,
        source=source,
        source_url=source_url,
        confidence="U",
        owner="FX Strategist",
        max_age_days=45,
        status="missing",
        missing_reason=reason,
        notes=notes,
    )


def signed(value: float, digits: int = 2) -> str:
    return f"{value:+.{digits}f}"


def main() -> None:
    for name, expected in EXPECTED.items():
        got = sha256(P2 / name)
        if got != expected:
            raise SystemExit(f"{name} sha256 {got} != audited {expected}")

    table = json.loads((P2 / "table.json").read_text(encoding="utf-8"))
    doc = json.loads(TILES.read_text(encoding="utf-8"))
    tiles = doc["tiles"]

    for row in table["currencies"]:
        ccy = row["currency"]
        low = ccy.lower()

        reer = row["reer_z"]
        tiles[f"fxval_{low}_reer_z"] = live(
            f"fxval_{low}_reer_z",
            f"{ccy} BIS REER z-score",
            reer["value"],
            "z",
            month_end(reer["as_of"]),
            reer["source"],
            SOURCE_URL["bis"],
            reer["label"],
            signed(reer["value"]),
            f"REER month {reer['as_of']}. Window {reer['window']}. Positive = rich.",
            45,
        )

        for base, key in (("CHF", "reer_rel_z_vs_chf"), ("USD", "reer_rel_z_vs_usd")):
            item = row[key]
            tiles[f"fxval_{low}_reer_rel_{base.lower()}"] = live(
                f"fxval_{low}_reer_rel_{base.lower()}",
                f"{ccy} relative REER z vs {base}",
                item["value"],
                "z",
                month_end(item["as_of"]),
                item["source"],
                SOURCE_URL["bis"],
                item["label"],
                signed(item["value"]),
                f"REER month {item['as_of']}. Difference of multilateral REER z-scores, not a bilateral real rate. Positive = rich.",
                45,
            )

        for base, key in (("USD", "ppp_misalignment_pct_vs_usd"), ("CHF", "ppp_misalignment_pct_vs_chf")):
            item = row[key]
            tiles[f"fxval_{low}_ppp_mis_{base.lower()}"] = live(
                f"fxval_{low}_ppp_mis_{base.lower()}",
                f"{ccy} PPP misalignment vs {base}",
                item["value"],
                "percent",
                item["as_of"],
                item["source"],
                SOURCE_URL["oecd"],
                item["label"],
                f"{item['value']:+.1f}%",
                f"OECD PPP 2024 vs ECB spot {item['as_of']}. Positive = rich.",
                400,
            )

        for base, key in (("USD", "ppp_z_vs_usd"), ("CHF", "ppp_z_vs_chf")):
            item = row[key]
            tid = f"fxval_{low}_ppp_z_{base.lower()}"
            if item["value"] is None:
                tiles[tid] = missing(
                    tid,
                    f"{ccy} PPP z vs {base}",
                    "z",
                    item["source"],
                    SOURCE_URL["oecd"],
                    item.get("reason") or "PPP z unavailable",
                    PPP_CAVEAT,
                )
            else:
                tiles[tid] = live(
                    tid,
                    f"{ccy} PPP z vs {base}",
                    item["value"],
                    "z",
                    item["as_of"],
                    item["source"],
                    SOURCE_URL["oecd"],
                    item["label"],
                    signed(item["value"]),
                    PPP_CAVEAT,
                    400,
                )

        chf_disp, usd_disp = WRITEUP_COMPOSITE[ccy]
        for base, key, disp in (
            ("CHF", "composite_vs_chf", chf_disp),
            ("USD", "composite_vs_usd", usd_disp),
        ):
            item = row[key]
            tiles[f"fxval_{low}_composite_{base.lower()}"] = live(
                f"fxval_{low}_composite_{base.lower()}",
                f"{ccy} composite valuation z vs {base}",
                item["value"],
                "z",
                "2026-11-30",
                item["source"],
                SOURCE_URL["composite"],
                item["label"],
                disp,
                (
                    f"as_of inputs: {item['as_of']}. Equal-weight average of available "
                    f"relative REER z and PPP z. Positive = rich. {PPP_CAVEAT}"
                ),
                45,
            )

    tiles["p2_fx_valuation"] = live(
        "p2_fx_valuation",
        "FX valuation: BIS REER and OECD PPP",
        10,
        "currencies",
        "2026-11-30",
        "BIS WS_EER REER through November 2026; OECD PPP 2024; ECB spot 30 Dec 2026",
        SOURCE_URL["bis"],
        "d",
        "G10 composite z",
        (
            "Composite z vs CHF and vs USD for 10 G10 currencies. Positive = rich. "
            + PPP_CAVEAT
        ),
        45,
    )

    TILES.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(f"wired P2 valuation tiles for {len(table['currencies'])} currencies")


if __name__ == "__main__":
    main()
