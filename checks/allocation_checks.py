"""Allocation-page consistency checks."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))
import consistency_check as cc  # noqa: E402


def check_allocation(errors: list[str]) -> None:
    required = [
        ROOT / "allocation.html",
        ROOT / "reasoning" / "allocation.html",
        ROOT / "data" / "etf_universe.json",
        ROOT / "data" / "benchmark" / "weights_2026-12.json",
        ROOT / "data" / "portfolio" / "model_weights.json",
        ROOT / "data" / "portfolio" / "fx_forwards.json",
        ROOT / "data" / "portfolio" / "futures_overlay.json",
        ROOT / "data" / "portfolio" / "krd_shares.json",
        ROOT / "data" / "portfolio" / "rebalance_log.jsonl",
        ROOT / "data" / "allocation" / "snapshot.json",
    ]
    for path in required:
        if not path.exists():
            cc.fail(errors, f"missing allocation file {path.relative_to(ROOT)}")

    page = ROOT / "allocation.html"
    if page.exists():
        text = page.read_text(encoding="utf-8")
        if "Risk-control status" not in text:
            cc.fail(errors, "allocation.html missing risk-control status panel")
        if "GAC-0004" not in text:
            cc.fail(errors, "allocation.html must name GAC-0004")
        if "never scored" not in text:
            cc.fail(errors, "allocation.html must say GAC-0003 is never scored")
        if "never counted" not in text:
            cc.fail(errors, "allocation.html must say superseded calls never counted")
        if "GTB-0002" in text:
            cc.fail(errors, "allocation.html must not show the Treasury book")
        if "Live record starts 2027-01-04" not in text:
            cc.fail(errors, "allocation.html must say Live record starts 2027-01-04")
        if "Eligible ETF universe" not in text:
            cc.fail(errors, "allocation.html missing Eligible ETF universe")
        if "Active duration total" not in text:
            cc.fail(errors, "allocation.html missing active duration total")
        if "Active spread duration" not in text:
            cc.fail(errors, "allocation.html missing active spread duration")
        if "6.25" not in text or "pending a CTD DV01" not in text:
            cc.fail(errors, "allocation.html must state the TYH7 6.25 duration proxy")
        if "10y bucket" not in text:
            cc.fail(errors, "allocation.html must place TYH7 in the 10y bucket")
        if "DTS:" not in text:
            cc.fail(errors, "allocation.html must keep DTS visible")
        if "GTB-0003" in text:
            cc.fail(errors, "allocation.html must not show the Treasury book")
        if "Vanguard USD Treasury Bond UCITS ETF" not in text:
            cc.fail(errors, "allocation.html must use official fund names")
        if "ProShares Short High Yield" not in text or "iShares $ High Yield Corp Bond UCITS ETF" not in text:
            cc.fail(errors, "allocation.html must use the exact official high-yield ETF names")
        if "chart-positioning" not in text:
            cc.fail(errors, "allocation.html missing benchmark versus book chart")
        if "treasury/index.html" not in text or "Global Agg allocation" not in text:
            cc.fail(errors, "allocation.html missing the Global Treasury nav link")
        if "US 10-Year Treasury Note future (TYH7)" not in text:
            cc.fail(errors, "allocation.html must name the TYH7 future")
        if "1-month FX forward: long CHF vs USD" not in text:
            cc.fail(errors, "allocation.html must name the CHF forward")
        if "Illustrative backtest (not track record)" not in text:
            cc.fail(errors, "allocation.html missing illustrative backtest label")
        if "Views, not advice" not in text:
            cc.fail(errors, "allocation.html missing Views, not advice")
        pos = text.find(">Positioning<")
        perf = text.find(">Performance<")
        universe = text.find("Eligible ETF universe")
        if pos < 0 or perf < 0 or pos > perf:
            cc.fail(errors, "allocation.html must put Positioning before Performance")
        if universe < perf:
            cc.fail(errors, "allocation.html must put the ETF universe last")
        for tag_name in ("[Fundamental]", "[Technical]", "[Political]"):
            if tag_name not in text:
                cc.fail(errors, f"allocation.html missing argument tag {tag_name}")

    snap_path = ROOT / "data" / "allocation" / "snapshot.json"
    if snap_path.exists():
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        if snap.get("live", {}).get("started") or snap.get("live", {}).get("performance") is not None:
            cc.fail(errors, "live numbers must not appear before 2027-01-04")

    # Append-only rebalance log versus merge-base, same rule as the ideas log.
    log_path = ROOT / "data" / "portfolio" / "rebalance_log.jsonl"
    if log_path.exists():
        current = log_path.read_text(encoding="utf-8")
        baseline = ""
        import subprocess
        for ref in ("origin/main", "main"):
            try:
                base = subprocess.check_output(
                    ["git", "merge-base", "HEAD", ref], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
                ).strip()
                baseline = subprocess.check_output(
                    ["git", "show", f"{base}:data/portfolio/rebalance_log.jsonl"],
                    cwd=ROOT, text=True, stderr=subprocess.DEVNULL,
                )
                break
            except Exception:
                baseline = ""
        if not cc.ideas_append_only(baseline, current):
            cc.fail(errors, "rebalance_log.jsonl is append-only; an existing row was modified or removed")

    universe = ROOT / "data" / "etf_universe.json"
    if universe.exists():
        doc = json.loads(universe.read_text(encoding="utf-8"))
        tickers = [row["ticker"] for row in doc.get("funds", [])]
        expect = [
            "VDTA.L", "LQDA.L", "IMBS.L", "XGLE.DE", "IEAA.L", "CNYB.AS", "XJSE.DE",
            "IGLT.L", "XBB.TO", "VAF.AX", "IHYA.L", "IHYG.L", "COCB.L", "AT1.L",
            "JPEA.L", "SJB", "XTC5.DE",
        ]
        if tickers != expect:
            cc.fail(errors, "etf_universe.json ticker list does not match the eligible universe")
