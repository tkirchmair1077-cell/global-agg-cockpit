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
    injected = clean.replace("</body>", "<p>USD HY OAS 2.95%</p></body>")
    hits = MOD.leak_hits(injected)
    assert_true(any("2.95" in hit for hit in hits), "OAS 2.95% injection was not caught")


def test_missing_score_tag() -> None:
    scores = json.loads((ROOT / "data" / "scores.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    MOD._walk_numbers(scores, "scores.json", errors)
    assert_true(errors == [], f"clean scores failed tag check: {errors[:5]}")
    del scores["neutral"]["duration"]["US"]["tag"]
    errors = []
    MOD._walk_numbers(scores, "scores.json", errors)
    assert_true(any("duration.US.score" in err for err in errors), "removing US duration tag was not caught")


def test_ideas_edit() -> None:
    previous = '{"id":"a","status":"open"}\n'
    edited = '{"id":"a","status":"hit"}\n'
    appended = previous + '{"id":"b","status":"open"}\n'
    assert_true(MOD.ideas_append_only(previous, previous), "identical log should pass")
    assert_true(MOD.ideas_append_only(previous, appended), "append should pass")
    assert_true(not MOD.ideas_append_only(previous, edited), "edited row should fail")


def main() -> int:
    test_leak()
    test_missing_score_tag()
    test_ideas_edit()
    print("AUDITOR FAULT TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
