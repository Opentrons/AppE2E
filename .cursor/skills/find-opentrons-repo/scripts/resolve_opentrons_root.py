#!/usr/bin/env python3
"""Print the absolute Opentrons monorepo root, or exit 1 if not found.

Discovery order:
1. ``OPENTRONS_ROOT`` environment variable
2. ``OPENTRONS_ROOT`` from a nearby ``.env``
3. Walk up from this file / cwd for ``app/Makefile`` + ``robot-server/Makefile``
4. Sibling directory named ``opentrons`` next to this e2e workspace
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _looks_like_monorepo(root: Path) -> bool:
    return (root / "app" / "Makefile").is_file() and (root / "robot-server" / "Makefile").is_file()


def _from_env(value: str | None) -> Path | None:
    raw = (value or "").strip()
    if not raw:
        return None
    root = Path(raw).expanduser().resolve()
    return root if _looks_like_monorepo(root) else None


def _parse_dotenv(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        if key.strip() != "OPENTRONS_ROOT":
            continue
        return value.strip().strip("'").strip('"')
    return None


def _from_dotenv(start: Path) -> Path | None:
    for parent in [start, *start.parents]:
        candidate = _from_env(_parse_dotenv(parent / ".env"))
        if candidate is not None:
            return candidate
        if parent.parent == parent:
            break
    return None


def _walk_up(start: Path) -> Path | None:
    for parent in [start, *start.parents]:
        if _looks_like_monorepo(parent):
            return parent
        if parent.parent == parent:
            break
    return None


def _nearby_opentrons(start: Path) -> Path | None:
    """Look for a sibling or uncle directory named ``opentrons``."""
    for parent in [start, *start.parents]:
        sibling = (parent / "opentrons").resolve()
        if _looks_like_monorepo(sibling):
            return sibling
        if parent.parent == parent:
            break
    return None


def resolve_opentrons_root(*, e2e_root: Path | None = None) -> Path:
    """Return the monorepo root or raise ``FileNotFoundError``."""
    skill_dir = Path(__file__).resolve().parent
    # scripts -> find-opentrons-repo -> skills -> .cursor -> workspace
    inferred_e2e = skill_dir.parents[3]
    workspace = (e2e_root or inferred_e2e).resolve()

    env_raw = os.environ.get("OPENTRONS_ROOT")
    env_root = _from_env(env_raw)
    if (env_raw or "").strip() and env_root is None:
        print(
            f"warning: OPENTRONS_ROOT={env_raw!r} is set but is not a monorepo; "
            "continuing discovery",
            file=sys.stderr,
        )

    for candidate in (
        env_root,
        _from_dotenv(workspace),
        _from_dotenv(Path.cwd()),
        _walk_up(Path.cwd()),
        _walk_up(workspace),
        _nearby_opentrons(workspace),
        _nearby_opentrons(Path.cwd()),
    ):
        if candidate is not None:
            return candidate

    raise FileNotFoundError(
        "Could not find Opentrons monorepo. Set OPENTRONS_ROOT in the environment "
        "or .env (expected app/Makefile and robot-server/Makefile)."
    )


def main() -> int:
    try:
        root = resolve_opentrons_root()
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
