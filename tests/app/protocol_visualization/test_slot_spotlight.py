"""Generic Slot Spotlight reviewer coverage (any protocol with occupied deck slots)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from playwright.sync_api import Page

from automation.app_helpers.test_progress import log_done, log_step
from automation.app_pages import ProtocolVisualizationPage


@pytest.mark.workflow(
    group="protocol_visualization",
    section="Slot Spotlight",
    label="Inspect all deck slots",
    order=40,
)
def test_inspect_all_deck_slots_in_spotlight(
    run_local_app: Page,
    vacuum_protocol_name: str,
) -> None:
    """Click every occupied deck slot and verify Slot Spotlight via the shared reviewer.

    Uses the vacuum demo protocol as a rich deck fixture; the reviewer itself is
    protocol-agnostic (``ProtocolVisualizationPage.review_occupied_slots``).
    """
    page = run_local_app
    viz = ProtocolVisualizationPage(page)
    log_step(f"Open visualization for '{vacuum_protocol_name}'")
    viz.open(vacuum_protocol_name)

    log_step("Select a protocol step so Slot Spotlight can open")
    viz.select_command_step(r"Moving Opentrons Vacuum Manifold Collar")

    log_step("Review every occupied deck slot in Slot Spotlight")
    labels = viz.review_occupied_slots()
    log_done(f"Reviewed {len(labels)} deck slot(s) in Slot Spotlight")


@pytest.mark.workflow(
    group="protocol_visualization",
    section="Slot Spotlight",
    label="Spotlight names its deck slot",
    order=50,
)
def test_spotlight_names_each_deck_slot(
    run_local_app: Page,
    vacuum_protocol_name: str,
    visual_witness: Callable[..., Path],
) -> None:
    """Click each occupied deck slot and assert "this is the spotlight of deck slot X".

    The slot name comes from the spotlight's own header (``RobotInfoLabel_<slot>``)
    and is matched against where the clicked overlay sits on the deck grid. Each
    spotlight window is captured with TestivAI and shown under the video in the runner.
    """
    page = run_local_app
    viz = ProtocolVisualizationPage(page)
    log_step(f"Open visualization for '{vacuum_protocol_name}'")
    viz.open(vacuum_protocol_name)

    log_step("Select a protocol step so Slot Spotlight can open")
    viz.select_command_step(r"Moving Opentrons Vacuum Manifold Collar")

    slots = viz.occupied_slots()
    assert slots, "Expected at least one occupied deck slot on the visualization deck"
    visual_witness(page, "deck-map", caption=f"Deck with occupied slots: {', '.join(sorted(slots))}")

    for slot, label in slots.items():
        log_step(f"Click deck slot {slot} ({label}) → expect Slot Spotlight for {slot}")
        spotlight = viz.open_slot_spotlight_for_slot(slot)
        spotlight.expect_slot(slot)
        caption = f"Slot Spotlight is showing deck slot {slot}: {label}"
        visual_witness(spotlight.page, f"slot-spotlight-{slot}", slot=slot, caption=caption)
        log_done(caption)
