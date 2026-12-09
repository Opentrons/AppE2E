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

import argparse
import json
import re
import shutil
import subprocess
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from automation.app_helpers.reporting import screenshots_dir, slugify_nodeid
from automation.app_helpers.test_progress import emit_event

WITNESS_PROPERTY = "witness"

_UNSAFE_NAME = re.compile(r"[^a-z0-9_-]+")

# Keep this short enough to sit under every AssertionError / runner failure.
EXPLAIN_SNAPSHOT_BLURB = (
    "Run `make visual-review` for a local Noise vs. real change verdict "
    "(`make visual-open` for the HTML report, `make visual-approve` to update baselines) "
    "— or call MCP `explain_snapshot` + `get_diff` (no API key, no hosted AI) to ask what changed visually."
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
    """One-liner with a runnable ``make`` review command and the MCP tool call(s)."""
    names = [witness_name(s) for s in (snapshots or ()) if s]
    if snapshot:
        names.insert(0, witness_name(snapshot))
    # Preserve order, drop duplicates.
    unique = list(dict.fromkeys(names))
    if not unique:
        return (
            f"{EXPLAIN_SNAPSHOT_BLURB} "
            'MCP: `explain_snapshot` with `{ "name": "<snapshot>" }` '
            "(name from visual-report/results.json or the witness caption)."
        )
    make_cmd = f'make visual-review SNAPSHOTS="{" ".join(unique)}"'
    if len(unique) == 1:
        name = unique[0]
        return (
            f"Review visual diff: `{make_cmd}` (`make visual-open` / `make visual-approve`). "
            f"{EXPLAIN_SNAPSHOT_BLURB} "
            f'MCP: `explain_snapshot` with {{ "name": "{name}" }}.'
        )
    listed = ", ".join(f'{{ "name": "{name}" }}' for name in unique)
    return (
        f"Review visual diff: `{make_cmd}` (`make visual-open` / `make visual-approve`). "
        f"{EXPLAIN_SNAPSHOT_BLURB} "
        f"MCP: `explain_snapshot` for each of: {listed}."
    )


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


def format_review(root: Path, names: Sequence[str] = ()) -> tuple[str, int]:
    """Build a human-readable Noise vs. real change summary from ``results.json``.

    Returns ``(text, exit_code)`` where ``exit_code`` is ``0`` when all selected
    snapshots passed or are new, and ``1`` when any snapshot changed, is missing,
    or the report is absent.
    """
    report_dir = _report_dir(root)
    results_path = report_dir / "results.json"
    if not results_path.is_file():
        return (
            f"No visual report found at {results_path}.\n"
            "Run a test with visual_witness first, or run: npx --yes @testivai/witness report",
            1,
        )
    try:
        payload = json.loads(results_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        return (f"Could not read {results_path}: {err}", 1)

    all_snapshots = [s for s in (payload.get("snapshots") or []) if isinstance(s, dict) and s.get("name")]
    by_name = {str(s["name"]): s for s in all_snapshots}
    requested = [witness_name(n) for n in names if n.strip()]
    selected = [by_name[n] for n in requested if n in by_name] if requested else all_snapshots
    missing_requested = [n for n in requested if n not in by_name]

    lines: list[str] = []
    has_issue = bool(missing_requested)
    needs_approve: list[str] = []

    for snap in selected:
        name = str(snap["name"])
        status = str(snap.get("status") or "")
        verdict = snapshot_verdict(snap)
        diff_pct = snap.get("diffPercent")
        pct_str = f" ({diff_pct:.2f}%)" if isinstance(diff_pct, (int, float)) and diff_pct > 0 else ""
        lines.append(f"  {name}: {verdict}{pct_str}")
        if status == "changed":
            has_issue = True
            needs_approve.append(name)
            diff_img = report_dir / "images" / name / "diff.png"
            if diff_img.is_file():
                lines.append(f"    diff: {diff_img}")
        elif status == "new":
            needs_approve.append(name)
        elif status == "missing":
            has_issue = True

    for name in missing_requested:
        lines.append(f"  {name}: not found in {results_path}")

    if not lines:
        lines.append("  No snapshots recorded in results.json.")

    html_report = report_dir / "index.html"
    if html_report.is_file():
        lines.append(f"\nHTML report: {html_report}")
    if needs_approve:
        approve_target = "--all" if not requested else " ".join(needs_approve)
        lines.append(f"Approve baselines: npx --yes @testivai/witness approve {approve_target}")

    return ("\n".join(lines), 1 if has_issue else 0)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint: ``uv run python -m automation.app_helpers.visual_witness [snapshots...]``."""
    parser = argparse.ArgumentParser(
        prog="python -m automation.app_helpers.visual_witness",
        description="Show local TestivAI Noise vs. real change verdicts from visual-report/results.json.",
    )
    parser.add_argument("snapshots", nargs="*", help="Optional snapshot name(s) to filter to.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Project root (default: cwd).")
    parser.add_argument("--open", action="store_true", help="Open visual-report/index.html in your browser.")
    parser.add_argument(
        "--approve",
        action="store_true",
        help="Approve baselines via `npx --yes @testivai/witness approve`.",
    )
    args = parser.parse_args(argv)

    if args.approve:
        cmd = ["npx", "--yes", "@testivai/witness", "approve"]
        cmd.extend(args.snapshots if args.snapshots else ["--all"])
        return subprocess.run(cmd, cwd=str(args.root)).returncode

    text, code = format_review(args.root, args.snapshots)
    print(text)
    if args.open:
        html_report = _report_dir(args.root) / "index.html"
        if html_report.is_file():
            webbrowser.open(html_report.resolve().as_uri())
    return code


if __name__ == "__main__":
    raise SystemExit(main())
