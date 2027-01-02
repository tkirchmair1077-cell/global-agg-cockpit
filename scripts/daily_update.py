#!/usr/bin/env python3
"""Fetch public closes, mark the shadow book, and rebuild allocation pages.

Does not change model weights or the rebalance log. Missing prints stay missing.
"""
from __future__ import annotations

import csv
import json
import math
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from allocation_engine import (  # noqa: E402
    ACTIVE_SLEEVE,
    ANN,
    DATA,
    DIST_TICKERS,
    FROZEN_SHA256,
    FX_FOR_CCY,
    ILLUSTRATIVE_END,
    ILLUSTRATIVE_START,
    LIVE_START,
    ROOT,
    SLEEVE_GROUPS,
    TE_AMBER,
    TE_CAP,
    active_path_stats,
    active_weights,
    chain_twr,
    common_days,
    drift_path,
    euler_contributions,
    ewma_cov,
    funded_model_weights,
    load_json,
    load_weight_files,
    perf_block,
    price_on,
    read_prices,
    sha256_file,
    tracking_error,
    usd_price,
    weights_for,
)

UA = "global-agg-cockpit/1.0 (public research)"
ALLOC = DATA / "allocation"
PRICE_PATH = ALLOC / "prices.csv"
RATE_PATH = ALLOC / "rates.csv"
SNAP_PATH = ALLOC / "snapshot.json"
CHART_PATH = ALLOC / "charts.json"

YAHOO = [
    "VDTA.L", "LQDA.L", "IMBS.L", "XGLE.DE", "IEAA.L", "CNYB.AS", "XJSE.DE",
    "IGLT.L", "XBB.TO", "VAF.AX", "SJB", "XTC5.DE", "ZN=F",
    "EURUSD=X", "GBPUSD=X", "CAD=X", "AUDUSD=X", "CHF=X", "JPY=X",
]
TICKER_CCY = {
    "VDTA.L": "USD", "LQDA.L": "USD", "IMBS.L": "USD", "XGLE.DE": "EUR",
    "IEAA.L": "EUR", "CNYB.AS": "USD", "XJSE.DE": "EUR", "IGLT.L": "GBP",
    "XBB.TO": "CAD", "VAF.AX": "AUD", "SJB": "USD", "XTC5.DE": "EUR",
    "ZN=F": "USD",
}


def fetch(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    ctx = ssl.create_default_context()
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last


def yahoo_rows(ticker: str) -> list[dict]:
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + urllib.parse.quote(ticker)
        + "?period1=1609459200&period2=1893456000&interval=1d&events=div"
    )
    payload = json.loads(fetch(url).decode())
    result = payload["chart"]["result"][0]
    meta = result["meta"]
    tz_name = meta.get("exchangeTimezoneName") or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    stamps = result.get("timestamp") or []
    quote = result["indicators"]["quote"][0]
    adj = (result["indicators"].get("adjclose") or [{}])[0].get("adjclose")
    rows = []
    fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for i, ts in enumerate(stamps):
        close = quote["close"][i] if quote.get("close") else None
        adj_v = adj[i] if adj else None
        if close is None and adj_v is None:
            continue
        day = datetime.fromtimestamp(ts, tz).date()
        rows.append({
            "date": day.isoformat(),
            "ticker": ticker,
            "close": "" if close is None else f"{float(close):.8f}",
            "adjclose": "" if adj_v is None else f"{float(adj_v):.8f}",
            "currency": meta.get("currency") or "",
            "source": "Yahoo Finance v8 chart",
            "fetched_at": fetched,
        })
    return rows


