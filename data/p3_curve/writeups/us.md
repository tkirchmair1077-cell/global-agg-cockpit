# US Treasury curve: slopes and butterfly percentiles

**As of 31 Dec 2026 close.** Curve object: U.S. Treasury daily par yield curve (CMT), par yields, semi-annual bond-equivalent, % p.a. (V). Slopes and percentiles (d).

| Measure | Level bp (d) | 1y pct (n) (d) | 5y pct (n) (d) | Full pct (n, from) (d) | 3m change bp (d) |
|---|---|---|---|---|---|
| 2s10s | 23.0 | 9.6 (250) | 55.7 (1248) | 27.2 (12642, 1976) | −18.0 |
| 5s30s | 55.0 | 19.2 (250) | 66.0 (1248) | 47.9 (11470, 1977) | +0.0 |
| 10s30s | 38.0 | 22.4 (250) | 69.3 (1248) | 60.2 (11470, 1977) | +3.0 |
| 2s5s10s fly | −11.0 | 76.8 (250) | 76.4 (1248) | 28.9 (12642, 1976) | −12.0 |

Yields 31 Dec: 2y 4.98, 5y 5.04, 10y 5.21, 30y 5.59 (V).

**Shape.** The curve rises from 2y to 30y, but the front is flat: 2s10s at 23.0 bp (d) is in the bottom tenth of its one-year range (14.0 bp on 9 Dec 2026 to 74.0 bp on 30 Jan 2026) (d). Its 5y percentile is 55.7 (d), mid-range. 5s30s at 55.0 bp and 10s30s at 38.0 bp (d) are in the upper part of their five-year ranges (percentiles 66.0 (d) and 69.3 (d)) and the lower third of their one-year ranges (percentiles 19.2 and 22.4) (d). The fly at −11.0 bp (d) means the 5y is rich versus 2y and 10y; its 1y percentile is 76.8 and its 5y percentile is 76.4 (d).

**Drivers.** NY Fed ACM 10Y term premium is 0.712% on 2026-12-30 (V), with a 3-month change of −17.3 bp (d). Over three months to 2026-09-30, 2s10s flattened 18.0 bp (d). The refreshed public files do not include a 2y ACM tenor, so a 10y−2y term-premium slope is not stated.

**Caveats.** Before 1990, FRED DGS series are used; they match Treasury exactly on the overlap. The 30y CMT is missing Feb 2002–Feb 2006; not filled. Curve objects differ across markets, so cross-market comparisons are approximate. 3-month changes use the last business day on or before 30 Sep 2026.

**Sources.** Treasury par yield curve CSV 1990–2026; FRED DGS2/5/10/30 before 1990; NY Fed ACM (https://www.newyorkfed.org/research/data_indicators/term-premia-tabs). Attribution: Source: U.S. Department of the Treasury, Daily Treasury Par Yield Curve Rates. Pre-1990: Board of Governors of the Federal Reserve System (US), Market Yield on U.S. Treasury Securities at constant maturity (DGS2, DGS5, DGS10, DGS30), retrieved from FRED, Federal Reserve Bank of St. Louis. Term premia: Federal Reserve Bank of New York, ACM Treasury term premia (Adrian, Crump and Moench); these are model estimates and not an official New York Fed estimate.
