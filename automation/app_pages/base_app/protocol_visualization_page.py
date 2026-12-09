"""Page object for protocol visualization (timeline / deck map)."""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from automation.app_helpers.left_nav import link
from automation.app_helpers.locator_helpers import exact_text
from automation.app_helpers.visual_witness import with_explain_hint
from automation.app_pages.base_app.app_base_page import AppBasePage
from automation.app_pages.base_app.deck_slots import normalize_slot
from automation.app_pages.base_app.protocols_page import ProtocolsPage
from automation.app_pages.base_app.slot_spotlight_page import (
    VISUALIZATION_URL,
    SlotSpotlightPage,
)

# Annotated-step command text → DeckLabelSet spotlight summary
# (``protocol_command_text`` → ``command_type_summary``).
VACUUM_SPOTLIGHT_CASES: tuple[tuple[str, str], ...] = (
    (r"Closing Vacuum Module vent", "Close vent"),
    (r"Opening Vacuum Module vent", "Open vent"),
    (r"Setting Vacuum Module to .+mbar", "Start vacuum pressure"),
    (r"Setting Vacuum Module to .+%", "Start vacuum power"),
    (r"Stopping Vacuum Module", "Stop vacuum"),
    (r"Running Vacuum Module profile", "Run profile"),
)

_OVERLAY_SELECTOR = 'foreignObject:has([class*="deck_overlay"])'
# Fixture glyphs (not labware ``deck_overlay`` labels). Trash/waste sit on cutouts and
# keep their own containers; empty purple hover FOs on those slots are click targets.
_DISPOSAL_SELECTOR = (
    'foreignObject:has([class*="trash_container"]), '
    'foreignObject:has([class*="waste_chute_fixture_container"])'
)
_DISPOSAL_HOVER_SELECTOR = (
    'foreignObject:not(:has([class*="deck_overlay"]))'
    ':not(:has([class*="trash_container"]))'
    ':not(:has([class*="waste_chute_fixture_container"]))'
)

TRASH_BIN_LABEL = "Trash bin"
WASTE_CHUTE_LABEL = "Waste chute"
# Slot Spotlight TipDisposalSlot uses protocol_visualization i18n deckLabels.
TRASH_SPOTLIGHT_PATTERN = re.compile(r"^TRASH(?:\s+BIN)?$", re.IGNORECASE)
WASTE_CHUTE_SPOTLIGHT_PATTERN = re.compile(r"^WASTE\s+CHUTE$", re.IGNORECASE)

# Place each occupied overlay on the Flex deck grid. The A-D / 1-4 axis labels are
# ``RobotInfoLabel`` elements, so their on-screen centres give row / column anchors.
_OVERLAY_SLOTS_JS = """(overlaySelector) => {
    const center = (el) => {
        const r = el.getBoundingClientRect();
        return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    };
    const anchors = (names) => names
        .map((name) => {
            const el = document.querySelector(`[data-testid="RobotInfoLabel_${name}"]`);
            return el ? { name, ...center(el) } : null;
        })
        .filter(Boolean);
    const rows = anchors(["A", "B", "C", "D"]);
    const columns = anchors(["1", "2", "3", "4"]);
    if (!rows.length || !columns.length) return [];
    const nearest = (list, value, axis) =>
        list.reduce((best, item) =>
            Math.abs(item[axis] - value) < Math.abs(best[axis] - value) ? item : best);
    return [...document.querySelectorAll(overlaySelector)].map((overlay, index) => {
        const c = center(overlay);
        return {
            index,
            slot: nearest(rows, c.y, "y").name + nearest(columns, c.x, "x").name,
            label: (overlay.textContent || "").trim(),
        };
    });
}"""

COLLAR_STEP_PATTERN = r"Moving Opentrons Vacuum Manifold Collar"
COLLAR_OVERLAY_PATTERN = r"Opentrons Vacuum Manifold Collar"
COLLAR_SPOTLIGHT_PATTERN = re.compile(r"Vacuum Module GEN1|Opentrons Vacuum Manifold Collar")


def _normalize_disposal_label(raw: str) -> str | None:
    """Map fixture text to ``Trash bin`` / ``Waste chute``, or ``None`` if unrecognized."""
    text = " ".join(raw.split())
    if re.search(r"waste\s*chute", text, re.IGNORECASE):
        return WASTE_CHUTE_LABEL
    if re.search(r"trash", text, re.IGNORECASE):
        return TRASH_BIN_LABEL
    return None


