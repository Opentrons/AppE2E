"""Calibration suite: Flex setup gate, progress banners, and timing table."""

from __future__ import annotations

import os
import sys

import pytest

from automation.app_helpers.test_progress import (
    make_suite_logstart,
    print_timing_table,
    safe_print,
)

pytest_runtest_logstart = make_suite_logstart("calibration")

_SKIP_PROMPT_ENV = "SKIP_FLEX_SETUP_PROMPT"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Tag calibration-suite tests. Headed runs record a per-test video."""
    marker = pytest.mark.calibration
    for item in items:
        nodeid = item.nodeid.replace("\\", "/")
        if "/calibration/" not in nodeid:
            continue
        if item.get_closest_marker("calibration") is None:
            item.add_marker(marker)


def _confirm_flex_setup(*, request: pytest.FixtureRequest) -> None:
    """Ask the operator to confirm physical Flex prep before destructive/calibration work."""
    if os.environ.get(_SKIP_PROMPT_ENV, "").strip().lower() in {"1", "true", "yes"}:
        safe_print(f"  -> Skipping Flex setup prompt ({_SKIP_PROMPT_ENV} set)")
        return

    prompt = (
        "\n"
        "Have you set up your Flex?\n"
        "  Please ensure your device is reset manually before calibration.\n"
        "  Recommended before calibration:\n"
        "  - Gripper calibrated (manual — not automated here)\n"
        "  - Modules attached, powered, and cool\n"
        "  - Calibration adapters + pipette probe ready\n"
        "  (Deck Configuration for HS / Temp / TC is checked before module calib)\n"
        "\n"
        "Continue? [y/N]: "
    )

    capmanager = request.config.pluginmanager.get_plugin("capturemanager")
    if capmanager is not None:
        capmanager.suspend_global_capture(in_=True)
    try:
        if not sys.stdin.isatty():
            pytest.exit(
                "Flex setup confirmation needs an interactive terminal. "
                f"Re-run headed with a TTY, or set {_SKIP_PROMPT_ENV}=1 to skip.",
                returncode=1,
            )
        answer = input(prompt).strip().lower()
    finally:
        if capmanager is not None:
            capmanager.resume_global_capture()

    if answer not in {"y", "yes"}:
        pytest.exit("Aborted: Flex not confirmed set up.", returncode=1)

    safe_print("  [ok] Flex setup confirmed")


@pytest.fixture(scope="session", autouse=True)
def confirm_flex_setup(request: pytest.FixtureRequest) -> None:
    """CLI gate once per calibration session: have you set up your Flex?"""
    _confirm_flex_setup(request=request)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Print the calibration timing table at the end of the session."""
    del session, exitstatus
    print_timing_table(title="CALIBRATION TIMING SUMMARY")