def fetch_rates() -> list[dict]:
    rows = []
    fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sofr = json.loads(fetch(
        "https://markets.newyorkfed.org/api/rates/secured/sofr/search.json?startDate=2021-12-01&endDate=2027-12-31"
    ).decode())
    for item in sofr.get("refRates", []):
        if item.get("percentRate") is None:
            continue
        rows.append({
            "date": item["effectiveDate"],
            "series": "SOFR",
            "value": str(item["percentRate"]),
            "source": "Federal Reserve Bank of New York SOFR",
            "fetched_at": fetched,
        })
    saron_txt = fetch(
        "https://data.snb.ch/api/cube/snbgwdzid/data/csv/en?dimSel=D0(SARON)&fromDate=2021-12-01&toDate=2027-12-31"
    ).decode("utf-8-sig")
    for line in saron_txt.splitlines():
        parts = [p.strip().strip('"') for p in line.split(";")]
        if len(parts) >= 3 and parts[1] == "SARON" and parts[2]:
            rows.append({
                "date": parts[0],
                "series": "SARON",
                "value": parts[2],
                "source": "SNB data portal cube snbgwdzid",
                "fetched_at": fetched,
            })
    tona_txt = fetch(
        "https://www.stat-search.boj.or.jp/api/v1/getDataCode?code=STRDCLUCON&db=FM01&format=csv&lang=en&startDate=202112"
    ).decode()
    for line in tona_txt.splitlines():
        if not line.startswith("STRDCLUCON"):
            continue
        # CSV with quoted name; last fields are date and value.
        cols = next(csv.reader([line]))
        if len(cols) < 2:
            continue
        raw_day, raw_val = cols[-2], cols[-1]
        if raw_val in ("", "null", "NA"):
            continue
        day = f"{raw_day[0:4]}-{raw_day[4:6]}-{raw_day[6:8]}"
        rows.append({
            "date": day,
            "series": "TONA",
            "value": raw_val,
            "source": "Bank of Japan STRDCLUCON",
            "fetched_at": fetched,
        })
    return rows


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def rate_map(path: Path) -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = {}
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out.setdefault(row["series"], {})[date.fromisoformat(row["date"])] = float(row["value"])
    return out


def last_rate(series: dict[date, float], day: date) -> float | None:
    prior = [d for d in series if d <= day]
    if not prior:
        return None
    return series[max(prior)]


def build_usd_panel(series, tickers_ccy, days):
    panel = {t: [] for t in tickers_ccy}
    kept = []
    for day in days:
        vals = {}
        ok = True
        for ticker, ccy in tickers_ccy.items():
            px = usd_price(series, ticker, ccy, day)
            if px is None:
                ok = False
                break
            vals[ticker] = px
        if not ok:
            continue
        kept.append(day)
        for ticker, px in vals.items():
            panel[ticker].append(px)
    return kept, panel


def returns_from_panel(panel):
    out = {}
    for ticker, prices in panel.items():
        arr = np.array(prices, dtype=float)
        out[ticker] = arr[1:] / arr[:-1] - 1.0
    return out


def fx_spot_return(series, pair_ticker, days):
    """USD return of being long the foreign currency versus USD."""
    rets = []
    kept = []
    prev = None
    prev_day = None
    for day in days:
        px = price_on(series, pair_ticker, day)
        if px is None:
            prev = None
            continue
        # CHF=X and JPY=X are foreign currency per USD. Long CHF return = previous/current - 1.
        if prev is not None and prev_day is not None:
            rets.append(prev / px - 1.0)
            kept.append(day)
        prev = px
        prev_day = day
    return kept, rets


def _drift_weights(weights: dict[str, float], rets: dict[str, float]) -> dict[str, float]:
    grown = {ticker: weights[ticker] * (1.0 + rets[ticker]) for ticker in weights}
    total = sum(grown.values())
    if not total:
        return dict(weights)
    return {ticker: value / total for ticker, value in grown.items()}


