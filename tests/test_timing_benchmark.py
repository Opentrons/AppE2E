"""Unit tests for golden timing compare (informational deltas only)."""

from __future__ import annotations

from automation.app_helpers.test_progress import TestTiming, reset_timing_report
from automation.app_helpers.timing_benchmark import (
    _format_delta,
    compare_to_baseline,
    format_baseline_label,
    format_vs_golden,
    timings_to_payload,
)


def test_compare_reports_faster_and_slower_without_pass_fail() -> None:
    reset_timing_report()
    actual = [
        TestTiming(name="fast", nodeid="t::fast", wall_seconds=8.0, status="passed"),
        TestTiming(name="slow", nodeid="t::slow", wall_seconds=20.0, status="passed"),
        TestTiming(name="same", nodeid="t::same", wall_seconds=10.0, status="passed"),
    ]
    baseline = timings_to_payload(
        [
            TestTiming(name="fast", nodeid="t::fast", wall_seconds=10.0),
            TestTiming(name="slow", nodeid="t::slow", wall_seconds=10.0),
            TestTiming(name="same", nodeid="t::same", wall_seconds=10.0),
        ],
        app_release="10.2.0-alpha.15",
    )
    deltas = compare_to_baseline(actual, baseline)
    by_name = {d.name: d for d in deltas}
    assert "faster" in _format_delta(by_name["fast"])
    assert "slower" in _format_delta(by_name["slow"])
    assert _format_delta(by_name["same"]) == "same"
    assert "10.2.0-alpha.15" in format_baseline_label(baseline)


def test_compare_skips_tests_missing_from_baseline() -> None:
    actual = [TestTiming(name="new", nodeid="t::new", wall_seconds=5.0)]
    baseline = timings_to_payload([])
    assert compare_to_baseline(actual, baseline) == []


def test_payload_records_app_release() -> None:
    payload = timings_to_payload(
        [TestTiming(name="t", nodeid="n::t", wall_seconds=1.0)],
        app_release="10.2.0-alpha.15",
    )
    assert payload["app_release"] == "10.2.0-alpha.15"
    assert format_baseline_label(payload).startswith("app 10.2.0-alpha.15")


def test_format_vs_golden_for_ui_cards() -> None:
    assert "faster than golden (18.6s)" in format_vs_golden(13.1, 18.6)
    assert "slower than golden (1.0s)" in format_vs_golden(2.0, 1.0)
    assert format_vs_golden(10.0, 10.0) == "same as golden (10.0s)"
