# Swiss Confederation curve: slopes and butterfly percentiles

**As of 29 Dec 2026 (SNB NSS cube, edition 30 Dec 2026 08:31). Staleness 2 days at 31 Dec 2026: current.**

Curve object: SNB spot interest rates (Kassazinssätze) on CHF Swiss Confederation bonds, % p.a. The SNB methodology describes its NSS spot rates as continuous (stetige Kassazinssätze) (V, SNB explanations). History to 31 Jul 2025 comes from cube `rendoblid`; 4 Aug 2025 to 29 Dec 2026 comes from the NSS cube `SNB1A@SNB.NSS.KZS.EID` (daily, 11:00, not aggregated). The splice is used only because the two cubes are identical on every shared day: 7,534 days for 2y, 5y and 10y and 6,913 for 30y, maximum difference 0.0 (d). Cube `rendeiduebd` (to 30 Nov 2026) is identical to both on its overlap (d). That the cubes share one methodology rests only on these identical values (U). Slopes and percentiles (d).

| Measure | Level bp (d), 29 Dec 2026 | 1y pct (n) | 5y pct (n) | Full pct (n, from) |
|---|---|---|---|---|
| 2s10s | 28.0 | 21.1 (251) | 48.5 (1255) | 18.1 (7888, 1988) |
| 5s30s | 23.3 | 28.7 (251) | 52.9 (1255) | 10.7 (7267, 1997) |
| 10s30s | 10.5 | 31.5 (251) | 67.1 (1255) | 13.7 (7267, 1997) |
| 2s5s10s fly | 2.4 | 81.7 (251) | 84.4 (1255) | 82.5 (7888, 1988) |

Spot yields on 29 Dec 2026: 2y 0.363, 5y 0.515, 10y 0.643, 30y 0.748 (V).

**Shape.** The Confederation curve is upward sloping but flat by its own history. 2s10s at 28.0bp is in the lower fifth of full history (18.1 percentile) and the lower quarter of the past year (21.1), after falling 10.0bp over the year from 38.0bp (d). It has re-steepened 8.6bp since 27 Nov, when it stood at its one-year low of 19.4bp (d). 5s30s (23.3bp) and 10s30s (10.5bp) are also low against full history (10.7 and 13.7 percentiles) but mid-range over five years. Both rose over the past three months (+17.9bp and +17.4bp, d), from a 10s30s inversion of −6.9bp on 29 Sep. The fly at +2.4bp is high: the 5y is cheap against the 2y and 10y wings, in the top fifth of the one-year, five-year and full windows (81.7, 84.4, 82.5).

**Drivers.** Not assessed quantitatively: no Swiss term-premium or Confederation supply series is on file. Any driver reading would be judgement (j).

**Caveats.** Spot rates, continuously compounded, so not directly comparable with UST or JGB par slopes. The 10s30s full percentile is 13.6507 before rounding, which rounds to 13.7; the audit report shows 13.6. Daily data for 30y start 29 Dec 1997.

**Sources.** SNB data portal: cube `rendoblid` (https://data.snb.ch/api/cube/rendoblid/data/csv/en, to 31 Jul 2025); NSS cube `SNB1A@SNB.NSS.KZS.EID`, daily file retrieved by Research Manager on 31 Dec 2026 at 08:03 (internal data run); cube `rendeiduebd` (https://data.snb.ch/api/cube/rendeiduebd/data/csv/en, pulled 31 Dec 2026 08:14, cross-check); SNB explanations on methods (Kassazinssätze, NSS). Attribution: Source: Swiss National Bank data portal.