def live_net_returns(series, rates, model, bench_doc, live_days):
    """Net-of-fee daily returns. Weights drift daily and reset at the month-end close."""
    from allocation_engine import futures_roll_dates

    bench_tickers = [row["ticker"] for row in bench_doc["sleeves"]]
    ccy = {row["ticker"]: row["ccy"] for row in bench_doc["sleeves"]}
    bench_target = {row["ticker"]: float(row["weight"]) for row in bench_doc["sleeves"]}
    funded_target = funded_model_weights(model, bench_doc)
    bench_w = dict(bench_target)
    funded_w = dict(funded_target)
    model_r = []
    bench_r = []
    nav = float(model["nav_usd"])
    first_notice = date.fromisoformat(model["overlays"][0]["first_notice"])
    roll_days = futures_roll_dates([first_notice, date(2027, 5, 28)])
    established = False
    for i in range(1, len(live_days)):
        day = live_days[i]
        prev = live_days[i - 1]
        etf_rets = {}
        ok = True
        for ticker in list(bench_target) + ["SJB", "XTC5.DE"]:
            ccy_t = ccy.get(ticker) or ("USD" if ticker == "SJB" else "EUR")
            p0 = usd_price(series, ticker, ccy_t, prev)
            p1 = usd_price(series, ticker, ccy_t, day)
            if p0 is None or p1 is None:
                ok = False
                break
            etf_rets[ticker] = p1 / p0 - 1.0
        if not ok:
            continue
        z0 = price_on(series, "ZN=F", prev)
        z1 = price_on(series, "ZN=F", day)
        if z0 is None or z1 is None:
            continue
        b = sum(bench_w[ticker] * etf_rets[ticker] for ticker in bench_tickers)
        m = sum(funded_w.get(ticker, 0.0) * etf_rets[ticker] for ticker in funded_w)
        fut = z1 / z0 - 1.0
        m += (float(model["overlays"][0]["notional_pct_nav"]) / 100.0) * fut
        carry_ok = True
        for pair, rate_name, notional in (
            ("CHF=X", "SARON", float(model["overlays"][1]["notional_pct_nav"]) / 100.0),
            ("JPY=X", "TONA", float(model["overlays"][2]["notional_pct_nav"]) / 100.0),
        ):
            c0 = price_on(series, pair, prev)
            c1 = price_on(series, pair, day)
            sofr = last_rate(rates.get("SOFR", {}), prev)
            local = last_rate(rates.get(rate_name, {}), prev)
            if None in (c0, c1, sofr, local):
                carry_ok = False
                break
            spot = c0 / c1 - 1.0
            carry = (local - sofr) / 100.0 * (day - prev).days / 360.0
            m += notional * (spot + carry)
        if not carry_ok:
            continue
        bench_w = _drift_weights(bench_w, etf_rets)
        funded_w = _drift_weights(funded_w, etf_rets)
        month_end = i == len(live_days) - 1 or live_days[i + 1].month != day.month or live_days[i + 1].year != day.year
        if not established:
            turnover = sum(abs(funded_target.get(ticker, 0.0)) for ticker in funded_target)
            m -= turnover * 0.0005
            contracts = abs(int(model["overlays"][0]["contracts"]))
            half_tick = 7.8125  # half of the USD 15.625 TY tick (d)
            m -= contracts * (2.50 + half_tick) / nav
            fx_notional = abs(float(model["overlays"][1]["notional_usd"])) + abs(float(model["overlays"][2]["notional_usd"]))
            m -= fx_notional * 0.0001 / nav
            established = True
        elif month_end:
            turnover = sum(abs(funded_target.get(ticker, 0.0) - funded_w.get(ticker, 0.0)) for ticker in set(funded_target) | set(funded_w))
            m -= turnover * 0.0005
            fx_notional = abs(float(model["overlays"][1]["notional_usd"])) + abs(float(model["overlays"][2]["notional_usd"]))
            m -= fx_notional * 0.0001 / nav
            bench_w = dict(bench_target)
            funded_w = dict(funded_target)
        if day in roll_days:
            # Roll closes TYH7 and opens the next quarterly contract. Two sides.
            contracts = abs(int(model["overlays"][0]["contracts"]))
            half_tick = 7.8125
            m -= 2.0 * contracts * (2.50 + half_tick) / nav
        model_r.append(m)
        bench_r.append(b)
    return model_r, bench_r


