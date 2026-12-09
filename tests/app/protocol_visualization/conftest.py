"""Protocol visualization suite — deck timeline + Slot Spotlight flows."""

from __future__ import annotations

import os

import pytest

from automation.app_helpers.test_progress import make_suite_logstart

pytestmark = pytest.mark.protocol_visualization

pytest_runtest_logstart = make_suite_logstart("protocol_visualization")

DEFAULT_VACUUM_PROTOCOL_NAME = os.environ.get(
    "VACUUM_PROTOCOL_NAME",
    "Vacuum Module Full API Demo (Colored Liquids)",
)


@pytest.fixture(scope="session")
def vacuum_protocol_name() -> str:
    """Protocol used for vacuum manifold visualization checks.

    Override with ``VACUUM_PROTOCOL_NAME`` when the installed title differs.
    """
    return DEFAULT_VACUUM_PROTOCOL_NAME
