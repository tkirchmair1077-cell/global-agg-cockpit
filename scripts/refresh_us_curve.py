#!/usr/bin/env python3
"""Recompute US curve slopes and percentiles from the committed yield history."""
from __future__ import annotations

import calendar
import csv
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "data" / "snapshot" / "ust_curve_history.csv"
OUT = ROOT / "data" / "us_curve_refresh.json"
AS_OF = date(2026, 12, 31)


def load_history() -> list[dict]:
    rows = []
    with HISTORY.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rec = {"date": date.fromisoformat(row["date"])}
            for key in ("y2", "y5", "y10", "y30"):
                rec[key] = float(row[key]) if row[key] else None
            rows.append(rec)
    return rows


def series_for(rows: list[dict], measure: str) -> list[tuple[date, float]]:
    out = []
    for row in rows:
        if measure == "2s10s" and row["y10"] is not None and row["y2"] is not None:
            out.append((row["date"], round((row["y10"] - row["y2"]) * 100, 1)))
        elif measure == "5s30s" and row["y30"] is not None and row["y5"] is not None:
            out.append((row["date"], round((row["y30"] - row["y5"]) * 100, 1)))
        elif measure == "10s30s" and row["y30"] is not None and row["y10"] is not None:
            out.append((row["date"], round((row["y30"] - row["y10"]) * 100, 1)))
        elif measure == "fly" and None not in (row["y5"], row["y2"], row["y10"]):
            out.append((row["date"], round((2 * row["y5"] - row["y2"] - row["y10"]) * 100, 1)))
    return out


def percentile(series: list[tuple[date, float]], latest: float, start_exclusive: date | None, end: date) -> tuple[float, int]:
    window = [v for d, v in series if (start_exclusive is None or d > start_exclusive) and d <= end]
    if not window:
        raise SystemExit("empty percentile window")
    rank = sum(1 for v in window if v <= latest)
    return round(100.0 * rank / len(window), 1), len(window)


def shift_years(d: date, years: int) -> date:
    return date(d.year - years, d.month, d.day)


def shift_months(d: date, months: int) -> date:
    """Same calendar day, clipped to the last day of the target month."""
    month_index = d.month - 1 - months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, last))


def last_business_day_on_or_before(target: date, available: list[date]) -> date:
    prior = sorted(d for d in available if d <= target)
    if not prior:
        raise SystemExit(f"no business day on or before {target.isoformat()}")
    return prior[-1]


def three_month_reference(as_of: date, available: list[date]) -> date:
    """Last business day on or before the same calendar day three months back."""
    return last_business_day_on_or_before(shift_months(as_of, 3), available)


def compute(as_of: date = AS_OF) -> dict:
    rows = load_history()
    measures = {}
    for measure in ("2s10s", "5s30s", "10s30s", "fly"):
        series = series_for(rows, measure)
        latest = next(v for d, v in series if d == as_of)
        p1, n1 = percentile(series, latest, shift_years(as_of, 1), as_of)
        p5, n5 = percentile(series, latest, shift_years(as_of, 5), as_of)
        pf, nf = percentile(series, latest, None, as_of)
        ref = three_month_reference(as_of, [d for d, _ in series])
        prior = [v for d, v in series if d == ref]
        change_3m = round(latest - prior[-1], 1) if prior else None
        measures[measure] = {
            "level_bp": latest,
            "level_tag": "d",
            "change_3m_bp": change_3m,
            "change_3m_bp_tag": "d",
            "change_3m_ref": ref.isoformat(),
            "change_3m_ref_tag": "d",
            "pct_1y": p1,
            "pct_1y_tag": "d",
            "pct_1y_n": n1,
            "pct_1y_n_tag": "d",
            "pct_5y": p5,
            "pct_5y_tag": "d",
            "pct_5y_n": n5,
            "pct_5y_n_tag": "d",
            "pct_full": pf,
            "pct_full_tag": "d",
            "pct_full_n": nf,
            "pct_full_n_tag": "d",
            "as_of": as_of.isoformat(),
            "method": "Slope in bp from Treasury par yields on and after 1990-01-02, and FRED DGS2/DGS5/DGS10/DGS30 before that. Percentile = 100 * count(window value <= latest) / n. 1y and 5y windows are date > as_of minus 1 or 5 calendar years and date <= as_of.",
            "tag": "d",
        }
    return {
        "as_of": as_of.isoformat(),
        "tag": "d",
        "source": "data/snapshot/ust_curve_history.csv",
        "measures": measures,
    }


def main() -> None:
    payload = compute()
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: {"level_bp": v["level_bp"], "pct_1y": v["pct_1y"]} for k, v in payload["measures"].items()}))


if __name__ == "__main__":
    main()
