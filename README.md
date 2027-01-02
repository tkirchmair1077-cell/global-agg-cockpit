# Global Agg Cockpit

Public decision cockpit for a Global Aggregate fixed-income manager. It covers duration, curve, FX, and government versus corporate credit. Each cockpit field links to a reasoning page.

This repository is the public cockpit. v1 adds a regime call, discretionary scores, hedges by regime, and an empty CIO ideas log. Licensed OAS levels and FCI scores stay off the site.

## Layout

```
index.html                 cockpit, rendered from data
reasoning/template.html    reasoning-page template
reasoning/*.html           one page per cockpit field; US duration is the first full page
data/schema/               JSON Schema for tiles
data/sources.json          public source inventory
data/fields.json           cockpit field → reasoning page
data/tiles.json            current tile values
data/snapshot/             last fetched public files and sha256
scripts/fetch_public.py    fetch public sources and write tiles
scripts/build.py           render HTML from data JSON
checks/consistency_check.py
assets/cockpit.css
```

## Data contract

Every tile carries `value`, `unit`, `as_of`, `source`, `source_url`, `confidence` (`V` verified / `U` unverified / `d` derived) and `owner`.

- Missing data is `null` and rendered as **n/a**. Values are never imputed.
- Rates and FX max-age is 7 days. A live value older than its max-age must show a **STALE** badge.
- P1 term premium is live: ACM and Kim-Wright 10Y, shown separately. ACM is the NY Fed refresh of 30 Dec 2026. The ex-US proxy is n/a.
- P3 curve percentiles are live for US, euro area, Japan and Switzerland. The committed curve tables are the public subset of audited d49afb43/b83450a8, with UK rows removed. The UK slot is n/a because its inputs are third-party and internal.
- P2 FX valuation is live: G10 composite z vs CHF and vs USD, positive = rich. PPP z uses 5 annual points and is indicative.
- This public repo uses no licensed credit, index-vendor, or survey data and no secrets.

## Build

```
pip install -r requirements.txt
python scripts/fetch_public.py
python scripts/build.py
python checks/consistency_check.py
```

CI rebuilds the pages from committed `data/tiles.json` and runs the consistency check. It does not fetch live markets, so a pull request stays reproducible.

## GitHub Pages

The deploy workflow publishes `main` with GitHub Actions. In the repository settings, Pages source must be **GitHub Actions**. After the first successful deploy the site is `https://tkirchmair1077-cell.github.io/global-agg-cockpit/`.

## What P0 does not do

- No composite scores or duration/curve/FX/credit stances
- No composite scores
- No trade-ideas log (P8)
- No licensed credit OAS or FCI
- Reasoning pages other than US duration are P0 stubs with live inputs where a public series exists

Research only. Not investment advice.