def compute(as_of: date | None = None) -> dict:
    files = load_weight_files()
    frozen = DATA / "benchmark" / "weights_2026-12.json"
    if sha256_file(frozen) != FROZEN_SHA256:
        raise SystemExit("frozen benchmark sha256 mismatch")
    model = load_json(DATA / "portfolio" / "model_weights.json")
    series = read_prices(PRICE_PATH)
    rates = rate_map(RATE_PATH)
    bench_doc = weights_for(date(2026, 12, 31), files)
    bench_tickers = [row["ticker"] for row in bench_doc["sleeves"]]
    ccy = {row["ticker"]: row["ccy"] for row in bench_doc["sleeves"]}

    need = bench_tickers + ["SJB", "XTC5.DE", "ZN=F", "EURUSD=X", "GBPUSD=X", "CAD=X", "AUDUSD=X", "CHF=X", "JPY=X"]
    # Illustrative calendar: dates where every required print exists. No fill.
    raw_days = common_days(series, need, date(2022, 1, 4), ILLUSTRATIVE_END)
    kept, panel = build_usd_panel(series, {**ccy, "SJB": "USD", "XTC5.DE": "EUR", "ZN=F": "USD"}, raw_days)
    if len(kept) < 3:
        raise SystemExit("not enough aligned public closes")
    rets = returns_from_panel(panel)
    ret_days = kept[1:]

    # FX spot returns aligned to ret_days.
    chf = []
    jpy = []
    for i, day in enumerate(ret_days):
        prev = kept[i]
        c0 = price_on(series, "CHF=X", prev)
        c1 = price_on(series, "CHF=X", day)
        j0 = price_on(series, "JPY=X", prev)
        j1 = price_on(series, "JPY=X", day)
        chf.append(None if None in (c0, c1) else c0 / c1 - 1.0)
        jpy.append(None if None in (j0, j1) else j0 / j1 - 1.0)

    target = np.array([float(row["weight"]) for row in bench_doc["sleeves"]])
    bench_mat = np.column_stack([rets[t] for t in bench_tickers])
    # Illustrative window starts 2022-01-05.
    idx = [i for i, d in enumerate(ret_days) if ILLUSTRATIVE_START <= d <= ILLUSTRATIVE_END]
    ill_days = [ret_days[i] for i in idx]
    bench_r, _ = drift_path(ill_days, bench_mat[idx], target)

    funded = funded_model_weights(model, bench_doc)
    funded_tickers = list(funded)
    funded_w = np.array([funded[t] for t in funded_tickers])
    funded_mat = np.column_stack([rets[t] for t in funded_tickers])
    funded_r, _ = drift_path(ill_days, funded_mat[idx], funded_w)

    model_r = []
    fx_u_days = 0
    for j, i in enumerate(idx):
        day = ret_days[i]
        prev = kept[i]
        fut = float(rets["ZN=F"][i])
        if abs(fut) > 0.015:
            fut = 0.0  # roll jump excluded (d)
        overlay = (float(model["overlays"][0]["notional_pct_nav"]) / 100.0) * fut
        carry_ok = True
        for spot, rate_name, notional in (
            (chf[i], "SARON", float(model["overlays"][1]["notional_pct_nav"]) / 100.0),
            (jpy[i], "TONA", float(model["overlays"][2]["notional_pct_nav"]) / 100.0),
        ):
            sofr = last_rate(rates.get("SOFR", {}), prev)
            local = last_rate(rates.get(rate_name, {}), prev)
            if spot is None or sofr is None or local is None:
                carry_ok = False
                break
            days_gap = (day - prev).days
            carry = (local - sofr) / 100.0 * days_gap / 360.0
            overlay += notional * (spot + carry)
        if not carry_ok:
            fx_u_days += 1
            model_r.append(None)
        else:
            model_r.append(funded_r[j] + overlay)

    # Drop U days from illustrative chart rather than filling.
    chart_days, chart_b, chart_m = [], [], []
    nav_b = nav_m = 100.0
    for day, br, mr in zip(ill_days, bench_r, model_r):
        if mr is None:
            continue
        nav_b *= 1.0 + br
        nav_m *= 1.0 + mr
        chart_days.append(day.isoformat())
        chart_b.append(round(nav_b, 4))
        chart_m.append(round(nav_m, 4))

    # Ex-ante TE from history through the last illustrative close. No live look-ahead.
    factor_names = bench_tickers + ["SJB", "XTC5.DE", "ZN=F", "CHFUSD", "JPYUSD"]
    factor_rets = []
    for i in idx:
        row = [float(rets[t][i]) for t in bench_tickers + ["SJB", "XTC5.DE", "ZN=F"]]
        if chf[i] is None or jpy[i] is None:
            continue
        row.extend([chf[i], jpy[i]])
        factor_rets.append(row)
    R = np.array(factor_rets, dtype=float)
    active = active_weights(model, bench_doc)
    w = np.array([active.get(name, 0.0) for name in factor_names])
    cov_e = ewma_cov(R, 60)
    te_e = tracking_error(w, cov_e)
    cov_1y = np.cov(R[-252:].T, ddof=1)
    te_1y = tracking_error(w, cov_1y)
    te_chk, rc = euler_contributions(w, cov_e)
    pos_rc = []
    for name, weight, contrib in zip(factor_names, w, rc):
        if abs(weight) < 1e-12:
            continue
        pos_rc.append({
            "id": name,
            "active_pct_nav": round(float(weight) * 100, 4),
            "active_pct_nav_tag": "d",
            "rc_pct": round(float(contrib / te_chk) * 100, 2) if te_chk else None,
            "rc_pct_tag": "d",
        })
    sleeve_rc = []
    for sleeve, members in SLEEVE_GROUPS.items():
        total = 0.0
        for name, contrib in zip(factor_names, rc):
            if name in members:
                total += float(contrib)
        sleeve_rc.append({
            "sleeve": sleeve,
            "rc_pct": round(total / te_chk * 100, 2) if te_chk else None,
            "rc_pct_tag": "d",
        })

    price_dates = list(series.get("VDTA.L", {}))
    latest_price = max(price_dates) if price_dates else None
    live_started = latest_price is not None and latest_price >= LIVE_START
    if as_of is not None:
        live_started = live_started and as_of >= LIVE_START
    # Today in this build is before the live start, unless a later as_of is supplied.
    snapshot = {
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "built_at_tag": "V",
        "live_start": LIVE_START.isoformat(),
        "live_start_tag": "V",
        "live_status": "Live record starts 2027-01-04",
        "live_status_tag": "V",
        "live": {
            "started": False,
            "message": "Live record starts 2027-01-04",
            "message_tag": "V",
            "performance": None,
        },
        "risk": {
            "ex_ante_te_ewma60_pct": round(te_e * 100, 3),
            "ex_ante_te_ewma60_pct_tag": "d",
            "ex_ante_te_1y_pct": round(te_1y * 100, 3),
            "ex_ante_te_1y_pct_tag": "d",
            "te_cap_pct": 1.0,
            "te_cap_pct_tag": "d",
            "te_target_pct": 0.8,
            "te_target_pct_tag": "d",
            "te_amber_pct": 0.9,
            "te_amber_pct_tag": "d",
            "amber": te_e > TE_AMBER,
            "breach": te_e > TE_CAP,
            "method": "EWMA half-life 60 trading days on daily USD returns; 1y sample covariance check",
            "method_tag": "d",
            "as_of": ill_days[-1].isoformat() if ill_days else None,
            "as_of_tag": "V",
            "positions": pos_rc,
            "sleeves": sleeve_rc,
        },
        "illustrative": {
            "label": "Illustrative backtest (not track record)",
            "label_tag": "d",
            "start": ILLUSTRATIVE_START.isoformat(),
            "end": ILLUSTRATIVE_END.isoformat(),
            "note": "Uses the frozen 2026-12 weights and the GAC-0004 tilts on earlier prices. Not linked into live TWR. Days with missing FX carry are omitted, not filled.",
            "note_tag": "d",
            "fx_carry_omitted_days": fx_u_days,
            "fx_carry_omitted_days_tag": "d",
            "n_chart_days": len(chart_days),
            "n_chart_days_tag": "d",
        },
        "risk_control": {
            "status": "Live record starts 2027-01-04",
            "status_tag": "V",
            "ytd_active_bp": None,
            "ytd_active_bp_tag": "U",
            "drawdown_from_peak_bp": None,
            "drawdown_from_peak_bp_tag": "U",
            "halve_risk_bp": -50,
            "halve_risk_bp_tag": "d",
            "flat_to_benchmark_bp": -80,
            "flat_to_benchmark_bp_tag": "d",
            "hard_floor_bp": -100,
            "hard_floor_bp_tag": "d",
            "active_target_bp_low": 50,
            "active_target_bp_low_tag": "d",
            "active_target_bp_high": 100,
            "active_target_bp_high_tag": "d",
            "breach_flag": False,
            "breach_flag_tag": "d",
            "ladder_flag": "OK",
            "ladder_flag_tag": "d",
            "action": "Daily job flags breaches only. It does not change allocations.",
            "action_tag": "d",
        },
        "model_id": model.get("id"),
        "model_id_tag": "V",
        "benchmark_sha256": FROZEN_SHA256,
        "benchmark_sha256_tag": "V",
        "price_source": "Yahoo Finance v8 chart",
        "price_source_tag": "V",
        "sofr_source": "Federal Reserve Bank of New York",
        "sofr_source_tag": "V",
    }
    # Live numbers stay absent before 2027-01-04. Live returns use only closes on or after that date.
    if live_started:
        live_days = [d for d in kept if d >= LIVE_START]
        snapshot["live"]["started"] = True
        snapshot["live"]["as_of"] = live_days[-1].isoformat() if live_days else None
        snapshot["live"]["as_of_tag"] = "V"
        snapshot["live"]["message"] = "Live record"
        if len(live_days) < 2:
            snapshot["live"]["performance"] = None
            snapshot["live"]["note"] = "Inception close is marked. The first live return needs a second close on or after 2027-01-04."
            snapshot["live"]["note_tag"] = "d"
        else:
            live_model, live_bench = live_net_returns(series, rates, model, bench_doc, live_days)
            stats = active_path_stats(live_model, live_bench)
            snapshot["live"]["performance"] = {
                "model_twr": chain_twr(live_model),
                "model_twr_tag": "d",
                "benchmark_twr": chain_twr(live_bench),
                "benchmark_twr_tag": "d",
                "ytd_active_bp": round(stats["ytd_active_bp"], 1),
                "ytd_active_bp_tag": "d",
                "drawdown_bp": round(stats["drawdown_bp"], 1),
                "drawdown_bp_tag": "d",
                "cost_note": "ETF 5 bp per side, TY USD 2.50 per contract plus half a tick, FX 1 bp. FX forwards at spot plus CIP carry from SOFR, SARON and TONA.",
                "cost_note_tag": "d",
            }
            snapshot["risk_control"]["ytd_active_bp"] = round(stats["ytd_active_bp"], 1)
            snapshot["risk_control"]["ytd_active_bp_tag"] = "d"
            snapshot["risk_control"]["drawdown_from_peak_bp"] = round(stats["drawdown_bp"], 1)
            snapshot["risk_control"]["drawdown_from_peak_bp_tag"] = "d"
            snapshot["risk_control"]["ladder_flag"] = stats["flag"]
            snapshot["risk_control"]["ladder_flag_tag"] = "d"
            snapshot["risk_control"]["breach_flag"] = stats["flag"] == "BREACH"
        snapshot["risk_control"]["status"] = "Live record"
        snapshot["risk_control"]["as_of"] = snapshot["live"].get("as_of")
        snapshot["risk_control"]["as_of_tag"] = "V"

    charts = {
        "illustrative": {
            "label": "Illustrative backtest (not track record)",
            "dates": chart_days,
            "benchmark_nav": chart_b,
            "model_nav": chart_m,
        },
        "live": {"dates": [], "benchmark_nav": [], "model_nav": []},
        "active_weights": [
            {"id": row["ticker"], "name": json.loads((DATA / "etf_universe.json").read_text()) and next(f["name"]["value"] for f in json.loads((DATA / "etf_universe.json").read_text())["funds"] if f["ticker"] == row["ticker"]), "pct": row["active_pct_nav"]} for row in model["funded_tilts"]
        ] + [
            {"id": "TYH7", "name": "US 10-Year Treasury Note future (TYH7)", "pct": model["overlays"][0]["notional_pct_nav"]},
            {"id": "CHFUSD", "name": "1-month FX forward: long CHF vs USD", "pct": model["overlays"][1]["notional_pct_nav"]},
            {"id": "JPYUSD", "name": "1-month FX forward: long JPY vs USD", "pct": model["overlays"][2]["notional_pct_nav"]},
        ],
        "sleeves": sleeve_rc,
    }
    ALLOC.mkdir(parents=True, exist_ok=True)
    SNAP_PATH.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    CHART_PATH.write_text(json.dumps(charts) + "\n", encoding="utf-8")
    return snapshot


