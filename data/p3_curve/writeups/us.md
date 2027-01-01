# US Treasury curve: slopes and butterfly percentiles

**As of 30 Dec 2026 close. Staleness 1 day at 31 Dec 2026.** Curve object: U.S. Treasury daily par yield curve (CMT), par yields, semi-annual bond-equivalent, % p.a. (V). Slopes and percentiles (d).

| Measure | Level bp (d) | 1y pct (n) | 5y pct (n) | Full pct (n, from) | 3m change bp (d) |
|---|---|---|---|---|---|
| 2s10s | 23.0 | 9.2 (250) | 55.6 (1248) | 27.2 (12641, 1976) | −18.0 |
| 5s30s | 60.0 | 27.6 (250) | 69.6 (1248) | 51.7 (11469, 1977) | +5.0 |
| 10s30s | 41.0 | 30.0 (250) | 71.3 (1248) | 62.2 (11469, 1977) | +6.0 |
| 2s5s10s fly | −15.0 | 62.4 (250) | 71.1 (1248) | 24.6 (12641, 1976) | −16.0 |

Yields 30 Dec: 2y 4.83, 5y 4.87, 10y 5.06, 30y 5.47 (V).

**Shape.** The curve rises from 2y to 30y, but the front is flat: 2s10s at 23bp is in the bottom tenth of its one-year range (14bp on 9 Dec to 74bp on 30 Jan). It is mid-range over five years. 5s30s and 10s30s are in the upper part of their five-year ranges but the lower third of their one-year ranges, as the curve was steeper in January. The fly at −15bp means the 5y is rich versus 2y and 10y; it is mid-range.

**Drivers.** NY Fed ACM term premia (V, 29 Dec): 2y 0.119%, 10y 0.703%, a 10y−2y term-premium slope of 58.3bp (d). Cash 2s10s is well below that, which points to the expected policy path holding the front end up (j). Over three months 2s10s flattened 18bp while the ACM slope rose from 44.0bp (29 Sep), again pointing to the policy path (j).

**Caveats.** Before 1990, FRED DGS series are used; they match Treasury exactly on the overlap. The 30y CMT is missing Feb 2002–Feb 2006; not filled. Curve objects differ across markets, so cross-market comparisons are approximate.

**Sources.** Treasury par yield curve CSV 1990–2026; FRED DGS2/5/10/30 before 1990; NY Fed ACM (https://www.newyorkfed.org/research/data_indicators/term-premia-tabs). Attribution: Source: U.S. Department of the Treasury, Daily Treasury Par Yield Curve Rates. Pre-1990: Board of Governors of the Federal Reserve System (US), Market Yield on U.S. Treasury Securities at constant maturity (DGS2, DGS5, DGS10, DGS30), retrieved from FRED, Federal Reserve Bank of St. Louis. Term premia: Federal Reserve Bank of New York, ACM Treasury term premia (Adrian, Crump and Moench); these are model estimates and not an official New York Fed estimate.
