# LongShot

A powerful macOS command-line tool for capturing full-page scrolling screenshots of web pages. Give it any URL, and it outputs a single long image containing the complete page content — including lazy-loaded images and dynamically rendered elements.

## Features

- **Full-page capture** — Automatically scrolls through the page to trigger lazy-loaded content, then captures everything in one shot
- **Device emulation** — Built-in presets for Desktop, iPhone, iPad, and more
- **Multiple formats** — PNG, JPEG, and WebP output
- **Dark mode** — Capture pages in dark color scheme
- **Smart cleanup** — Automatically hides fixed/sticky headers, footers, and cookie banners
- **Custom element hiding** — Hide any element by CSS selector (ads, popups, banners)
- **Batch capture** — Screenshot multiple URLs in one command
- **Custom CSS/JS injection** — Modify pages before capture
- **Retina-quality output** — 2x/3x scale factor for crisp screenshots
- **Three browser engines** — Chromium (default), Firefox, WebKit

## Installation

### Prerequisites

- Python 3.10+
- pip

### Quick Setup

```bash
# Clone and install
git clone <repo-url> && cd long-screenshot-mac
pip install -e .

# Install browser (one-time setup)
longshot install
```

### Manual Browser Install

```bash
python -m playwright install chromium
# Optional: install other engines
python -m playwright install firefox
python -m playwright install webkit
```

## Usage

### Basic Screenshot

```bash
# Capture a full-page screenshot (auto-named)
longshot capture https://github.com

# Specify output file
longshot capture https://github.com -o github.png

# Capture as JPEG with custom quality
longshot capture https://news.ycombinator.com -f jpeg -q 85 -o hn.jpeg
```

### Device Emulation

```bash
# iPhone 14 Pro
longshot capture https://apple.com --device iphone-14

# iPad
longshot capture https://apple.com --device ipad

# List all available devices
longshot devices
```

### Dark Mode

```bash
longshot capture https://github.com --dark -o github_dark.png
```

### Hide Elements

```bash
# Hide cookie banners and popups
longshot capture https://example.com --hide ".cookie-banner" --hide "#popup"

# Keep fixed headers/footers visible
longshot capture https://example.com --no-hide-fixed
```

### Custom CSS/JavaScript

```bash
# Inject CSS
longshot capture https://example.com --css "body { font-size: 20px !important; }"

# Run JavaScript before capture
longshot capture https://example.com --js "document.querySelector('.modal').remove()"
```

### Batch Capture

```bash
# Capture multiple URLs
longshot batch https://github.com https://apple.com https://google.com

# With options
longshot batch url1 url2 url3 -o ./screenshots -f jpeg --dark
```

### Advanced Options

```bash
# Custom viewport size
longshot capture https://example.com -W 1920 -H 1080

# Higher scale for extra crisp output
longshot capture https://example.com -s 3.0

# Wait for a specific element to appear
longshot capture https://example.com --wait-for ".main-content"

# Use a different wait strategy
longshot capture https://example.com -w load        # Wait for load event
longshot capture https://example.com -w networkidle  # Wait for network idle (default)

# Custom timeouts and delays
longshot capture https://example.com --timeout 60000 --delay 2.0 --scroll-delay 0.5

# Set max capture height (pixels)
longshot capture https://example.com --max-height 30000

# Use Firefox or WebKit engine
longshot capture https://example.com --browser firefox
longshot capture https://example.com --browser webkit

# Viewport-only screenshot (no scrolling)
longshot capture https://example.com --no-full-page
```

## Available Devices

| Name        | Description            | Viewport   | Scale | Mobile |
|-------------|------------------------|------------|-------|--------|
| desktop     | Desktop (1440px)       | 1440×900   | 2.0x  |        |
| desktop-hd  | Desktop HD (1920px)    | 1920×1080  | 2.0x  |        |
| desktop-sm  | Desktop Small (1280px) | 1280×800   | 2.0x  |        |
| iphone-14   | iPhone 14 Pro          | 393×852    | 3.0x  | ✓      |
| iphone-se   | iPhone SE              | 375×667    | 2.0x  | ✓      |
| ipad        | iPad Pro 12.9          | 1024×1366  | 2.0x  | ✓      |
| ipad-mini   | iPad Mini              | 768×1024   | 2.0x  | ✓      |

## How It Works

1. **Launch** a headless Chromium browser (sandboxed, no system impact)
2. **Navigate** to the URL and wait for the page to fully load
3. **Scroll** through the entire page to trigger lazy-loaded images and content
4. **Clean up** by hiding fixed/sticky elements (headers, footers, cookie banners)
5. **Capture** the full page as a single image
6. **Save** in your chosen format (PNG/JPEG/WebP)

The tool runs entirely in a sandboxed headless browser — it never modifies your system, intercepts keyboard/mouse input, or require any accessibility permissions.

## Python API

You can also use LongShot programmatically:

```python
from longshot.capture import CaptureOptions, OutputFormat, run_capture

options = CaptureOptions(
    url="https://github.com",
    output="github.png",
    device="desktop",
    format=OutputFormat.PNG,
    dark_mode=True,
)

result = run_capture(options, on_progress=print)
print(f"Saved: {result.path} ({result.width}x{result.height})")
```

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Install browser for testing
python -m playwright install chromium
```

## License

MIT
