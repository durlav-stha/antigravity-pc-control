"""Unit tests for Windows DPI awareness, virtual screen geometry, and coordinate clamping."""

from __future__ import annotations

import pytest

from pc_control.dpi import (
    VirtualScreenBounds,
    clamp_mouse_target,
    clamp_point_to_bounds,
    enable_dpi_awareness,
    get_system_dpi,
    get_virtual_screen_bounds,
    list_monitors,
    map_scaled_image_point_to_screen,
)


def test_dpi_awareness_and_live_virtual_screen() -> None:
    mode = enable_dpi_awareness()
    assert mode in ("per_monitor_v2", "per_monitor_v1", "shcore_per_monitor", "system_dpi_aware", "already_set_or_default")

    vs = get_virtual_screen_bounds()
    assert vs.width >= 800
    assert vs.height >= 600
    assert vs.right == vs.left + vs.width
    assert vs.bottom == vs.top + vs.height

    dpi = get_system_dpi()
    assert 72 <= dpi <= 480

    monitors = list_monitors()
    assert len(monitors) >= 1
    assert monitors[0].index == 1
    assert monitors[0].is_primary is True
    assert monitors[0].width >= 800
    assert monitors[0].scale_percent >= 100


def test_clamp_point_to_single_monitor_bounds() -> None:
    bounds = VirtualScreenBounds(left=0, top=0, width=1920, height=1080)
    assert clamp_point_to_bounds(500, 400, bounds) == (500, 400)
    assert clamp_point_to_bounds(-100, -50, bounds) == (0, 0)
    assert clamp_point_to_bounds(1920, 1080, bounds) == (1919, 1079)
    assert clamp_point_to_bounds(9999, 5000, bounds) == (1919, 1079)


def test_clamp_point_to_negative_multimonitor_bounds() -> None:
    bounds = VirtualScreenBounds(left=-1920, top=-200, width=3840, height=1280)
    assert clamp_point_to_bounds(-500, -100, bounds) == (-500, -100)
    assert clamp_point_to_bounds(-3000, -900, bounds) == (-1920, -200)
    assert clamp_point_to_bounds(2500, 1500, bounds) == (1919, 1079)


def test_clamp_mouse_target_avoids_pyautogui_failsafe_corners() -> None:
    bounds = VirtualScreenBounds(left=0, top=0, width=1920, height=1080)
    # Exact corners get nudged 1px inward to avoid self-tripping PyAutoGUI corner failsafe
    assert clamp_mouse_target(0, 0, bounds) == (1, 1)
    assert clamp_mouse_target(-50, -50, bounds) == (1, 1)
    assert clamp_mouse_target(1919, 0, bounds) == (1918, 1)
    assert clamp_mouse_target(0, 1079, bounds) == (1, 1078)
    assert clamp_mouse_target(5000, 5000, bounds) == (1918, 1078)
    # Non-corner edges remain exact
    assert clamp_mouse_target(500, 0, bounds) == (500, 0)
    assert clamp_mouse_target(0, 500, bounds) == (0, 500)
    assert clamp_mouse_target(960, 540, bounds) == (960, 540)


def test_scaled_image_point_mapping() -> None:
    # 1920x1080 downscaled to 1280x720 -> scale_factor = 2/3
    scale = 1280 / 1920
    sx, sy = map_scaled_image_point_to_screen(640, 360, capture_left=0, capture_top=0, scale_factor=scale)
    assert (sx, sy) == (960, 540)

    # Secondary monitor offset (-1920, 0)
    sx2, sy2 = map_scaled_image_point_to_screen(100, 200, capture_left=-1920, capture_top=50, scale_factor=0.5)
    assert (sx2, sy2) == (-1720, 450)

    with pytest.raises(ValueError, match="positive"):
        map_scaled_image_point_to_screen(10, 10, 0, 0, 0.0)
