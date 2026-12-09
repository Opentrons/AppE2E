# Opentrons desktop app + ODD E2E testing

ifneq (,$(wildcard .env))
include .env
export
endif

HEADED ?=
PYTEST_ARGS ?=
PYTEST_HEADED := $(if $(HEADED),HEADED=1,)

.PHONY: setup test-setup ensure-ffmpeg format lint typecheck prep check \
	configure-robot check-robot \
	_pytest-app _app-report-banner \
	test-app test-app-headed test-app-nav test-app-nav-headed \
	test-app-device-cards test-app-device-cards-headed \
	test-app-robot-settings test-app-robot-settings-headed \
	test-app-calibration test-app-calibration-headed \
	test-app-protocol-visualization test-app-protocol-visualization-headed \
	test-app-admin-headed run_abr_2_and_4 \
	ui test-ui catalog \
	test-odd test-odd-headed \
	playwriting \
	troubleshoot

# Robot Settings plan: open robot detail first, then settings (one Electron session).
ROBOT_SETTINGS_PATH := \
	tests/app/device_cards/test_devices_nav.py \
	tests/app/device_cards/test_robot_settings.py

# --- Setup & quality ---

setup: ensure-ffmpeg
	uv sync --frozen

# Video encoding (screencasts, suite mp4) calls ffmpeg on PATH.
ensure-ffmpeg:
	@if command -v ffmpeg >/dev/null 2>&1; then \
		echo "ffmpeg: already installed"; \
	elif command -v winget >/dev/null 2>&1; then \
		echo "ffmpeg: installing with winget"; \
		winget install --id Gyan.FFmpeg -e --source winget --accept-source-agreements --accept-package-agreements; \
	elif command -v brew >/dev/null 2>&1; then \
		echo "ffmpeg: installing with Homebrew"; \
		brew install ffmpeg; \
	elif command -v apt-get >/dev/null 2>&1; then \
		echo "ffmpeg: installing with apt"; \
		sudo apt-get update && sudo apt-get install -y ffmpeg; \
	else \
		echo "ffmpeg is required for test video encoding. Install it, then re-run make setup."; \
		exit 1; \
	fi

test-setup:
	uv run playwright install chromium --with-deps

format:
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy automation tests conftest.py

prep: format typecheck

check: lint typecheck

# --- Robot & app (Electron) ---

configure-robot:
	uv run python configure_robot.py

check-robot:
	uv run python -m automation.app_helpers.robot_connection $(ROBOT_IP)

_pytest-app:
	@status=0; \
	$(HEADED_ENV) uv run pytest $(TEST_PATH) $(PYTEST_ARGS) || status=$$?; \
	$(MAKE) --no-print-directory _app-report-banner; \
	exit $$status

test-app:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/app/ HEADED_ENV="$(PYTEST_HEADED)"

test-app-headed:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/app/ HEADED_ENV="HEADED=1"

# Interactive workflow picker — starts the server and opens http://127.0.0.1:8000.
# Alias: ``make test-ui``.
ui test-ui:
	uv run python -m automation.ui_runner.server

# Print local TestivAI Noise vs. real change verdicts (pass SNAPSHOTS="deck-map ...").
visual-review:
	uv run python -m automation.app_helpers.visual_witness $(SNAPSHOTS)

# Open visual-report/index.html in the browser (pass SNAPSHOTS="..." to filter CLI output).
visual-open:
	uv run python -m automation.app_helpers.visual_witness --open $(SNAPSHOTS)

# Approve TestivAI baselines (all by default, or pass SNAPSHOTS="deck-map ...").
visual-approve:
	uv run python -m automation.app_helpers.visual_witness --approve $(SNAPSHOTS)

# Refresh the static browse page from live tests + testing_workflows.md.
catalog:
	uv run python scripts/generate_test_catalog.py

test-app-nav:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/app/nav/ HEADED_ENV="$(PYTEST_HEADED)"

test-app-nav-headed:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/app/nav/ HEADED_ENV="HEADED=1"

test-app-device-cards:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/app/device_cards/ HEADED_ENV="$(PYTEST_HEADED)"

