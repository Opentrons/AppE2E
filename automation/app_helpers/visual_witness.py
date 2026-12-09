"""Visual witnesses: TestivAI snapshots that also show up in the runner and HTML report.

``testivai_witness(page, name)`` (from the ``testivai`` pytest plugin) writes
``.testivai/temp/<name>/screenshot.png`` for baseline comparison. This module wraps
it so each capture is also:

* copied into the run's ``screenshots/witness`` folder (served at ``/test-results/…``),
* recorded on the test item as a ``witness`` property, which ``event_plugin`` turns
  into a ``witnesses`` list on the ``test_end`` event (the runner renders it under
  the video) and ``tests/app/conftest.py`` turns into pytest-html extras.

When a snapshot differs from its baseline, the free local ``@testivai/mcp`` server
exposes ``explain_snapshot`` — layered pixel / DOM / style evidence for your own
model. No hosted AI, no API key. Failure text from :func:`with_explain_hint` tells
agents (and humans) the exact tool call to make.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from automation.app_helpers.reporting import screenshots_dir, slugify_nodeid
from automation.app_helpers.test_progress import emit_event

WITNESS_PROPERTY = "witness"

_UNSAFE_NAME = re.compile(r"[^a-z0-9_-]+")

# Keep this short enough to sit under every AssertionError / runner failure.
EXPLAIN_SNAPSHOT_BLURB = (
    "TestivAI MCP `explain_snapshot` hands your agent the layered evidence "
    "(pixel regions, selectors, DOM/style) — local, no API key, no hosted AI. "
    "Pair with `get_diff` for the images. Ask: what changed visually, and give a "
    "Noise vs. real change verdict (noise | real change | unclear — why)."
)


def witness_name(name: str) -> str:
    """Snapshot name safe for a directory (and TestivAI's baseline key)."""
    cleaned = _UNSAFE_NAME.sub("_", name.strip().lower()).strip("_")
    if not cleaned:
        raise ValueError(f"witness name {name!r} has no usable characters")
    return cleaned


def explain_snapshot_hint(
    snapshot: str | None = None,
    *,
    snapshots: Sequence[str] | None = None,
) -> str:
    """One-liner that names the MCP tool call(s) for the given snapshot(s)."""
    names = [witness_name(s) for s in (snapshots or ()) if s]
    if snapshot:
        names.insert(0, witness_name(snapshot))
    # Preserve order, drop duplicates.
    unique = list(dict.fromkeys(names))
    if not unique:
        return (
            f"{EXPLAIN_SNAPSHOT_BLURB} "
            'Call MCP tool `explain_snapshot` with `{ "name": "<snapshot>" }` '
            "(name from visual-report/results.json or the witness caption)."
        )
    if len(unique) == 1:
        name = unique[0]
        return f'{EXPLAIN_SNAPSHOT_BLURB} Call MCP tool `explain_snapshot` with {{ "name": "{name}" }}.'
    listed = ", ".join(f'{{ "name": "{name}" }}' for name in unique)
    return f"{EXPLAIN_SNAPSHOT_BLURB} Call MCP tool `explain_snapshot` for each of: {listed}."


def with_explain_hint(
    message: str,
    snapshot: str | None = None,
    *,
    snapshots: Sequence[str] | None = None,
) -> str:
    """Append the ``explain_snapshot`` tip to an assertion / failure message.

    Idempotent: if the tip is already present (e.g. expect_slot then event_plugin),
    the original message is returned unchanged.
    """
    body = message.rstrip()
    if "explain_snapshot" in body:
        return body
    return f"{body}\n\n{explain_snapshot_hint(snapshot, snapshots=snapshots)}"


def snapshot_names(user_properties: list[tuple[str, object]]) -> list[str]:
    """Ordered unique TestivAI snapshot names recorded on a test item."""
    names: list[str] = []
    for record in parse_witnesses(user_properties):
        name = str(record.get("name") or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def capture_witness(
    user_properties: list[tuple[str, object]],
    nodeid: str,
    testivai_witness: Callable[..., Path],
    page: Any,
    name: str,
    *,
    caption: str | None = None,
    slot: str | None = None,
    **witness_kwargs: Any,
) -> Path:
    """Capture ``page`` with TestivAI and register the picture for the runner and report.

    Args:
        user_properties: ``item.user_properties`` of the running test.
        nodeid: pytest node id (names the copied file).
        testivai_witness: the ``testivai_witness`` fixture value.
        page: Playwright page to capture (main window or Slot Spotlight).
        name: TestivAI snapshot name (baseline key).
        caption: Result line shown under the picture, e.g. "Slot Spotlight is showing deck slot A1".
        slot: Deck slot the picture is about, if any.
        witness_kwargs: forwarded to TestivAI (``ignore_selectors``, ``variant``, …).

    Returns:
        Path of the copy stored under the run's ``screenshots/witness`` folder.
    """
    snapshot = witness_name(name)
    temp_dir = testivai_witness(page, snapshot, **witness_kwargs)
    source = Path(temp_dir) / "screenshot.png"

    destination_dir = screenshots_dir() / "witness"
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / f"{slugify_nodeid(nodeid)}__{snapshot}.png"
    shutil.copy2(source, destination)

    record = {
        "name": snapshot,
        "path": str(destination),
        "caption": caption or snapshot,
        "slot": slot,
    }
    user_properties.append((WITNESS_PROPERTY, json.dumps(record)))
    emit_event({"type": "witness", **record})
    return destination


NOISE_VERDICT = "Noise"
REAL_CHANGE_VERDICT = "Real change"
UNCLEAR_VERDICT = "Unclear"


def snapshot_verdict(snapshot: Mapping[str, Any]) -> str:
    """Noise vs. real change verdict for one ``results.json`` snapshot entry.

    Deterministic: it reads the signals TestivAI writes (``status``, ``dom.changed``,
    ``dom.styleCheck``, ``dom.noiseHint``, ``diffPercent``, ``regions``) and applies
    the documented rules. Anything the rules can't settle is ``Unclear``, so the
    reader knows to compare the images (MCP ``get_diff``) before deciding.
    """
    status = str(snapshot.get("status") or "")
    if status == "passed":
        return "No change"
    if status == "new":
        return "New: no baseline yet"
    if status == "missing":
        return f"{UNCLEAR_VERDICT}: baseline has no capture this run"
    if status != "changed":
        return UNCLEAR_VERDICT

    health = snapshot.get("captureHealth") or {}
    if isinstance(health, Mapping) and health.get("unhealthy"):
        return f"{UNCLEAR_VERDICT}: capture failed to load (see captureHealth)"
    if snapshot.get("sizeMismatch"):
        return f"{UNCLEAR_VERDICT}: page size changed, compare images"

    dom = snapshot.get("dom") or {}
    if not isinstance(dom, Mapping):
        dom = {}
    if dom.get("changed"):
        return f"{REAL_CHANGE_VERDICT}: DOM changed"
    style = dom.get("styleCheck")
    if style == "mismatch":
        return f"{REAL_CHANGE_VERDICT}: style-only change"

    regions = snapshot.get("regions") or []
    try:
        diff_percent = float(snapshot.get("diffPercent") or 0)
    except (TypeError, ValueError):
        diff_percent = 100.0
    # Render noise: DOM and styles identical, at most 1% of pixels, scattered (no regions).
    if dom.get("noiseHint") and style == "match" and diff_percent <= 1 and not regions:
        return f"{NOISE_VERDICT}: likely render noise"
    if style == "match":
        return f"{UNCLEAR_VERDICT}: diff is concentrated or large, compare images"
    return f"{UNCLEAR_VERDICT}: styles not compared, compare images"


def _report_dir(root: Path) -> Path:
    try:
        config = json.loads((root / ".testivai" / "config.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        config = {}
    report = config.get("reportDir") if isinstance(config, dict) else None
    return root / str(report or "visual-report")


def load_verdicts(root: Path, *, since: float | None = None) -> dict[str, str]:
    """Snapshot name -> verdict from the TestivAI report written under ``root``.

    ``since`` (epoch seconds) ignores a report older than this run, so a stale
    ``results.json`` from an earlier run never labels today's captures.
    """
    results = _report_dir(root) / "results.json"
    try:
        if since is not None and results.stat().st_mtime < since:
            return {}
        payload = json.loads(results.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    verdicts: dict[str, str] = {}
    for snapshot in payload.get("snapshots") or []:
        if isinstance(snapshot, dict) and snapshot.get("name"):
            verdicts[str(snapshot["name"])] = snapshot_verdict(snapshot)
    return verdicts


def parse_witnesses(user_properties: list[tuple[str, object]]) -> list[dict[str, Any]]:
    """Decode the ``witness`` properties recorded by :func:`capture_witness`."""
    witnesses: list[dict[str, Any]] = []
    for key, value in user_properties:
        if key != WITNESS_PROPERTY:
            continue
        try:
            record = json.loads(str(value))
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and record.get("path"):
            witnesses.append(record)
    return witnesses
