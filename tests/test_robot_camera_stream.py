"""Unit tests for Flex HLS URL helpers used by dual-feed recording."""

from __future__ import annotations

from automation.app_helpers.robot_camera_stream import ensure_camera_enabled, robot_hls_url


def test_robot_hls_url_uses_robot_port() -> None:
    assert robot_hls_url("10.14.19.176") == "http://10.14.19.176:31950/hls/stream.m3u8"


def test_ensure_camera_enabled_skips_post_when_already_on(monkeypatch) -> None:
    calls: list[str] = []

    def fake_get(_ip=None):
        calls.append("get")
        return {"cameraEnabled": True, "liveStreamEnabled": True}

    def fake_post(*_a, **_k):
        calls.append("post")
        raise AssertionError("should not POST when already enabled")

    monkeypatch.setattr(
        "automation.app_helpers.robot_camera_stream.get_camera_enablement",
        fake_get,
    )
    monkeypatch.setattr("httpx.Client", fake_post)
    assert ensure_camera_enabled("10.14.19.176") is True
    assert calls == ["get"]
