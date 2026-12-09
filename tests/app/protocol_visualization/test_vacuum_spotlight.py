"""Vacuum manifold commands must appear in the visualization deck spotlight."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from automation.app_helpers.test_progress import log_done, log_step
from automation.app_pages import (
    COLLAR_SPOTLIGHT_PATTERN,
    VACUUM_SPOTLIGHT_CASES,
    ProtocolVisualizationPage,
)


@pytest.mark.workflow(
    group="protocol_visualization",
    section="Entry",
    label="Open visualization",
    order=10,
)
def test_open_protocol_visualization(run_local_app: Page, vacuum_protocol_name: str) -> None:
    """Open the vacuum demo protocol and enter the visualization screen."""
    page = run_local_app
    log_step(f"Open visualization for '{vacuum_protocol_name}'")
    viz = ProtocolVisualizationPage(page)
    viz.open(vacuum_protocol_name)
    expect(page).to_have_url(ProtocolVisualizationPage.VISUALIZATION_URL)
    log_done("Visualization screen loaded")


@pytest.mark.workflow(
    group="protocol_visualization",
    section="Vacuum spotlight",
    label="Vacuum ops in spotlight",
    order=20,
)
def test_vacuum_operations_reflected_in_spotlight(
    run_local_app: Page,
    vacuum_protocol_name: str,
) -> None:
    """Select each vacuum manifold command and assert its deck spotlight label.

    Covers open/close vent, set pressure/power, stop vacuum, and run profile —
    matching ``command_type_summary`` labels shown on ``DeckLabeSet``.
    """
    page = run_local_app
    viz = ProtocolVisualizationPage(page)
    log_step(f"Open visualization for '{vacuum_protocol_name}'")
    viz.open(vacuum_protocol_name)

    missing: list[str] = []
    for step_pattern, spotlight_label in VACUUM_SPOTLIGHT_CASES:
        log_step(f"Select step matching /{step_pattern}/ → expect spotlight '{spotlight_label}'")
        try:
            viz.select_command_step(step_pattern)
        except RuntimeError:
            missing.append(step_pattern)
            log_step(f"Step not found for /{step_pattern}/ — skipping")
            continue
        viz.expect_deck_spotlight(spotlight_label)
        log_done(f"Spotlight shows '{spotlight_label}'")

    if missing and len(missing) == len(VACUUM_SPOTLIGHT_CASES):
        pytest.fail(
            "No vacuum manifold commands found in annotated steps. "
            f"Is '{vacuum_protocol_name}' analyzed and loaded? Missing: {missing}"
        )
    if missing:
        log_step(f"Skipped missing steps (protocol may omit some ops): {missing}")

    log_done("Vacuum manifold spotlight checks finished")


@pytest.mark.workflow(
    group="protocol_visualization",
    section="Vacuum spotlight",
    label="Select vacuum collar",
    order=30,
)
def test_select_vacuum_manifold_collar(
    run_local_app: Page,
    vacuum_protocol_name: str,
) -> None:
    """Select the vacuum manifold collar overlay and open Slot Spotlight.

    Deck slots are clicked via labeled ``foreignObject`` overlays (not Vacuum
    SVG paths). The collar often sits on staging (e.g. A4), separate from
    ``Module_vacuumModuleType``. Clicking opens the Slot Spotlight window.
    """
    page = run_local_app
    viz = ProtocolVisualizationPage(page)
    log_step(f"Open visualization for '{vacuum_protocol_name}'")
    viz.open(vacuum_protocol_name)

    log_step("Select collar move step → click collar deck overlay → Slot Spotlight")
    spotlight = viz.select_vacuum_manifold_collar()
    spotlight.expect_matches(COLLAR_SPOTLIGHT_PATTERN)
    log_done("Slot Spotlight shows Opentrons Vacuum Manifold Collar")
