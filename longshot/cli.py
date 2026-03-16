"""Command-line interface for LongShot screenshot tool."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from longshot.capture import CaptureOptions, OutputFormat, WaitStrategy, run_capture
from longshot.devices import DEVICE_PRESETS, list_devices

console = Console()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _human_size(n: int) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f}{u}"
        n //= 1024
    return f"{n:.1f}TB"


def _progress(msg: str) -> None:
    console.print(f"  [dim]→[/] {msg}")


# ── Root group ────────────────────────────────────────────────────────────────

@click.group(invoke_without_command=True)
@click.pass_context
def main(ctx: click.Context) -> None:
    """LongShot — Full-page & app scrolling screenshots on macOS.

    \b
    Modes:
      longshot capture <url>        Capture a full-page web screenshot
      longshot app [app_name]       Capture a scrolling screenshot of any macOS app
      longshot windows              List open windows
      longshot devices              List device presets for web capture
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


# ── Web capture ───────────────────────────────────────────────────────────────

@main.command()
@click.argument("url")
@click.option("-o", "--output", default="", help="Output file path.")
@click.option("-d", "--device", default="desktop",
              help=f"Device preset: {', '.join(list_devices())}")
@click.option("-W", "--width", type=int, default=None, help="Viewport width (px).")
@click.option("-H", "--height", type=int, default=None, help="Viewport height (px).")
@click.option("-s", "--scale", type=float, default=None, help="Device scale factor.")
@click.option("-f", "--format", "fmt",
              type=click.Choice(["png", "jpeg", "webp"]), default="png")
@click.option("-q", "--quality", type=int, default=90, help="JPEG/WebP quality 1-100.")
@click.option("-w", "--wait",
              type=click.Choice(["load", "domcontentloaded", "networkidle", "commit"]),
              default="networkidle", help="Page-load wait strategy.")
@click.option("--timeout", type=int, default=30000, help="Nav timeout (ms).")
@click.option("--delay", type=float, default=0.5, help="Extra delay after load (s).")
@click.option("--scroll-delay", type=float, default=0.3,
              help="Delay between scroll steps (s).")
@click.option("--max-height", type=int, default=50000, help="Max capture height (px).")
@click.option("--no-full-page", is_flag=True, help="Viewport-only capture.")
@click.option("--dark", is_flag=True, help="Dark colour scheme.")
@click.option("--no-hide-fixed", is_flag=True, help="Keep fixed/sticky elements.")
@click.option("--hide", multiple=True, help="CSS selector(s) to hide.")
@click.option("--wait-for", default=None, help="Wait for CSS selector.")
@click.option("--css", default=None, help="Inject custom CSS.")
@click.option("--js", default=None, help="Run custom JS before capture.")
@click.option("--browser",
              type=click.Choice(["chromium", "firefox", "webkit"]),
              default="chromium")