test-app-device-cards-headed:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/app/device_cards/ HEADED_ENV="HEADED=1"

# T69745–T69756: Devices → robot detail, then Robot Settings (same headed window).
# Optional filters: PYTEST_ARGS="-k 'not device_reset'" or "-k 'robot_detail or networking'"
test-app-robot-settings:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH="$(ROBOT_SETTINGS_PATH)" HEADED_ENV="$(PYTEST_HEADED)"

test-app-robot-settings-headed:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH="$(ROBOT_SETTINGS_PATH)" HEADED_ENV="HEADED=1"

# Interactive Flex setup prompt — keep -s so stdin/stdout stay attached.
test-app-calibration:
	@$(MAKE) --no-print-directory _pytest-app \
		TEST_PATH=tests/app/calibration/ \
		HEADED_ENV="$(PYTEST_HEADED)" \
		PYTEST_ARGS="-s $(PYTEST_ARGS)"

test-app-calibration-headed:
	@$(MAKE) --no-print-directory _pytest-app \
		TEST_PATH=tests/app/calibration/ \
		HEADED_ENV="HEADED=1" \
		PYTEST_ARGS="-s $(PYTEST_ARGS)"

# Protocol visualization (timeline / deck spotlight). Default protocol:
# VACUUM_PROTOCOL_NAME="Vacuum Module Full API Demo (Colored Liquids)"
test-app-protocol-visualization:
	@$(MAKE) --no-print-directory _pytest-app \
		TEST_PATH=tests/app/protocol_visualization/ HEADED_ENV="$(PYTEST_HEADED)"

test-app-protocol-visualization-headed:
	@$(MAKE) --no-print-directory _pytest-app \
		TEST_PATH=tests/app/protocol_visualization/ HEADED_ENV="HEADED=1"

# CRS logged-in set only. Existing tests/app/ targets stay logged out.
# Example: make test-app-admin-headed PYTEST_ARGS="-k test_robot_detail_from_devices_list"
test-app-admin-headed:
	@$(MAKE) --no-print-directory _pytest-app \
		TEST_PATH=tests/compliance/admin_walk/ \
		HEADED_ENV="HEADED=1"

# Flex ODD (remote CDP on ROBOT_IP:9223 — enable Developer Tools on the touchscreen first)
# Examples:
#   make test-odd-headed ROBOT_IP=10.14.19.200
#   make test-odd-headed PYTEST_ARGS="--robot-ip 10.14.19.200"
test-odd:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/odd/ HEADED_ENV="$(PYTEST_HEADED)"

test-odd-headed:
	@$(MAKE) --no-print-directory _pytest-app TEST_PATH=tests/odd/ HEADED_ENV="HEADED=1"

# ABR is excluded from ``test-app`` / ``test-app-headed`` (see tests/app/conftest.py).
run_abr_2_and_4:
	@$(MAKE) --no-print-directory _pytest-app \
		TEST_PATH=tests/app/abr_orchestration/test_abr_2_and_4.py HEADED_ENV="HEADED=1"

# Open the packaged app and pause in Playwright Inspector so clicks can be recorded.
# --timeout=0: the session waits until the Inspector is resumed or closed.
playwriting:
	@$(MAKE) --no-print-directory _pytest-app \
		TEST_PATH=tests/compliance/example_test.py \
		HEADED_ENV="HEADED=1" \
		PYTEST_ARGS="-s --timeout=0 $(PYTEST_ARGS)"

troubleshoot:
	@echo "Re-running last failures in headed mode..."
	-HEADED=1 uv run pytest --lf -s --tb=short

_app-report-banner:
	@echo ""
	@echo "---------------------------------------------------------"
	@echo "App tests finished."
	@echo "Open test-results/latest/report.html for the HTML report."
	@echo "Videos: test-results/latest/videos/ (headed runs; app_suite.mp4 stitches all tests)"
	@echo "Traces: test-results/latest/traces/"
	@echo "Dated runs: test-results/YYYY-MM/YYYY-MM-DD/"
	@echo "---------------------------------------------------------"
