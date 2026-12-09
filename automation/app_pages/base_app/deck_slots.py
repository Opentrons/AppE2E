"""Deck slot names shared by the visualization deck and Slot Spotlight.

The app renders every slot name through ``RobotInfoLabel``, which exposes
``data-testid="RobotInfoLabel_<name>"`` (``RobotInfoLabel_A1``, ``RobotInfoLabel_D3``,
…). The same component draws the A-D / 1-4 axis labels on the main deck map and
the slot header inside the Slot Spotlight window, so one vocabulary connects both.
"""

from __future__ import annotations

import re

FLEX_ROWS: tuple[str, ...] = ("A", "B", "C", "D")
FLEX_COLUMNS: tuple[str, ...] = ("1", "2", "3", "4")

#: Every Flex deck slot, row-major (``A1`` … ``D4``). Column 4 is the staging area.
FLEX_DECK_SLOTS: tuple[str, ...] = tuple(f"{row}{column}" for row in FLEX_ROWS for column in FLEX_COLUMNS)

#: Flex (``A1``-``D4``) or OT-2 (``1``-``12``) slot names. Excludes axis letters and icon names.
SLOT_NAME = re.compile(r"^(?:[A-D][1-4]|[1-9]|1[0-2])$")

ROBOT_INFO_LABEL_PREFIX = "RobotInfoLabel_"


def normalize_slot(slot: str) -> str:
    """Return ``slot`` upper-cased and stripped, or raise ``ValueError`` if it is not a deck slot."""
    name = slot.strip().upper()
    if SLOT_NAME.fullmatch(name) is None:
        raise ValueError(f"{slot!r} is not a deck slot name (expected A1-D4 or 1-12)")
    return name


def slot_test_id(slot: str) -> str:
    """``data-testid`` of the ``RobotInfoLabel`` that shows ``slot``."""
    return f"{ROBOT_INFO_LABEL_PREFIX}{normalize_slot(slot)}"


def slot_from_test_id(test_id: str | None) -> str | None:
    """Return the slot name encoded in a ``RobotInfoLabel_*`` test id, else ``None``.

    Module-icon labels (``RobotInfoLabel_ot-heater-shaker``) and axis labels
    (``RobotInfoLabel_A``) are not slots and return ``None``.
    """
    if not test_id or not test_id.startswith(ROBOT_INFO_LABEL_PREFIX):
        return None
    name = test_id.removeprefix(ROBOT_INFO_LABEL_PREFIX)
    return name if SLOT_NAME.fullmatch(name) else None
