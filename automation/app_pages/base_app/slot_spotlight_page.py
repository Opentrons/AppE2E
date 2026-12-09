"""Page object for the desktop Slot Spotlight secondary window.

Slot Spotlight is the Electron Step Detail Viewer: a sibling BrowserWindow on
the same ``#/protocols/.../visualization`` hash route as the main visualizer.
It opens on the first deck-slot click (when a protocol step is selected) and
**updates in place** on later clicks — it does not spawn a new page each time.

Desktop sets the OS window title to ``Slot Spotlight``, but the HTML document
title stays ``Opentrons``, so Playwright ``page.title()`` cannot identify it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Pattern

from playwright.sync_api import Locator, Page, expect

from automation.app_helpers.visual_witness import with_explain_hint
from automation.app_pages.base_app.app_base_page import AppBasePage
from automation.app_pages.base_app.deck_slots import normalize_slot, slot_from_test_id, slot_test_id

VISUALIZATION_URL = re.compile(r"#/protocols/.+/visualization")
_CONTENT = '[class*="slot_details"], [class*="slot_container"], [class*="slot_detail_container"]'


class SlotSpotlightPage(AppBasePage):
    """Reviewer for Slot Spotlight (Step Detail Viewer) contents."""

    def wait_ready(self, timeout: int = 15_000) -> SlotSpotlightPage:
        """Wait until slot details content is visible in this window."""
        self.page.wait_for_load_state()
        expect(self.content.first).to_be_visible(timeout=timeout)
        return self

    @property
    def content(self) -> Locator:
        """Root slot-details container(s) inside the secondary window."""
        return self.page.locator(_CONTENT)

    def slot_label(self, slot: str) -> Locator:
        """Header label (``RobotInfoLabel_<slot>``) that names the deck slot being spotlighted."""
        return self.content.get_by_test_id(slot_test_id(slot))

    def displayed_slots(self) -> list[str]:
        """Deck slot names shown in this window, in DOM order (header first), de-duplicated."""
        test_ids: list[str | None] = self.content.locator('[data-testid^="RobotInfoLabel_"]').evaluate_all(
            "els => els.map(el => el.getAttribute('data-testid'))"
        )
        slots: list[str] = []
        for test_id in test_ids:
            slot = slot_from_test_id(test_id)
            if slot is not None and slot not in slots:
                slots.append(slot)
        return slots

    @property
    def slot(self) -> str | None:
        """Deck slot this spotlight is about (its header label), or ``None`` if none is shown."""
        slots = self.displayed_slots()
        return slots[0] if slots else None

    def expect_slot(self, slot: str, *, timeout: int = 15_000, snapshot: str | None = None) -> None:
        """Assert this is the spotlight of deck slot ``slot`` (e.g. ``"A1"``).

        Spotlight updates in place, so this polls until a ``RobotInfoLabel`` naming
        ``slot`` is visible. (A stacked module + labware can show more than one
        slot label, so any visible match counts; a failure lists what is shown.)

        Pass ``snapshot`` (the TestivAI baseline key, e.g. ``slot-spotlight-a1``) so
        a failure tells the agent to call MCP ``explain_snapshot`` for that capture.
        """
        expected = normalize_slot(slot)
        try:
            expect(self.slot_label(expected).first).to_be_visible(timeout=timeout)
        except AssertionError as error:
            shown = self.displayed_slots() or "no slot"
            message = f"Expected Slot Spotlight for deck slot {expected}, but it shows {shown}"
            # Prefer the caller's name; otherwise the conventional spotlight key.
            raise AssertionError(
                with_explain_hint(message, snapshot or f"slot-spotlight-{expected.lower()}")
            ) from error

    def expect_shows(self, label: str, *, exact: bool = False, timeout: int = 15_000) -> None:
        """Assert the spotlight window displays ``label`` (labware / module text)."""
        expect(self.page.get_by_text(label, exact=exact).first).to_be_visible(timeout=timeout)

    def expect_matches(self, pattern: str | Pattern[str], timeout: int = 15_000) -> None:
        """Assert the spotlight window matches a regex (module stacks, aliases)."""
        compiled = pattern if isinstance(pattern, re.Pattern) else re.compile(pattern)
        expect(self.page.get_by_text(compiled).first).to_be_visible(timeout=timeout)

    @classmethod
    def find(cls, main_page: Page) -> SlotSpotlightPage | None:
        """Return the open Slot Spotlight sibling of ``main_page``, if any."""
        for candidate in main_page.context.pages:
            if candidate == main_page or candidate.is_closed():
                continue
            try:
                title = candidate.title() or ""
                if "Slot Spotlight" in title:
                    return cls(candidate)
                if VISUALIZATION_URL.search(candidate.url or ""):
                    return cls(candidate)
            except Exception:
                continue
        return None

    @classmethod
    def open_from_click(
        cls,
        main_page: Page,
        click: Callable[[], None],
        *,
        timeout: int = 20_000,
    ) -> SlotSpotlightPage:
        """Run ``click`` and return Slot Spotlight, creating or reusing the window.

        First deck-slot click opens a new page; later clicks update the existing
        window in place (no new ``page`` event).
        """
        existing = cls.find(main_page)
        if existing is None:
            with main_page.context.expect_page(timeout=timeout) as new_page_info:
                click()
            spotlight = cls(new_page_info.value)
        else:
            click()
            spotlight = existing
        return spotlight.wait_ready()
