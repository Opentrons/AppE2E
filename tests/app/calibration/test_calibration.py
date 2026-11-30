from __future__ import annotations

import pytest
from playwright.sync_api import Page

from automation.app_helpers.clear_protocol_run import cancel_open_protocol_run_if_present
from automation.app_helpers.test_progress import log_done, log_step
from automation.app_pages import DeckConfigurationPage
from automation.app_pages.LPC_Helpers.calibration_helper import CalibrationHelper

# Gripper calibration is still manual (see Flex setup prompt).
# Modules require a calibrated pipette; deck check is optional (not a locked prereq).
# Please ensure your device is reset manually before this suite
# (Robot Settings > Advanced > Device Reset: pipette / gripper / module calibration,
# protocol run history, labware offsets — then wait for the robot to come back).
# An open protocol run blocks calibrate + deck edits; tests cancel one if present.
# Robot-moving calibration tests use ``@pytest.mark.robot_camera`` to enable the
# Flex camera (if needed) and record HLS beside the app screencast.

"""
C44408	HS Calibration
C44407	TD Calibration
C44406	TC Calibration
C44404	Devices > Robot > Protocol Run > Module controls
"""

PIPETTE_96_CHANNEL = "tests/app/calibration/test_calibration.py::test_96_channel_calibration"


@pytest.mark.workflow(group="calibration", section="Status", label="Review calibration status", order=10)
def test_calibration_flow(run_local_app: Page, robot_name: str) -> None:
    """List pipette, gripper, and module calibration status on Robot Settings."""
    log_step(f"Open Robot Settings Calibration for '{robot_name}'")
    calibration = CalibrationHelper(run_local_app, robot_name=robot_name)
    calibration.get_calibration_page()

    log_step("List calibration status for pipettes, grippers, and modules")
    items = calibration.list_calibration_status()
    for item in items:
        if item.is_calibrated:
            log_step(f"{item.category}: {item.label} ({item.serial}) - {item.state_label} ({item.status})")
        else:
            log_step(f"{item.category}: {item.label} ({item.serial}) - {item.state_label}")

    if calibration.is_calibration_needed():
        log_done(f"Calibration needed on at least one instrument ({robot_name})")
    else:
        log_done(f"All calibratable instruments are calibrated ({robot_name})")


@pytest.mark.workflow(
    group="calibration",
    section="Status",
    label="Open calibration overflow menus",
    order=20,
)
def test_calibration_overflow_menu(run_local_app: Page, robot_name: str) -> None:
    """Open overflow menu for each instrument that shows Not calibrated."""
    log_step(f"Open Robot Settings Calibration for '{robot_name}'")
    calibration = CalibrationHelper(run_local_app, robot_name=robot_name)
    calibration.get_calibration_page()

    log_step("Open overflow menus for uncalibrated instruments")
    # Pick categories as needed, e.g. categories=["pipette", "gripper"]
    uncalibrated = calibration.verify_overflow_menus()
    if not uncalibrated:
        pytest.skip("No uncalibrated instruments on Robot Settings > Calibration")

    log_done(f"Overflow menus verified for uncalibrated instruments ({robot_name})")


@pytest.mark.robot_camera
@pytest.mark.workflow(
    group="calibration",
    section="Pipette",
    label="Calibrate 96-channel pipette",
    order=30,
    cases=(("T69746", "Pipette Calibrations"),),
)
def test_96_channel_calibration(run_local_app: Page, robot_name: str) -> None:
    """Run the full Flex 96-channel pipette calibration wizard.

    After attach-probe Continue, SelectCalibrationSlot offers B2/C2 (default B2)
    unless a waste chute is on deck, which forces B2 and skips the picker.
    """
    cancel_open_protocol_run_if_present(run_local_app, robot_name=robot_name)
    log_step(f"Open Robot Settings Calibration for '{robot_name}'")
    calibration = CalibrationHelper(run_local_app, robot_name=robot_name)
    calibration.get_calibration_page()

    log_step("Run 96-channel calibration (attach probe when prompted; pick B2/C2 if offered)")
    item = calibration.run_96_channel_calibration()
    log_done(f"{calibration.last_success_message} - {item.label} ({item.serial})")


@pytest.mark.workflow(
    group="calibration",
    section="Deck check",
    label="Check deck configuration for modules",
    order=40,
)
def test_deck_configuration_before_modules(
    run_local_app: Page,
    robot_name: str,
    device_details_tabs: bool,
) -> None:
    """Verify deck slots before Module Wizard calibration.

    Missing modules are added on their standard slots (Temperature D1, Heater-Shaker
    C1, Thermocycler B1, Absorbance Plate Reader B3). A trash bin is removed and
    replaced with a deck expansion slot, then every other empty expansion column
    (A4, B4, C4, D4) gets a staging area, the same fixture the ODD deck setup adds
    on A4.
    """
    if not device_details_tabs:
        pytest.skip("Deck Configuration tab requires the Device Details tabs layout.")

    cancel_open_protocol_run_if_present(run_local_app, robot_name=robot_name)
    log_step(f"Check Deck Configuration for '{robot_name}' before module calibration")
    deck = DeckConfigurationPage(run_local_app, robot_name=robot_name)
    labels = deck.ensure_calibration_modules_configured()
    log_done(f"Deck ready for module calibration: {labels}")


