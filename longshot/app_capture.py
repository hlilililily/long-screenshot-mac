"""Orchestrator for capturing scrolling screenshots of native macOS applications.

Flow:
  1. Select / find the target window.
  2. Focus the window and position the cursor.
  3. Capture frame → scroll → wait → capture next frame → repeat.
  4. Stop when the content no longer changes (end of scroll).
  5. Stitch all frames into one long image.
"""

from __future__ import annotations

import signal
import tempfile
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from longshot.macos import (
    WindowInfo,
    bring_window_to_front,
    capture_window,
    move_mouse,
    scroll_wheel,
    send_key,
)
from longshot.stitcher import (
    FixedRegion,
    detect_fixed_regions,
    find_overlap,
    frames_are_identical,
    stitch_frames,
)


class ScrollMethod(str, Enum):
    WHEEL = "wheel"
    PAGEDOWN = "pagedown"
    ARROW = "arrow"


class ScrollDirection(str, Enum):
    DOWN = "down"
    UP = "up"


@dataclass
class AppCaptureOptions:
    window: WindowInfo
    output: str = ""
    direction: ScrollDirection = ScrollDirection.DOWN
    scroll_method: ScrollMethod = ScrollMethod.WHEEL
    scroll_amount: int = 5
    scroll_repeat: int = 3
    scroll_delay: float = 0.5
    max_scrolls: int = 100
    auto_detect_fixed: bool = True
    crop_top: int = 0
    crop_bottom: int = 0
    crop_left: int = 0
    crop_right: int = 0
    strip_height: int = 120
    min_confidence: float = 0.90
    output_format: str = "png"
    quality: int = 90
    identical_threshold: float = 1.5
    identical_streak_limit: int = 2

    def resolve_output_path(self) -> Path:
        if self.output:
            return Path(self.output)
        name = self.window.owner_name.replace(" ", "_").replace("/", "_").lower()
        ts = time.strftime("%Y%m%d_%H%M%S")
        return Path(f"{name}_{ts}.{self.output_format}")


@dataclass
class AppCaptureResult:
    path: Path
    width: int
    height: int
    file_size: int
    elapsed: float
    num_frames: int
    window_name: str


def _perform_scroll(opts: AppCaptureOptions) -> None:
    """Execute one scroll step according to the chosen method and direction."""
    sign = -1 if opts.direction == ScrollDirection.DOWN else 1

    if opts.scroll_method == ScrollMethod.WHEEL:
        scroll_wheel(lines=sign * opts.scroll_amount, repeat=opts.scroll_repeat)
    elif opts.scroll_method == ScrollMethod.PAGEDOWN:
        key = "pagedown" if opts.direction == ScrollDirection.DOWN else "pageup"
        send_key(key)
    elif opts.scroll_method == ScrollMethod.ARROW:
        key = "down" if opts.direction == ScrollDirection.DOWN else "up"
        send_key(key, repeat=opts.scroll_amount)


def _apply_crop(frame: np.ndarray, opts: AppCaptureOptions) -> np.ndarray:
    """Apply manual pixel crops from all four edges."""
    h, w = frame.shape[:2]
    t = opts.crop_top
    b = h - opts.crop_bottom if opts.crop_bottom else h
    l = opts.crop_left
    r = w - opts.crop_right if opts.crop_right else w
    return frame[t:b, l:r]


def _save_image(arr: np.ndarray, path: Path, fmt: str, quality: int) -> None:
    img = Image.fromarray(arr)
    kwargs: dict = {}
    if fmt in ("jpeg", "jpg"):
        kwargs["quality"] = quality
    elif fmt == "webp":
        kwargs["quality"] = quality
    img.save(str(path), **kwargs)


def _human_size(n: int) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f}{u}"
        n //= 1024
    return f"{n:.1f}TB"


