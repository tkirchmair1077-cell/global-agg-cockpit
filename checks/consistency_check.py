#!/usr/bin/env python3
"""P0 consistency check: schema, reasoning links, stale badges, internal links."""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

HREF_RE = re.compile(r"""href=["']([^"']+)["']""", re.I)
ID_RE = re.compile(r"""\bid=["']([^"']+)["']""", re.I)
FIELD_RE = re.compile(r"""data-field=["']([^"']+)["']""")
TILE_RE = re.compile(
    r"""data-tile=["']([^"']+)["'][^>]*data-status=["']([^"']+)["'][^>]*data-stale=["']([^"']+)["']""",
    re.I,
)


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        ad = dict(attrs)
        if "id" in ad:
            self.ids.add(ad["id"])
        if tag == "a" and "href" in ad:
            self.hrefs.append(ad["href"])
        if tag == "link" and "href" in ad:
            self.hrefs.append(ad["href"])


def fail(errors: list[str], msg: str) -> None:
    errors.append(msg)


def load_schema_validator() -> Draft202012Validator:
    tile = json.loads((DATA / "schema" / "tile.schema.json").read_text(encoding="utf-8"))
    tiles = json.loads((DATA / "schema" / "tiles.schema.json").read_text(encoding="utf-8"))
    registry = Registry().with_resources(
        [
            (tile["$id"], Resource.from_contents(tile, default_specification=DRAFT202012)),
            ("tile.schema.json", Resource.from_contents(tile, default_specification=DRAFT202012)),
        ]
    )
    return Draft202012Validator(tiles, registry=registry)


def is_external(href: str) -> bool:
    return href.startswith(("http://", "https://", "mailto:"))


def resolve_internal(page: Path, href: str) -> tuple[Path | None, str | None]:
    if href.startswith("#"):
        return page, href[1:]
    path_part, frag = (href.split("#", 1) + [None])[:2]
    if path_part == "":
        return page, frag
    target = (page.parent / path_part).resolve()
    try:
        target.relative_to(ROOT)
    except ValueError:
        return None, frag
    return target, frag


def html_pages() -> list[Path]:
    pages = [ROOT / "index.html"]
    pages.extend(sorted((ROOT / "reasoning").glob("*.html")))
    return [p for p in pages if p.name != "template.html"]


