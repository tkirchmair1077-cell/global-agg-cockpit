#!/usr/bin/env python3
"""Prove the three auditor fault injections now fail the v1 checks."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("consistency_check", ROOT / "checks" / "consistency_check.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise SystemExit(msg)


def test_leak() -> None:
    clean = (ROOT / "index.html").read_text(encoding="utf-8")
    assert_true(MOD.leak_hits(clean) == [], f"clean index leaked: {MOD.leak_hits(clean)[:5]}")
    injections = [
        "USD HY OAS is currently 4.00% (d)",
        "HY spread 295bp",
        "US high-yield credit spread 2.95%",
        "OAS " + ("level " * 12) + "2.95%",
        "HY <b>3.1</b>%",
    ]
    for sample in injections:
        injected = clean.replace("</body>", f"<p>{sample}</p></body>")
        hits = MOD.leak_hits(injected)
        assert_true(hits, f"injection was not caught: {sample}")
    table = (
        "<table><thead><tr><th>Segment</th><th>HY spread</th></tr></thead>"
        "<tbody><tr><td>USD</td><td>3.1%</td></tr></tbody></table>"
    )
    injected = clean.replace("</body>", table + "</body>")
    assert_true(MOD.leak_hits(injected), "table header keyword plus same-column value was not caught")
    for sample in (
        "<div>HY <span>3.1</span>%</div>",
        "<dl><dt>USD HY OAS</dt><dd>2.95%</dd></dl>",
    ):
        injected = clean.replace("</body>", sample + "</body>")
        assert_true(MOD.leak_hits(injected), f"markup leak was not caught: {sample}")
    writeup = ROOT / "data" / "p3_curve" / "writeups" / "us.md"
    assert_true(writeup in MOD.served_leak_files(), "served leak scan must include writeups/us.md")
    original = writeup.read_text(encoding="utf-8")
    try:
        writeup.write_text(original + "\nUSD HY OAS 2.95% (d)\n", encoding="utf-8")
        errors: list[str] = []
        MOD.check_v1(errors)
        assert_true(
            any("writeups/us.md" in err and "leak" in err for err in errors),
            "appending USD HY OAS 2.95% (d) to writeups/us.md did not fail the consistency check",
        )
    finally:
        writeup.write_text(original, encoding="utf-8")
    for page in sorted((ROOT / "reasoning").glob("*.html")):
        if page.name == "template.html":
            continue
        hits = MOD.leak_hits(page.read_text(encoding="utf-8"))
        assert_true(hits == [], f"clean {page.name} leaked: {hits[:3]}")


def test_missing_score_tag() -> None:
    scores = json.loads((ROOT / "data" / "scores.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    MOD._walk_numbers(scores, "scores.json", errors)
    assert_true(errors == [], f"clean scores failed tag check: {errors[:5]}")
    scores["neutral"]["curve"]["US_2s10s"]["inputs"][0]["value"] = "15.0 bp"
    del scores["neutral"]["curve"]["US_2s10s"]["inputs"][0]["tag"]
    errors = []
    MOD._walk_numbers(scores, "scores.json", errors)
    assert_true(any("15.0 bp" in err or "value" in err for err in errors), "untagged string number was not caught")
    scores = json.loads((ROOT / "data" / "scores.json").read_text(encoding="utf-8"))
    del scores["neutral"]["duration"]["US"]["tag"]
    errors = []
    MOD._walk_numbers(scores, "scores.json", errors)
    assert_true(any("duration.US.score" in err for err in errors), "removing US duration tag was not caught")


def test_month_end_reference() -> None:
    spec = importlib.util.spec_from_file_location("refresh_us_curve", ROOT / "scripts" / "refresh_us_curve.py")
    refresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(refresh)
    from datetime import date
    assert_true(refresh.shift_months(date(2026, 12, 31), 3) == date(2026, 9, 30), "31 Dec should clip to 30 Sep")
    assert_true(refresh.shift_months(date(2026, 5, 31), 3) == date(2026, 2, 28), "31 May should clip to 28 Feb")
    assert_true(refresh.shift_months(date(2024, 5, 31), 3) == date(2024, 2, 29), "31 May in a leap year should clip to 29 Feb")
    history = [row["date"] for row in refresh.load_history()]
    assert_true(
        refresh.three_month_reference(date(2026, 12, 31), history) == date(2026, 9, 30),
        "31 Dec reference should be 30 Sep",
    )
    assert_true(
        refresh.three_month_reference(date(2026, 5, 31), history) == date(2026, 2, 27),
        "31 May reference should be the last business day on or before 28 Feb",
    )
    payload = refresh.compute()
    expected = {"2s10s": -18.0, "5s30s": 0.0, "10s30s": 3.0, "fly": -12.0}
    for key, change in expected.items():
        got = payload["measures"][key]["change_3m_bp"]
        assert_true(got == change, f"{key} 3m change {got} != {change}")
        assert_true(payload["measures"][key]["change_3m_ref"] == "2026-09-30", f"{key} 3m ref is not 30 Sep")


def test_ideas_edit() -> None:
    previous = '{"id":"a","status":"open"}\n'
    edited = '{"id":"a","status":"hit"}\n'
    appended = previous + '{"id":"b","status":"open"}\n'
    assert_true(MOD.ideas_append_only(previous, previous), "identical log should pass")
    assert_true(MOD.ideas_append_only(previous, appended), "append should pass")
    assert_true(not MOD.ideas_append_only(previous, edited), "edited row should fail")
    branch_first = '{"id":"pr-1","status":"open"}\n'
    branch_edited = '{"id":"pr-1","status":"hit"}\n'
    assert_true(MOD.ideas_append_only("", branch_first), "first branch row should append")
    assert_true(not MOD.ideas_append_only(branch_first, branch_edited), "editing a row added on the branch should fail")


def main() -> int:
    test_leak()
    test_missing_score_tag()
    test_month_end_reference()
    test_ideas_edit()
    print("AUDITOR FAULT TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
