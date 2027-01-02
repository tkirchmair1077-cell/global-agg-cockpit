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
    pages = [ROOT / "index.html", ROOT / "allocation.html"]
    pages.extend(sorted((ROOT / "reasoning").glob("*.html")))
    return [p for p in pages if p.name != "template.html"]


TAG_KEYS = {
    "tag",
    "call_tag",
    "value_tag",
    "pct_tag",
    "level_tag",
    "change_tag",
    "threshold_tag",
    "sessions_tag",
    "window_tag",
    "status_tag",
    "overall_tag",
    "cost_tag",
    "sizing_tag",
    "invalidation_tag",
    "source_tag",
    "first_target_tag",
    "trailing_stop_tag",
    "pnl_price_tag",
    "pnl_carry_tag",
}


def _walk_numbers(obj, path: str, errors: list[str]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            numeric_string = isinstance(value, str) and re.search(r"[-+]?\d+(?:\.\d+)?\s*(?:%|bp|bps|basis points)\b", value)
            if (isinstance(value, (int, float)) and not isinstance(value, bool)) or numeric_string:
                if "tag" not in obj and f"{key}_tag" not in obj:
                    fail(errors, f"{path}.{key}: numeric field has no tag key")
        for k, v in obj.items():
            _walk_numbers(v, f"{path}.{k}", errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk_numbers(v, f"{path}[{i}]", errors)


LEAK_KEYWORDS = (
    re.compile(r"credit spread", re.I),
    re.compile(r"high-yield", re.I),
    re.compile(r"high yield", re.I),
    re.compile(r"\bOAS\b", re.I),
    re.compile(r"\bspread\b", re.I),
    re.compile(r"\bHY\b", re.I),
    re.compile(r"\bIG\b", re.I),
    re.compile(r"\bFCI\b", re.I),
    re.compile(r"\bMOVE\b", re.I),
    re.compile(r"\bVIX\b", re.I),
)
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\+\d{2}:\d{2})?)?")
NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_.])[-+]?\d+(?:\.\d+)?\s*(?:%|bps|bp|basis points)?(?![A-Za-z0-9])",
    re.I,
)