def capture(url, output, device, width, height, scale, fmt, quality, wait,
            timeout, delay, scroll_delay, max_height, no_full_page, dark,
            no_hide_fixed, hide, wait_for, css, js, browser):
    """Capture a full-page screenshot of a web URL."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    opts = CaptureOptions(
        url=url, output=output, device=device, width=width, height=height,
        scale=scale, format=OutputFormat(fmt), quality=quality,
        wait=WaitStrategy(wait), wait_timeout=timeout, delay=delay,
        scroll_delay=scroll_delay, max_height=max_height,
        full_page=not no_full_page, dark_mode=dark,
        hide_fixed=not no_hide_fixed, hide_selectors=list(hide),
        wait_for_selector=wait_for, extra_css=css, javascript=js,
        browser_type=browser,
    )

    console.print(Panel(
        f"[bold blue]URL:[/] {url}\n"
        f"[bold blue]Device:[/] {device}\n"
        f"[bold blue]Format:[/] {fmt.upper()}\n"
        f"[bold blue]Browser:[/] {browser}",
        title="[bold green]LongShot · Web[/]", border_style="green",
    ))

    try:
        result = run_capture(opts, on_progress=_progress)
    except RuntimeError as e:
        console.print(f"\n[bold red]Error:[/] {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Unexpected error:[/] {e}")
        sys.exit(1)

    _print_web_result(result)


def _print_web_result(result) -> None:
    console.print()
    t = Table(title="Screenshot Result", border_style="green")
    t.add_column("Property", style="bold")
    t.add_column("Value")
    t.add_row("File", str(result.path.absolute()))
    t.add_row("Dimensions", f"{result.width} × {result.height} px")
    t.add_row("File size", _human_size(result.file_size))
    t.add_row("Time", f"{result.elapsed:.2f}s")
    console.print(t)


# ── App capture ───────────────────────────────────────────────────────────────

@main.command()
@click.argument("app_name", required=False, default=None)
@click.option("-o", "--output", default="", help="Output file path.")
@click.option("-d", "--direction",
              type=click.Choice(["down", "up"]), default="down",
              help="Scroll direction (down=see newer/below, up=see older/above).")
@click.option("-m", "--method",
              type=click.Choice(["wheel", "pagedown", "arrow"]), default="wheel",
              help="Scroll method.")
@click.option("-a", "--amount", type=int, default=5,
              help="Scroll intensity (lines for wheel, repeat count for arrow).")
@click.option("-r", "--repeat", type=int, default=3,
              help="How many scroll events per step (wheel mode).")
@click.option("--delay", type=float, default=0.5,
              help="Wait time after each scroll (s).")
@click.option("--max-scrolls", type=int, default=100,
              help="Maximum scroll steps before stopping.")
@click.option("--no-auto-detect", is_flag=True,
              help="Disable auto-detection of fixed header/footer regions.")
@click.option("--crop-top", type=int, default=0,
              help="Manually crop N pixels from top of each frame.")
@click.option("--crop-bottom", type=int, default=0,
              help="Manually crop N pixels from bottom of each frame.")
@click.option("--crop-left", type=int, default=0,
              help="Manually crop N pixels from left.")
@click.option("--crop-right", type=int, default=0,
              help="Manually crop N pixels from right.")
@click.option("-f", "--format", "fmt",
              type=click.Choice(["png", "jpeg", "webp"]), default="png")
@click.option("-q", "--quality", type=int, default=90)
@click.option("--confidence", type=float, default=0.90,
              help="Minimum overlap match confidence (0.0–1.0).")
def app(app_name, output, direction, method, amount, repeat, delay,
        max_scrolls, no_auto_detect, crop_top, crop_bottom, crop_left,
        crop_right, fmt, quality, confidence):
    """Capture a scrolling screenshot of any macOS application window.

    \b
    If APP_NAME is given, the first matching window is used automatically.
    Otherwise an interactive picker is shown.

    \b
    Examples:
      longshot app                         # pick from open windows
      longshot app "WeChat"                # auto-select WeChat window
      longshot app "Slack" -d up           # scroll up for older messages
      longshot app "Notes" -m pagedown     # use Page Down key to scroll
      longshot app "Preview" -o doc.png    # save to specific path
    """
    if platform.system() != "Darwin":
        console.print(
            "[bold red]Error:[/] App capture requires macOS.\n"
            "Use [cyan]longshot capture <url>[/] for web screenshots on any platform."
        )
        sys.exit(1)

    from longshot.app_capture import (
        AppCaptureOptions,
        ScrollDirection,
        ScrollMethod,
        capture_app,
    )
    from longshot.macos import WindowInfo, find_windows_by_app, list_windows

    window = _pick_window(app_name)
    if window is None:
        return

    opts = AppCaptureOptions(
        window=window,
        output=output,
        direction=ScrollDirection(direction),
        scroll_method=ScrollMethod(method),
        scroll_amount=amount,
        scroll_repeat=repeat,
        scroll_delay=delay,
        max_scrolls=max_scrolls,
        auto_detect_fixed=not no_auto_detect,
        crop_top=crop_top,
        crop_bottom=crop_bottom,
        crop_left=crop_left,
        crop_right=crop_right,
        output_format=fmt,
        quality=quality,
        min_confidence=confidence,
    )

    console.print(Panel(
        f"[bold blue]Window:[/] {window.display_str()}\n"
        f"[bold blue]Direction:[/] {direction}\n"
        f"[bold blue]Method:[/] {method}\n"
        f"[bold blue]Format:[/] {fmt.upper()}",
        title="[bold green]LongShot · App[/]", border_style="green",
    ))
    console.print("[dim]Press Ctrl+C to stop early and save what's captured.[/]\n")

    try:
        result = capture_app(opts, on_progress=_progress)
    except (RuntimeError, PermissionError) as e:
        console.print(f"\n[bold red]Error:[/] {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Unexpected error:[/] {e}")
        sys.exit(1)

    _print_app_result(result)


def _pick_window(app_name: str | None) -> "WindowInfo | None":
    """Resolve which window to capture — by name or interactive picker."""
    from longshot.macos import find_windows_by_app, list_windows

    if app_name:
        matches = find_windows_by_app(app_name)
        if not matches:
            console.print(f"[red]No windows found matching '{app_name}'.[/]")
            console.print("Run [cyan]longshot windows[/] to see open windows.")
            return None
        if len(matches) == 1:
            return matches[0]
        console.print(f"[yellow]Multiple windows match '{app_name}':[/]")
        windows = matches
    else:
        try:
            windows = list_windows()
        except PermissionError as e:
            console.print(f"[bold red]{e}[/]")
            return None
        if not windows:
            console.print("[red]No windows found.[/]")
            return None

    t = Table(title="Select a Window", border_style="blue")
    t.add_column("#", style="bold cyan", justify="right")
    t.add_column("Application")
    t.add_column("Title")
    t.add_column("Size", justify="right")

    for i, w in enumerate(windows, 1):
        t.add_row(str(i), w.owner_name, w.name or "(untitled)",
                  f"{w.width}×{w.height}")

    console.print(t)

    try:
        choice = click.prompt("Enter window number", type=int)
    except (click.Abort, EOFError):
        return None

    if choice < 1 or choice > len(windows):
        console.print("[red]Invalid choice.[/]")
        return None

    return windows[choice - 1]


def _print_app_result(result) -> None:
    console.print()
    t = Table(title="App Screenshot Result", border_style="green")
    t.add_column("Property", style="bold")
    t.add_column("Value")
    t.add_row("File", str(result.path.absolute()))
    t.add_row("Window", result.window_name)
    t.add_row("Frames captured", str(result.num_frames))
    t.add_row("Dimensions", f"{result.width} × {result.height} px")
    t.add_row("File size", _human_size(result.file_size))
    t.add_row("Time", f"{result.elapsed:.2f}s")
    console.print(t)


# ── Window list ───────────────────────────────────────────────────────────────

@main.command(name="windows")
def windows_cmd():
    """List all open windows on macOS (useful for finding window names)."""
    if platform.system() != "Darwin":
        console.print("[bold red]This command requires macOS.[/]")
        sys.exit(1)

    from longshot.macos import list_windows

    try:
        wins = list_windows()
    except PermissionError as e:
        console.print(f"[bold red]{e}[/]")
        sys.exit(1)

    if not wins:
        console.print("[yellow]No windows found.[/]")
        return

    t = Table(title="Open Windows", border_style="blue")
    t.add_column("ID", justify="right")
    t.add_column("Application", style="bold")
    t.add_column("Title")
    t.add_column("Size", justify="right")
    t.add_column("Position", justify="right")

    for w in wins:
        t.add_row(
            str(w.window_id), w.owner_name, w.name or "(untitled)",
            f"{w.width}×{w.height}", f"({w.x}, {w.y})",
        )
    console.print(t)


# ── Device presets ────────────────────────────────────────────────────────────

@main.command(name="devices")
def list_devices_cmd():
    """List device presets for web capture mode."""
    t = Table(title="Device Presets", border_style="blue")
    t.add_column("Name", style="bold cyan")
    t.add_column("Description")
    t.add_column("Viewport", justify="right")
    t.add_column("Scale", justify="right")
    t.add_column("Mobile", justify="center")

    for name, p in DEVICE_PRESETS.items():
        t.add_row(name, p.name, f"{p.width}×{p.height}",
                  f"{p.device_scale_factor}x", "✓" if p.is_mobile else "")
    console.print(t)


# ── Batch web capture ────────────────────────────────────────────────────────

@main.command()
@click.argument("urls", nargs=-1, required=True)
@click.option("-o", "--output-dir", default=".", help="Output directory.")
@click.option("-d", "--device", default="desktop")
@click.option("-f", "--format", "fmt",
              type=click.Choice(["png", "jpeg", "webp"]), default="png")
@click.option("--delay", type=float, default=0.5)
@click.option("--dark", is_flag=True)
def batch(urls, output_dir, device, fmt, delay, dark):
    """Capture screenshots of multiple web URLs at once.

    \b
    Example:
      longshot batch https://github.com https://apple.com -o ./shots
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    console.print(Panel(
        f"[bold]Capturing {len(urls)} URLs[/]\n"
        f"[blue]Output:[/] {out.absolute()}\n"
        f"[blue]Device:[/] {device}  [blue]Format:[/] {fmt.upper()}",
        title="[bold green]LongShot · Batch[/]", border_style="green",
    ))

    results = []
    for i, url in enumerate(urls, 1):
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        console.print(f"\n[bold][{i}/{len(urls)}][/] {url}")
        opts = CaptureOptions(url=url, device=device, format=OutputFormat(fmt),
                              delay=delay, dark_mode=dark)
        resolved = opts.resolve_output_path()
        opts.output = str(out / resolved.name)
        try:
            r = run_capture(opts, on_progress=_progress)
            results.append((url, r, None))
            console.print(f"  [green]✓[/] {r.path} ({_human_size(r.file_size)})")
        except Exception as e:
            results.append((url, None, str(e)))
            console.print(f"  [red]✗[/] Failed: {e}")

    ok = sum(1 for *_, err in results if err is None)
    fail = len(results) - ok
    console.print(
        f"\n[bold green]{ok} succeeded[/]"
        + (f", [bold red]{fail} failed[/]" if fail else "")
    )


# ── Browser install ──────────────────────────────────────────────────────────

@main.command()
def install():
    """Install browser dependencies (Playwright Chromium)."""
    import subprocess
    console.print("[bold]Installing Playwright browsers...[/]")
    try:
        subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            check=True,
        )
        console.print("[green]✓ Chromium installed[/]")
    except subprocess.CalledProcessError as e:
        console.print(f"[red]Failed: {e}[/]")
        sys.exit(1)
    console.print("\n[bold green]Ready![/]  Use: longshot capture <url>")


if __name__ == "__main__":
    main()
