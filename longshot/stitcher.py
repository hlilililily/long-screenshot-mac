"""Image stitching engine for scrolling screenshots.

Takes multiple overlapping screenshots and stitches them into one long image.
Uses template matching to find overlap regions and handles fixed headers/footers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image


@dataclass
class FixedRegion:
    """Non-scrolling areas detected in the window (e.g. title bar, bottom bar)."""
    header_height: int = 0
    footer_height: int = 0


def to_gray(img: np.ndarray) -> np.ndarray:
    """Convert RGB/RGBA image array to float32 grayscale."""
    if img.ndim == 3:
        return np.mean(img[:, :, :3], axis=2).astype(np.float32)
    return img.astype(np.float32)


def detect_fixed_regions(
    frame_a: np.ndarray,
    frame_b: np.ndarray,
    threshold: float = 3.0,
    scrollbar_margin: int = 20,
) -> FixedRegion:
    """Compare two frames taken before/after scroll to find non-scrolling regions.

    Rows that are identical between both frames at the top are the fixed header.
    Rows that are identical at the bottom are the fixed footer.
    """
    ga = to_gray(frame_a)
    gb = to_gray(frame_b)

    h = min(ga.shape[0], gb.shape[0])
    w = min(ga.shape[1], gb.shape[1]) - scrollbar_margin
    if w <= 0:
        return FixedRegion()

    ga = ga[:h, :w]
    gb = gb[:h, :w]

    row_diffs = np.mean(np.abs(ga - gb), axis=1)

    header_height = 0
    for i in range(h):
        if row_diffs[i] > threshold:
            break
        header_height = i + 1

    footer_height = 0
    for i in range(h - 1, -1, -1):
        if row_diffs[i] > threshold:
            break
        footer_height = h - i

    content_height = h - header_height - footer_height
    if content_height < 50:
        return FixedRegion()

    return FixedRegion(header_height=header_height, footer_height=footer_height)


def find_overlap(
    prev: np.ndarray,
    curr: np.ndarray,
    strip_height: int = 120,
    scrollbar_margin: int = 20,
    fixed: FixedRegion | None = None,
    min_confidence: float = 0.90,
) -> tuple[int, float]:
    """Find where the bottom of prev appears in curr (vertical overlap).

    Strategy:
      1. Take a horizontal strip from the bottom of prev's content region.
      2. Pick the most distinctive row in that strip for a fast vectorized scan.
      3. Verify the top candidates with full-strip normalized cross-correlation.

    Returns:
        (new_content_row, confidence)
        new_content_row: index in curr where genuinely new content begins.
        confidence: NCC score of the match (0.0–1.0). 0.0 means no match found.
    """
    gp = to_gray(prev)
    gc = to_gray(curr)

    w = min(gp.shape[1], gc.shape[1]) - scrollbar_margin
    if w <= 0:
        return 0, 0.0
    gp = gp[:, :w]
    gc = gc[:, :w]

    hdr = fixed.header_height if fixed else 0
    ftr = fixed.footer_height if fixed else 0

    cp = gp[hdr: gp.shape[0] - ftr] if ftr > 0 else gp[hdr:]
    cc = gc[hdr: gc.shape[0] - ftr] if ftr > 0 else gc[hdr:]

    h_cp = cp.shape[0]
    h_cc = cc.shape[0]

    strip_height = min(strip_height, h_cp // 3, h_cc // 3)
    if strip_height < 20:
        return 0, 0.0

    template = cp[-strip_height:]

    variances = np.var(template, axis=1)
    ref_idx = int(np.argmax(variances))
    ref_row = template[ref_idx]

    search_end = min(h_cc - strip_height, h_cp)
    if search_end <= 0:
        return 0, 0.0

    candidates = cc[ref_idx: search_end + ref_idx]
    diffs = np.mean(np.abs(candidates - ref_row[np.newaxis, :]), axis=1)

    n_top = min(10, len(diffs))
    top_ys = np.argsort(diffs)[:n_top]

    best_y = -1
    best_ncc = -1.0

    for y in top_ys:
        y = int(y)
        block = cc[y: y + strip_height]
        if block.shape[0] != strip_height:
            continue

        t_c = template - template.mean()
        b_c = block - block.mean()
        denom = np.sqrt(np.sum(t_c ** 2) * np.sum(b_c ** 2))
        if denom < 1e-10:
            continue
        ncc = float(np.sum(t_c * b_c) / denom)
        if ncc > best_ncc:
            best_ncc = ncc
            best_y = y

    if best_ncc < min_confidence or best_y < 0:
        return 0, 0.0

    new_content_row = hdr + best_y + strip_height
    return new_content_row, best_ncc


def frames_are_identical(
    a: np.ndarray,
    b: np.ndarray,
    scrollbar_margin: int = 20,
    threshold: float = 1.5,
) -> bool:
    """Return True when two frames show essentially the same content."""
    ga = to_gray(a)
    gb = to_gray(b)
    h = min(ga.shape[0], gb.shape[0])
    w = min(ga.shape[1], gb.shape[1]) - scrollbar_margin
    if h <= 0 or w <= 0:
        return True
    return float(np.mean(np.abs(ga[:h, :w] - gb[:h, :w]))) < threshold


def stitch_frames(
    frames: list[np.ndarray],
    new_content_rows: list[int],
    fixed: FixedRegion | None = None,
) -> np.ndarray:
    """Combine captured frames into one long image.

    Args:
        frames: ordered list of frame arrays.
        new_content_rows: for frames[1..n], the row where new content starts.
        fixed: if provided, header/footer from first/last frame are preserved.
    """
    if not frames:
        raise ValueError("No frames to stitch")
    if len(frames) == 1:
        return frames[0]
    if len(new_content_rows) != len(frames) - 1:
        raise ValueError("new_content_rows length must equal len(frames) - 1")

    ftr = fixed.footer_height if fixed else 0

    if fixed and (fixed.header_height > 0 or ftr > 0):
        parts: list[np.ndarray] = []

        if fixed.header_height > 0:
            parts.append(frames[0][: fixed.header_height])

        first_footer_cut = frames[0].shape[0] - ftr if ftr > 0 else frames[0].shape[0]
        parts.append(frames[0][fixed.header_height: first_footer_cut])

        for frame, nsr in zip(frames[1:], new_content_rows):
            footer_cut = frame.shape[0] - ftr if ftr > 0 else frame.shape[0]
            chunk = frame[nsr: footer_cut]
            if chunk.shape[0] > 0:
                parts.append(chunk)

        if ftr > 0:
            parts.append(frames[-1][frames[-1].shape[0] - ftr:])

    else:
        parts = [frames[0]]
        for frame, nsr in zip(frames[1:], new_content_rows):
            chunk = frame[nsr:]
            if chunk.shape[0] > 0:
                parts.append(chunk)

    parts = [p for p in parts if p.shape[0] > 0]
    return np.concatenate(parts, axis=0)
