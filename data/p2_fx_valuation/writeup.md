# FX valuation: G10 z-scores vs CHF and vs USD

## Method

Positive = rich (overvalued); negative = cheap (undervalued).

- **BIS REER:** monthly real broad index (CPI-based). REER z = (ln latest − mean ln REER) / sample standard deviation, January 1995 to November 2026 (383 months). Relative z vs a base = REER z(currency) − REER z(base): a difference of multilateral z-scores, not a bilateral real rate. EUR = euro area.
- **OECD PPP:** GDP PPP, national currency per USD, latest 2024. Misalignment = (PPP / spot − 1) × 100; spot = ECB reference rates, 30 December 2026, crossed via EUR. Vs CHF, PPP and spot are crossed via USD. PPP z compares the current misalignment with the 2020–2024 annual misalignments (same-year PPP vs annual average spot), sample standard deviation. Only five years are published.
- **Composite:** the spec defines none, so it is the equal-weight average of the relative REER z and the PPP z vs the same base. n/a components are excluded, never filled.

## Results

| Ccy | REER z | REER rel. vs CHF | REER rel. vs USD | PPP mis. vs USD | PPP mis. vs CHF | PPP z vs USD | PPP z vs CHF | Composite vs CHF | Composite vs USD |
|---|---|---|---|---|---|---|---|---|---|
| USD | +1.52 (d) | +0.65 (d) | +0.00 (d) | +0.0% (d) | -8.4% (d) | n/a (U) | -0.03 (d) | +0.31 (d) | +0.00 (d) |
| EUR | -0.49 (d) | -1.36 (d) | -2.01 (d) | -30.8% (d) | -36.6% (d) | -0.80 (d) | -2.68 (d) | -2.02 (d) | -1.41 (d) |
| JPY | -2.02 (d) | -2.89 (d) | -3.54 (d) | -41.9% (d) | -46.8% (d) | -1.33 (d) | -1.77 (d) | -2.33 (d) | -2.43 (d) |
| GBP | +0.08 (d) | -0.79 (d) | -1.44 (d) | -15.7% (d) | -22.8% (d) | +0.03 (d) | +0.05 (d) | -0.37 (d) | -0.70 (d) |
| CHF | +0.87 (d) | +0.00 (d) | -0.65 (d) | +9.2% (d) | +0.0% (d) | -0.02 (d) | n/a (U) | +0.00 (d) | -0.33 (d) |
| AUD | +0.73 (d) | -0.13 (d) | -0.78 (d) | -11.3% (d) | -18.8% (d) | -1.03 (d) | -1.29 (d) | -0.71 (d) | -0.91 (d) |
| NZD | -0.22 (d) | -1.09 (d) | -1.74 (d) | -21.9% (d) | -28.5% (d) | -2.45 (d) | -2.73 (d) | -1.91 (d) | -2.09 (d) |
| CAD | -1.09 (d) | -1.96 (d) | -2.61 (d) | -20.4% (d) | -27.1% (d) | -2.26 (d) | -1.62 (d) | -1.79 (d) | -2.44 (d) |
| NOK | -1.04 (d) | -1.90 (d) | -2.56 (d) | -8.8% (d) | -16.5% (d) | -0.14 (d) | -0.22 (d) | -1.06 (d) | -1.35 (d) |
| SEK | -1.63 (d) | -2.50 (d) | -3.15 (d) | -19.9% (d) | -26.6% (d) | -0.82 (d) | -1.39 (d) | -1.94 (d) | -1.98 (d) |

**Vs CHF:** cheapest JPY (−2.33), then EUR (−2.02) and SEK (−1.94). Richest is USD (+0.31); GBP (−0.37) is the least cheap of the rest.

**Vs USD:** cheapest CAD (−2.44), then JPY (−2.43) and NZD (−2.09). Richest non-USD currency is CHF (−0.33), then GBP (−0.70).

JPY, CAD, SEK, NZD and EUR are cheap on both anchors. NOK is cheap on REER but near its PPP norm. GBP is near fair value.

## Caveats

PPP is a slow anchor: 2024 PPP against December 2026 spot. PPP z rests on n=5 annual observations (2020–2024), so it is indicative only. The current point uses 2024 PPP against the 30 Dec 2026 spot, while the history uses same-year PPP against the annual-average spot, so the two are timed differently. REER is multilateral, so relative REER z is not a bilateral valuation. Lags differ: REER November 2026, spot 30 December 2026, PPP 2024. A currency against itself is an identity: PPP z is n/a (zero dispersion). A longer OECD GDP PPP history in the national accounts table was not used, because it differs from the PPP dataset for CHF (2022–2024) and the euro area (2022).

## Sources and timestamps

BIS WS_EER bulk CSV, fetched 31 Dec 2026 07:34 (UTC+1), latest November 2026; BIS SDMX API v1 and v2 returned HTTP 503. OECD PPP dataset DSD_PPP@DF_PPP v1.0 and v1.1, fetched 31 Dec 2026 07:35–07:36 (UTC+1), latest 2024. ECB reference rates, fetched 31 Dec 2026 07:34 (UTC+1), latest 30 December 2026. Labels: V verified, d derived, U unavailable (n/a).

## Attribution

Sources: BIS, effective exchange rates, dataset WS_EER, monthly real broad REER (CPI-based), bulk download, file dated 22 Dec 2026, retrieved 31 Dec 2026. OECD, purchasing power parities, dataset DSD_PPP@DF_PPP, retrieved 31 Dec 2026. ECB, euro foreign exchange reference rates, retrieved 31 Dec 2026.
