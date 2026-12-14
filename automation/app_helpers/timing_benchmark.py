"""Golden timing baselines: save last run, compare deltas (informational only).

Never fails a pytest session based on faster/slower timings. Comparison is a
report so operators can see regressions or improvements against a committed
golden run under ``.timings/baselines/``.

Workflow:
- Every run writes ``.timings/last/<suite>.json`` and compares to the committed
  baseline when present (faster/slower only — never fails the suite).
- After a *good* run on a known release: ``make timing-approve`` copies last →
  baseline. Baselines always record ``app_release`` so reports say which
  Opentrons app version the golden timings came from.
"""

from __future__ import annotations

import json
import os
import plistlib
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from automation.app_helpers.test_progress import (
    TestTiming,
    format_elapsed,
    get_test_timings,
    safe_print,
)

TIMINGS_ROOT = Path(".timings")
BASELINES_DIR = TIMINGS_ROOT / "baselines"
LAST_DIR = TIMINGS_ROOT / "last"
DEFAULT_SUITE = "app"

_session_app_release: str | None = None


@dataclass(frozen=True)
class TimingDelta:
    """One test compared to its golden baseline wall time."""

    nodeid: str
    name: str
    actual_seconds: float
    baseline_seconds: float
    delta_seconds: float
    status: str

    @property
    def pct(self) -> float:
        if self.baseline_seconds <= 0:
            return 0.0
        return (self.delta_seconds / self.baseline_seconds) * 100.0


def _repo_relative(path: Path) -> str:
    return path.as_posix()


def baseline_path(suite: str = DEFAULT_SUITE) -> Path:
    return BASELINES_DIR / f"{suite}.json"


def last_run_path(suite: str = DEFAULT_SUITE) -> Path:
    return LAST_DIR / f"{suite}.json"


def set_timing_app_release(release: str | None) -> None:
    """Record the Opentrons app release for this pytest session's timing files."""
    global _session_app_release
    text = (release or "").strip()
    _session_app_release = text or None


def get_timing_app_release() -> str | None:
    """Return the release set for this session, if any."""
    return _session_app_release


def read_installed_app_release() -> str | None:
    """Best-effort Opentrons.app CFBundleShortVersionString (macOS), else None."""
    env = (os.environ.get("TIMING_APP_RELEASE") or os.environ.get("OPENTRONS_APP_RELEASE") or "").strip()
    if env:
        return env
    if _session_app_release:
        return _session_app_release
    if sys.platform != "darwin":
        return None
    plist_path = Path("/Applications/Opentrons.app/Contents/Info.plist")
    if not plist_path.is_file():
        return None
    try:
        with plist_path.open("rb") as handle:
            info = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return None
    raw = info.get("CFBundleShortVersionString") or info.get("CFBundleVersion")
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def format_baseline_label(payload: dict[str, Any], *, path: Path | None = None) -> str:
    """Human label for a golden/last payload, always preferring the app release."""
    release = str(payload.get("app_release") or "").strip()
    source = str(payload.get("source_run") or "").strip()
    parts: list[str] = []
    if release:
        parts.append(f"app {release}")
    if source:
        parts.append(source)
    if not parts and path is not None:
        parts.append(path.as_posix())
    return " · ".join(parts) if parts else "unknown baseline"


def timings_to_payload(
    tests: list[TestTiming],
    *,
    suite: str = DEFAULT_SUITE,
    source_run: str | None = None,
    note: str | None = None,
    app_release: str | None = None,
) -> dict[str, Any]:
    """Serialize collected timings to the on-disk JSON shape."""
    rows: list[dict[str, Any]] = []
    for test in tests:
        nodeid = test.nodeid or test.name
        rows.append(
            {
                "nodeid": nodeid,
                "name": test.name,
                "wall_seconds": None if test.wall_seconds is None else round(float(test.wall_seconds), 1),
                "status": test.status,
                "steps": [
                    {
                        "label": step.label,
                        "seconds": round(float(step.seconds), 1),
                        "depth": step.depth,
                    }
                    for step in test.steps
                    if not step.pending
                ],
            }
        )
    release = (app_release or read_installed_app_release() or "").strip() or None
    payload: dict[str, Any] = {
        "version": 1,
        "suite": suite,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tests": rows,
    }
    if release:
        payload["app_release"] = release
    if source_run:
        payload["source_run"] = source_run
    if note:
        payload["note"] = note
    return payload


