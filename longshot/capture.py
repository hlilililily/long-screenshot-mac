"""Core screenshot capture engine using Playwright."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable

from playwright.async_api import async_playwright, Page, Browser, BrowserContext

from longshot.devices import DeviceProfile, get_device


class WaitStrategy(str, Enum):
    LOAD = "load"
    DOMCONTENTLOADED = "domcontentloaded"
    NETWORKIDLE = "networkidle"
    COMMIT = "commit"


class OutputFormat(str, Enum):
    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"


@dataclass
class CaptureOptions:
    url: str
    output: str = ""
    device: str = "desktop"
    width: int | None = None
    height: int | None = None
    scale: float | None = None
    format: OutputFormat = OutputFormat.PNG
    quality: int = 90
    wait: WaitStrategy = WaitStrategy.NETWORKIDLE
    wait_timeout: int = 30000
    delay: float = 0.5
    scroll_delay: float = 0.3
    max_height: int = 50000
    full_page: bool = True
    dark_mode: bool = False
    hide_fixed: bool = True
    hide_selectors: list[str] = field(default_factory=list)
    wait_for_selector: str | None = None
    extra_css: str | None = None
    javascript: str | None = None
    cookies: list[dict] | None = None
    headers: dict[str, str] | None = None
    browser_type: str = "chromium"

    def resolve_output_path(self) -> Path:
        if self.output:
            return Path(self.output)
        from urllib.parse import urlparse
        parsed = urlparse(self.url)
        hostname = parsed.hostname or "screenshot"
        hostname = hostname.replace(".", "_")
        ts = time.strftime("%Y%m%d_%H%M%S")
        ext = self.format.value
        return Path(f"{hostname}_{ts}.{ext}")


@dataclass
class CaptureResult:
    path: Path
    width: int
    height: int
    file_size: int
    elapsed: float
    url: str


async def _scroll_page_for_lazy_content(page: Page, scroll_delay: float, max_height: int) -> None:
    """Scroll through the entire page to trigger lazy-loaded content."""
    await page.evaluate("""
        async (args) => {
            const { scrollDelay, maxHeight } = args;
            await new Promise((resolve) => {
                let totalHeight = 0;
                const viewportHeight = window.innerHeight;
                const step = Math.floor(viewportHeight * 0.8);
                const timer = setInterval(() => {
                    window.scrollBy(0, step);
                    totalHeight += step;
                    const scrollHeight = document.body.scrollHeight;
                    if (totalHeight >= scrollHeight || totalHeight >= maxHeight) {
                        clearInterval(timer);
                        // Scroll back to top
                        window.scrollTo(0, 0);
                        resolve();
                    }
                }, scrollDelay * 1000);
            });
        }
    """, {"scrollDelay": scroll_delay, "maxHeight": max_height})


async def _hide_fixed_elements(page: Page) -> None:
    """Hide fixed/sticky positioned elements that interfere with full-page screenshots."""
    await page.evaluate("""
        () => {
            const elements = document.querySelectorAll('*');
            for (const el of elements) {
                const style = window.getComputedStyle(el);
                if (style.position === 'fixed' || style.position === 'sticky') {
                    el.style.setProperty('display', 'none', 'important');
                }
            }
        }
    """)


async def _hide_selectors(page: Page, selectors: list[str]) -> None:
    """Hide specific elements by CSS selector."""
    for selector in selectors:
        await page.evaluate("""
            (sel) => {
                document.querySelectorAll(sel).forEach(el => {
                    el.style.setProperty('display', 'none', 'important');
                });
            }
        """, selector)


async def _inject_css(page: Page, css: str) -> None:
    """Inject custom CSS into the page."""
    await page.evaluate("""
        (css) => {
            const style = document.createElement('style');
            style.textContent = css;
            document.head.appendChild(style);
        }
    """, css)


async def _get_page_dimensions(page: Page) -> tuple[int, int]:
    """Get the full page dimensions."""
    dims = await page.evaluate("""
        () => ({
            width: Math.max(
                document.body.scrollWidth,
                document.documentElement.scrollWidth,
                document.body.offsetWidth,
                document.documentElement.offsetWidth,
                document.body.clientWidth,
                document.documentElement.clientWidth
            ),
            height: Math.max(
                document.body.scrollHeight,
                document.documentElement.scrollHeight,
                document.body.offsetHeight,
                document.documentElement.offsetHeight,
                document.body.clientHeight,
                document.documentElement.clientHeight
            ),
        })
    """)
    return dims["width"], dims["height"]


async def capture_screenshot(
    options: CaptureOptions,
    on_progress: Callable[[str], None] | None = None,
) -> CaptureResult:
    """Capture a full-page screenshot of a URL.

    This is the main entry point for the capture engine.
    """
    start_time = time.monotonic()

    def progress(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    device = get_device(options.device)
    viewport_width = options.width or device.width
    viewport_height = options.height or device.height
    scale = options.scale or device.device_scale_factor

    output_path = options.resolve_output_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    progress(f"Launching {options.browser_type} browser...")

    async with async_playwright() as p:
        browser_launcher = getattr(p, options.browser_type)
        browser: Browser = await browser_launcher.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ] if options.browser_type == "chromium" else [],
        )

        context_options: dict = {
            "viewport": {"width": viewport_width, "height": viewport_height},
            "device_scale_factor": scale,
            "user_agent": device.user_agent,
            "is_mobile": device.is_mobile,
        }

        if options.dark_mode:
            context_options["color_scheme"] = "dark"

        if options.headers:
            context_options["extra_http_headers"] = options.headers

        context: BrowserContext = await browser.new_context(**context_options)

        if options.cookies:
            await context.add_cookies(options.cookies)

        page: Page = await context.new_page()

        progress(f"Navigating to {options.url}...")
        try:
            await page.goto(
                options.url,
                wait_until=options.wait.value,
                timeout=options.wait_timeout,
            )
        except Exception as e:
            await browser.close()
            raise RuntimeError(f"Failed to load page: {e}") from e

        if options.wait_for_selector:
            progress(f"Waiting for selector: {options.wait_for_selector}")
            try:
                await page.wait_for_selector(
                    options.wait_for_selector,
                    timeout=options.wait_timeout,
                )
            except Exception:
                progress("Warning: selector wait timed out, continuing anyway...")

        if options.delay > 0:
            progress(f"Waiting {options.delay}s for page to settle...")
            await asyncio.sleep(options.delay)

        if options.javascript:
            progress("Executing custom JavaScript...")
            await page.evaluate(options.javascript)

        if options.extra_css:
            progress("Injecting custom CSS...")
            await _inject_css(page, options.extra_css)

        if options.full_page:
            progress("Scrolling page to trigger lazy content...")
            await _scroll_page_for_lazy_content(page, options.scroll_delay, options.max_height)
            await asyncio.sleep(0.5)

        if options.hide_fixed:
            progress("Hiding fixed/sticky elements...")
            await _hide_fixed_elements(page)

        if options.hide_selectors:
            progress("Hiding specified elements...")
            await _hide_selectors(page, options.hide_selectors)

        page_width, page_height = await _get_page_dimensions(page)
        capped_height = min(page_height, options.max_height)
        progress(f"Page dimensions: {page_width}x{page_height}px (capped to {capped_height}px height)")

        progress("Capturing screenshot...")
        screenshot_options: dict = {
            "path": str(output_path),
            "full_page": options.full_page,
        }

        if options.format == OutputFormat.JPEG:
            screenshot_options["type"] = "jpeg"
            screenshot_options["quality"] = options.quality
        elif options.format == OutputFormat.WEBP:
            tmp_png = output_path.with_suffix(".tmp.png")
            screenshot_options["path"] = str(tmp_png)
            screenshot_options["type"] = "png"
        else:
            screenshot_options["type"] = "png"

        await page.screenshot(**screenshot_options)

        await browser.close()

    if options.format == OutputFormat.WEBP:
        progress("Converting to WebP format...")
        tmp_png = output_path.with_suffix(".tmp.png")
        _convert_to_webp(tmp_png, output_path, options.quality)

    file_size = output_path.stat().st_size
    elapsed = time.monotonic() - start_time

    from PIL import Image
    with Image.open(output_path) as img:
        final_width, final_height = img.size

    progress(f"Done! Saved to {output_path} ({_human_size(file_size)})")

    return CaptureResult(
        path=output_path,
        width=final_width,
        height=final_height,
        file_size=file_size,
        elapsed=elapsed,
        url=options.url,
    )


def _convert_to_webp(src: Path, dest: Path, quality: int) -> None:
    """Convert a PNG image to WebP format."""
    from PIL import Image
    with Image.open(src) as img:
        img.save(dest, "WEBP", quality=quality)
    src.unlink()


def _human_size(size_bytes: int) -> str:
    """Convert bytes to human-readable size."""
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024  # type: ignore[assignment]
    return f"{size_bytes:.1f}TB"


def run_capture(
    options: CaptureOptions,
    on_progress: Callable[[str], None] | None = None,
) -> CaptureResult:
    """Synchronous wrapper for capture_screenshot."""
    return asyncio.run(capture_screenshot(options, on_progress))