class ProtocolVisualizationPage(AppBasePage):
    """Open visualization from protocol details and drive the deck / timeline."""

    VISUALIZATION_URL = VISUALIZATION_URL
    _STEPS_SCROLL = '[class*="command_step_groups"]'
    _MAX_STEP_SCROLLS = 80

    @property
    def visualization_nav(self) -> Locator:
        """Breadcrumb / nav link for the visualization screen."""
        return link(self.page, "Visualization", first=True)

    @property
    def visualize_button(self) -> Locator:
        """Protocol-details Visualize CTA (Flex protocols only)."""
        return self.page.get_by_role("button", name=exact_text("Visualize"))

    @property
    def deck_label_set(self) -> Locator:
        """Deck spotlight label container (note: product typo ``DeckLabeSet``)."""
        return self.page.get_by_test_id("DeckLabeSet")

    @property
    def vacuum_module(self) -> Locator:
        """Vacuum module glyph on the deck map."""
        return self.page.locator('[data-test="Module_vacuumModuleType"]')

    @property
    def step_detail_panel(self) -> Locator:
        """Right-hand step detail column (pipette / labware for the selected command)."""
        return self.page.locator('[class*="right_column"]').first

    def open(self, protocol_name: str) -> None:
        """Open a protocol from the landing list, then enter visualization."""
        ProtocolsPage(self.page).open(protocol_name)
        expect(self.visualize_button).to_be_visible(timeout=60_000)
        self.visualize_button.click()
        self.page.wait_for_url(self.VISUALIZATION_URL)
        expect(self.visualization_nav).to_be_visible()

    def spotlight_label(self, text: str) -> Locator:
        """DeckLabelSet that shows the given spotlight summary text."""
        return self.deck_label_set.filter(has_text=exact_text(text))

    def command_step(self, pattern: str) -> Locator:
        """Annotated-steps row whose command text matches ``pattern``."""
        return self.page.get_by_text(re.compile(pattern)).first

    def select_command_step(self, pattern: str) -> None:
        """Scroll the protocol-steps list until ``pattern`` is visible, then click it."""
        target = self.command_step(pattern)
        for _ in range(self._MAX_STEP_SCROLLS):
            if target.count() > 0 and target.is_visible():
                target.scroll_into_view_if_needed()
                target.click()
                return
            scrolled = self.page.evaluate(
                """(selector) => {
                    const el = document.querySelector(selector);
                    if (!el) return false;
                    const before = el.scrollTop;
                    el.scrollTop = Math.min(el.scrollTop + el.clientHeight, el.scrollHeight);
                    return el.scrollTop !== before;
                }""",
                self._STEPS_SCROLL,
            )
            if not scrolled:
                break
            self.page.wait_for_timeout(100)

        if target.count() == 0 or not target.is_visible():
            raise RuntimeError(f"Annotated step matching /{pattern}/ not found after scrolling protocol steps.")
        target.scroll_into_view_if_needed()
        target.click()

    def expect_deck_spotlight(self, label: str) -> None:
        """Assert the in-deck ``DeckLabeSet`` shows ``label`` for the selected command."""
        expect(self.spotlight_label(label).first).to_be_visible(timeout=15_000)

    # Back-compat alias used by existing vacuum tests.
    expect_spotlight = expect_deck_spotlight

    def occupied_deck_overlays(self) -> Locator:
        """All occupied deck-slot ``foreignObject`` overlays that carry a labware label.

        Excludes empty slots, trash bin / waste chute fixtures (see
        ``disposal_slots``), and A-D / 1-4 deck axis labels.
        """
        return self.page.locator(_OVERLAY_SELECTOR)

    def occupied_deck_slot_labels(self) -> list[str]:
        """Return the ordered, unique labware labels currently rendered on the deck."""
        overlays = self.occupied_deck_overlays()
        expect(overlays.first).to_be_attached(timeout=15_000)
        labels: list[str] = []
        for idx in range(overlays.count()):
            text = (overlays.nth(idx).text_content() or "").strip()
            if text and text not in labels:
                labels.append(text)
        return labels

    def occupied_slots(self) -> dict[str, str]:
        """Map each occupied deck slot name (``"A1"``…) to the labware label drawn on it.

        Overlays carry no slot id, so each one is placed on the A-D / 1-4 axis
        labels (``RobotInfoLabel_A`` … ``RobotInfoLabel_4``) by nearest centre.
        Module overlays that span two rows (e.g. a thermocycler) resolve to the
        nearer row; ``SlotSpotlightPage.expect_slot`` is the authoritative check.

        Does not include trash bin / waste chute — use ``disposal_slots``.
        """
        return {slot: label for slot, (label, _index) in self._placed_overlays().items()}

    def _placed_overlays(self) -> dict[str, tuple[str, int]]:
        """Slot name → (labware label, index into ``occupied_deck_overlays()``); first overlay wins."""
        expect(self.occupied_deck_overlays().first).to_be_attached(timeout=15_000)
        placed: list[dict[str, str | int]] = self.page.evaluate(_OVERLAY_SLOTS_JS, _OVERLAY_SELECTOR)
        slots: dict[str, tuple[str, int]] = {}
        for entry in placed:
            slots.setdefault(str(entry["slot"]), (str(entry["label"]), int(entry["index"])))
        return slots

    def disposal_overlays(self) -> Locator:
        """Trash-bin and waste-chute fixture ``foreignObject``s on the deck map.

        These use ``trash_container`` / ``waste_chute_fixture_container``, not
        ``deck_overlay``, so they are intentionally outside ``occupied_slots``.
        """
        return self.page.locator(_DISPOSAL_SELECTOR)

    def disposal_slots(self) -> dict[str, str]:
        """Map each trash-bin / waste-chute fixture to its deck slot.

        Values are ``"Trash bin"`` or ``"Waste chute"``. Placement uses the same
        A-D / 1-4 nearest-centre grid as ``occupied_slots``.
        """
        return {slot: label for slot, (label, _index) in self._placed_disposal_overlays().items()}

    def _placed_disposal_overlays(self) -> dict[str, tuple[str, int]]:
        """Slot → (normalized disposal label, index into ``disposal_overlays()``)."""
        overlays = self.disposal_overlays()
        if overlays.count() == 0:
            return {}
        expect(overlays.first).to_be_attached(timeout=15_000)
        placed: list[dict[str, str | int]] = self.page.evaluate(_OVERLAY_SLOTS_JS, _DISPOSAL_SELECTOR)
        slots: dict[str, tuple[str, int]] = {}
        for entry in placed:
            label = _normalize_disposal_label(str(entry["label"]))
            if label is None:
                continue
            slots.setdefault(str(entry["slot"]), (label, int(entry["index"])))
        return slots

    def _placed_disposal_hover_overlays(self) -> dict[str, int]:
        """Slot → index into empty purple hover ``foreignObject``s (disposal click targets)."""
        placed: list[dict[str, str | int]] = self.page.evaluate(
            _OVERLAY_SLOTS_JS, _DISPOSAL_HOVER_SELECTOR
        )
        slots: dict[str, int] = {}
        for entry in placed:
            slots.setdefault(str(entry["slot"]), int(entry["index"]))
        return slots

    def open_slot_spotlight_for_slot(self, slot: str) -> SlotSpotlightPage:
        """Click the overlay on deck slot ``slot``, then assert Slot Spotlight names that slot.

        Empty slots have no labeled overlay, so only occupied slots can be opened.
        A protocol step must already be selected. For trash / waste chute use
        ``open_slot_spotlight_for_disposal``.
        """
        name = normalize_slot(slot)
        snapshot = f"slot-spotlight-{name.lower()}"
        placed = self._placed_overlays()
        if name not in placed:
            raise AssertionError(
                with_explain_hint(
                    f"No occupied deck overlay on slot {name}; occupied slots: {sorted(placed)}",
                    "deck-map",
                )
            )
        _label, index = placed[name]
        overlay = self.occupied_deck_overlays().nth(index)
        spotlight = SlotSpotlightPage.open_from_click(
            self.page,
            lambda: overlay.locator("div").first.click(force=True),
        )
        spotlight.expect_slot(name, snapshot=snapshot)
        return spotlight

    def open_slot_spotlight_for_disposal(self, slot: str) -> SlotSpotlightPage:
        """Click the trash-bin / waste-chute slot and assert TipDisposalSlot contents.

        Fixtures are discovered via ``disposal_slots``. Clicks the empty purple
        hover overlay on that cutout (waste-chute glyphs are not themselves
        clickable in visualization; trash also exposes this hover FO). Slot
        Spotlight labels disposal as ``TRASH`` / ``WASTE CHUTE``, not ``A1``.
        A protocol step must already be selected.
        """
        name = normalize_slot(slot)
        disposal = self._placed_disposal_overlays()
        if name not in disposal:
            raise AssertionError(
                with_explain_hint(
                    f"No trash bin / waste chute on slot {name}; "
                    f"disposal slots: { {s: label for s, (label, _) in disposal.items()} }",
                    "deck-map",
                )
            )
        label, fixture_index = disposal[name]
        hovers = self._placed_disposal_hover_overlays()
        if name in hovers:
            target = self.page.locator(_DISPOSAL_HOVER_SELECTOR).nth(hovers[name])
        else:
            # Fallback: FlexTrash ``onClick`` lives on the fixture FO itself.
            target = self.disposal_overlays().nth(fixture_index)

        snapshot = f"slot-spotlight-disposal-{name.lower()}"
        spotlight = SlotSpotlightPage.open_from_click(
            self.page,
            lambda: target.locator("div").first.click(force=True),
        )
        pattern = (
            WASTE_CHUTE_SPOTLIGHT_PATTERN
            if label == WASTE_CHUTE_LABEL
            else TRASH_SPOTLIGHT_PATTERN
        )
        try:
            spotlight.expect_matches(pattern)
        except AssertionError as error:
            raise AssertionError(
                with_explain_hint(
                    f"Expected Slot Spotlight disposal label for {name} ({label}), "
                    f"matching /{pattern.pattern}/",
                    snapshot,
                )
            ) from error
        return spotlight

    def deck_overlay(self, label_pattern: str) -> Locator:
        """Deck-slot ``foreignObject`` overlay whose label matches ``label_pattern``.

        Every selectable deck slot has one of these purple-border overlays. Labels
        live in the overlay body (often ``opacity: 0`` until hover/selection).
        Prefer this over Vacuum SVG path / ``nth-child`` clicks.
        """
        return self.page.locator("foreignObject").filter(has_text=re.compile(label_pattern)).first

    def click_deck_overlay(self, label_pattern: str) -> None:
        """Force-click a deck overlay by its label text (idle overlays use opacity 0)."""
        overlay = self.deck_overlay(label_pattern)
        expect(overlay).to_be_attached(timeout=15_000)
        overlay.locator("div").first.click(force=True)

    def open_slot_spotlight(self, label_pattern: str) -> SlotSpotlightPage:
        """Click a labeled deck overlay and return the Slot Spotlight reviewer.

        Requires a protocol step to already be selected — the app only launches
        / updates the secondary window when ``selectedRunTimeCommand`` is set.
        """
        return SlotSpotlightPage.open_from_click(
            self.page,
            lambda: self.click_deck_overlay(label_pattern),
        )

    def open_slot_spotlight_for_label(self, label: str) -> SlotSpotlightPage:
        """Open or update Slot Spotlight for an exact deck-slot labware label."""
        return self.open_slot_spotlight(re.escape(label))

    def review_slot(self, label: str) -> SlotSpotlightPage:
        """Open Slot Spotlight for ``label`` and assert that labware text is shown."""
        spotlight = self.open_slot_spotlight_for_label(label)
        spotlight.expect_shows(label)
        return spotlight

    def review_occupied_slots(self) -> list[str]:
        """Click every occupied deck overlay and assert Slot Spotlight for each label.

        Returns the labels reviewed. A protocol step must already be selected.
        """
        labels = self.occupied_deck_slot_labels()
        if not labels:
            raise AssertionError("Expected at least one occupied deck slot overlay on the deck")
        for label in labels:
            self.review_slot(label)
        return labels

    def select_vacuum_manifold_collar(self) -> SlotSpotlightPage:
        """Select the collar move step and open Slot Spotlight for its slot.

        After ``Moving Opentrons Vacuum Manifold Collar`` executes, the collar
        sits on the Vacuum Module (A3), so its deck overlay is inside
        ``Module_vacuumModuleType`` (whose label shows the topmost labware, e.g.
        the filter plate, not the collar). If the collar overlay is still
        labeled on staging (before the move), click that instead.
        """
        self.select_command_step(COLLAR_STEP_PATTERN)
        collar_overlay = self.deck_overlay(COLLAR_OVERLAY_PATTERN)
        if collar_overlay.count() > 0:
            return self.open_slot_spotlight(COLLAR_OVERLAY_PATTERN)
        return self.open_vacuum_slot_details()

    def open_vacuum_slot_details(self) -> SlotSpotlightPage:
        """Open Slot Spotlight for the vacuum module deck slot.

        Clicks the module's ``foreignObject`` hit target (not the Vacuum SVG
        paths). A protocol step must already be selected.
        """
        expect(self.vacuum_module.first).to_be_visible(timeout=15_000)
        overlay = self.vacuum_module.locator("foreignObject").first
        expect(overlay).to_be_attached(timeout=15_000)
        return SlotSpotlightPage.open_from_click(
            self.page,
            lambda: overlay.locator("div").first.click(force=True),
        )

    def expect_liquid_row(self, name: str) -> None:
        """Assert a liquid row is visible in slot / well details on the main page."""
        expect(self.page.get_by_role("row", name=re.compile(re.escape(name)))).to_be_visible()
