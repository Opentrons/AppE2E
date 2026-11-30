"""Robot Settings tab exercises on the robot detail page.

Runs after ``test_devices_nav`` and before device-card smoke tests. Covers
T69745–T69756 plus Analytics in plan order. Device Reset (T69755) runs last
because it restarts the robot.

TODO(T69745/T69746): Handle non-connectable robots that redirect Calibration → Networking.
TODO(T69751): Pause protocol when robot door opens — OT-2 only; not exercised on Flex.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page

from automation.app_helpers.app_version import parse_app_version, versions_match
from automation.app_helpers.robot_connection import RobotConnection
from automation.app_helpers.test_progress import log_done, log_step
from automation.app_pages import AppSettingsPage, DevicesPage, RobotSettingsPage

ROBOT_DETAIL_REQUIRED = "tests/app/device_cards/test_devices_nav.py::test_robot_detail_from_devices_list"


@pytest.fixture(scope="session")
def robot_settings_page(run_local_app: Page, robot_name: str) -> RobotSettingsPage:
    """Shared Robot Settings page object (navigation happens per test, while video records).

    Name must not start with ``_``: CRS admin-walk mirrors use ``import *``, which
    skips underscore names and would leave ``robot_settings`` without this fixture.
    """
    return RobotSettingsPage(run_local_app, robot_name=robot_name)


@pytest.fixture
def robot_settings(robot_settings_page: RobotSettingsPage, robot_name: str) -> RobotSettingsPage:
    """Open Robot Settings inside each test so headed video includes the navigation."""
    log_step(f"Open Robot Settings for '{robot_name}'")
    robot_settings_page.navigate()
    log_done(f"Robot Settings loaded ({robot_name})")
    return robot_settings_page


@pytest.mark.workflow(
    group="robot_settings",
    section="Calibration",
    label="About Calibration",
    order=10,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69745", "About Calibration"),),
)
def test_calibration_about_calibration(robot_settings: RobotSettingsPage) -> None:
    """T69745: Robot Settings > Calibration > About Calibration."""
    log_step("Validate About Calibration section")
    robot_settings.validate_calibration_about()
    log_done("About Calibration OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Calibration",
    label="Pipette Calibrations",
    order=20,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69746", "Pipette Calibrations"),),
)
def test_calibration_pipette_calibrations(robot_settings: RobotSettingsPage) -> None:
    """T69746: Robot Settings > Calibration > Pipette Calibrations."""
    log_step("Validate Pipette Calibrations section")
    robot_settings.validate_calibration_pipettes()
    log_done("Pipette Calibrations OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Networking",
    label="Networking",
    order=30,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69747", "Networking"),),
)
def test_networking(robot_settings: RobotSettingsPage) -> None:
    """T69747: Robot Settings > Networking — active tab."""
    log_step("Open Networking tab")
    robot_settings.validate_networking()
    log_done("Networking tab OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Camera",
    label="Privacy and camera usage",
    order=40,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69748", "Privacy"),),
)
def test_privacy(robot_settings: RobotSettingsPage) -> None:
    """T69748: Robot Settings > Camera — enable camera and exercise usage."""
    log_step("Enable Camera Status and exercise usage settings")
    robot_settings.validate_privacy()
    log_done("Privacy OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Advanced",
    label="Rename robot and restore name",
    order=50,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69749", "Robot Name"),),
)
def test_advanced_robot_name(robot_settings: RobotSettingsPage) -> None:
    """T69749: Robot Settings > Advanced > Robot Name."""
    log_step("Validate Robot Name and rename slideout")
    robot_settings.validate_advanced_robot_name()
    log_done("Robot Name OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Advanced",
    label="Robot Server Version",
    order=60,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69750", "Robot server Version"),),
)
def test_advanced_robot_server_version(robot_settings: RobotSettingsPage) -> None:
    """T69750: Robot Settings > Advanced > Robot server Version."""
    log_step("Validate Robot Server Version")
    robot_settings.validate_advanced_robot_server_version()
    log_done("Robot Server Version OK")


@pytest.mark.skip(reason="TODO(T69751): OT-2 only — pause on door open not exercised on Flex")
@pytest.mark.workflow(
    group="robot_settings",
    section="Advanced",
    label="Pause protocol when door opens",
    order=70,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69751", "Pause protocol when robot door opens"),),
)
def test_advanced_pause_on_door_open(robot_settings: RobotSettingsPage) -> None:
    """T69751: Robot Settings > Advanced > Pause protocol when robot door opens."""
    log_step("Validate pause-on-door-open toggle when present")
    robot_settings.validate_advanced_pause_on_door_open()
    log_done("Pause on door open OK")


@pytest.mark.robot_camera
@pytest.mark.workflow(
    group="robot_settings",
    section="Overview",
    label="Home gantry",
    order=80,
    requires=ROBOT_DETAIL_REQUIRED,
)
def test_home_gantry_from_overview_overflow(robot_settings: RobotSettingsPage) -> None:
    """Home gantry via Robot Overview overflow (not Advanced Settings).

    Must run before any test that loads a protocol onto the robot: Home gantry
    is disabled while a current protocol run exists (``useIsRobotBusy``).
    Protocol-run workflows require this node so the UI runner keeps that order.

    ``robot_camera`` ensures Camera + Live video are on, then records Flex HLS
    beside the app screencast. Uses ``RobotOverviewOverflowMenu_homeGantry_{robot_name}``.
    """
    log_step("Home gantry from Robot Overview overflow menu")
    DevicesPage(robot_settings.page, robot_name=robot_settings.robot_name).home_gantry()
    # Session-scoped robot_settings tests continue on Robot Settings afterward.
    robot_settings.navigate()
    log_done("Gantry homing OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Advanced",
    label="Jupyter Notebook",
    order=90,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69753", "Jupyter Notebook"),),
)
def test_advanced_jupyter_notebook(robot_settings: RobotSettingsPage) -> None:
    """T69753: Robot settings > Advanced > Jupyter Notebook."""
    log_step("Validate Jupyter Notebook section")
    robot_settings.validate_advanced_jupyter_notebook()
    log_done("Jupyter Notebook OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Advanced",
    label="Update robot software",
    order=100,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69754", "Update robot software"),),
)
def test_advanced_update_robot_software(robot_settings: RobotSettingsPage) -> None:
    """T69754: Robot Settings > Advanced > Update robot software."""
    log_step("Validate Update Robot Software section")
    robot_settings.validate_advanced_update_robot_software()
    log_done("Update robot software OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Advanced",
    label="Robot Server reinstall",
    order=110,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69756", "Robot Server Reinstall"),),
)
def test_advanced_robot_server_reinstall(robot_settings: RobotSettingsPage) -> None:
    """T69756: Robot settings > Advanced > Robot Server Reinstall."""
    log_step("Validate Robot Server reinstall controls")
    robot_settings.validate_advanced_robot_server_reinstall()
    log_done("Robot Server Reinstall OK")


@pytest.mark.workflow(
    group="robot_settings",
    section="Camera",
    label="Camera analytics settings",
    order=120,
    requires=ROBOT_DETAIL_REQUIRED,
)
def test_analytics(robot_settings: RobotSettingsPage) -> None:
    """Analytics: Camera usage settings on Robot Settings > Camera."""
    log_step("Validate Camera usage/analytics controls")
    robot_settings.validate_analytics()
    log_done("Analytics OK")


@pytest.mark.slow
@pytest.mark.workflow(
    group="robot_settings",
    # Own section so it sorts after every other Robot settings section in ``make ui``.
    section="Device reset",
    label="Device Reset, then app/robot versions match",
    order=130,
    requires=ROBOT_DETAIL_REQUIRED,
    cases=(("T69755", "Device Reset"),),
)
def test_advanced_device_reset(
    run_local_app: Page,
    robot_name: str,
    robot_connection: RobotConnection,
) -> None:
    """T69755: Robot Settings > Advanced > Device Reset (all except SSH keys).

    Restarts the robot; keep this last in the robot_settings group. After the
    UI confirms, wait for ``/health`` plus a settle period, then assert the
    desktop App Software Version matches Robot server version (UI + ``/health``).
    """
    log_step("Device Reset: select all except SSH public keys, then restart")
    settings = RobotSettingsPage(run_local_app, robot_name=robot_name)
    settings.reset_all_except_ssh()
    log_done("Device reset confirmed; landed on Devices")

    log_step("Wait for robot /health after device reset, then settle 2 minutes")
    health = robot_connection.wait_for_ready_after_reset()
    log_done("Robot healthy again after device reset")

    api_version = str(health.get("api_version") or health.get("api_Version") or "").strip()
    if not api_version:
        raise AssertionError(f"/health cleared but api_version missing: {health!r}")

    log_step("Read App Software Version and Robot server version after health clears")
    app_raw = AppSettingsPage(run_local_app).read_app_software_version()
    # Prefer the configured name; fall back to /health name if reset renamed the robot.
    health_name = str(health.get("name") or "").strip()
    settings = RobotSettingsPage(run_local_app, robot_name=robot_name)
    try:
        robot_ui = settings.read_robot_server_version()
    except Exception:
        if not health_name or health_name == robot_name:
            raise
        log_step(f"Robot not found as {robot_name!r}; retrying as /health name {health_name!r}")
        settings = RobotSettingsPage(run_local_app, robot_name=health_name)
        robot_ui = settings.read_robot_server_version()
    log_done(f"App={app_raw!r}, Robot UI={robot_ui!r}, /health api_version={api_version!r}")

    log_step("Assert app and robot server versions are the same")
    if not versions_match(app_raw, api_version):
        raise AssertionError(
            f"App Software Version {app_raw!r} ({parse_app_version(app_raw)}) does not match "
            f"/health api_version {api_version!r} ({parse_app_version(api_version)})"
        )
    if not versions_match(app_raw, robot_ui):
        raise AssertionError(
            f"App Software Version {app_raw!r} ({parse_app_version(app_raw)}) does not match "
            f"Robot server version {robot_ui!r} ({parse_app_version(robot_ui)})"
        )
    log_done(f"App and robot server versions match ({parse_app_version(app_raw)})")
