# LongShot

A macOS scrolling screenshot tool that captures **any application** or **any web page** as a single long image. Scroll through a chat app, a document, a code editor — LongShot captures every frame, detects overlapping regions, and stitches them into one seamless image.

## Two Modes

| Mode | Command | Use Case |
|------|---------|----------|
| **App** | `longshot app` | Any macOS application — IM chats, documents, code editors, etc. |
| **Web** | `longshot capture <url>` | Full-page web screenshots via headless browser |

## Installation

```bash
# Python 3.10+ required
pip install -e .

# For web capture mode, also install the browser engine:
longshot install
# or: python -m playwright install chromium
```

## App Capture Mode (macOS)

Capture scrolling screenshots of **any native macOS application**.

### How It Works

1. Select an open window (interactive picker or by app name)
2. LongShot focuses the window and positions the cursor
3. Automatically scrolls and captures frames at each step
4. Detects fixed regions (title bars, toolbars, input areas) and excludes them from duplication
5. Finds precise overlap between consecutive frames using template matching
6. Stitches all frames into one seamless long image
7. Stops automatically when no more content is detected

### Quick Start

```bash
# Interactive — pick from all open windows
longshot app

# By app name — auto-selects the first matching window
longshot app "WeChat"
longshot app "Slack"
longshot app "Notes"
longshot app "Finder"
```

### Scroll Direction

```bash
# Scroll DOWN to capture content below (default)
longshot app "Safari" -d down

# Scroll UP to capture older chat messages
longshot app "WeChat" -d up
longshot app "Slack" -d up
```

### Scroll Methods

Different apps respond to different scroll inputs. Choose the one that works:

```bash
# Mouse wheel (default, works for most apps)
longshot app "Notes" -m wheel

# Page Down key (good for document viewers, PDFs)
longshot app "Preview" -m pagedown

# Arrow keys (works for list views, some chat apps)
longshot app "Messages" -m arrow
```

### Tuning Scroll Behaviour

```bash
# Scroll more per step (faster, but risk missing content if too fast)
longshot app "Safari" -a 10

# Scroll less per step (slower, but safer for apps with complex rendering)
longshot app "Figma" -a 2 -r 2

# Longer delay after each scroll (for apps with smooth scroll animations)
longshot app "Notion" --delay 1.0

# Limit maximum scroll steps
longshot app "Discord" --max-scrolls 50
```

### Manual Cropping

If auto-detection doesn't perfectly exclude toolbars or sidebars:

```bash
# Crop 80px from top (e.g., a toolbar) and 60px from bottom (e.g., input bar)
longshot app "Slack" --crop-top 80 --crop-bottom 60

# Crop a sidebar from the left
longshot app "Messages" --crop-left 300
```

### Output Options

```bash
longshot app "WeChat" -o chat_history.png
longshot app "WeChat" -f jpeg -q 85
longshot app "WeChat" -f webp -q 90
```

### Interrupt & Save

Press **Ctrl+C** at any time to stop scrolling and save what has been captured so far.

### Listing Windows

```bash
# See all open windows (helps find the right app name)
longshot windows
```

### macOS Permissions

The first time you run `longshot app`, macOS may ask for:
- **Screen Recording** permission (System Settings → Privacy & Security → Screen Recording)

No Accessibility permission is needed. The tool runs as a normal user process.

## Web Capture Mode (Cross-Platform)

Full-page screenshots of web pages using a headless browser. Works on macOS, Linux, and Windows.

```bash
# Basic
longshot capture https://github.com
longshot capture https://github.com -o github.png

# Mobile device emulation
longshot capture https://apple.com --device iphone-14

# Dark mode
longshot capture https://github.com --dark

# JPEG/WebP with quality
longshot capture https://news.ycombinator.com -f jpeg -q 85

# Hide cookie banners and popups
longshot capture https://example.com --hide ".cookie-banner" --hide "#popup"

# Inject custom CSS
longshot capture https://example.com --css "body { font-size: 20px !important; }"

# Batch capture
longshot batch https://github.com https://apple.com -o ./screenshots
```

### Device Presets

```bash
longshot devices  # show all presets
```

| Name | Viewport | Scale | Mobile |
|------|----------|-------|--------|
| desktop | 1440×900 | 2.0x | |
| desktop-hd | 1920×1080 | 2.0x | |
| desktop-sm | 1280×800 | 2.0x | |
| iphone-14 | 393×852 | 3.0x | Yes |
| iphone-se | 375×667 | 2.0x | Yes |
| ipad | 1024×1366 | 2.0x | Yes |
| ipad-mini | 768×1024 | 2.0x | Yes |

## Python API

```python
# Web capture
from longshot.capture import CaptureOptions, run_capture

result = run_capture(CaptureOptions(url="https://github.com", output="gh.png"))
print(f"{result.width}x{result.height}")

# App capture (macOS only)
from longshot.macos import find_windows_by_app
from longshot.app_capture import AppCaptureOptions, capture_app

windows = find_windows_by_app("WeChat")
result = capture_app(AppCaptureOptions(window=windows[0], output="chat.png"))
```

## Architecture

```
longshot/
├── cli.py            CLI interface (click + rich)
├── capture.py        Web capture engine (Playwright)
├── app_capture.py    App capture orchestrator (scroll → capture → stitch)
├── stitcher.py       Image stitching (overlap detection via NCC, frame assembly)
├── macos.py          macOS helpers (window list, screencapture, scroll events)
└── devices.py        Device presets for web capture
```

### Stitching Algorithm

1. **Fast scan**: Pick the most distinctive row from the template strip and scan the next frame with vectorized numpy operations.
2. **NCC verification**: Verify top candidates using normalized cross-correlation on the full strip.
3. **Fixed region detection**: Compare two frames to find rows that don't change between scrolls (headers, footers).
4. **Assembly**: Concatenate unique content from each frame, preserving a single header and footer.

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -v

# Stitcher tests run on any platform (no macOS required)
pytest tests/test_stitcher.py -v
```

## Troubleshooting

**"Screen recording permission is required"**
→ Open System Settings → Privacy & Security → Screen Recording → enable your terminal app.

**Scroll not working for my app**
→ Try different methods: `-m wheel`, `-m pagedown`, `-m arrow`
→ Adjust amount: `-a 3` (less) or `-a 10` (more)
→ Increase delay: `--delay 1.0`

**Overlap detection failing**
→ Lower confidence threshold: `--confidence 0.80`
→ Increase scroll delay for animation-heavy apps: `--delay 1.5`

**Fixed header/footer not detected correctly**
→ Use manual crop: `--crop-top 80 --crop-bottom 60`
→ Disable auto-detection: `--no-auto-detect`

## License

MIT
