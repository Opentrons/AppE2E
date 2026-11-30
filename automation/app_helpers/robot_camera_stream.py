"""Record the Flex robot HLS live stream beside headed app screencasts.

``@pytest.mark.robot_camera`` tests call :func:`ensure_camera_enabled` first
(check ``GET /camera``, enable Camera + Live video via ``POST /camera`` if needed),
then record ``http://{ROBOT_IP}:31950/hls/stream.m3u8`` (``.m3u`` fallback).
Individual ``stream-N.ts`` segments are ephemeral and must not be hard-coded.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from automation.app_helpers.ffmpeg_setup import tool_executable
from automation.app_helpers.robot_connection import ROBOT_PORT, resolve_robot_ip

_OPENTRONS_HEADERS = {"Opentrons-Version": "*"}
_STREAM_WAIT_S = 30.0
_STREAM_POLL_S = 1.0
_PLAYLIST_SUFFIXES = ("stream.m3u8", "stream.m3u")


def robot_hls_url(robot_ip: str | None = None, *, suffix: str = "stream.m3u8") -> str:
    """Return an absolute HLS playlist URL for the robot live stream."""
    ip = (robot_ip or "").strip() or resolve_robot_ip()
    return f"http://{ip}:{ROBOT_PORT}/hls/{suffix}"


def _camera_base(robot_ip: str | None = None) -> str:
    ip = (robot_ip or "").strip() or resolve_robot_ip()
    return f"http://{ip}:{ROBOT_PORT}"


def get_camera_enablement(robot_ip: str | None = None) -> dict[str, Any]:
    """Return ``GET /camera`` JSON (camera / live-stream / error-recovery flags)."""
    url = f"{_camera_base(robot_ip)}/camera"
    with httpx.Client(headers=_OPENTRONS_HEADERS, timeout=10.0) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.json()


def camera_stream_status(robot_ip: str | None = None) -> dict[str, object]:
    """Return ``GET /camera/stream`` JSON (enabled flag + relative URLs)."""
    url = f"{_camera_base(robot_ip)}/camera/stream"
    with httpx.Client(headers=_OPENTRONS_HEADERS, timeout=10.0) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.json()


def ensure_camera_enabled(robot_ip: str | None = None) -> bool:
    """Check camera + live video; enable both via robot API when either is off.

    Returns True when both flags are on afterward (or already were). Soft-fails
    with a warning and False if the robot rejects the request.
    """
    ip = (robot_ip or "").strip() or resolve_robot_ip()
    try:
        status = get_camera_enablement(ip)
    except Exception as error:  # noqa: BLE001
        print(f"\n⚠️  Could not read robot camera status: {error}")
        return False

    camera_on = bool(status.get("cameraEnabled"))
    live_on = bool(status.get("liveStreamEnabled"))
    if camera_on and live_on:
        print("\n📷 Robot camera already enabled (Camera + Live video)")
        return True

    print(
        f"\n📷 Enabling robot camera "
        f"(cameraEnabled={camera_on} → True, liveStreamEnabled={live_on} → True)"
    )
    try:
        with httpx.Client(headers=_OPENTRONS_HEADERS, timeout=15.0) as client:
            response = client.post(
                f"{_camera_base(ip)}/camera",
                json={"data": {"cameraEnabled": True, "liveStreamEnabled": True}},
            )
            response.raise_for_status()
            updated = response.json()
    except Exception as error:  # noqa: BLE001
        print(f"\n⚠️  Could not enable robot camera: {error}")
        return False

    ok = bool(updated.get("cameraEnabled")) and bool(updated.get("liveStreamEnabled"))
    if ok:
        print("\n📷 Robot camera enabled")
    else:
        print(f"\n⚠️  Robot camera enable returned unexpected payload: {updated}")
    return ok


def wait_for_hls_playlist(robot_ip: str | None = None, *, timeout_s: float = _STREAM_WAIT_S) -> str | None:
    """Poll until an HLS playlist responds, returning its URL or ``None``."""
    ip = (robot_ip or "").strip() or resolve_robot_ip()
    candidates = [robot_hls_url(ip, suffix=suffix) for suffix in _PLAYLIST_SUFFIXES]
    deadline = time.monotonic() + timeout_s
    last_error = ""
    while time.monotonic() < deadline:
        try:
            status = camera_stream_status(ip)
            if not status.get("enabled"):
                last_error = "live stream not enabled on robot"
            else:
                statuses: list[int] = []
                with httpx.Client(timeout=5.0, follow_redirects=True) as client:
                    for playlist in candidates:
                        response = client.get(playlist)
                        statuses.append(response.status_code)
                        if response.status_code == 200 and response.text.strip():
                            return playlist
                last_error = f"playlist HTTP {statuses}"
        except Exception as error:  # noqa: BLE001 — surface last failure in the warning
            last_error = str(error)
        time.sleep(_STREAM_POLL_S)
    print(f"\n⚠️  Robot camera stream not ready ({last_error})")
    return None


@dataclass
class RobotCameraRecording:
    """In-flight ffmpeg capture of the robot HLS stream."""

    output_path: Path
    hls_url: str
    process: subprocess.Popen[bytes] | None = None


class RobotCameraRecorder:
    """Capture the robot HLS playlist to an mp4 with ffmpeg until stopped."""

    def __init__(self, output_path: Path, *, robot_ip: str | None = None) -> None:
        self.output_path = output_path
        self.robot_ip = (robot_ip or "").strip() or resolve_robot_ip()
        self._recording: RobotCameraRecording | None = None

    @property
    def hls_url(self) -> str:
        return robot_hls_url(self.robot_ip)

    def start(self) -> str | None:
        """Ensure camera is on, then record once the playlist is reachable."""
        ffmpeg = tool_executable("ffmpeg")
        if ffmpeg is None:
            print("\n⚠️  ffmpeg missing; skipping robot camera recording")
            return None
        ensure_camera_enabled(self.robot_ip)
        playlist = wait_for_hls_playlist(self.robot_ip)
        if playlist is None:
            return None
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        # Re-encode so a SIGINT still yields a playable mp4 (stream copy often truncates).
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            playlist,
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "28",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(self.output_path),
        ]
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        except OSError as error:
            print(f"\n⚠️  Unable to start robot camera recording: {error}")
            return None
        self._recording = RobotCameraRecording(
            output_path=self.output_path,
            hls_url=playlist,
            process=process,
        )
        print(f"\n📷 Recording robot camera → {self.output_path.name}")
        return playlist

    def stop(self) -> Path | None:
        """Stop ffmpeg and return the saved mp4 when it looks valid."""
        recording = self._recording
        self._recording = None
        if recording is None or recording.process is None:
            return None
        process = recording.process
        if process.poll() is None:
            _interrupt_ffmpeg(process)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        stderr = ""
        if process.stderr is not None:
            try:
                stderr = process.stderr.read().decode("utf-8", errors="replace").strip()
            except OSError:
                stderr = ""
        if not recording.output_path.exists() or recording.output_path.stat().st_size == 0:
            detail = f" ({stderr})" if stderr else ""
            print(f"\n⚠️  Robot camera recording produced no file{detail}")
            recording.output_path.unlink(missing_ok=True)
            return None
        print(f"\n📷 Robot camera saved → {recording.output_path.name}")
        return recording.output_path


def _interrupt_ffmpeg(process: subprocess.Popen[bytes]) -> None:
    """Ask ffmpeg to finalize the container, then escalate if needed."""
    try:
        if os.name == "nt":
            process.terminate()
        else:
            process.send_signal(signal.SIGINT)
    except (ProcessLookupError, OSError):
        try:
            process.terminate()
        except ProcessLookupError:
            return