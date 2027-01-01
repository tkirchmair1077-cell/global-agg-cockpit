# JGB curve: slopes and butterfly percentiles

**As of 25 Dec 2026. Staleness 6 days at 31 Dec 2026.** The 28–30 Dec curves were not yet in the MoF file when checked on 31 Dec.

Curve object: MoF JGB constant-maturity par yields as published, % p.a. (V). Semi-annual compound, constant-maturity basis (V, MoF Interest Rate Q&A). Slopes and percentiles (d).

| Measure | Level bp (d) | 1y pct (n) | 5y pct (n) | Full pct (n, from) | 3m change bp (d) |
|---|---|---|---|---|---|
| 2s10s | 87.3 | 5.4 (242) | 79.9 (1221) | 51.2 (10007, 1986) | −25.0 |
| 5s30s | 186.8 | 71.1 (242) | 86.5 (1221) | 94.4 (6691, 1999) | +17.9 |
| 10s30s | 126.7 | 86.4 (242) | 82.4 (1221) | 96.8 (6691, 1999) | +22.6 |
| 2s5s10s fly | −32.9 | 3.3 (242) | 0.7 (1221) | 21.0 (10007, 1986) | −15.6 |

Par yields 25 Dec: 2y 1.892, 5y 2.164, 10y 2.765, 30y 4.032 (V).

**Shape.** The curve is steep, mostly at the long end: 10s30s at 126.7bp is in the top 4% of its history since 1999, and 5s30s at 186.8bp in the top 6%. 2s10s at 87.3bp is instead in the bottom 6% of its one-year range after flattening 25bp in three months, though still high over five years. The fly at −32.9bp is at the 0.7th percentile of its five-year range: the 5y is very rich against 2y and 10y, the same richness behind the 24 Dec JGB butterfly idea.

**Drivers.** The 10 Dec 5y auction had a longer tail (1.4bp) and lower cover than October and November (V), which argues against auction demand as the cause of the richness (j). JSDA flows on file end in November. No Japanese term-premium series is on file.

**Caveats.** Par yields. Full history starts 1986 for 2s10s and the fly, 1999 for the 30y measures.

**Sources.** MoF `jgbcme_all.csv` and `jgbcme.csv`, unified in `/workspace/research/rates_ideas_refresh/2026-12-28/jpy/jgb_par_unified.csv`. Attribution: Source: Ministry of Finance, Japan. Compounding: MoF Interest Rate Q&A (`inputs_rm128/raw/mof_qa.htm`).
