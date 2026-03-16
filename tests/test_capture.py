"""Tests for the LongShot capture engine."""

import asyncio
from pathlib import Path

import pytest

from longshot.capture import CaptureOptions, OutputFormat, WaitStrategy, run_capture
from longshot.devices import get_device, list_devices, DEVICE_PRESETS


class TestDevices:
    def test_list_devices(self) -> None:
        devices = list_devices()
        assert len(devices) > 0
        assert "desktop" in devices

    def test_get_known_device(self) -> None:
        device = get_device("desktop")
        assert device.width == 1440
        assert device.height == 900
        assert device.device_scale_factor == 2.0

    def test_get_unknown_device_falls_back(self) -> None:
        device = get_device("nonexistent")
        assert device == DEVICE_PRESETS["desktop"]

    def test_iphone_is_mobile(self) -> None:
        device = get_device("iphone-14")
        assert device.is_mobile is True

    def test_desktop_is_not_mobile(self) -> None:
        device = get_device("desktop")
        assert device.is_mobile is False


class TestCaptureOptions:
    def test_default_output_path_generation(self) -> None:
        opts = CaptureOptions(url="https://example.com/page")
        path = opts.resolve_output_path()
        assert path.name.startswith("example_com_")
        assert path.suffix == ".png"

    def test_explicit_output_path(self) -> None:
        opts = CaptureOptions(url="https://example.com", output="my_shot.png")
        path = opts.resolve_output_path()
        assert path.name == "my_shot.png"

    def test_jpeg_format_extension(self) -> None:
        opts = CaptureOptions(url="https://test.com", format=OutputFormat.JPEG)
        path = opts.resolve_output_path()
        assert path.suffix == ".jpeg"

    def test_webp_format_extension(self) -> None:
        opts = CaptureOptions(url="https://test.com", format=OutputFormat.WEBP)
        path = opts.resolve_output_path()
        assert path.suffix == ".webp"


class TestCapture:
    """Integration tests that require Playwright browsers to be installed."""

    @pytest.fixture(autouse=True)
    def _setup_output_dir(self, tmp_path: Path) -> None:
        self.output_dir = tmp_path

    def test_capture_simple_page(self) -> None:
        output = self.output_dir / "test.png"
        options = CaptureOptions(
            url="https://example.com",
            output=str(output),
            delay=0.2,
            scroll_delay=0.1,
        )
        progress_messages: list[str] = []
        result = run_capture(options, on_progress=progress_messages.append)

        assert result.path.exists()
        assert result.file_size > 0
        assert result.width > 0
        assert result.height > 0
        assert result.elapsed > 0
        assert len(progress_messages) > 0

    def test_capture_jpeg_format(self) -> None:
        output = self.output_dir / "test.jpeg"
        options = CaptureOptions(
            url="https://example.com",
            output=str(output),
            format=OutputFormat.JPEG,
            quality=80,
            delay=0.2,
            scroll_delay=0.1,
        )
        result = run_capture(options)
        assert result.path.exists()
        assert result.path.suffix == ".jpeg"

    def test_capture_viewport_only(self) -> None:
        output = self.output_dir / "viewport.png"
        options = CaptureOptions(
            url="https://example.com",
            output=str(output),
            full_page=False,
            delay=0.2,
        )
        result = run_capture(options)
        assert result.path.exists()

    def test_capture_with_dark_mode(self) -> None:
        output = self.output_dir / "dark.png"
        options = CaptureOptions(
            url="https://example.com",
            output=str(output),
            dark_mode=True,
            delay=0.2,
            scroll_delay=0.1,
        )
        result = run_capture(options)
        assert result.path.exists()

    def test_capture_mobile_device(self) -> None:
        output = self.output_dir / "mobile.png"
        options = CaptureOptions(
            url="https://example.com",
            output=str(output),
            device="iphone-14",
            delay=0.2,
            scroll_delay=0.1,
        )
        result = run_capture(options)
        assert result.path.exists()

    def test_capture_custom_dimensions(self) -> None:
        output = self.output_dir / "custom.png"
        options = CaptureOptions(
            url="https://example.com",
            output=str(output),
            width=800,
            height=600,
            delay=0.2,
            scroll_delay=0.1,
        )
        result = run_capture(options)
        assert result.path.exists()

    def test_capture_with_custom_css(self) -> None:
        output = self.output_dir / "styled.png"
        options = CaptureOptions(
            url="https://example.com",
            output=str(output),
            extra_css="body { background: red !important; }",
            delay=0.2,
            scroll_delay=0.1,
        )
        result = run_capture(options)
        assert result.path.exists()

    def test_capture_invalid_url_raises(self) -> None:
        output = self.output_dir / "fail.png"
        options = CaptureOptions(
            url="https://this-domain-does-not-exist-xyz123.com",
            output=str(output),
            wait_timeout=5000,
            delay=0,
        )
        with pytest.raises(RuntimeError, match="Failed to load page"):
            run_capture(options)
