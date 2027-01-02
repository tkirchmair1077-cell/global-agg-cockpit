#!/usr/bin/env python3
"""Shadow benchmark and GAC-0001 model-portfolio engine.

Honesty: V sourced, (d) derived, U unavailable. Missing prices are never filled.
Live TWR starts at the 2027-01-04 close. Earlier history is illustrative only.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LIVE_START = date(2027, 1, 4)
ILLUSTRATIVE_START = date(2022, 1, 5)
ILLUSTRATIVE_END = date(2026, 12, 30)
FROZEN_SHA256 = "b39508bd08cee7e0f7f7483ab8d5c0e801421695a4a4bd6716b8abdf6c268afa"
TE_CAP = 0.0100
TE_TARGET = 0.0080
TE_AMBER = 0.0090
ACTIVE_HALVE_BP = -50
ACTIVE_FLAT_BP = -80
ACTIVE_FLOOR_BP = -100
EWMA_HALFLIFE = 60
ANN = 252.0

# Dist share classes use Yahoo adjclose. Acc share classes use the close.
DIST_TICKERS = {"IMBS.L", "IGLT.L", "XBB.TO", "VAF.AX", "CNYB.AS", "SJB"}
FX_FOR_CCY = {
    "USD": None,
    "EUR": ("EURUSD=X", "mul"),
    "GBP": ("GBPUSD=X", "mul"),
    "CAD": ("CAD=X", "div"),
    "AUD": ("AUDUSD=X", "mul"),
}
ACTIVE_SLEEVE = {
    "US_TREAS": "VDTA.L",
    "US_CORP": "LQDA.L",
    "EUR_GOVT": "XGLE.DE",
    "EUR_CORP": "IEAA.L",
    "JPY_GOVT": "XJSE.DE",
    "SHORT_USHY": "SJB",
    "SHORT_XO": "XTC5.DE",
}
SLEEVE_GROUPS = {
    "Duration and cross-market": ["VDTA.L", "XGLE.DE", "XJSE.DE", "ZN=F"],
    "Credit investment-grade underweight": ["LQDA.L", "IEAA.L"],
    "Credit shorts lower-rated and crossover": ["SJB", "XTC5.DE"],
    "FX forwards": ["CHFUSD", "JPYUSD"],
}


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_weight_files() -> list[dict]:
    files = sorted((DATA / "benchmark").glob("weights_*.json"))
    out = []
    for path in files:
        doc = load_json(path)
        doc["_path"] = str(path.relative_to(ROOT))
        doc["_sha256"] = sha256_file(path)
        out.append(doc)
    if not out:
        raise FileNotFoundError("no data/benchmark/weights_YYYY-MM.json")
    return out


def weights_for(day: date, files: list[dict]) -> dict:
    chosen = None
    for doc in files:
        effective = date.fromisoformat(doc["effective_from"])
        if effective <= day:
            chosen = doc
    if chosen is None:
        chosen = files[0]
    return chosen


def target_vector(doc: dict) -> tuple[list[str], np.ndarray]:
    tickers = [row["ticker"] for row in doc["sleeves"]]
    weights = np.array([float(row["weight"]) for row in doc["sleeves"]], dtype=float)
    return tickers, weights


def read_prices(path: Path) -> dict[str, dict[date, dict]]:
    series: dict[str, dict[date, dict]] = {}
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            day = date.fromisoformat(row["date"])
            series.setdefault(row["ticker"], {})[day] = row
    return series


def price_on(series: dict, ticker: str, day: date) -> float | None:
    row = series.get(ticker, {}).get(day)
    if not row:
        return None
    use_adj = ticker in DIST_TICKERS
    raw = row["adjclose"] if use_adj else row["close"]
    if raw in ("", None):
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if not math.isfinite(value) or value == 0:
        return None
    return value


def usd_price(series: dict, ticker: str, ccy: str, day: date) -> float | None:
    px = price_on(series, ticker, day)
    if px is None:
        return None
    spec = FX_FOR_CCY.get(ccy)
    if spec is None:
        return px
    fx_ticker, op = spec
    fx = price_on(series, fx_ticker, day)
    if fx is None:
        # FX may print on a nearby session; do not fill. Require the same calendar date.
        return None
    return px * fx if op == "mul" else px / fx


def common_days(series: dict, tickers: list[str], start: date, end: date) -> list[date]:
    sets = []
    for ticker in tickers:
        sets.append({d for d in series.get(ticker, {}) if start <= d <= end})
    if not sets:
        return []
    days = set.intersection(*sets)
    return sorted(days)


def chain_twr(returns: list[float]) -> float:
    nav = 1.0
    for r in returns:
        nav *= 1.0 + r
    return nav - 1.0


def link_periods(period_returns: list[float]) -> float:
    """Geometric chain-link of already computed sub-period returns."""
    return chain_twr(period_returns)


def ewma_cov(returns: np.ndarray, halflife: int = EWMA_HALFLIFE) -> np.ndarray:
    lam = 2.0 ** (-1.0 / halflife)
    t_len = returns.shape[0]
    weights = np.array([lam ** (t_len - 1 - t) for t in range(t_len)], dtype=float)
    weights /= weights.sum()
    mu = np.average(returns, axis=0, weights=weights)
    centered = returns - mu
    return (centered.T * weights) @ centered


def tracking_error(weights: np.ndarray, cov_daily: np.ndarray) -> float:
    var = float(weights @ cov_daily @ weights)
    return math.sqrt(max(var, 0.0) * ANN)


def euler_contributions(weights: np.ndarray, cov_daily: np.ndarray) -> tuple[float, np.ndarray]:
    te = tracking_error(weights, cov_daily)
    if te <= 0:
        return te, np.zeros_like(weights)
    # Annualised covariance contribution.
    cov_ann = cov_daily * ANN
    mrc = (cov_ann @ weights) / te
    return te, weights * mrc


def month_end_flags(days: list[date]) -> list[bool]:
    flags = []
    for i, day in enumerate(days):
        nxt = days[i + 1] if i + 1 < len(days) else None
        flags.append(nxt is None or (nxt.month != day.month or nxt.year != day.year))
    return flags


def business_day_before(day: date, n: int) -> date:
    """Return the date n weekdays before day. Exchange holidays are not applied."""
    cursor = day
    left = n
    while left:
        cursor = date.fromordinal(cursor.toordinal() - 1)
        if cursor.weekday() < 5:
            left -= 1
    return cursor


def futures_roll_dates(first_notice_dates: list[date]) -> set[date]:
    """Quarterly roll dates: the fifth business day before each first-notice date."""
    return {business_day_before(day, 5) for day in first_notice_dates}


def drift_path(days: list[date], returns: np.ndarray, target: np.ndarray) -> tuple[list[float], list[np.ndarray]]:
    """Daily portfolio returns with drift and month-end reset to target."""
    w = target.copy()
    port = []
    weights_used = []
    ends = month_end_flags(days)
    for i, _day in enumerate(days):
        weights_used.append(w.copy())
        r = returns[i]
        pr = float(np.dot(w, r))
        port.append(pr)
        grown = w * (1.0 + r)
        total = grown.sum()
        w = grown / total if total else target.copy()
        if ends[i]:
            w = target.copy()
    return port, weights_used


def active_weights(model: dict, bench_doc: dict) -> dict[str, float]:
    bench = {row["ticker"]: float(row["weight"]) for row in bench_doc["sleeves"]}
    active = {ticker: 0.0 for ticker in bench}
    for row in model["funded_tilts"]:
        active[row["ticker"]] = float(row["active_pct_nav"]) / 100.0
    for row in model["overlays"]:
        active[row["id"]] = float(row["notional_pct_nav"]) / 100.0
    return active


def funded_model_weights(model: dict, bench_doc: dict) -> dict[str, float]:
    weights = {row["ticker"]: float(row["weight"]) for row in bench_doc["sleeves"]}
    for row in model["funded_tilts"]:
        weights[row["ticker"]] = weights.get(row["ticker"], 0.0) + float(row["active_pct_nav"]) / 100.0
    return weights


def ladder_flag(ytd_active_bp: float, drawdown_bp: float) -> str:
    """Map calendar-year active return and drawdown from the active peak to a ladder flag."""
    worst = min(float(ytd_active_bp), float(drawdown_bp))
    if worst <= ACTIVE_FLOOR_BP:
        return "BREACH"
    if worst <= ACTIVE_FLAT_BP:
        return "FLAT"
    if worst <= ACTIVE_HALVE_BP:
        return "WARNING"
    return "OK"


def active_path_stats(model_returns: list[float], bench_returns: list[float]) -> dict:
    """Calendar-year cumulative active return and drawdown from the active peak, in bp."""
    if not model_returns or len(model_returns) != len(bench_returns):
        return {"status": "n/a", "tag": "U"}
    active_nav = 1.0
    peak = 1.0
    max_dd = 0.0
    for mr, br in zip(model_returns, bench_returns):
        active_nav *= (1.0 + mr) / (1.0 + br)
        peak = max(peak, active_nav)
        dd = active_nav / peak - 1.0
        max_dd = min(max_dd, dd)
    ytd = active_nav - 1.0
    ytd_bp = ytd * 10000.0
    dd_bp = max_dd * 10000.0
    return {
        "ytd_active_bp": ytd_bp,
        "drawdown_bp": dd_bp,
        "flag": ladder_flag(ytd_bp, dd_bp),
        "tag": "d",
    }


def period_slice(days: list[date], start: date, end: date) -> list[int]:
    return [i for i, day in enumerate(days) if start <= day <= end]


def perf_block(model_r: list[float], bench_r: list[float]) -> dict:
    if not model_r:
        return {"status": "n/a", "tag": "U"}
    tm = chain_twr(model_r)
    tb = chain_twr(bench_r)
    arith = tm - tb
    geom = (1.0 + tm) / (1.0 + tb) - 1.0 if tb != -1 else None
    return {
        "model_twr": tm,
        "benchmark_twr": tb,
        "active_arith": arith,
        "active_geom": geom,
        "tag": "d",
        "method": "geometric chain-link of daily USD total returns",
    }