def fetch_all() -> None:
    rows = []
    for ticker in YAHOO:
        rows.extend(yahoo_rows(ticker))
    write_csv(PRICE_PATH, rows, ["date", "ticker", "close", "adjclose", "currency", "source", "fetched_at"])
    rate_rows = fetch_rates()
    write_csv(RATE_PATH, rate_rows, ["date", "series", "value", "source", "fetched_at"])


def main() -> int:
    offline = "--offline" in sys.argv
    if not offline:
        fetch_all()
    snap = compute()
    # Rebuild pages from committed-style data. Allocation changes are not made here.
    import subprocess
    subprocess.check_call([sys.executable, str(ROOT / "scripts" / "build.py")])
    subprocess.check_call([sys.executable, str(ROOT / "checks" / "consistency_check.py")])
    flag = snap["risk_control"].get("ladder_flag") or "OK"
    te_breach = bool(snap["risk"].get("breach"))
    summary = (
        f"model {snap.get('model_id')}\\n"
        f"TE EWMA60 {snap['risk']['ex_ante_te_ewma60_pct']}%\\n"
        f"TE 1y {snap['risk']['ex_ante_te_1y_pct']}%\\n"
        f"TE breach {te_breach}\\n"
        f"ladder {flag}\\n"
        f"live {snap['live_status']}\\n"
    )
    summary_path = __import__("os").environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write("## Allocation daily flags\\n\\n```\\n" + summary + "```\\n")
    print(summary)
    if flag == "BREACH" or te_breach:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
