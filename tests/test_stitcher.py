"""Tests for the image stitching engine.

Uses synthetic images to verify overlap detection and frame stitching
without requiring macOS or any screen capture.
"""

from __future__ import annotations

import numpy as np
import pytest

from longshot.stitcher import (
    FixedRegion,
    detect_fixed_regions,
    find_overlap,
    frames_are_identical,
    stitch_frames,
    to_gray,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_page(height: int = 2000, width: int = 600, channels: int = 3,
               seed: int = 42) -> np.ndarray:
    """Create a tall synthetic page with varied, non-repeating content."""
    rng = np.random.RandomState(seed)
    page = rng.randint(30, 225, (height, width, channels), dtype=np.uint8)
    for y in range(0, height, 40):
        page[y: y + 2, :, :] = rng.randint(0, 255, (1, width, channels))
    return page


def _window(page: np.ndarray, scroll_y: int, view_h: int,
            header: np.ndarray | None = None,
            footer: np.ndarray | None = None) -> np.ndarray:
    """Simulate a window view of the page at a given scroll offset."""
    content_h = view_h
    if header is not None:
        content_h -= header.shape[0]
    if footer is not None:
        content_h -= footer.shape[0]

    content = page[scroll_y: scroll_y + content_h]
    parts = []
    if header is not None:
        parts.append(header)
    parts.append(content)
    if footer is not None:
        parts.append(footer)
    return np.concatenate(parts, axis=0)


# ── to_gray ───────────────────────────────────────────────────────────────────

class TestToGray:
    def test_rgb_to_gray(self):
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        img[:, :, 0] = 90
        img[:, :, 1] = 120
        img[:, :, 2] = 150
        gray = to_gray(img)
        assert gray.shape == (10, 10)
        assert gray.dtype == np.float32
        np.testing.assert_allclose(gray, 120.0)

    def test_rgba_ignores_alpha(self):
        img = np.zeros((5, 5, 4), dtype=np.uint8)
        img[:, :, :3] = 60
        img[:, :, 3] = 255
        gray = to_gray(img)
        np.testing.assert_allclose(gray, 60.0)

    def test_already_gray(self):
        img = np.full((5, 5), 100, dtype=np.uint8)
        gray = to_gray(img)
        np.testing.assert_allclose(gray, 100.0)


# ── frames_are_identical ─────────────────────────────────────────────────────

class TestFramesIdentical:
    def test_identical_frames(self):
        f = np.random.randint(0, 255, (200, 300, 3), dtype=np.uint8)
        assert frames_are_identical(f, f.copy()) is True

    def test_clearly_different(self):
        a = np.zeros((200, 300, 3), dtype=np.uint8)
        b = np.full((200, 300, 3), 200, dtype=np.uint8)
        assert frames_are_identical(a, b) is False

    def test_minor_noise_tolerance(self):
        rng = np.random.RandomState(0)
        a = rng.randint(100, 200, (200, 300, 3), dtype=np.uint8)
        b = a.copy()
        noise = rng.randint(-1, 2, b.shape).astype(np.int16)
        b = np.clip(b.astype(np.int16) + noise, 0, 255).astype(np.uint8)
        assert frames_are_identical(a, b) is True


# ── detect_fixed_regions ─────────────────────────────────────────────────────

class TestDetectFixedRegions:
    def test_no_fixed_regions(self):
        page = _make_page(1000, 400)
        f1 = page[0:500]
        f2 = page[200:700]
        fixed = detect_fixed_regions(f1, f2)
        assert fixed.header_height == 0
        assert fixed.footer_height == 0

    def test_fixed_header(self):
        page = _make_page(1000, 400)
        header = np.full((50, 400, 3), 128, dtype=np.uint8)
        f1 = np.concatenate([header, page[0:450]], axis=0)
        f2 = np.concatenate([header, page[200:650]], axis=0)
        fixed = detect_fixed_regions(f1, f2)
        assert fixed.header_height >= 48
        assert fixed.header_height <= 52

    def test_fixed_header_and_footer(self):
        page = _make_page(1000, 400)
        header = np.full((40, 400, 3), 80, dtype=np.uint8)
        footer = np.full((30, 400, 3), 200, dtype=np.uint8)
        f1 = np.concatenate([header, page[0:430], footer], axis=0)
        f2 = np.concatenate([header, page[150:580], footer], axis=0)
        fixed = detect_fixed_regions(f1, f2)
        assert fixed.header_height >= 38
        assert fixed.footer_height >= 28


# ── find_overlap ─────────────────────────────────────────────────────────────

class TestFindOverlap:
    def test_known_overlap(self):
        """Two views with exactly 200px of overlapping content."""
        page = _make_page(2000, 500)
        view_h = 600
        f1 = page[0: view_h]
        f2 = page[400: 400 + view_h]

        nsr, conf = find_overlap(f1, f2, strip_height=100)
        assert conf > 0.95
        expected_overlap = 200
        expected_nsr = expected_overlap
        assert abs(nsr - expected_nsr) <= 3

    def test_half_overlap(self):
        """Scroll by exactly half the viewport."""
        page = _make_page(2000, 500)
        view_h = 400
        scroll = 200
        f1 = page[0: view_h]
        f2 = page[scroll: scroll + view_h]

        nsr, conf = find_overlap(f1, f2, strip_height=80)
        expected_nsr = view_h - scroll  # 200
        assert conf > 0.95
        assert abs(nsr - expected_nsr) <= 3

    def test_small_scroll(self):
        """Very small scroll — large overlap."""
        page = _make_page(2000, 500)
        view_h = 500
        scroll = 50
        f1 = page[0: view_h]
        f2 = page[scroll: scroll + view_h]

        nsr, conf = find_overlap(f1, f2, strip_height=80)
        expected_nsr = view_h - scroll  # 450
        assert conf > 0.95
        assert abs(nsr - expected_nsr) <= 3

    def test_large_scroll(self):
        """Large scroll with only 100px overlap."""
        page = _make_page(2000, 500)
        view_h = 500
        scroll = 400
        f1 = page[0: view_h]
        f2 = page[scroll: scroll + view_h]

        nsr, conf = find_overlap(f1, f2, strip_height=60)
        expected_nsr = view_h - scroll  # 100
        assert conf > 0.95
        assert abs(nsr - expected_nsr) <= 3

    def test_no_overlap(self):
        """Two frames with completely different content."""
        rng = np.random.RandomState(1)
        f1 = rng.randint(0, 255, (400, 300, 3), dtype=np.uint8)
        rng2 = np.random.RandomState(99)
        f2 = rng2.randint(0, 255, (400, 300, 3), dtype=np.uint8)

        nsr, conf = find_overlap(f1, f2, strip_height=80)
        assert conf < 0.90 or nsr == 0

    def test_with_fixed_header(self):
        """Overlap detection with a fixed header region."""
        page = _make_page(2000, 400)
        header = np.full((50, 400, 3), 128, dtype=np.uint8)
        content_h = 450
        scroll = 200

        f1 = np.concatenate([header, page[0: content_h]], axis=0)
        f2 = np.concatenate([header, page[scroll: scroll + content_h]], axis=0)

        fixed = FixedRegion(header_height=50, footer_height=0)
        nsr, conf = find_overlap(f1, f2, strip_height=80, fixed=fixed)

        assert conf > 0.95
        expected_nsr = 50 + (content_h - scroll)  # header + remaining overlap
        assert abs(nsr - expected_nsr) <= 3

    def test_with_fixed_header_and_footer(self):
        """Overlap detection with both fixed header and footer."""
        page = _make_page(2000, 400)
        header = np.full((40, 400, 3), 80, dtype=np.uint8)
        footer = np.full((30, 400, 3), 200, dtype=np.uint8)
        content_h = 430
        scroll = 150

        f1 = np.concatenate([header, page[0: content_h], footer], axis=0)
        f2 = np.concatenate([header, page[scroll: scroll + content_h], footer], axis=0)

        fixed = FixedRegion(header_height=40, footer_height=30)
        nsr, conf = find_overlap(f1, f2, strip_height=80, fixed=fixed)

        assert conf > 0.95
        expected_nsr = 40 + (content_h - scroll)
        assert abs(nsr - expected_nsr) <= 3

    def test_with_noise(self):
        """Overlap still detected when frames have slight rendering noise."""
        page = _make_page(2000, 400)
        view_h = 500
        scroll = 200
        f1 = page[0: view_h].copy()
        f2 = page[scroll: scroll + view_h].copy()

        rng = np.random.RandomState(7)
        noise = rng.randint(-2, 3, f2.shape).astype(np.int16)
        f2 = np.clip(f2.astype(np.int16) + noise, 0, 255).astype(np.uint8)

        nsr, conf = find_overlap(f1, f2, strip_height=100, min_confidence=0.85)
        expected_nsr = view_h - scroll
        assert conf > 0.85
        assert abs(nsr - expected_nsr) <= 5


# ── stitch_frames (no fixed regions) ─────────────────────────────────────────

class TestStitchFrames:
    def test_single_frame(self):
        f = np.random.randint(0, 255, (300, 200, 3), dtype=np.uint8)
        result = stitch_frames([f], [])
        np.testing.assert_array_equal(result, f)

    def test_two_frames_no_overlap(self):
        f1 = np.full((100, 50, 3), 10, dtype=np.uint8)
        f2 = np.full((100, 50, 3), 20, dtype=np.uint8)
        result = stitch_frames([f1, f2], [0])
        assert result.shape == (200, 50, 3)
        np.testing.assert_array_equal(result[:100], f1)
        np.testing.assert_array_equal(result[100:], f2)

    def test_two_frames_with_overlap(self):
        page = _make_page(1000, 300)
        f1 = page[0:500]
        f2 = page[300:800]
        result = stitch_frames([f1, f2], [200])
        assert result.shape[0] == 800
        np.testing.assert_array_equal(result[:500], f1)
        np.testing.assert_array_equal(result[500:], page[500:800])

    def test_three_frames(self):
        page = _make_page(1500, 200)
        view_h = 600
        f1 = page[0:600]
        f2 = page[300:900]
        f3 = page[600:1200]
        result = stitch_frames([f1, f2, f3], [300, 300])
        assert result.shape[0] == 1200

    def test_stitch_preserves_width(self):
        page = _make_page(1000, 400)
        f1 = page[0:500]
        f2 = page[250:750]
        result = stitch_frames([f1, f2], [250])
        assert result.shape[1] == 400

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            stitch_frames([], [])

    def test_mismatched_lengths_raises(self):
        f1 = np.zeros((100, 50, 3), dtype=np.uint8)
        f2 = np.zeros((100, 50, 3), dtype=np.uint8)
        with pytest.raises(ValueError):
            stitch_frames([f1, f2], [])


# ── stitch_frames with fixed regions ─────────────────────────────────────────

class TestStitchWithFixedRegions:
    def test_header_only(self):
        page = _make_page(1000, 300)
        header = np.full((40, 300, 3), 128, dtype=np.uint8)

        f1 = np.concatenate([header, page[0:460]], axis=0)
        f2 = np.concatenate([header, page[200:660]], axis=0)
        f3 = np.concatenate([header, page[400:860]], axis=0)

        fixed = FixedRegion(header_height=40, footer_height=0)
        result = stitch_frames(
            [f1, f2, f3],
            [40 + 260, 40 + 260],
            fixed=fixed,
        )
        assert result.shape[1] == 300
        np.testing.assert_array_equal(result[:40], header)

    def test_header_and_footer(self):
        page = _make_page(1000, 300)
        header = np.full((30, 300, 3), 80, dtype=np.uint8)
        footer = np.full((20, 300, 3), 200, dtype=np.uint8)
        content_h = 450
        scroll = 200

        f1 = np.concatenate([header, page[0: content_h], footer], axis=0)
        f2 = np.concatenate([header, page[scroll: scroll + content_h], footer], axis=0)
        f3 = np.concatenate([header, page[2*scroll: 2*scroll + content_h], footer], axis=0)

        fixed = FixedRegion(header_height=30, footer_height=20)
        nsr = 30 + (content_h - scroll)

        result = stitch_frames([f1, f2, f3], [nsr, nsr], fixed=fixed)

        np.testing.assert_array_equal(result[:30], header)
        np.testing.assert_array_equal(result[-20:], footer)
        assert result.shape[0] == 30 + content_h + 2 * scroll + 20


# ── End-to-end: simulate full capture+stitch pipeline ─────────────────────────

class TestEndToEndSimulation:
    def test_full_pipeline_no_fixed(self):
        """Simulate 5 scroll-and-capture steps, then stitch."""
        page = _make_page(3000, 400)
        view_h = 600
        scroll_step = 300

        frames = []
        for i in range(6):
            y = i * scroll_step
            if y + view_h > page.shape[0]:
                break
            frames.append(page[y: y + view_h].copy())

        ncrs: list[int] = []
        for i in range(1, len(frames)):
            nsr, conf = find_overlap(frames[i-1], frames[i], strip_height=100)
            assert conf > 0.95, f"Frame {i}: confidence too low: {conf}"
            ncrs.append(nsr)

        result = stitch_frames(frames, ncrs)

        total_scroll = (len(frames) - 1) * scroll_step
        expected_h = total_scroll + view_h
        assert abs(result.shape[0] - expected_h) <= len(frames) * 3

    def test_full_pipeline_with_fixed_regions(self):
        """Simulate pipeline with a 50px header and 30px footer."""
        page = _make_page(3000, 400)
        header = np.full((50, 400, 3), 100, dtype=np.uint8)
        footer = np.full((30, 400, 3), 180, dtype=np.uint8)
        content_view = 420
        scroll_step = 200

        frames = []
        for i in range(6):
            y = i * scroll_step
            if y + content_view > page.shape[0]:
                break
            frame = np.concatenate(
                [header, page[y: y + content_view], footer], axis=0
            )
            frames.append(frame)

        fixed = detect_fixed_regions(frames[0], frames[1])
        assert fixed.header_height >= 48
        assert fixed.footer_height >= 28

        ncrs: list[int] = []
        for i in range(1, len(frames)):
            nsr, conf = find_overlap(
                frames[i-1], frames[i], strip_height=80, fixed=fixed
            )
            assert conf > 0.95, f"Frame {i}: confidence {conf}"
            ncrs.append(nsr)

        result = stitch_frames(frames, ncrs, fixed=fixed)

        np.testing.assert_array_equal(result[:50], header)
        np.testing.assert_array_equal(result[-30:], footer)

    def test_identical_frames_stops(self):
        """When consecutive frames are identical, capture should stop."""
        page = _make_page(1000, 300)
        f1 = page[0:500]
        f2 = page[200:700]
        f3 = page[200:700].copy()

        assert not frames_are_identical(f1, f2)
        assert frames_are_identical(f2, f3)