def capture_app(
    opts: AppCaptureOptions,
    on_progress: Callable[[str], None] | None = None,
) -> AppCaptureResult:
    """Main entry point: scroll-capture-stitch a native macOS window."""
    t0 = time.monotonic()

    def progress(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    win = opts.window
    out = opts.resolve_output_path()
    out.parent.mkdir(parents=True, exist_ok=True)

    has_crop = any([opts.crop_top, opts.crop_bottom, opts.crop_left, opts.crop_right])

    # -- Focus & position ---------------------------------------------------
    progress(f"Activating window: {win.display_str()}")
    bring_window_to_front(win.owner_pid)
    move_mouse(win.center_x, win.center_y)
    time.sleep(0.3)

    frames: list[np.ndarray] = []
    new_content_rows: list[int] = []
    fixed: FixedRegion | None = None
    interrupted = False
    identical_streak = 0

    def _on_interrupt(sig, frame):
        nonlocal interrupted
        interrupted = True
        progress("Interrupted — saving captured content so far...")

    prev_handler = signal.signal(signal.SIGINT, _on_interrupt)

    try:
        with tempfile.TemporaryDirectory(prefix="longshot_") as tmpdir:
            # -- First frame ------------------------------------------------
            progress("Capturing initial frame...")
            p0 = Path(tmpdir) / "frame_000.png"
            capture_window(win.window_id, str(p0))
            f0 = np.array(Image.open(p0))
            if has_crop:
                f0 = _apply_crop(f0, opts)
            frames.append(f0)

            for step in range(1, opts.max_scrolls + 1):
                if interrupted:
                    break

                progress(f"Step {step}/{opts.max_scrolls} — scrolling...")
                _perform_scroll(opts)
                time.sleep(opts.scroll_delay)

                fp = Path(tmpdir) / f"frame_{step:03d}.png"
                capture_window(win.window_id, str(fp))
                frame = np.array(Image.open(fp))
                if has_crop:
                    frame = _apply_crop(frame, opts)

                # -- Detect end of scroll -----------------------------------
                if frames_are_identical(frames[-1], frame, threshold=opts.identical_threshold):
                    identical_streak += 1
                    if identical_streak >= opts.identical_streak_limit:
                        progress("Reached end of content (no new content detected).")
                        break
                    progress("No change detected, retrying...")
                    continue
                identical_streak = 0

                # -- Auto-detect fixed header / footer on first real scroll --
                if step == 1 and opts.auto_detect_fixed and not has_crop:
                    fixed = detect_fixed_regions(frames[0], frame)
                    if fixed.header_height or fixed.footer_height:
                        progress(
                            f"Fixed regions detected — header: {fixed.header_height}px, "
                            f"footer: {fixed.footer_height}px"
                        )

                # -- Find overlap -------------------------------------------
                nsr, conf = find_overlap(
                    frames[-1],
                    frame,
                    strip_height=opts.strip_height,
                    fixed=fixed,
                    min_confidence=opts.min_confidence,
                )

                if nsr == 0:
                    progress(
                        f"Step {step}: overlap detection failed — "
                        "falling back to header boundary"
                    )
                    nsr = fixed.header_height if fixed else 0
                else:
                    progress(
                        f"Step {step}: matched (confidence {conf:.3f}, "
                        f"new content at row {nsr})"
                    )

                new_content_rows.append(nsr)
                frames.append(frame)

    finally:
        signal.signal(signal.SIGINT, prev_handler)

    if len(frames) < 1:
        raise RuntimeError("No frames were captured")

    # -- Stitch -------------------------------------------------------------
    progress(f"Stitching {len(frames)} frames...")
    stitched = stitch_frames(frames, new_content_rows, fixed=fixed)

    progress(f"Saving {out} ...")
    _save_image(stitched, out, opts.output_format, opts.quality)

    elapsed = time.monotonic() - t0
    fs = out.stat().st_size
    h, w = stitched.shape[:2]
    progress(f"Done! {w}×{h}px — {_human_size(fs)} in {elapsed:.1f}s")

    return AppCaptureResult(
        path=out,
        width=w,
        height=h,
        file_size=fs,
        elapsed=elapsed,
        num_frames=len(frames),
        window_name=win.display_str(),
    )