def visible_text(text: str) -> str:
    import html as html_lib
    text = re.sub(r"<svg[\s\S]*?</svg>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return html_lib.unescape(text)


def trigger_sentences() -> list[str]:
    regime = json.loads((DATA / "regime.json").read_text(encoding="utf-8"))
    rules = [
        regime["triggers"]["risk_off"]["rule"],
        regime["triggers"]["risk_on"]["rule"],
    ]
    rendered = []
    for rule in rules:
        rendered.append(rule)
        rendered.append(rule.replace("<", "&lt;").replace(">", "&gt;"))
    return rendered


def _strip_tags(fragment: str) -> str:
    import html as html_lib
    return html_lib.unescape(re.sub(r"<[^>]+>", "", fragment))


def _table_units(text: str) -> list[str]:
    """Header cell plus the body cell in the same column, and each full row."""
    units = []
    for table in re.findall(r"<table[\s\S]*?</table>", text, flags=re.I):
        rows = re.findall(r"<tr[\s\S]*?</tr>", table, flags=re.I)
        parsed = []
        for row in rows:
            cells = re.findall(r"<t[hd][^>]*>([\s\S]*?)</t[hd]>", row, flags=re.I)
            parsed.append([_strip_tags(cell).strip() for cell in cells])
        if not parsed:
            continue
        headers = parsed[0]
        units.append(" ".join(headers))
        for row in parsed[1:]:
            for header, cell in zip(headers, row):
                units.append(f"{header} {cell}".strip())
    return units


BLOCK_TAGS = {
    "p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "figcaption",
    "blockquote", "div", "span", "section", "details", "summary", "dl", "dt", "dd",
    "article",
}


class _VisibleBlockParser(HTMLParser):
    """Join sibling and nested markup into visible text for each block."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.blocks: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"script", "style"}:
            self._skip += 1
            return
        if tag in BLOCK_TAGS:
            self.stack.append({"tag": tag, "parts": [], "has_table": False})
        if tag == "table":
            for node in self.stack:
                node["has_table"] = True

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1
            return
        if tag not in BLOCK_TAGS or not self.stack:
            return
        # Close the nearest matching block, folding any unclosed inner blocks into it.
        idx = len(self.stack) - 1
        while idx >= 0 and self.stack[idx]["tag"] != tag:
            idx -= 1
        if idx < 0:
            return
        while len(self.stack) > idx:
            node = self.stack.pop()
            text = re.sub(r"\s+", " ", " ".join(node["parts"])).strip()
            if text:
                # A wrapper around a table is not one sentence: cells stay separate units.
                # Section, details, and nested divs without a table are joined.
                if not node.get("has_table"):
                    self.blocks.append(text)
                if self.stack:
                    self.stack[-1]["parts"].append(text)

    def handle_data(self, data):
        if self._skip:
            return
        if self.stack:
            self.stack[-1]["parts"].append(data)
        elif data.strip():
            self.blocks.append(data.strip())


def flatten_json_lines(obj, prefix: str = "") -> list[str]:
    """Flatten JSON to 'key: value' lines, including nested keys and sibling joins."""
    lines: list[str] = []
    if isinstance(obj, dict):
        sibling = []
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, (dict, list)):
                lines.extend(flatten_json_lines(value, path))
                sibling.append(f"{key}: …")
            else:
                rendered = "" if value is None else str(value)
                lines.append(f"{key}: {rendered}")
                sibling.append(f"{key}: {rendered}")
        if sibling:
            # Sibling join catches a keyword in one field and a level in another.
            # Bare integers (ages, scores, counts) are not treated as licensed levels here.
            joined = " ".join(sibling)
            if re.search(r"\d+(?:\.\d+)?\s*(?:%|bps|bp|basis points)", joined, re.I):
                lines.append(joined)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            path = f"{prefix}[]" if prefix else "[]"
            lines.extend(flatten_json_lines(value, path))
    else:
        rendered = "" if obj is None else str(obj)
        lines.append(f"{prefix}: {rendered}" if prefix else rendered)
    return lines


def extract_visible_text(text: str) -> list[str]:
    """Single text-extraction pass used by the leak and vendor scans."""
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = None
        if payload is not None:
            return flatten_json_lines(payload)
    if "<" not in text:
        return [text]
    parser = _VisibleBlockParser()
    parser.feed(text)
    parser.close()
    units = _table_units(text)
    units.extend(parser.blocks)
    if not units:
        units.append(visible_text(text))
    return [u for u in units if u and u.strip()]


def leak_units(text: str) -> list[str]:
    """Return visible block text, table column pairs, flattened JSON, or plain text."""
    return extract_visible_text(text)


def served_leak_files() -> list[Path]:
    """HTML pages plus every served markdown, JSON, CSV, TXT, and SVG file."""
    files = [ROOT / "index.html", ROOT / "allocation.html", *sorted((ROOT / "reasoning").glob("*.html"))]
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if any(part in {".git", "_site", "__pycache__"} for part in path.parts):
            continue
        if path.suffix.lower() in {".md", ".json", ".csv", ".jsonl", ".txt", ".svg"}:
            files.append(path)
    seen = set()
    ordered = []
    for path in files:
        if path not in seen:
            seen.add(path)
            ordered.append(path)
    return ordered


BLOOMBERG_INDEX_RE = re.compile(
    r"Bloomberg\s+(?:Global Aggregate|Global Treasury|U\.S\. MBS|China Treasury(?:\s*\+\s*Policy Bank)?|"
    r"AusBond|Euro Corporate|Global Aggregate US Treasury)(?:\s+[A-Za-z0-9+./&%-]+){0,8}(?:\s+Index)?",
    re.I,
)


def vendor_hits(text: str) -> list[str]:
    """Fail on internal vendor names in served output. Bloomberg is allowed only in index names."""
    hits = []
    for unit in extract_visible_text(text):
        if re.search(r"Deutsche Bank", unit, re.I):
            hits.append("Deutsche Bank")
        if re.search(r"\bDB\b", unit):
            hits.append("DB")
        if re.search(r"\bISM\b", unit):
            hits.append("ISM")
        if re.search(r"\bANFCI\b", unit):
            hits.append("ANFCI")
        elif re.search(r"\bNFCI\b", unit):
            hits.append("NFCI")
        masked = BLOOMBERG_INDEX_RE.sub(" ", unit)
        if re.search(r"Bloomberg", masked, re.I):
            hits.append("Bloomberg")
    # Preserve order, drop duplicates.
    out = []
    for hit in hits:
        if hit not in out:
            out.append(hit)
    return out


SPREAD_DURATION_RE = re.compile(r"spread[\s_-]*duration", re.I)


def spread_duration_years_window(window: str) -> bool:
    """Allow a duration in years next to 'spread duration'. Licensed spread levels stay blocked."""
    spans = [match.span() for match in SPREAD_DURATION_RE.finditer(window)]
    if not spans:
        return False
    if re.search(r"%|\bbps?\b|\bOAS\b", window, re.I):
        return False
    for cre in LEAK_KEYWORDS:
        for match in cre.finditer(window):
            if not any(start <= match.start() and match.end() <= end for start, end in spans):
                return False
    return True


OFFICIAL_NAME_ALLOWLIST = (
    "iShares $ High Yield Corp Bond UCITS ETF",
    "iShares € High Yield Corp Bond UCITS ETF",
    "ProShares Short High Yield",
)


def mask_official_names(text: str) -> str:
    """Hide exact official ETF names so the leak probe still catches other High Yield wording."""
    for name in OFFICIAL_NAME_ALLOWLIST:
        text = text.replace(name, "OFFICIAL ETF NAME")
    return text


def leak_hits(text: str) -> list[str]:
    masked = mask_official_names(text)
    for sentence in trigger_sentences():
        masked = masked.replace(sentence, " ")
    hits = []
    for node in leak_units(masked):
        cleaned = DATE_RE.sub(" ", node)
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        for sentence in sentences:
            if not any(cre.search(sentence) for cre in LEAK_KEYWORDS):
                continue
            # Whole sentence, and also a 120-character window around each keyword.
            windows = [sentence]
            for cre in LEAK_KEYWORDS:
                for match in cre.finditer(sentence):
                    start = max(0, match.start() - 120)
                    end = min(len(sentence), match.end() + 120)
                    windows.append(sentence[start:end])
            for window in windows:
                if spread_duration_years_window(window):
                    continue
                for num in NUMBER_RE.findall(window):
                    hits.append(f"{window.strip()[:80]} :: {num.strip()}")
                    break
                if hits and hits[-1].startswith(window.strip()[:80]):
                    break
    return hits


HTML_TAG_RE = re.compile(
    r"(?:conf-V\">V|conf-d\">d|conf-U\">U|\(V|\(d|\(U|\bV\b|\bd\b|\bU\b)"
)
HTML_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_./-])[-+]?\d+(?:\.\d+)?%?(?![A-Za-z0-9])")


def html_untagged_numbers(text: str) -> list[str]:
    missing = []
    blocks = re.split(r"(?=<section|<div class=\"card)", text)
    for block in blocks:
        missing.extend(_untagged_in_block(block))
    return missing


def _untagged_in_block(text: str) -> list[str]:
    block_tagged = bool(re.search(r"conf conf-[VdU]|\([VdU]\)", text))
    stripped = re.sub(r"<svg[\s\S]*?</svg>", " ", text, flags=re.I)
    stripped = re.sub(r"<[^>]+>", " ", stripped)
    stripped = DATE_RE.sub(" ", stripped)
    missing = []
    if block_tagged:
        return missing
    for match in HTML_NUMBER_RE.finditer(stripped):
        after = stripped[match.end() : match.end() + 3]
        token = match.group(0)
        monthish = stripped[match.end() : match.end() + 12]
        if after.startswith(" ·") or re.fullmatch(r"(?:19|20)\d{2}", token):
            continue
        if re.match(r"\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", monthish):
            continue
        if re.fullmatch(r"\d{1,2}", token) and re.search(r"\d{1,2}:\d{2}", stripped[max(0, match.start() - 3) : match.end() + 6]):
            continue
        start = stripped.rfind(".", 0, match.start())
        end = stripped.find(".", match.end())
        sentence = stripped[start + 1 : end if end >= 0 else len(stripped)]
        window = stripped[max(0, match.start() - 24) : match.end() + 64]
        if not HTML_TAG_RE.search(window) and not HTML_TAG_RE.search(sentence):
            missing.append(token)
    return missing


def ideas_append_only(previous: str, current: str) -> bool:
    prev_lines = [ln for ln in previous.splitlines() if ln.strip()]
    cur_lines = [ln for ln in current.splitlines() if ln.strip()]
    return cur_lines[: len(prev_lines)] == prev_lines and len(cur_lines) >= len(prev_lines)


def ideas_branch_append_only() -> bool:
    import subprocess

    try:
        base = subprocess.check_output(
            ["git", "merge-base", "HEAD", "origin/main"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        try:
            base = subprocess.check_output(
                ["git", "merge-base", "HEAD", "main"],
                cwd=ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except Exception:
            return False
    commits = subprocess.check_output(
        ["git", "rev-list", "--reverse", f"{base}..HEAD"],
        cwd=ROOT,
        text=True,
    ).split()
    previous = ""
    try:
        previous = subprocess.check_output(
            ["git", "show", f"{base}:data/ideas_log.jsonl"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        previous = ""
    for commit in commits:
        try:
            current = subprocess.check_output(
                ["git", "show", f"{commit}:data/ideas_log.jsonl"],
                cwd=ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            current = ""
        if not ideas_append_only(previous, current):
            return False
        previous = current
    working = (DATA / "ideas_log.jsonl").read_text(encoding="utf-8") if (DATA / "ideas_log.jsonl").exists() else ""
    return ideas_append_only(previous, working)


def latest_ideas_baseline() -> str | None:
    import subprocess

    for ref in ("origin/main", "main"):
        try:
            base = subprocess.check_output(
                ["git", "merge-base", "HEAD", ref],
                cwd=ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
        except Exception:
            continue
        try:
            return subprocess.check_output(
                ["git", "show", f"{base}:data/ideas_log.jsonl"],
                cwd=ROOT,
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            return ""
    return None


def check_v1(errors: list[str]) -> None:
    required = [
        DATA / "regime.json",
        DATA / "scores.json",
        DATA / "hedges.json",
        DATA / "desk_ideas.json",
        DATA / "ideas_log.jsonl",
        ROOT / "reasoning" / "regime.html",
        ROOT / "reasoning" / "track-record.html",
    ]
    for path in required:
        if not path.exists():
            fail(errors, f"missing v1 file {path.relative_to(ROOT)}")

    for name in ("regime.json", "scores.json", "hedges.json", "desk_ideas.json"):
        path = DATA / name
        if path.exists():
            _walk_numbers(json.loads(path.read_text(encoding="utf-8")), name, errors)

    log_path = DATA / "ideas_log.jsonl"
    current_lines = []
    if log_path.exists():
        current_lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        for i, line in enumerate(current_lines, 1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                fail(errors, f"ideas_log.jsonl line {i} is not JSON")
                continue
            _walk_numbers(row, f"ideas_log.jsonl:{i}", errors)

    baseline = latest_ideas_baseline()
    current_log = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    if baseline is None:
        fail(errors, "ideas_log.jsonl baseline missing: need merge-base with main")
    elif not ideas_append_only(baseline, current_log):
        fail(errors, "ideas_log.jsonl is append-only; an existing row was modified or removed")
    if not ideas_branch_append_only():
        fail(errors, "ideas_log.jsonl changed a row that was already committed on this branch")

    regime = json.loads((DATA / "regime.json").read_text(encoding="utf-8"))
    if regime.get("call") != "NEUTRAL":
        fail(errors, "regime call must be NEUTRAL")
    if regime.get("tilt") != "bear-rates / credit-beta risk":
        fail(errors, "regime tilt must be the revised bear-rates / credit-beta risk")
    scores = json.loads((DATA / "scores.json").read_text(encoding="utf-8"))
    if scores["neutral"]["duration"]["US"]["score"] != -1:
        fail(errors, "US duration score must be -1")
    if scores["neutral"]["curve"]["US_2s10s"]["score"] != 0:
        fail(errors, "US 2s10s score must be 0")
    refresh_path = DATA / "us_curve_refresh.json"
    if not refresh_path.exists():
        fail(errors, "missing data/us_curve_refresh.json")
    else:
        import importlib.util
        spec = importlib.util.spec_from_file_location("refresh_us_curve", ROOT / "scripts" / "refresh_us_curve.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        recomputed = mod.compute()
        committed = json.loads(refresh_path.read_text(encoding="utf-8"))
        if committed["measures"] != recomputed["measures"]:
            fail(errors, "us_curve_refresh.json does not match recomputation from ust_curve_history.csv")
        tiles_doc = json.loads((DATA / "tiles.json").read_text(encoding="utf-8"))
        for measure, slug in (("2s10s", "2s10s"), ("5s30s", "5s30s"), ("10s30s", "10s30s"), ("fly", "fly")):
            m = recomputed["measures"][measure]
            expect = {
                f"p3_us_{slug}_bp": m["level_bp"],
                f"p3_us_{slug}_pct1y": m["pct_1y"],
                f"p3_us_{slug}_pct5y": m["pct_5y"],
                f"p3_us_{slug}_pctfull": m["pct_full"],
            }
            for tid, value in expect.items():
                tile = tiles_doc["tiles"].get(tid) or {}
                if tile.get("value") != value or tile.get("as_of") != "2026-12-31":
                    fail(errors, f"{tid} must match the 2026-12-31 US curve refresh")
    stamp = json.loads((DATA / "build_stamp.json").read_text(encoding="utf-8"))["built_at"]
    manifest = json.loads((DATA / "snapshot" / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("built_at") != stamp or manifest.get("fetched_at") != stamp:
        fail(errors, "manifest timestamps must equal the build stamp")
    index_text = (ROOT / "index.html").read_text(encoding="utf-8")
    if index_text.count(stamp) < 2:
        fail(errors, "index header and footer must use the build stamp")
    if scores["neutral"]["credit"]["HY"]["score"] != -2:
        fail(errors, "HY score must be -2")
    if scores["neutral"]["duration"]["UK"]["score"] is not None:
        fail(errors, "UK duration must be U")
    risk_off_fx = " ".join(scores["risk_off_flip"]["fx"]["pairs"])
    if "CHF/NOK" in risk_off_fx or "NOK" in risk_off_fx:
        fail(errors, "risk-off FX must drop CHF/NOK")
    if "CHF/USD" not in risk_off_fx or "JPY/USD" not in risk_off_fx:
        fail(errors, "risk-off FX must be long CHF/USD and JPY/USD")

    public_files = [ROOT / "index.html", *sorted((ROOT / "reasoning").glob("*.html"))]
    public_files += [DATA / n for n in ("regime.json", "scores.json", "hedges.json", "desk_ideas.json", "ideas_log.jsonl")]
    banned = (
        "-1.40",
        "-1.56",
        "3.56",
        "100.29",
        "BAMLH0A0HYM2",
        "BAMLC0A0CM",
    )
    for path in public_files:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for needle in banned:
            if needle in text:
                fail(errors, f"{path.relative_to(ROOT)}: licensed or FCI numeric level {needle} is not allowed")
    for path in served_leak_files():
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for hit in leak_hits(text):
            fail(errors, f"{path.relative_to(ROOT)}: licensed proximity leak: {hit}")
        for hit in vendor_hits(text):
            fail(errors, f"{path.relative_to(ROOT)}: vendor or internal name {hit} is not allowed")
        if path.suffix != ".html":
            continue
        if path.name == "template.html":
            continue
        if "Views, not advice" not in text:
            fail(errors, f"{path.relative_to(ROOT)}: missing Views, not advice")
        if path.suffix == ".html" and path.name != "template.html":
            missing = html_untagged_numbers(text)
            if missing:
                fail(errors, f"{path.relative_to(ROOT)}: untagged rendered numbers {missing[:8]}")
        if path.suffix == ".html" and 'class="sc"' in text:
            for score_html in re.findall(r'<span class="sc">[^<]+</span>(.{0,40})', text):
                if "conf conf-" not in score_html:
                    fail(errors, f"{path.relative_to(ROOT)}: rendered score has no V/d/U tag")

    index = (ROOT / "index.html").read_text(encoding="utf-8")
    for needle in (
        "NEUTRAL",
        "bear-rates / credit-beta risk",
        "No CIO ideas issued yet",
        "Desk ideas referenced",
        "RECEIVED 2027-01-02 from Andy Constan Bot",
        "reasoning/regime.html",
        "reasoning/track-record.html",
    ):
        if needle not in index:
            fail(errors, f"index.html missing {needle}")
    if "CHF/NOK" in (ROOT / "reasoning" / "regime.html").read_text(encoding="utf-8") and "dropped" not in (DATA / "hedges.json").read_text(encoding="utf-8"):
        fail(errors, "CHF/NOK must not remain the risk-off hedge")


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

    expected_p1 = {
        "tile.json": "cf43e5216ade906d2b4cf4ab67e7457d7a87fb5dcd484c81da5c4e872bddc23d",
        "writeup.md": "865ab87fbd5b2f8d7ab882dfb7809b608d3568a78f0e3c8314a99520a2cf511a",
        "term_premium_acm_kw_2y.png": "19ed07031b289e4f949f89c28aa7c88f839c99661d2c8ec7b7864f645f9aa31c",
        "term_premium_acm_kw_2y.svg": "1eacacfc4079a4d572d2817a88f971d679f87af08ef227bd18b0e2d6232bc033",
    }
    for name, expected in expected_p1.items():
        path = DATA / "p1_term_premium" / name
        if not path.exists():
            fail(errors, f"missing audited P1 file {name}")
            continue
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != expected:
            fail(errors, f"P1 {name} sha256 {got} != audited {expected}")

    # Public subset of audited d49afb43/b83450a8. UK rows are not committed.
    expected_p3 = {
        "curve_table.csv": "3ec2b2845ad93f2cc87f158986664d023cdb05975266e4f81c98c9aec8e32fed",
        "curve_table.json": "1649a9009b5df9618357afe5aac4d6b6f5d64b44a090a9432fd36fc4929acb15",
    }
    for name, expected in expected_p3.items():
        path = DATA / "p3_curve" / name
        if not path.exists():
            fail(errors, f"missing public P3 file {name}")
            continue
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != expected:
            fail(errors, f"P3 {name} sha256 {got} != public subset {expected}")
    note = DATA / "p3_curve" / "PUBLIC_SUBSET.md"
    if not note.exists():
        fail(errors, "missing P3 public-subset note")
    else:
        note_text = note.read_text(encoding="utf-8")
        for needle in (
            "public subset of audited d49afb43/b83450a8",
            "paths scrubbed",
            "d49afb43157349a5ef856611a26b130aab0f5e0222eefca640bea80b63c41410",
            "b83450a8d0ad6252d16018d8b7e22096546f54ff0b72a14d9584a66c7d5f0fcf",
        ):
            if needle not in note_text:
                fail(errors, f"P3 public-subset note missing {needle}")

    # Internal UK/GB curve values must not appear anywhere under data/.
    uk_curve_markers = (
        '"market": "UK"',
        '"market": "GB"',
        '"UK": {',
        '"GB": {',
        "GLC nominal",
        "gilt curve",
    )
    for path in sorted(DATA.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg", ".webp"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT)
        if path.name in {"regime.json", "scores.json", "hedges.json", "desk_ideas.json", "ideas_log.jsonl"}:
            continue
        if path.name == "curve_table.csv":
            for line in text.splitlines()[1:]:
                market = line.split(",", 1)[0]
                if market in ("UK", "GB"):
                    fail(errors, f"{rel}: UK/GB curve row is not allowed in data/")
        for marker in uk_curve_markers:
            if marker in text:
                fail(errors, f"{rel}: UK/GB curve value marker {marker!r} is not allowed in data/")
    curve_doc = json.loads((DATA / "p3_curve" / "curve_table.json").read_text(encoding="utf-8"))
    for market in curve_doc.get("markets", {}):
        if market in ("UK", "GB"):
            fail(errors, f"curve_table.json still contains market {market}")
    for tid, tile in tiles.items():
        if tid.startswith(("p3_uk_", "p3_gb_")) and tile.get("value") is not None:
            fail(errors, f"{tid}: UK/GB curve value must not appear in data/")

    p1 = tiles.get("p1_term_premium")
    if not p1 or p1.get("status") != "live" or p1.get("value") is None:
        fail(errors, "p1_term_premium must be live")
    acm = tiles.get("p1_acm_tp10_level") or {}
    if acm.get("display") != "0.712%" or acm.get("as_of") != "2026-12-30" or acm.get("confidence") != "V":
        fail(errors, "ACM 10Y term premium must be the refreshed 0.712% on 2026-12-30 (V)")
    acm_chg = tiles.get("p1_acm_tp10_3m_change") or {}
    if acm_chg.get("display") != "-17.3 bp" or acm_chg.get("confidence") != "d":
        fail(errors, "ACM 3-month change must be the refreshed -17.3 bp (d)")
    kw = tiles.get("p1_kw_tp10_level") or {}
    if kw.get("display") != "0.897%" or kw.get("as_of") != "2026-12-24" or kw.get("confidence") != "V":
        fail(errors, "Kim-Wright 10Y term premium must be 0.897% on 2026-12-24 (V)")
    kw_chg = tiles.get("p1_kw_tp10_3m_change") or {}
    if kw_chg.get("display") != "-12.9 bp" or kw_chg.get("confidence") != "d":
        fail(errors, "Kim-Wright 3-month change must be -12.9 bp (d)")
    exus = tiles.get("p1_exus_proxy") or {}
    if exus.get("status") != "missing" or exus.get("value") is not None or exus.get("confidence") != "U":
        fail(errors, "ex-US term premium proxy must be n/a (U)")

    p3 = tiles.get("p3_curve_percentiles")
    if not p3 or p3.get("status") != "live" or p3.get("value") is None:
        fail(errors, "p3_curve_percentiles must be live")
    for market in ("us", "ea", "jp", "ch"):
        for measure in ("2s10s", "5s30s", "10s30s", "fly"):
            tid = f"p3_{market}_{measure}_bp"
            tile = tiles.get(tid)
            if not tile or tile.get("status") != "live" or tile.get("confidence") != "d":
                fail(errors, f"{tid} must be a live derived curve level")
    uk = tiles.get("p3_uk_curve") or {}
    if uk.get("status") != "missing" or uk.get("value") is not None:
        fail(errors, "UK P3 curve must be n/a")
    if any(tid.startswith("p3_uk_") and tid != "p3_uk_curve" for tid in tiles):
        fail(errors, "UK P3 curve numbers must not be published as tiles")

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
        for needle in (
            "p1_term_premium",
            "p2_fx_valuation",
            "p3_curve_percentiles",
            "Composite z vs CHF",
            "Composite z vs USD",
            "0.712%",
            "0.897%",
            "-17.3 bp",
            "-12.9 bp",
            "Source: SNB (data.snb.ch), non-commercial use",
            "Federal Reserve Bank of New York (ACM)",
            "Federal Reserve Board (Kim-Wright)",
        ):
            if needle not in index_text:
                fail(errors, f"index.html missing {needle}")
        if "COMING" in index_text:
            fail(errors, "index.html still marks a tile COMING")
        uk_page = (ROOT / "reasoning" / "curve_uk.html").read_text(encoding="utf-8")
        if "third-party and internal" not in uk_page or "n/a" not in uk_page:
            fail(errors, "UK curve page must say the P3 slot is n/a")
        if "GLC nominal" in uk_page or "GLC nominal" in index_text:
            fail(errors, "UK curve figures must not be published")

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
                # The Global Treasury page is published by a separate change.
                if target == (ROOT / "treasury" / "index.html").resolve():
                    continue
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

    # Site output must not contain internal box paths.
    site_files = [ROOT / "index.html", *sorted((ROOT / "reasoning").glob("*.html")), *sorted((ROOT / "assets").glob("*"))]
    site_files.extend(p for p in sorted(DATA.rglob("*")) if p.is_file())
    for path in site_files:
        if path.name == "template.html" or not path.is_file():
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "/workspace/" in text:
            fail(errors, f"{path.relative_to(ROOT)}: site output contains /workspace/")

    check_v1(errors)
    sys.path.insert(0, str(ROOT / "checks"))
    from allocation_checks import check_allocation
    check_allocation(errors)

    if errors:
        print("CONSISTENCY CHECK FAILED")
        for e in errors:
            print(" -", e)
        return 1
    print(f"CONSISTENCY CHECK PASSED · {len(tiles)} tiles · {len(pages)} pages · build_date {build_date}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