def write_timings_payload(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def load_timings_payload(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_last_run(
    *,
    suite: str = DEFAULT_SUITE,
    source_run: str | None = None,
    also_write: Path | None = None,
    app_release: str | None = None,
) -> Path | None:
    """Write current in-memory timings to ``.timings/last/<suite>.json``."""
    tests = get_test_timings()
    if not tests:
        return None
    payload = timings_to_payload(
        tests,
        suite=suite,
        source_run=source_run,
        app_release=app_release,
    )
    path = write_timings_payload(last_run_path(suite), payload)
    if also_write is not None:
        write_timings_payload(also_write, payload)
    return path


def approve_last_as_baseline(*, suite: str = DEFAULT_SUITE) -> Path:
    """Copy last-run timings into the committed golden baseline.

    Use after a good run. The baseline keeps ``app_release`` from that run so
    later comparisons show which Opentrons release the golden timings are from.
    """
    src = last_run_path(suite)
    if not src.is_file():
        raise FileNotFoundError(
            f"No last-run timings at {src}. Run a suite first, then approve."
        )
    payload = load_timings_payload(src) or {}
    release = str(payload.get("app_release") or "").strip()
    if not release:
        release = read_installed_app_release() or ""
        if release:
            payload["app_release"] = release
            write_timings_payload(src, payload)
        else:
            raise ValueError(
                "Last-run timings have no app_release. Re-run with the app so "
                "version is recorded, or set TIMING_APP_RELEASE=x.y.z, then approve."
            )
    dest = baseline_path(suite)
    dest.parent.mkdir(parents=True, exist_ok=True)
    write_timings_payload(dest, payload)
    safe_print(
        f"Golden timings updated for app {release}: {_repo_relative(dest)}\n"
        f"  (from {_repo_relative(src)}; later runs compare to this baseline by default)"
    )
    return dest


def _index_by_nodeid(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in payload.get("tests", []):
        nodeid = str(row.get("nodeid") or row.get("name") or "")
        if nodeid:
            out[nodeid] = row
    return out


def compare_to_baseline(
    actual_tests: list[TestTiming],
    baseline_payload: dict[str, Any],
) -> list[TimingDelta]:
    """Build per-test deltas. Skips tests with no baseline wall time or no actual time."""
    baseline = _index_by_nodeid(baseline_payload)
    deltas: list[TimingDelta] = []
    for test in actual_tests:
        if test.wall_seconds is None:
            continue
        nodeid = test.nodeid or test.name
        row = baseline.get(nodeid)
        if row is None:
            # Try short-name match for older baselines.
            row = next(
                (r for r in baseline.values() if r.get("name") == test.name),
                None,
            )
        if row is None:
            continue
        base = row.get("wall_seconds")
        if base is None:
            continue
        base_s = float(base)
        actual_s = float(test.wall_seconds)
        deltas.append(
            TimingDelta(
                nodeid=nodeid,
                name=test.name,
                actual_seconds=actual_s,
                baseline_seconds=base_s,
                delta_seconds=actual_s - base_s,
                status=test.status,
            )
        )
    return deltas


def _format_delta(delta: TimingDelta) -> str:
    seconds = delta.delta_seconds
    if abs(seconds) < 0.05:
        return "same"
    faster = seconds < 0
    mag = format_elapsed(abs(seconds))
    pct = abs(delta.pct)
    word = "faster" if faster else "slower"
    return f"{mag} {word} ({pct:.0f}%)"


def lookup_golden_wall(nodeid: str, *, suite: str = DEFAULT_SUITE) -> float | None:
    """Return golden wall seconds for ``nodeid``, or None if no baseline entry."""
    payload = load_timings_payload(baseline_path(suite))
    if payload is None:
        return None
    row = _index_by_nodeid(payload).get(nodeid)
    if row is None:
        short = nodeid.rsplit("::", 1)[-1]
        row = next((r for r in payload.get("tests", []) if r.get("name") == short), None)
    if row is None or row.get("wall_seconds") is None:
        return None
    return float(row["wall_seconds"])


def format_vs_golden(actual_seconds: float, golden_seconds: float) -> str:
    """Short phrase for UI cards: ``5.5s faster than golden (18.6s)``."""
    delta = actual_seconds - golden_seconds
    golden_label = format_elapsed(golden_seconds)
    if abs(delta) < 0.05:
        return f"same as golden ({golden_label})"
    mag = format_elapsed(abs(delta))
    word = "faster" if delta < 0 else "slower"
    return f"{mag} {word} than golden ({golden_label})"


def golden_compare_fields(
    nodeid: str,
    actual_seconds: float,
    *,
    suite: str = DEFAULT_SUITE,
) -> dict[str, object]:
    """Fields to attach to a UI ``test_end`` event (informational only)."""
    golden = lookup_golden_wall(nodeid, suite=suite)
    if golden is None:
        return {}
    return {
        "golden_seconds": round(golden, 1),
        "vs_golden": format_vs_golden(actual_seconds, golden),
    }


def print_benchmark_report(
    deltas: list[TimingDelta],
    *,
    title: str = "TIMING vs GOLDEN",
    baseline_label: str | None = None,
) -> None:
    """Print an informational faster/slower table. Does not fail the session."""
    if not deltas:
        return

    name_width = max(len("Test"), max(len(d.name) for d in deltas), 12)
    dur_width = max(
        len("Actual"),
        len("Golden"),
        max(len(format_elapsed(d.actual_seconds)) for d in deltas),
        max(len(format_elapsed(d.baseline_seconds)) for d in deltas),
        8,
    )
    delta_width = max(len("vs golden"), max(len(_format_delta(d)) for d in deltas), 12)
    rule = "─" * (name_width + dur_width + dur_width + delta_width + 10)

    safe_print("")
    safe_print(rule)
    safe_print(f" {title} (informational — does not fail the run)")
    if baseline_label:
        safe_print(f" Golden baseline: {baseline_label}")
    safe_print(rule)
    safe_print(
        f"{'Test':<{name_width}}  {'Actual':>{dur_width}}  {'Golden':>{dur_width}}  "
        f"{'vs golden':<{delta_width}}"
    )
    safe_print(rule)

    slower = faster = same = 0
    suite_delta = 0.0
    for delta in deltas:
        label = _format_delta(delta)
        if label == "same":
            same += 1
        elif "faster" in label:
            faster += 1
        else:
            slower += 1
        suite_delta += delta.delta_seconds
        safe_print(
            f"{delta.name:<{name_width}}  "
            f"{format_elapsed(delta.actual_seconds):>{dur_width}}  "
            f"{format_elapsed(delta.baseline_seconds):>{dur_width}}  "
            f"{label:<{delta_width}}"
        )

    safe_print(rule)
    if suite_delta < -0.05:
        suite_note = f"{format_elapsed(abs(suite_delta))} faster overall"
    elif suite_delta > 0.05:
        suite_note = f"{format_elapsed(suite_delta)} slower overall"
    else:
        suite_note = "same overall"
    safe_print(
        f" Compared {len(deltas)} tests · {faster} faster · {slower} slower · {same} same · {suite_note}"
    )
    safe_print(rule)
    safe_print("")


def finalize_timing_benchmark(
    *,
    suite: str = DEFAULT_SUITE,
    source_run: str | None = None,
    results_timings_path: Path | None = None,
    app_release: str | None = None,
) -> None:
    """Save last run and print golden comparison when a baseline exists."""
    release = app_release or read_installed_app_release()
    saved = save_last_run(
        suite=suite,
        source_run=source_run,
        also_write=results_timings_path,
        app_release=release,
    )
    if saved is None:
        return
    release_note = f" (app {release})" if release else ""
    safe_print(f"  · Timings saved: {_repo_relative(saved)}{release_note}")
    if results_timings_path is not None:
        safe_print(f"  · Timings copy: {_repo_relative(results_timings_path)}")

    baseline_file = baseline_path(suite)
    baseline = load_timings_payload(baseline_file)
    if baseline is None:
        safe_print(
            f"  · No golden timings at {_repo_relative(baseline_file)} — "
            "after a good run, `make timing-approve` promotes last → baseline."
        )
        return

    deltas = compare_to_baseline(get_test_timings(), baseline)
    label = format_baseline_label(baseline, path=baseline_file)
    if not deltas:
        safe_print(
            f"  · Golden timings present ({label}) but no overlapping tests in this run — "
            "nothing to compare."
        )
        return
    print_benchmark_report(deltas, baseline_label=label)
