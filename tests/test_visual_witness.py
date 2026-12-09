"""Unit tests for deck-slot selectors and visual-witness plumbing (no Opentrons app needed)."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from playwright.sync_api import Page, sync_playwright

from automation.app_helpers import visual_witness
from automation.app_pages.base_app.deck_slots import (
    FLEX_DECK_SLOTS,
    normalize_slot,
    slot_from_test_id,
    slot_test_id,
)
from automation.app_pages.base_app.protocol_visualization_page import (
    TRASH_BIN_LABEL,
    WASTE_CHUTE_LABEL,
    ProtocolVisualizationPage,
    _normalize_disposal_label,
)
from automation.app_pages.base_app.slot_spotlight_page import SlotSpotlightPage
from automation.ui_runner.event_plugin import _witness_payload


@pytest.fixture
def chromium_page() -> Generator[Page, None, None]:
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Exception as error:  # browser binaries not installed
            pytest.skip(f"Playwright chromium unavailable: {error}")
        try:
            yield browser.new_page()
        finally:
            browser.close()


def test_flex_deck_slots_cover_a1_to_d4() -> None:
    assert len(FLEX_DECK_SLOTS) == 16
    assert FLEX_DECK_SLOTS[0] == "A1"
    assert FLEX_DECK_SLOTS[-1] == "D4"


def test_slot_names_round_trip_through_test_ids() -> None:
    assert normalize_slot(" b2 ") == "B2"
    assert slot_test_id("c3") == "RobotInfoLabel_C3"
    assert slot_from_test_id("RobotInfoLabel_C3") == "C3"
    assert slot_from_test_id("RobotInfoLabel_5") == "5"
    # Axis letters, module icons and unrelated ids are not slots.
    assert slot_from_test_id("RobotInfoLabel_A") is None
    assert slot_from_test_id("RobotInfoLabel_ot-heater-shaker") is None
    assert slot_from_test_id("Toast_warning") is None
    assert slot_from_test_id(None) is None
    with pytest.raises(ValueError):
        normalize_slot("E1")


def test_slot_spotlight_reads_and_asserts_its_deck_slot(chromium_page: Page) -> None:
    chromium_page.set_content(
        """
        <div class="slot_container"><div class="slot_details">
          <div data-testid="RobotInfoLabel_B2">B2</div>
          <div data-testid="RobotInfoLabel_ot-heater-shaker"></div>
          <div data-testid="RobotInfoLabel_B2">B2</div>
        </div></div>
        """
    )
    spotlight = SlotSpotlightPage(chromium_page)
    assert spotlight.displayed_slots() == ["B2"]
    assert spotlight.slot == "B2"
    spotlight.expect_slot("b2", timeout=1_000)
    with pytest.raises(AssertionError, match=r"(?s)deck slot A1.*\['B2'\].*explain_snapshot") as raised:
        spotlight.expect_slot("A1", timeout=500)
    assert '"name": "slot-spotlight-a1"' in str(raised.value)


def test_slot_spotlight_empty_state_names_its_slot(chromium_page: Page) -> None:
    chromium_page.set_content(
        '<div class="slot_detail_container"><div data-testid="RobotInfoLabel_D3">D3</div><p>Slot is empty</p></div>'
    )
    spotlight = SlotSpotlightPage(chromium_page)
    spotlight.expect_slot("D3", timeout=1_000)
    assert spotlight.slot == "D3"


def test_occupied_overlays_are_placed_on_the_deck_grid(chromium_page: Page) -> None:
    axis_rows = "".join(
        f'<div data-testid="RobotInfoLabel_{row}" style="position:absolute;left:0;top:{40 + i * 100}px;'
        f'width:30px;height:30px">{row}</div>'
        for i, row in enumerate("ABCD")
    )
    axis_columns = "".join(
        f'<div data-testid="RobotInfoLabel_{col}" style="position:absolute;top:0;left:{60 + i * 100}px;'
        f'width:30px;height:30px">{col}</div>'
        for i, col in enumerate("1234")
    )

    def overlay(x: int, y: int, text: str) -> str:
        return (
            f'<foreignObject x="{x}" y="{y}" width="90" height="90">'
            f'<div class="deck_overlay"><div>{text}</div></div></foreignObject>'
        )

    chromium_page.set_content(
        f'{axis_rows}{axis_columns}<svg style="position:absolute;left:0;top:0;width:600px;height:600px">'
        f"{overlay(50, 30, 'Tip Rack')}{overlay(250, 230, 'Plate')}{overlay(350, 330, 'Reservoir')}</svg>"
    )
    viz = ProtocolVisualizationPage(chromium_page)
    assert viz.occupied_slots() == {"A1": "Tip Rack", "C3": "Plate", "D4": "Reservoir"}


def test_normalize_disposal_label() -> None:
    assert _normalize_disposal_label("Trash bin") == TRASH_BIN_LABEL
    assert _normalize_disposal_label("  Waste   chute ") == WASTE_CHUTE_LABEL
    assert _normalize_disposal_label("Plate") is None


def test_disposal_fixtures_are_placed_separately_from_labware(chromium_page: Page) -> None:
    axis_rows = "".join(
        f'<div data-testid="RobotInfoLabel_{row}" style="position:absolute;left:0;top:{40 + i * 100}px;'
        f'width:30px;height:30px">{row}</div>'
        for i, row in enumerate("ABCD")
    )
    axis_columns = "".join(
        f'<div data-testid="RobotInfoLabel_{col}" style="position:absolute;top:0;left:{60 + i * 100}px;'
        f'width:30px;height:30px">{col}</div>'
        for i, col in enumerate("1234")
    )

    def labware(x: int, y: int, text: str) -> str:
        return (
            f'<foreignObject x="{x}" y="{y}" width="90" height="90">'
            f'<div class="deck_overlay"><div>{text}</div></div></foreignObject>'
        )

    def trash(x: int, y: int) -> str:
        return (
            f'<foreignObject x="{x}" y="{y}" width="90" height="90">'
            f'<div class="trash_container"><div>Trash bin</div></div></foreignObject>'
        )

    def waste(x: int, y: int) -> str:
        return (
            f'<foreignObject x="{x}" y="{y}" width="90" height="90">'
            f'<div class="waste_chute_fixture_container"><div>Waste chute</div></div></foreignObject>'
        )

    chromium_page.set_content(
        f'{axis_rows}{axis_columns}<svg style="position:absolute;left:0;top:0;width:600px;height:600px">'
        f"{labware(150, 130, 'Plate')}{trash(50, 30)}{waste(250, 330)}</svg>"
    )
    viz = ProtocolVisualizationPage(chromium_page)
    assert viz.occupied_slots() == {"B2": "Plate"}
    assert viz.disposal_slots() == {"A1": TRASH_BIN_LABEL, "D3": WASTE_CHUTE_LABEL}


def test_capture_witness_copies_picture_and_records_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(visual_witness, "screenshots_dir", lambda: tmp_path / "test-results" / "screenshots")
    monkeypatch.chdir(tmp_path)
    emitted: list[dict[str, object]] = []
    monkeypatch.setattr(visual_witness, "emit_event", emitted.append)

    def fake_testivai_witness(page: object, name: str, **kwargs: object) -> Path:
        temp = tmp_path / ".testivai" / "temp" / name
        temp.mkdir(parents=True)
        (temp / "screenshot.png").write_bytes(b"png")
        return temp

    properties: list[tuple[str, object]] = []
    saved = visual_witness.capture_witness(
        properties,
        "tests/app/test_x.py::test_spotlight",
        fake_testivai_witness,
        object(),
        "Slot Spotlight A1",
        caption="Slot Spotlight is showing deck slot A1",
        slot="A1",
    )

    assert saved.read_bytes() == b"png"
    assert saved.parent == tmp_path / "test-results" / "screenshots" / "witness"
    assert (tmp_path / ".testivai" / "temp" / "slot_spotlight_a1" / "screenshot.png").exists()
    [record] = visual_witness.parse_witnesses(properties)
    assert record["slot"] == "A1"
    assert record["caption"] == "Slot Spotlight is showing deck slot A1"
    assert emitted and emitted[0]["type"] == "witness"

    class FakeItem:
        user_properties = properties

    [payload] = _witness_payload(FakeItem(), tmp_path.resolve())  # type: ignore[arg-type]
    assert payload["path"].startswith("test-results/screenshots/witness/")
    json.dumps(payload)


def test_witness_name_rejects_empty() -> None:
    assert visual_witness.witness_name("Deck / Map #1") == "deck_map_1"
    with pytest.raises(ValueError):
        visual_witness.witness_name("///")


def test_explain_snapshot_hint_names_the_mcp_tool_call() -> None:
    single = visual_witness.explain_snapshot_hint("slot-spotlight-a1")
    assert "explain_snapshot" in single
    assert '"name": "slot-spotlight-a1"' in single
    assert "no API key" in single
    assert "no hosted AI" in single
    assert "what changed visually" in single
    assert "Noise vs. real change verdict" in single

    multi = visual_witness.with_explain_hint(
        "Expected Slot Spotlight for deck slot A1, but it shows ['B2']",
        snapshots=["slot-spotlight-a1", "deck-map"],
    )
    assert multi.startswith("Expected Slot Spotlight")
    assert '"name": "slot-spotlight-a1"' in multi
    assert '"name": "deck-map"' in multi
    # Idempotent — do not stack the tip twice.
    assert visual_witness.with_explain_hint(multi, "slot-spotlight-a1") == multi


@pytest.mark.parametrize(
    ("snapshot", "expected"),
    [
        ({"status": "passed"}, "No change"),
        ({"status": "new"}, "New: no baseline yet"),
        (
            {"status": "changed", "dom": {"changed": True, "styleCheck": "match"}},
            "Real change: DOM changed",
        ),
        (
            {"status": "changed", "dom": {"changed": False, "styleCheck": "mismatch"}},
            "Real change: style-only change",
        ),
        (
            {
                "status": "changed",
                "diffPercent": 0.2,
                "dom": {"changed": False, "styleCheck": "match", "noiseHint": True},
            },
            "Noise: likely render noise",
        ),
        (
            {
                "status": "changed",
                "diffPercent": 0.2,
                "regions": [{"x": 0, "y": 0, "width": 10, "height": 10}],
                "dom": {"changed": False, "styleCheck": "match", "noiseHint": True},
            },
            "Unclear: diff is concentrated or large, compare images",
        ),
        (
            {"status": "changed", "dom": {"changed": False, "styleCheck": "unavailable", "noiseHint": True}},
            "Unclear: styles not compared, compare images",
        ),
        (
            {
                "status": "changed",
                "captureHealth": {"unhealthy": True},
                "dom": {"changed": False, "styleCheck": "match", "noiseHint": False},
            },
            "Unclear: capture failed to load (see captureHealth)",
        ),
    ],
)
def test_snapshot_verdict_follows_testivai_signals(snapshot: dict, expected: str) -> None:
    assert visual_witness.snapshot_verdict(snapshot) == expected


def test_load_verdicts_reads_current_report_and_ignores_stale(tmp_path: Path) -> None:
    report = tmp_path / "visual-report"
    report.mkdir()
    results = report / "results.json"
    results.write_text(
        json.dumps({"snapshots": [{"name": "slot-spotlight-c2", "status": "new"}]}),
        encoding="utf-8",
    )
    assert visual_witness.load_verdicts(tmp_path) == {"slot-spotlight-c2": "New: no baseline yet"}
    # A report written before this session started is ignored.
    assert visual_witness.load_verdicts(tmp_path, since=results.stat().st_mtime + 60) == {}
    assert visual_witness.load_verdicts(tmp_path / "missing") == {}


def test_format_review_prints_verdicts_and_exit_code(tmp_path: Path) -> None:
    report = tmp_path / "visual-report"
    report.mkdir()
    (report / "results.json").write_text(
        json.dumps(
            {
                "snapshots": [
                    {"name": "deck-map", "status": "passed", "diffPercent": 0},
                    {
                        "name": "slot-spotlight-c2",
                        "status": "changed",
                        "diffPercent": 1.25,
                        "dom": {"changed": True},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    text, code = visual_witness.format_review(tmp_path, ["deck-map"])
    assert code == 0
    assert "deck-map: No change" in text

    text_all, code_all = visual_witness.format_review(tmp_path)
    assert code_all == 1
    assert "slot-spotlight-c2: Real change: DOM changed (1.25%)" in text_all
    assert "npx --yes @testivai/witness approve --all" in text_all
