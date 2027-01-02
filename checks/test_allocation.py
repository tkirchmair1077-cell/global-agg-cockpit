#!/usr/bin/env python3
"""Allocation engine and honesty tests."""
from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ENG = load("allocation_engine", ROOT / "scripts" / "allocation_engine.py")
CHK = load("consistency_check", ROOT / "checks" / "consistency_check.py")


def assert_true(cond, msg):
    if not cond:
        raise SystemExit(msg)


def test_twr_link():
    # Two sub-periods: +10% then -5% links to 4.5%, not the arithmetic sum.
    linked = ENG.link_periods([0.10, -0.05])
    assert_true(abs(linked - 0.045) < 1e-12, f"TWR link {linked}")
    assert_true(abs(ENG.chain_twr([0.10, -0.05]) - 0.045) < 1e-12, "chain TWR")


def test_te_vs_numpy():
    rng = np.random.default_rng(7)
    rets = rng.normal(0, 0.01, size=(300, 4))
    w = np.array([0.02, -0.03, 0.01, 0.04])
    cov = np.cov(rets.T, ddof=1)
    got = ENG.tracking_error(w, cov)
    ref = float(np.sqrt(w @ cov @ w) * np.sqrt(252.0))
    assert_true(abs(got - ref) < 1e-12, f"TE {got} != numpy {ref}")


def test_weights():
    bench = json.loads((ROOT / "data" / "benchmark" / "weights_2026-12.json").read_text())
    total = sum(row["weight"] for row in bench["sleeves"])
    assert_true(abs(total - 1.0) < 1e-9, f"benchmark weights sum {total}")
    model = json.loads((ROOT / "data" / "portfolio" / "model_weights.json").read_text())
    tilt = sum(row["active_pct_nav"] for row in model["funded_tilts"])
    assert_true(abs(tilt) < 1e-9, f"funded tilts net {tilt}")
    assert_true(model["id"] == "GAC-0004", "active model must be GAC-0004")
    assert_true(model["te_cap_pct"] == 1.0 and model["te_target_pct"] == 0.8, "TE mandate")
    assert_true(model["overlays"][0]["contracts"] == -76, "TYH7 contract count")
    assert_true(model["scale_vs_gac_0003"] == 0.7978, "GAC-0004 scale")
    digest = ENG.sha256_file(ROOT / "data" / "benchmark" / "weights_2026-12.json")
    assert_true(digest == ENG.FROZEN_SHA256, "frozen hash changed")


def test_append_only():
    previous = '{"event_type":"A"}\n'
    edited = '{"event_type":"B"}\n'
    appended = previous + '{"event_type":"C"}\n'
    assert_true(CHK.ideas_append_only(previous, appended), "append should pass")
    assert_true(not CHK.ideas_append_only(previous, edited), "edit should fail")


def test_no_live_numbers():
    snap = json.loads((ROOT / "data" / "allocation" / "snapshot.json").read_text())
    assert_true(snap["live"]["started"] is False, "live record must not start before 2027-01-04")
    assert_true(snap["live"]["performance"] is None, "live performance must be absent")
    page = (ROOT / "allocation.html").read_text(encoding="utf-8")
    assert_true("Live record starts 2027-01-04" in page, "page must say live record starts 2027-01-04")
    assert_true("Illustrative backtest (not track record)" in page, "backtest must be labelled")


def test_leak_shapes():
    samples = [
        "<p><span>HY</span><span> 3.1%</span></p>",
        "<section>HY <span>3.1</span>%</section>",
        "<details><summary>HY</summary><p>3.1%</p></details>",
        "<div><div>HY</div><div>3.1%</div></div>",
        '{"segment": "HY", "level": "3.1%"}',
        "USD HY OAS 2.95%",
        "<svg><text>HY 3.1%</text></svg>",
    ]
    for sample in samples:
        assert_true(CHK.leak_hits(sample), f"leak shape not caught: {sample}")
    assert_true(CHK.vendor_hits("Deutsche Bank research") == ["Deutsche Bank"], "Deutsche Bank")
    assert_true("DB" in CHK.vendor_hits("DB note"), "standalone DB")
    assert_true("ISM" in CHK.vendor_hits("ISM print"), "ISM")
    assert_true(CHK.vendor_hits("Bloomberg Global Aggregate") == [], "index name allowed")
    assert_true(CHK.leak_hits("Active spread duration: -0.47 years (d)") == [], "spread duration in years is allowed")
    assert_true(CHK.leak_hits("HY spread 295bp"), "licensed spread level stays blocked")
    assert_true(CHK.leak_hits("ProShares Short High Yield duration -3.18 years (d)") == [], "official ETF name is allowlisted")
    assert_true(CHK.leak_hits("High Yield duration -3.18 years"), "paraphrase High Yield stays blocked")
    assert_true("Bloomberg" in CHK.vendor_hits("Bloomberg terminal"), "bare Bloomberg blocked")
    assert_true("NFCI" in CHK.vendor_hits("NFCI print"), "NFCI blocked")
    assert_true("ANFCI" in CHK.vendor_hits("ANFCI print"), "ANFCI blocked")


