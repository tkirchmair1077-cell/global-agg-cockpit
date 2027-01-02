#!/usr/bin/env python3
"""Fetch public market data and write data/tiles.json plus snapshots.

Missing observations stay null. Nothing is imputed. Licensed sources are not used.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import ssl
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SNAP = DATA / "snapshot"
UA = "global-agg-cockpit/0.1 (public research; +https://github.com/tkirchmair1077-cell/global-agg-cockpit)"
BUILD_DATE = date.today()  # overridden in main if needed


def fetch(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    ctx = ssl.create_default_context()
    last_exc = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 — retried, then surfaced as n/a
            last_exc = exc
            if attempt < 2:
                import time
                time.sleep(2 * (attempt + 1))
    raise last_exc


def save_snapshot(name: str, raw: bytes) -> dict:
    SNAP.mkdir(parents=True, exist_ok=True)
    path = SNAP / name
    path.write_bytes(raw)
    return {
        "file": f"data/snapshot/{name}",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
    }


def month_end(d: date) -> date:
    if d.month == 12:
        return date(d.year, 12, 31)
    return date.fromordinal(date(d.year, d.month + 1, 1).toordinal() - 1)


def parse_iso(d: str) -> date | None:
    d = d.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%d %b %Y"):
        try:
            return datetime.strptime(d, fmt).date()
        except ValueError:
            continue
    return None


def last_numeric_csv_fred(text: str) -> tuple[date, float] | None:
    rows = list(csv.reader(io.StringIO(text)))
    last = None
    for row in rows[1:]:
        if len(row) < 2:
            continue
        dt = parse_iso(row[0])
        val = row[1].strip()
        if dt is None or val in ("", "."):
            continue
        try:
            last = (dt, float(val))
        except ValueError:
            continue
    return last


def treasury_last(text: str, column: str) -> tuple[date, float] | None:
    rows = list(csv.DictReader(io.StringIO(text)))
    last = None
    for row in rows:
        dt = parse_iso(row.get("Date", ""))
        raw = (row.get(column) or "").strip()
        if dt is None or raw == "":
            continue
        try:
            last = (dt, float(raw))
        except ValueError:
            continue
    # Treasury CSV is newest-first; DictReader keeps file order. Pick max date.
    best = None
    for row in rows:
        dt = parse_iso(row.get("Date", ""))
        raw = (row.get(column) or "").strip()
        if dt is None or raw == "":
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if best is None or dt > best[0]:
            best = (dt, val)
    return best


def treasury_history(text: str, column: str) -> list[tuple[date, float]]:
    out = []
    rows = list(csv.DictReader(io.StringIO(text)))
    for row in rows:
        dt = parse_iso(row.get("Date", ""))
        raw = (row.get(column) or "").strip()
        if dt is None or raw == "":
            continue
        try:
            out.append((dt, float(raw)))
        except ValueError:
            continue
    out.sort()
    return out


def ecb_last(text: str) -> tuple[date, float] | None:
    rows = list(csv.DictReader(io.StringIO(text)))
    best = None
    for row in rows:
        dt = parse_iso(row.get("TIME_PERIOD", ""))
        raw = (row.get("OBS_VALUE") or "").strip()
        if dt is None or raw == "":
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if best is None or dt > best[0]:
            best = (dt, val)
    return best


def boe_last(text: str) -> tuple[date, float] | None:
    if "<html" in text.lower():
        return None
    rows = list(csv.reader(io.StringIO(text)))
    best = None
    for row in rows[1:]:
        if len(row) < 2:
            continue
        dt = parse_iso(row[0])
        raw = row[1].strip()
        if dt is None or raw == "":
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if best is None or dt > best[0]:
            best = (dt, val)
    return best


def mof_last(text: str, column: str) -> tuple[date, float] | None:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    header_idx = None
    for i, ln in enumerate(lines):
        if ln.startswith("Date,"):
            header_idx = i
            break
    if header_idx is None:
        return None
    reader = csv.DictReader(io.StringIO("\n".join(lines[header_idx:])))
    best = None
    for row in reader:
        dt = parse_iso(row.get("Date", ""))
        raw = (row.get(column) or "").strip()
        if dt is None or raw == "":
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if best is None or dt > best[0]:
            best = (dt, val)
    return best


def snb_curve_last(text: str, maturity: str) -> tuple[date, float] | None:
    # SNB CSV has metadata lines before the header.
    lines = text.splitlines()
    start = 0
    for i, ln in enumerate(lines):
        if ln.startswith('"Date"') or ln.startswith("Date"):
            start = i
            break
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])), delimiter=";")
    best = None
    for row in reader:
        if (row.get("LAUFZEIT") or "").strip('"') != maturity:
            continue
        dt = parse_iso((row.get("Date") or "").strip('"'))
        raw = (row.get("Value") or "").strip().strip('"')
        if dt is None or raw == "":
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if best is None or dt > best[0]:
            best = (dt, val)
    return best


def snb_policy_last(text: str) -> tuple[date, float] | None:
    lines = text.splitlines()
    start = 0
    for i, ln in enumerate(lines):
        if "Date" in ln and "D0" in ln:
            start = i
            break
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])), delimiter=";")
    best = None
    for row in reader:
        key = (row.get("D0") or "").strip('"')
        if key != "LZ":
            continue
        raw_date = (row.get("Date") or "").strip('"')
        # monthly YYYY-MM
        try:
            dt = datetime.strptime(raw_date + "-01", "%Y-%m-%d").date()
        except ValueError:
            dt = parse_iso(raw_date)
        raw = (row.get("Value") or "").strip().strip('"')
        if dt is None or raw == "":
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if best is None or dt > best[0]:
            best = (dt, val)
    return best


def tile(**kwargs) -> dict:
    base = {
        "coming_project": None,
        "missing_reason": None,
        "notes": None,
        "display": None,
    }
    base.update(kwargs)
    return base


def live(id_, label, value, unit, as_of, source, source_url, confidence, owner, max_age_days, display=None, notes=None):
    return tile(
        id=id_,
        label=label,
        value=value,
        unit=unit,
        as_of=as_of.isoformat(),
        source=source,
        source_url=source_url,
        confidence=confidence,
        owner=owner,
        max_age_days=max_age_days,
        status="live",
        display=display,
        notes=notes,
    )


def missing(id_, label, unit, source, source_url, owner, max_age_days, reason, confidence="U"):
    return tile(
        id=id_,
        label=label,
        value=None,
        unit=unit,
        as_of=None,
        source=source,
        source_url=source_url,
        confidence=confidence,
        owner=owner,
        max_age_days=max_age_days,
        status="missing",
        missing_reason=reason,
    )


def coming(id_, label, owner, project, reason):
    return tile(
        id=id_,
        label=label,
        value=None,
        unit=None,
        as_of=None,
        source=f"{project} not built",
        source_url=None,
        confidence="U",
        owner=owner,
        max_age_days=7,
        status="coming",
        coming_project=project,
        missing_reason=reason,
    )


def try_fetch(url: str) -> bytes | None:
    try:
        return fetch(url)
    except Exception as exc:  # noqa: BLE001 — fetch failures become n/a, never imputed
        print(f"FETCH FAIL {url}: {exc}")
        return None


def main() -> None:
    SNAP.mkdir(parents=True, exist_ok=True)
    manifest = {"fetched_at": datetime.now(timezone.utc).isoformat(), "files": []}
    tiles: dict[str, dict] = {}

    def take(name: str, url: str) -> str | None:
        raw = try_fetch(url)
        if raw is None:
            return None
        manifest["files"].append({"url": url, **save_snapshot(name, raw)})
        return raw.decode("utf-8", errors="replace")

    ust_nom = take(
        "treasury_par_2026.csv",
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv",
    )
    ust_real = take(
        "treasury_real_2026.csv",
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_real_yield_curve&field_tdr_date_value=2026&page&_format=csv",
    )

    fred_ids = {
        "T10Y2Y": "fred_T10Y2Y.csv",
        "T10Y3M": "fred_T10Y3M.csv",
        "DFEDTARU": "fred_DFEDTARU.csv",
        "DFEDTARL": "fred_DFEDTARL.csv",
        "UNRATE": "fred_UNRATE.csv",
        "PCEPILFE": "fred_PCEPILFE.csv",
        "GDPNOW": "fred_GDPNOW.csv",
        "DEXUSEU": "fred_DEXUSEU.csv",
        "DEXUSUK": "fred_DEXUSUK.csv",
        "DEXJPUS": "fred_DEXJPUS.csv",
        "DEXSZUS": "fred_DEXSZUS.csv",
    }
    fred_obs: dict[str, tuple[date, float] | None] = {}
    for sid, fname in fred_ids.items():
        text = take(fname, f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")
        fred_obs[sid] = last_numeric_csv_fred(text) if text else None

    ecb_urls = {
        "ea_10y": "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?format=csvdata&lastNObservations=10",
        "ea_2y": "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y?format=csvdata&lastNObservations=10",
        "ea_3m": "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_3M?format=csvdata&lastNObservations=10",
        "ecb_dfr": "https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR.LEV?format=csvdata&lastNObservations=5",
    }
    ecb_obs = {}
    for key, url in ecb_urls.items():
        text = take(f"{key}.csv", url)
        ecb_obs[key] = ecb_last(text) if text else None

    boe_codes = {
        "uk_10y": "IUDMNPY",
        "uk_5y": "IUDSNPY",
        "uk_bank_rate": "IUDBEDR",
    }
    boe_obs = {}
    for key, code in boe_codes.items():
        url = (
            "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp"
            f"?csv.x=yes&Datefrom=01/Jan/2026&Dateto=31/Dec/2026&SeriesCodes={code}"
            "&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
        )
        text = take(f"boe_{code}.csv", url)
        boe_obs[key] = boe_last(text) if text else None

    mof = take("mof_jgb.csv", "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv")
    jp_2y = mof_last(mof, "2Y") if mof else None
    jp_10y = mof_last(mof, "10Y") if mof else None

    snb_curve = take(
        "snb_confederation.csv",
        "https://data.snb.ch/api/warehouse/cube/SNB1A.SNB.NSS.KZS.EID/data/csv/en?dimSel=LAUFZEIT(J02M0,J10M0),ZEITPUNKT(A1100),frequency(P1D_L),AGGREGATIONSMETHODE(ZZ)&fromDate=2026-12-01&toDate=2026-12-31",
    )
    ch_2y = snb_curve_last(snb_curve, "J02M0") if snb_curve else None
    ch_10y = snb_curve_last(snb_curve, "J10M0") if snb_curve else None

    snb_pol = take(
        "snb_policy.csv",
        "https://data.snb.ch/api/cube/snboffzisa/data/csv/en?fromDate=2026-01-01",
    )
    ch_policy = snb_policy_last(snb_pol) if snb_pol else None

    ust_2y = treasury_last(ust_nom, "2 Yr") if ust_nom else None
    ust_10y = treasury_last(ust_nom, "10 Yr") if ust_nom else None
    ust_30y = treasury_last(ust_nom, "30 Yr") if ust_nom else None
    ust_3m = treasury_last(ust_nom, "3 Mo") if ust_nom else None
    tips_10y = treasury_last(ust_real, "10 YR") if ust_real else None

    src_ust = "US Treasury Daily Treasury Par Yield Curve"
    url_ust = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve"
    src_real = "US Treasury Daily Treasury Par Real Yield Curve"
    url_real = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_real_yield_curve"

    def put_level(id_, label, obs, unit, source, url, owner, max_age, conf="V", notes=None, display=None):
        if obs is None:
            tiles[id_] = missing(id_, label, unit, source, url, owner, max_age, "Source fetch failed or last observation empty")
        else:
            tiles[id_] = live(id_, label, obs[1], unit, obs[0], source, url, conf, owner, max_age, display=display, notes=notes)

    put_level("ust_2y", "US 2Y Treasury par yield", ust_2y, "percent", src_ust, url_ust, "Fed Staff Desk", 7)
    put_level("ust_10y", "US 10Y Treasury par yield", ust_10y, "percent", src_ust, url_ust, "Fed Staff Desk", 7)
    put_level("ust_30y", "US 30Y Treasury par yield", ust_30y, "percent", src_ust, url_ust, "Fed Staff Desk", 7)
    put_level("ust_3m", "US 3M Treasury par yield", ust_3m, "percent", src_ust, url_ust, "Fed Staff Desk", 7)
    put_level("tips_10y", "US 10Y TIPS real yield", tips_10y, "percent", src_real, url_real, "Fed Staff Desk", 7)

    if ust_10y and tips_10y and ust_10y[0] == tips_10y[0]:
        be = round(ust_10y[1] - tips_10y[1], 2)
        tiles["be_10y"] = live(
            "be_10y",
            "US 10Y breakeven (nominal minus real)",
            be,
            "percent",
            ust_10y[0],
            "Derived from US Treasury par nominal and real 10Y yields, same date",
            url_ust,
            "d",
            "Fed Staff Desk",
            7,
            notes="Inflation compensation, not a pure expected-inflation measure.",
        )
    else:
        tiles["be_10y"] = missing(
            "be_10y",
            "US 10Y breakeven (nominal minus real)",
            "percent",
            "Derived from US Treasury par nominal and real 10Y yields",
            url_ust,
            "Fed Staff Desk",
            7,
            "Nominal and real 10Y yields missing or not on the same date; breakeven not computed",
            confidence="d",
        )

    if ust_10y and ust_2y and ust_10y[0] == ust_2y[0]:
        tiles["us_2s10s"] = live(
            "us_2s10s",
            "US 2s10s slope",
            round(ust_10y[1] - ust_2y[1], 2),
            "percentage_points",
            ust_10y[0],
            "Derived from US Treasury 10Y and 2Y par yields, same date",
            url_ust,
            "d",
            "Rates Strategist",
            7,
        )
    else:
        tiles["us_2s10s"] = missing(
            "us_2s10s",
            "US 2s10s slope",
            "percentage_points",
            "Derived from US Treasury 10Y and 2Y par yields",
            url_ust,
            "Rates Strategist",
            7,
            "2Y or 10Y missing or dates differ",
            confidence="d",
        )

    # FRED cross-check slopes (V, official FRED)
    for sid, id_, label in (
        ("T10Y2Y", "fred_t10y2y", "US 10Y minus 2Y (FRED T10Y2Y)"),
        ("T10Y3M", "fred_t10y3m", "US 10Y minus 3M (FRED T10Y3M)"),
    ):
        put_level(
            id_,
            label,
            fred_obs[sid],
            "percentage_points",
            f"FRED {sid}",
            f"https://fred.stlouisfed.org/series/{sid}",
            "Fed Staff Desk",
            7,
        )

    put_level("fed_upper", "Fed funds target range, upper bound", fred_obs["DFEDTARU"], "percent", "FRED DFEDTARU", "https://fred.stlouisfed.org/series/DFEDTARU", "Fed Staff Desk", 7)
    put_level("fed_lower", "Fed funds target range, lower bound", fred_obs["DFEDTARL"], "percent", "FRED DFEDTARL", "https://fred.stlouisfed.org/series/DFEDTARL", "Fed Staff Desk", 7)
    if fred_obs["UNRATE"]:
        u_dt, u_val = fred_obs["UNRATE"]
        tiles["unrate"] = live("unrate", "US unemployment rate", u_val, "percent", month_end(u_dt), "BLS via FRED UNRATE", "https://fred.stlouisfed.org/series/UNRATE", "V", "Fed Staff Desk", 75, notes="FRED stamps the monthly print to the first of the month; as_of is the month-end.")
    else:
        tiles["unrate"] = missing("unrate", "US unemployment rate", "percent", "BLS via FRED UNRATE", "https://fred.stlouisfed.org/series/UNRATE", "Fed Staff Desk", 75, "Unemployment fetch failed")

    gdp_url = "https://www.atlantafed.org/research-and-data/data/gdpnow"
    gdp_raw = try_fetch(gdp_url)
    gdp_page = gdp_raw.decode("utf-8", errors="replace") if gdp_raw else None
    gdp_asof = None
    if gdp_page:
        import re
        m = re.search(r"Updated:(?:</strong>)?\s*([A-Za-z]+ \d{1,2}, \d{4})", gdp_page)
        if m:
            try:
                gdp_asof = datetime.strptime(m.group(1), "%B %d, %Y").date()
            except ValueError:
                gdp_asof = None
        extract = (
            f"url: {gdp_url}\n"
            f"updated: {gdp_asof.isoformat() if gdp_asof else 'n/a'}\n"
            f"sha256_html: {hashlib.sha256(gdp_raw).hexdigest()}\n"
        )
        manifest["files"].append({"url": gdp_url, **save_snapshot("atlantafed_gdpnow_extract.txt", extract.encode("utf-8"))})
    if fred_obs["GDPNOW"] and gdp_asof:
        tiles["gdpnow"] = live(
            "gdpnow",
            "Atlanta Fed GDPNow, current quarter SAAR",
            fred_obs["GDPNOW"][1],
            "percent_saar",
            gdp_asof,
            "Atlanta Fed GDPNow page; value cross-checked on FRED GDPNOW",
            "https://www.atlantafed.org/research-and-data/data/gdpnow",
            "V",
            "Fed Staff Desk",
            21,
            notes="FRED stores the same nowcast on the quarter-start date. The as_of date is the Atlanta Fed update date.",
        )
    else:
        tiles["gdpnow"] = missing(
            "gdpnow",
            "Atlanta Fed GDPNow, current quarter SAAR",
            "percent_saar",
            "Atlanta Fed GDPNow",
            "https://www.atlantafed.org/research-and-data/data/gdpnow",
            "Fed Staff Desk",
            21,
            "GDPNow value or Atlanta Fed update date was not retrieved; FRED quarter-start date is not used as the run date",
        )

    # Core PCE y/y derived from index
    pce_text = (SNAP / "fred_PCEPILFE.csv").read_text(encoding="utf-8") if (SNAP / "fred_PCEPILFE.csv").exists() else None
    pce_yy = None
    if pce_text:
        rows = []
        for row in csv.reader(io.StringIO(pce_text)):
            if len(row) < 2:
                continue
            dt = parse_iso(row[0])
            raw = row[1].strip()
            if dt and raw not in ("", "."):
                try:
                    rows.append((dt, float(raw)))
                except ValueError:
                    pass
        if len(rows) >= 13:
            last_dt, last_v = rows[-1]
            # find observation 12 months earlier
            target_month = date(last_dt.year - 1, last_dt.month, 1)
            prev = next((v for d, v in rows if d == target_month), None)
            if prev:
                pce_yy = (last_dt, round((last_v / prev - 1) * 100, 1))
    if pce_yy:
        tiles["core_pce_yy"] = live(
            "core_pce_yy",
            "US core PCE inflation, year on year",
            pce_yy[1],
            "percent",
            month_end(pce_yy[0]),
            "Derived from BEA PCEPILFE index via FRED",
            "https://fred.stlouisfed.org/series/PCEPILFE",
            "d",
            "Fed Staff Desk",
            75,
        )
    else:
        tiles["core_pce_yy"] = missing(
            "core_pce_yy",
            "US core PCE inflation, year on year",
            "percent",
            "BEA PCEPILFE via FRED",
            "https://fred.stlouisfed.org/series/PCEPILFE",
            "Fed Staff Desk",
            75,
            "Index history insufficient to compute year-on-year change",
            confidence="d",
        )

    # EA
    url_yc = "https://data.ecb.europa.eu/data/datasets/YC"
    put_level("ea_2y", "Euro area AAA 2Y spot rate", ecb_obs["ea_2y"], "percent", "ECB AAA yield curve", url_yc, "ECB Staff Desk", 7)
    put_level("ea_10y", "Euro area AAA 10Y spot rate", ecb_obs["ea_10y"], "percent", "ECB AAA yield curve", url_yc, "ECB Staff Desk", 7)
    put_level("ea_3m", "Euro area AAA 3M spot rate", ecb_obs["ea_3m"], "percent", "ECB AAA yield curve", url_yc, "ECB Staff Desk", 7)
    if ecb_obs["ea_10y"] and ecb_obs["ea_2y"] and ecb_obs["ea_10y"][0] == ecb_obs["ea_2y"][0]:
        tiles["ea_2s10s"] = live(
            "ea_2s10s",
            "Euro area AAA 2s10s slope",
            round(ecb_obs["ea_10y"][1] - ecb_obs["ea_2y"][1], 3),
            "percentage_points",
            ecb_obs["ea_10y"][0],
            "Derived from ECB AAA 10Y and 2Y spot rates, same date",
            url_yc,
            "d",
            "Rates Strategist",
            7,
        )
    else:
        tiles["ea_2s10s"] = missing("ea_2s10s", "Euro area AAA 2s10s slope", "percentage_points", "ECB AAA yield curve", url_yc, "Rates Strategist", 7, "2Y or 10Y missing or dates differ", "d")
    put_level("ecb_dfr", "ECB deposit facility rate", ecb_obs["ecb_dfr"], "percent", "ECB deposit facility", "https://data.ecb.europa.eu/main-figures/ecb-interest-rates-and-exchange-rates/key-ecb-interest-rates", "ECB Staff Desk", 45)

    # UK — festive pause: last curve 17 Dec 2026
    url_boe = "https://www.bankofengland.co.uk/boeapps/database/"
    put_level("uk_10y", "UK 10Y gilt nominal par yield", boe_obs["uk_10y"], "percent", "Bank of England IUDMNPY", url_boe, "BoE Staff Desk", 7, notes="BoE yield-curve publication paused after 17 Dec 2026 until 4 Jan 2027.")
    put_level("uk_5y", "UK 5Y gilt nominal par yield", boe_obs["uk_5y"], "percent", "Bank of England IUDSNPY", url_boe, "BoE Staff Desk", 7, notes="BoE yield-curve publication paused after 17 Dec 2026 until 4 Jan 2027.")
    tiles["uk_2y"] = missing(
        "uk_2y",
        "UK 2Y gilt yield",
        "percent",
        "Bank of England",
        url_boe,
        "BoE Staff Desk",
        7,
        "No public daily 2Y par series was retrieved for P0; 5Y and 10Y par yields are shown instead",
    )
    if boe_obs["uk_10y"] and boe_obs["uk_5y"] and boe_obs["uk_10y"][0] == boe_obs["uk_5y"][0]:
        tiles["uk_5s10s"] = live(
            "uk_5s10s",
            "UK 5s10s slope",
            round(boe_obs["uk_10y"][1] - boe_obs["uk_5y"][1], 3),
            "percentage_points",
            boe_obs["uk_10y"][0],
            "Derived from BoE 10Y and 5Y nominal par yields, same date",
            url_boe,
            "d",
            "Rates Strategist",
            7,
        )
    else:
        tiles["uk_5s10s"] = missing("uk_5s10s", "UK 5s10s slope", "percentage_points", "Bank of England", url_boe, "Rates Strategist", 7, "5Y or 10Y missing or dates differ", "d")
    tiles["uk_2s10s"] = missing(
        "uk_2s10s",
        "UK 2s10s slope",
        "percentage_points",
        "Bank of England",
        url_boe,
        "Rates Strategist",
        7,
        "UK 2Y yield is n/a, so 2s10s is not computed",
        "d",
    )
    put_level("boe_bank_rate", "Bank of England Bank Rate", boe_obs["uk_bank_rate"], "percent", "Bank of England IUDBEDR", url_boe, "BoE Staff Desk", 7)

    # JP
    url_mof = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm"
    put_level("jp_2y", "Japan 2Y JGB yield", jp_2y, "percent", "Japan MoF JGB interest rates", url_mof, "BoJ Staff Desk", 7)
    put_level("jp_10y", "Japan 10Y JGB yield", jp_10y, "percent", "Japan MoF JGB interest rates", url_mof, "BoJ Staff Desk", 7)
    if jp_2y and jp_10y and jp_2y[0] == jp_10y[0]:
        tiles["jp_2s10s"] = live(
            "jp_2s10s",
            "Japan 2s10s slope",
            round(jp_10y[1] - jp_2y[1], 3),
            "percentage_points",
            jp_10y[0],
            "Derived from MoF 10Y and 2Y JGB yields, same date",
            url_mof,
            "d",
            "Rates Strategist",
            7,
        )
    else:
        tiles["jp_2s10s"] = missing("jp_2s10s", "Japan 2s10s slope", "percentage_points", "Japan MoF", url_mof, "Rates Strategist", 7, "2Y or 10Y missing or dates differ", "d")

    # CH
    url_snb = "https://data.snb.ch/en/warehouse/SNB1A/cube/SNB1A@SNB.NSS.KZS.EID"
    put_level("ch_2y", "Swiss Confederation 2Y spot rate", ch_2y, "percent", "SNB Confederation spot rates", url_snb, "SNB Staff Desk", 7)
    put_level("ch_10y", "Swiss Confederation 10Y spot rate", ch_10y, "percent", "SNB Confederation spot rates", url_snb, "SNB Staff Desk", 7)
    if ch_2y and ch_10y and ch_2y[0] == ch_10y[0]:
        tiles["ch_2s10s"] = live(
            "ch_2s10s",
            "Switzerland 2s10s slope",
            round(ch_10y[1] - ch_2y[1], 3),
            "percentage_points",
            ch_10y[0],
            "Derived from SNB 10Y and 2Y Confederation spot rates, same date",
            url_snb,
            "d",
            "Rates Strategist",
            7,
        )
    else:
        tiles["ch_2s10s"] = missing("ch_2s10s", "Switzerland 2s10s slope", "percentage_points", "SNB", url_snb, "Rates Strategist", 7, "2Y or 10Y missing or dates differ", "d")
    if ch_policy:
        # monthly stamp: use last calendar day of that month as as_of
        y, m = ch_policy[0].year, ch_policy[0].month
        if m == 12:
            as_of = date(y, 12, 31)
        else:
            as_of = date(y, m + 1, 1).fromordinal(date(y, m + 1, 1).toordinal() - 1)
        tiles["snb_policy"] = live(
            "snb_policy",
            "SNB policy rate",
            ch_policy[1],
            "percent",
            as_of,
            "SNB official interest rates (monthly)",
            "https://data.snb.ch/en/topics/snb/cube/snboffzisa",
            "V",
            "SNB Staff Desk",
            45,
        )
    else:
        tiles["snb_policy"] = missing("snb_policy", "SNB policy rate", "percent", "SNB", "https://data.snb.ch/en/topics/snb/cube/snboffzisa", "SNB Staff Desk", 45, "SNB policy-rate fetch failed")

    # FX vs USD from FRED, then vs CHF derived
    fx_map = {
        "eurusd": ("DEXUSEU", "EUR per USD inverted: USD per EUR", "usd_per_eur"),
        "gbpusd": ("DEXUSUK", "USD per GBP", "usd_per_gbp"),
        "usdjpy": ("DEXJPUS", "JPY per USD", "jpy_per_usd"),
        "usdchf": ("DEXSZUS", "CHF per USD", "chf_per_usd"),
    }
    for id_, (sid, label, unit) in fx_map.items():
        put_level(id_, label, fred_obs[sid], unit, f"FRED {sid}", f"https://fred.stlouisfed.org/series/{sid}", "FX Strategist", 7)

    def fx_cross(id_, label, num, den, unit, formula):
        a = tiles.get(num)
        b = tiles.get(den)
        if a and b and a["status"] == "live" and b["status"] == "live" and a["as_of"] == b["as_of"] and b["value"]:
            tiles[id_] = live(
                id_,
                label,
                round(a["value"] / b["value"], 4) if den != "usdjpy" else round(b["value"] / a["value"], 4),
                unit,
                date.fromisoformat(a["as_of"]),
                formula,
                "https://fred.stlouisfed.org/categories/94",
                "d",
                "FX Strategist",
                7,
            )
        else:
            tiles[id_] = missing(id_, label, unit, "Derived from FRED FX fixings", "https://fred.stlouisfed.org/categories/94", "FX Strategist", 7, "USD legs missing or dates differ", "d")

    # EURCHF = EURUSD / (USDCHF? wait DEXSZUS is CHF per USD, DEXUSEU is USD per EUR)
    # EURCHF = (USD per EUR) * (CHF per USD) = DEXUSEU * DEXSZUS
    eurusd = tiles["eurusd"]
    usdchf = tiles["usdchf"]
    gbpusd = tiles["gbpusd"]
    usdjpy = tiles["usdjpy"]

    def live_pair(a, b):
        return a["status"] == "live" and b["status"] == "live" and a["as_of"] == b["as_of"]

    if live_pair(eurusd, usdchf):
        tiles["eurchf"] = live("eurchf", "EURCHF (derived)", round(eurusd["value"] * usdchf["value"], 4), "chf_per_eur", date.fromisoformat(eurusd["as_of"]), "Derived: FRED DEXUSEU × DEXSZUS, same date", "https://fred.stlouisfed.org/series/DEXUSEU", "d", "FX Strategist", 7)
    else:
        tiles["eurchf"] = missing("eurchf", "EURCHF (derived)", "chf_per_eur", "FRED", "https://fred.stlouisfed.org/series/DEXUSEU", "FX Strategist", 7, "EURUSD or USDCHF missing or dates differ", "d")

    if live_pair(gbpusd, usdchf):
        tiles["gbpchf"] = live("gbpchf", "GBPCHF (derived)", round(gbpusd["value"] * usdchf["value"], 4), "chf_per_gbp", date.fromisoformat(gbpusd["as_of"]), "Derived: FRED DEXUSUK × DEXSZUS, same date", "https://fred.stlouisfed.org/series/DEXUSUK", "d", "FX Strategist", 7)
    else:
        tiles["gbpchf"] = missing("gbpchf", "GBPCHF (derived)", "chf_per_gbp", "FRED", "https://fred.stlouisfed.org/series/DEXUSUK", "FX Strategist", 7, "GBPUSD or USDCHF missing or dates differ", "d")

    if live_pair(usdjpy, usdchf) and usdjpy["value"]:
        tiles["chfjpy"] = live("chfjpy", "CHFJPY (derived)", round(usdjpy["value"] / usdchf["value"], 3), "jpy_per_chf", date.fromisoformat(usdjpy["as_of"]), "Derived: FRED DEXJPUS / DEXSZUS, same date", "https://fred.stlouisfed.org/series/DEXJPUS", "d", "FX Strategist", 7)
    else:
        tiles["chfjpy"] = missing("chfjpy", "CHFJPY (derived)", "jpy_per_chf", "FRED", "https://fred.stlouisfed.org/series/DEXJPUS", "FX Strategist", 7, "USDJPY or USDCHF missing or dates differ", "d")

    # Scores are not computed in P0
    for id_, label, owner in (
        ("score_duration_us", "US duration composite score", "Fed Staff Desk"),
        ("score_duration_ea", "Euro area duration composite score", "ECB Staff Desk"),
        ("score_duration_uk", "UK duration composite score", "BoE Staff Desk"),
        ("score_duration_jp", "Japan duration composite score", "BoJ Staff Desk"),
        ("score_duration_ch", "Switzerland duration composite score", "SNB Staff Desk"),
        ("score_curve_us", "US curve composite score", "Rates Strategist"),
        ("score_curve_ea", "Euro area curve composite score", "Rates Strategist"),
        ("score_curve_uk", "UK curve composite score", "Rates Strategist"),
        ("score_curve_jp", "Japan curve composite score", "Rates Strategist"),
        ("score_curve_ch", "Switzerland curve composite score", "Rates Strategist"),
        ("score_fx_usd", "USD FX composite score", "FX Strategist"),
        ("score_fx_eur", "EUR FX composite score", "FX Strategist"),
        ("score_fx_gbp", "GBP FX composite score", "FX Strategist"),
        ("score_fx_jpy", "JPY FX composite score", "FX Strategist"),
        ("score_credit_usd_ig", "USD IG credit composite score", "Single-Name Credit"),
        ("score_credit_usd_hy", "USD HY credit composite score", "Single-Name Credit"),
        ("score_credit_eur_ig", "EUR IG credit composite score", "Single-Name Credit"),
        ("score_credit_eur_hy", "EUR HY credit composite score", "Single-Name Credit"),
    ):
        tiles[id_] = missing(id_, label, "score", "Not computed in P0", None, owner, 7, "P0 ships the foundation only. Composite scores are not computed and mockup example scores are not used.")

    # Credit OAS is licensed (ICE). Do not fetch FRED ICE series.
    for id_, label in (
        ("oas_usd_ig", "USD IG OAS"),
        ("oas_usd_hy", "USD HY OAS"),
        ("oas_eur_ig", "EUR IG OAS"),
        ("oas_eur_hy", "EUR HY OAS"),
    ):
        tiles[id_] = missing(
            id_,
            label,
            "percent",
            "Not used: ICE BofA OAS is licensed",
            None,
            "Single-Name Credit",
            5,
            "Public P0 repo excludes licensed credit and survey feeds. Credit valuation is P12 and stays n/a here.",
        )

    tiles["fci"] = missing(
        "fci",
        "Financial conditions index",
        "index",
        "Not used: published FCI uses licensed ICE OAS and MOVE inputs",
        None,
        "Risk overlay",
        7,
        "P0 does not copy licensed FCI inputs onto the public site.",
    )

    # Coming P1 P2 P3
    tiles["p1_term_premium"] = coming("p1_term_premium", "US ACM and Kim-Wright 10Y term premium", "Fed Staff Desk", "P1", "Term premium tile is scheduled for P1. No placeholder number is shown.")
    tiles["p2_fx_valuation"] = coming("p2_fx_valuation", "FX valuation: BIS REER and OECD PPP", "FX Strategist", "P2", "FX valuation tile is scheduled for P2. No placeholder number is shown.")
    tiles["p3_curve_percentiles"] = coming("p3_curve_percentiles", "Curve slope and fly percentiles, five markets", "Rates Strategist", "P3", "Curve percentile tile is scheduled for P3. No placeholder number is shown.")

    # History for the US duration chart
    history = []
    if ust_nom:
        history = [{"date": d.isoformat(), "ust_10y": v} for d, v in treasury_history(ust_nom, "10 Yr")]
    (DATA / "history_ust10y.json").write_text(json.dumps({"series": history}, indent=2) + "\n", encoding="utf-8")

    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "build_date": BUILD_DATE.isoformat(),
        "notes": "Public sources only. Missing values are null. Coming tiles have no numbers. Composite scores are not computed in P0.",
        "tiles": tiles,
    }
    (DATA / "tiles.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (SNAP / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(tiles)} tiles, build_date={BUILD_DATE.isoformat()}")
    import runpy
    runpy.run_path(str(Path(__file__).with_name("ingest_p2.py")), run_name="__main__")


if __name__ == "__main__":
    main()