def main() -> int:
    errors: list[str] = []
    tiles_doc = json.loads((DATA / "tiles.json").read_text(encoding="utf-8"))
    fields_doc = json.loads((DATA / "fields.json").read_text(encoding="utf-8"))
    build_date = date.fromisoformat(tiles_doc["build_date"])
    tiles = tiles_doc["tiles"]

    validator = load_schema_validator()
    for err in validator.iter_errors(tiles_doc):
        fail(errors, f"schema: {err.message} at {'/'.join(str(p) for p in err.path)}")

    for tid, tile in tiles.items():
        if tile.get("id") != tid:
            fail(errors, f"tile key {tid} does not match id {tile.get('id')}")
        status = tile.get("status")
        if status in ("missing", "coming") and tile.get("value") is not None:
            fail(errors, f"{tid}: {status} tile has a value; missing/coming must be null")
        if status == "coming" and tile.get("coming_project") not in ("P1", "P2", "P3"):
            fail(errors, f"{tid}: coming tile must name P1, P2 or P3")
        if status == "live":
            if tile.get("value") is None or not tile.get("as_of"):
                fail(errors, f"{tid}: live tile missing value or as_of")
            age = (build_date - date.fromisoformat(tile["as_of"])).days
            tile["_stale"] = age > int(tile["max_age_days"])
        else:
            tile["_stale"] = False

    # Audited P2 files must stay byte-identical to the passed package
    expected_p2 = {
        "table.json": "af52a13c3cfc6ae516471346d9c24ad44d6b41d10d09b6cabf347b00e33f0c46",
        "table.csv": "545a49afa649dd4ae1f66d57cc5ecde421951b5c5ddbb7fbabfce9a6c4081619",
        "writeup.md": "dd3e699a701b997e52eafad4f379b92832ac9fa80fc77d0c78f03a0d4a1bb60c",
    }
    import hashlib
    for name, expected in expected_p2.items():
        path = DATA / "p2_fx_valuation" / name
        if not path.exists():
            fail(errors, f"missing audited P2 file {name}")
            continue
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != expected:
            fail(errors, f"P2 {name} sha256 {got} != audited {expected}")

    p2 = tiles.get("p2_fx_valuation")
    if not p2 or p2.get("status") != "live" or p2.get("value") is None:
        fail(errors, "p2_fx_valuation must be live")
    for ccy in ("usd", "eur", "jpy", "gbp", "chf", "aud", "nzd", "cad", "nok", "sek"):
        for base in ("chf", "usd"):
            tid = f"fxval_{ccy}_composite_{base}"
            tile = tiles.get(tid)
            if not tile or tile.get("status") != "live" or tile.get("confidence") != "d":
                fail(errors, f"{tid} must be a live derived composite")

    # Coming P1 and P3 must exist and carry no numbers
    for tid, project in (("p1_term_premium", "P1"), ("p3_curve_percentiles", "P3")):
        tile = tiles.get(tid)
        if not tile:
            fail(errors, f"missing coming tile {tid}")
            continue
        if tile.get("status") != "coming" or tile.get("value") is not None:
            fail(errors, f"{tid} must be coming with a null value")
        if tile.get("coming_project") != project:
            fail(errors, f"{tid} coming_project must be {project}")

    pages = html_pages()
    parsed: dict[Path, LinkParser] = {}
    for page in pages:
        if not page.exists():
            fail(errors, f"missing page {page.relative_to(ROOT)}")
            continue
        parser = LinkParser()
        parser.feed(page.read_text(encoding="utf-8"))
        parsed[page.resolve()] = parser
        text = page.read_text(encoding="utf-8")
        if 'name="viewport"' not in text:
            fail(errors, f"{page.relative_to(ROOT)}: missing viewport meta")
        if "nav class=\"topnav\"" not in text:
            fail(errors, f"{page.relative_to(ROOT)}: missing fixed top nav")
        if 'aria-current="page"' not in text:
            fail(errors, f"{page.relative_to(ROOT)}: current page is not marked in the nav")

    index = ROOT / "index.html"
    if index.exists():
        index_text = index.read_text(encoding="utf-8")
        present_fields = set(FIELD_RE.findall(index_text))
        for field in fields_doc["fields"]:
            fid = field["id"]
            reasoning = ROOT / field["reasoning"]
            if fid not in present_fields:
                fail(errors, f"cockpit field {fid} is not marked on index.html")
            if f'href="{field["reasoning"]}"' not in index_text:
                fail(errors, f"cockpit field {fid} does not link to {field['reasoning']}")
            if not reasoning.exists():
                fail(errors, f"reasoning page missing for {fid}: {field['reasoning']}")
        for needle in ("COMING", "p1_term_premium", "p2_fx_valuation", "p3_curve_percentiles", "Composite z vs CHF", "Composite z vs USD"):
            if needle not in index_text:
                fail(errors, f"index.html missing coming marker {needle}")
        # Coming cards must not contain a numeric market print
        for block in re.findall(r'data-status="coming".{0,400}', index_text, re.S):
            if re.search(r"\d+\.\d+", block):
                fail(errors, "a coming tile block contains a decimal number")

    # Stale badges: every rendered live tile past max-age must show STALE
    for page in pages:
        if not page.exists():
            continue
        text = page.read_text(encoding="utf-8")
        for tid, status, stale_flag in TILE_RE.findall(text):
            tile = tiles.get(tid)
            if not tile:
                fail(errors, f"{page.relative_to(ROOT)}: unknown tile {tid}")
                continue
            if status != tile["status"]:
                fail(errors, f"{page.relative_to(ROOT)}: tile {tid} status {status} != data {tile['status']}")
            expect_stale = "1" if tile.get("_stale") else "0"
            if stale_flag != expect_stale:
                fail(errors, f"{page.relative_to(ROOT)}: tile {tid} data-stale={stale_flag}, expected {expect_stale}")
            if tile.get("_stale"):
                # The STALE badge must appear in the same cell. Search nearby.
                idx = text.find(f'data-tile="{tid}"')
                window = text[idx : idx + 500] if idx >= 0 else ""
                if "STALE" not in window:
                    fail(errors, f"{page.relative_to(ROOT)}: stale tile {tid} has no STALE badge")

    # Internal links
    for page in pages:
        if page.resolve() not in parsed:
            continue
        parser = parsed[page.resolve()]
        for href in parser.hrefs:
            if is_external(href) or href.startswith("mailto:"):
                continue
            target, frag = resolve_internal(page, href)
            if target is None:
                fail(errors, f"{page.relative_to(ROOT)}: internal link escapes repo: {href}")
                continue
            if not target.exists():
                fail(errors, f"{page.relative_to(ROOT)}: broken internal link {href}")
                continue
            if frag:
                target_parser = parsed.get(target.resolve())
                if target_parser is None and target.suffix == ".html":
                    target_parser = LinkParser()
                    target_parser.feed(target.read_text(encoding="utf-8"))
                    parsed[target.resolve()] = target_parser
                if target_parser is not None and frag not in target_parser.ids:
                    fail(errors, f"{page.relative_to(ROOT)}: missing fragment #{frag} for {href}")

    # Licensed data must not appear as a live source
    blob = json.dumps(tiles_doc).lower()
    for banned in ("bloomberg", "ism manufacturing", "ice bofa oas"):
        # allowed in missing_reason / exclusion notes
        pass
    for tid, tile in tiles.items():
        src = (tile.get("source") or "").lower()
        if tile.get("status") == "live" and any(x in src for x in ("bloomberg", "ism", "ice bofa", "ice data")):
            fail(errors, f"{tid}: live tile uses a licensed source")

    if errors:
        print("CONSISTENCY CHECK FAILED")
        for e in errors:
            print(" -", e)
        return 1
    print(f"CONSISTENCY CHECK PASSED · {len(tiles)} tiles · {len(pages)} pages · build_date {build_date}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
