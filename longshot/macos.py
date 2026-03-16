"""macOS native helpers: window management, screen capture, scroll simulation.

All functions in this module require macOS. They use:
  - osascript / JXA  for window listing and focus
  - screencapture     for window capture (no accessibility permission needed)
  - CoreGraphics via ctypes for scroll / mouse events
"""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import platform
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


def require_macos() -> None:
    if platform.system() != "Darwin":
        raise EnvironmentError(
            "App screenshot mode requires macOS.\n"
            "Use 'longshot capture <url>' for cross-platform web screenshots."
        )


# ---------------------------------------------------------------------------
# Window listing
# ---------------------------------------------------------------------------

@dataclass
class WindowInfo:
    window_id: int
    name: str
    owner_name: str
    owner_pid: int
    x: int
    y: int
    width: int
    height: int

    @property
    def center_x(self) -> int:
        return self.x + self.width // 2

    @property
    def center_y(self) -> int:
        return self.y + self.height // 2

    def display_str(self) -> str:
        title = self.name or "(untitled)"
        return f"{self.owner_name} — {title}  [{self.width}×{self.height}]"


_LIST_WINDOWS_JXA = r"""
ObjC.import('CoreGraphics');
var info = $.CGWindowListCopyWindowInfo(
    $.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0);
var wins = ObjC.deepUnwrap(info);
var out = wins
  .filter(function(w){ return w.kCGWindowLayer === 0 && w.kCGWindowBounds.Width > 50; })
  .map(function(w){
    return {
      id:    w.kCGWindowNumber,
      name:  w.kCGWindowName || '',
      owner: w.kCGWindowOwnerName,
      pid:   w.kCGWindowOwnerPID,
      x:     w.kCGWindowBounds.X,
      y:     w.kCGWindowBounds.Y,
      w:     w.kCGWindowBounds.Width,
      h:     w.kCGWindowBounds.Height
    };
  });
JSON.stringify(out);
"""


def list_windows() -> list[WindowInfo]:
    """Return all visible normal-layer windows via CoreGraphics (JXA)."""
    require_macos()
    result = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", _LIST_WINDOWS_JXA],
        capture_output=True, text=True, timeout=10,
    )
    if result.returncode != 0:
        err = result.stderr.strip()
        if "not allowed to send" in err or "screen recording" in err.lower():
            raise PermissionError(
                "Screen recording permission is required.\n"
                "Grant access in: System Settings → Privacy & Security → Screen Recording"
            )
        raise RuntimeError(f"Failed to list windows: {err}")

    raw = json.loads(result.stdout.strip())
    return [
        WindowInfo(
            window_id=w["id"],
            name=w["name"],
            owner_name=w["owner"],
            owner_pid=w["pid"],
            x=int(w["x"]),
            y=int(w["y"]),
            width=int(w["w"]),
            height=int(w["h"]),
        )
        for w in raw
    ]


def find_windows_by_app(app_name: str) -> list[WindowInfo]:
    """Partial case-insensitive match on owner name or window title."""
    q = app_name.lower()
    return [
        w for w in list_windows()
        if q in w.owner_name.lower() or q in w.name.lower()
    ]


# ---------------------------------------------------------------------------
# Window capture
# ---------------------------------------------------------------------------

def capture_window(window_id: int, output_path: str) -> Path:
    """Capture a window by its CGWindowID using macOS screencapture."""
    require_macos()
    path = Path(output_path)
    result = subprocess.run(
        ["screencapture", f"-l{window_id}", "-x", "-o", str(path)],
        capture_output=True, text=True, timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(f"screencapture failed: {result.stderr}")
    if not path.exists():
        raise RuntimeError("screencapture produced no output")
    return path


# ---------------------------------------------------------------------------
# Window focus
# ---------------------------------------------------------------------------

def bring_window_to_front(pid: int) -> None:
    """Activate the process that owns the target window."""
    require_macos()
    script = (
        'tell application "System Events"\n'
        f'  set frontmost of (first process whose unix id is {pid}) to true\n'
        'end tell'
    )
    subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
    time.sleep(0.3)


# ---------------------------------------------------------------------------
# Mouse & scroll via CoreGraphics ctypes
# ---------------------------------------------------------------------------

def _load_cg():
    """Load CoreGraphics framework. Cached after first call."""
    lib_path = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
    return ctypes.cdll.LoadLibrary(lib_path)


def _load_cf():
    lib_path = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
    return ctypes.cdll.LoadLibrary(lib_path)


class _CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


def move_mouse(x: int, y: int) -> None:
    """Warp the mouse cursor to the given screen position."""
    require_macos()
    cg = _load_cg()
    cg.CGWarpMouseCursorPosition.argtypes = [_CGPoint]
    cg.CGWarpMouseCursorPosition.restype = ctypes.c_int32
    cg.CGWarpMouseCursorPosition(_CGPoint(float(x), float(y)))


_KCG_SCROLL_EVENT_UNIT_LINE = 1
_KCG_HID_EVENT_TAP = 0


def scroll_wheel(lines: int = -5, repeat: int = 3, gap: float = 0.03) -> None:
    """Send scroll-wheel events via CoreGraphics.

    lines < 0 → scroll DOWN (content moves up, reveals content below).
    lines > 0 → scroll UP   (content moves down, reveals content above).

    Sends *repeat* individual events with a small gap for smooth behaviour.
    """
    require_macos()
    cg = _load_cg()
    cf = _load_cf()

    create = cg.CGEventCreateScrollWheelEvent
    create.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32]
    create.restype = ctypes.c_void_p

    post = cg.CGEventPost
    post.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    post.restype = None

    release = cf.CFRelease
    release.argtypes = [ctypes.c_void_p]
    release.restype = None

    for _ in range(repeat):
        ev = create(None, _KCG_SCROLL_EVENT_UNIT_LINE, 1, lines)
        if ev:
            post(_KCG_HID_EVENT_TAP, ev)
            release(ev)
        if gap > 0:
            time.sleep(gap)


# ---------------------------------------------------------------------------
# Keyboard-based scroll (AppleScript fallback)
# ---------------------------------------------------------------------------

_KEY_CODES = {
    "pagedown": 121,
    "pageup": 116,
    "down": 125,
    "up": 126,
}


def send_key(key: str, repeat: int = 1, gap: float = 0.03) -> None:
    """Send a key press via AppleScript System Events."""
    require_macos()
    code = _KEY_CODES.get(key)
    if code is None:
        raise ValueError(f"Unknown key: {key!r}. Available: {list(_KEY_CODES)}")

    for _ in range(repeat):
        subprocess.run(
            ["osascript", "-e", f'tell application "System Events" to key code {code}'],
            capture_output=True, timeout=5,
        )
        if gap > 0:
            time.sleep(gap)