def test_duration_methods():
    render = load("render_allocation", ROOT / "scripts" / "render_allocation.py")
    model = json.loads((ROOT / "data" / "portfolio" / "model_weights.json").read_text())
    bench = json.loads((ROOT / "data" / "benchmark" / "weights_2026-12.json").read_text())
    stats = render.book_duration_stats(model, bench)
    assert_true(abs(stats["tyh7_contrib"] - (-0.475)) < 1e-12, f"TYH7 contribution {stats['tyh7_contrib']}")
    xtc = next(line for line in stats["lines"] if line["ticker"] == "XTC5.DE")
    assert_true(xtc["dur"] == 0.0 and xtc["spread"] == -4.20, "XTC5 duration split")
    page = (ROOT / "allocation.html").read_text(encoding="utf-8")
    assert_true("Active duration total" in page and "Active spread duration" in page, "duration totals on page")
    assert_true("DTS:" in page, "DTS stays on the page")
    assert_true("GTB-0002" not in page and "GTB-0003" not in page, "treasury book stays off this page")
    assert_true("ProShares Short High Yield" in page, "official SJB name")
    assert_true("iShares $ High Yield Corp Bond UCITS ETF" in page, "official IHYA name")
    assert_true("chart-positioning" in page, "benchmark versus book chart")
    assert_true("Global Agg allocation" in page and "treasury/index.html" in page, "book nav")
    index = (ROOT / "index.html").read_text(encoding="utf-8")
    assert_true("Global Agg allocation" in index and "treasury/index.html" in index, "cockpit nav")


def test_drift_and_roll_timing():
    days = [date(2027, 1, 4), date(2027, 1, 5), date(2027, 1, 6)]
    returns = np.array([[0.10, 0.00], [0.10, 0.00], [0.00, 0.00]])
    target = np.array([0.5, 0.5])
    drifted, used = ENG.drift_path(days, returns, target)
    static = [float(np.dot(target, row)) for row in returns]
    assert_true(abs(drifted[0] - static[0]) < 1e-12, "first day matches target weights")
    assert_true(abs(drifted[1] - static[1]) > 1e-4, f"drift must diverge from static weights: {drifted} vs {static}")
    assert_true(used[1][0] > target[0], "winner weight drifts up before the month-end reset")
    assert_true(ENG.business_day_before(date(2027, 2, 26), 5) == date(2027, 2, 19), "TYH7 roll date")
    rolls = ENG.futures_roll_dates([date(2027, 2, 26), date(2027, 5, 28)])
    assert_true(date(2027, 2, 19) in rolls, "quarterly roll date")
    assert_true(date(2027, 1, 29) not in rolls, "month-end is not a futures roll date")


def test_ladder_flags():
    assert_true(ENG.ladder_flag(-10, -10) == "OK", "inside band")
    assert_true(ENG.ladder_flag(-50, -10) == "WARNING", "halve at -50 bp")
    assert_true(ENG.ladder_flag(-20, -80) == "FLAT", "flat at -80 bp drawdown")
    assert_true(ENG.ladder_flag(-100, -40) == "BREACH", "breach at -100 bp")
    stats = ENG.active_path_stats([0.0, -0.006], [0.0, 0.0])
    assert_true(stats["flag"] == "WARNING", f"synthetic warning {stats}")
    stats = ENG.active_path_stats([-0.011], [0.0])
    assert_true(stats["flag"] == "BREACH", f"synthetic breach {stats}")
    # Live figures must ignore a pre-2027 return. The helper itself has no dates;
    # the daily job refuses to start the live record before 2027-01-04.
    snap = json.loads((ROOT / "data" / "allocation" / "snapshot.json").read_text())
    assert_true(snap["live"]["started"] is False, "no live start before first close")


def main():
    test_twr_link()
    test_te_vs_numpy()
    test_weights()
    test_append_only()
    test_no_live_numbers()
    test_leak_shapes()
    test_duration_methods()
    test_drift_and_roll_timing()
    test_ladder_flags()
    print("ALLOCATION TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