@pytest.mark.robot_camera
@pytest.mark.workflow(
    group="calibration",
    section="Modules",
    label="Calibrate Heater-Shaker",
    order=50,
    requires=PIPETTE_96_CHANNEL,
    cases=(("C44408", "HS Calibration"),),
)
def test_heater_shaker_calibration(run_local_app: Page, robot_name: str) -> None:
    """Run the full Heater-Shaker Module Wizard calibration from Robot Settings.

    Requires an attached Heater-Shaker Module GEN1 with deck location configured,
    a calibrated pipette, calibration adapter + probe ready, and the module cool.

    Steps:
    - Calibrate module from the Module Calibration overflow menu
    - Start setup (firmware check runs first and may need Install update)
    - Confirm location
    - Verify the in-motion screen, no clicking
    - Confirm placement (secure the adapter with the T10 Torx screw first)
    - Verify the in-motion screen, no clicking
    - Begin calibration (attach the probe first)
    - Verify probing runs, no clicking
    - Complete calibration (remove the probe first)
    - Finish on the "successfully set up" screen
    """
    log_step(f"Open Robot Settings Calibration for '{robot_name}'")
    calibration = CalibrationHelper(run_local_app, robot_name=robot_name)
    calibration.get_calibration_page()

    log_step("Run Heater-Shaker calibration (adapter + probe when prompted)")
    item = calibration.run_heater_shaker_calibration()
    log_done(f"{calibration.last_success_message} - {item.label} ({item.serial})")


@pytest.mark.robot_camera
@pytest.mark.workflow(
    group="calibration",
    section="Modules",
    label="Calibrate Temperature Module",
    order=60,
    requires=PIPETTE_96_CHANNEL,
    cases=(("C44407", "TD Calibration"),),
)
def test_temperature_module_calibration(run_local_app: Page, robot_name: str) -> None:
    """Run the full Temperature Module Wizard calibration from Robot Settings.

    Requires an attached Temperature Module GEN2 with deck location configured,
    a calibrated pipette, calibration adapter + probe ready, and the module cool.

    Steps:
    - Calibrate module from the Module Calibration overflow menu
    - Start setup (firmware check runs first and may need Install update)
    - Confirm location
    - Verify the in-motion screen, no clicking
    - Confirm placement (place the adapter flush on the module first)
    - Verify the in-motion screen, no clicking
    - Begin calibration (attach the probe first)
    - Verify probing runs, no clicking
    - Complete calibration (remove the probe first)
    - Finish on the "successfully set up" screen
    """
    log_step(f"Open Robot Settings Calibration for '{robot_name}'")
    calibration = CalibrationHelper(run_local_app, robot_name=robot_name)
    calibration.get_calibration_page()

    log_step("Run Temperature Module calibration (adapter + probe when prompted)")
    item = calibration.run_temperature_module_calibration()
    log_done(f"{calibration.last_success_message} - {item.label} ({item.serial})")


@pytest.mark.robot_camera
@pytest.mark.workflow(
    group="calibration",
    section="Modules",
    label="Calibrate Thermocycler",
    order=70,
    requires=PIPETTE_96_CHANNEL,
    cases=(("C44406", "TC Calibration"),),
)
def test_thermocycler_calibration(run_local_app: Page, robot_name: str) -> None:
    """Run the full Thermocycler Module Wizard calibration from Robot Settings.

    Requires an attached Thermocycler Module GEN2 with deck location configured,
    a calibrated pipette, calibration adapter + probe ready, and the module cool.
    Open the Thermocycler lid before Confirm placement.

    Steps:
    - Calibrate module from the Module Calibration overflow menu
    - Start setup (firmware check runs first and may need Install update)
    - Confirm location
    - Verify the in-motion screen, no clicking
    - Confirm placement (lid open, adapter flush on the module first)
    - Verify the in-motion screen, no clicking
    - Begin calibration (attach the probe first)
    - Verify probing runs, no clicking
    - Complete calibration (remove the probe first)
    - Finish on the "successfully set up" screen
    """
    log_step(f"Open Robot Settings Calibration for '{robot_name}'")
    calibration = CalibrationHelper(run_local_app, robot_name=robot_name)
    calibration.get_calibration_page()

    log_step("Run Thermocycler calibration (adapter + probe when prompted)")
    item = calibration.run_thermocycler_calibration()
    log_done(f"{calibration.last_success_message} - {item.label} ({item.serial})")
