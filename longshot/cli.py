"""Command-line interface for LongShot screenshot tool."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from longshot.capture import CaptureOptions, OutputFormat, WaitStrategy, run_capture
from longshot.devices import DEVICE_PRESETS, list_devices

console = Console()


def _format_choices(enum_cls: type) -> str:
    return ", ".join(e.value for e in enum_cls)


@click.group(invoke_without_command=True)
@click.pass_context
def main(ctx: click.Context) -> None:
    """LongShot - Capture full-page scrolling screenshots on macOS.

    \b
    Quick start:
      longshot capture https://example.com
      longshot capture https://example.com -o page.png
      longshot capture https://example.com --device iphone-14
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@main.command()
@click.argument("url")
@click.option("-o", "--output", default="", help="Output file path. Auto-generated if not specified.")
@click.option("-d", "--device", default="desktop", help=f"Device preset: {', '.join(list_devices())}")
@click.option("-W", "--width", type=int, default=None, help="Override viewport width in pixels.")
@click.option("-H", "--height", type=int, default=None, help="Override viewport height in pixels.")
@click.option("-s", "--scale", type=float, default=None, help="Device scale factor (e.g. 2.0 for Retina).")
@click.option("-f", "--format", "fmt", type=click.Choice(["png", "jpeg", "webp"]), default="png", help="Output image format.")
@click.option("-q", "--quality", type=int, default=90, help="Image quality for JPEG/WebP (1-100).")
@click.option(
    "-w", "--wait",
    type=click.Choice(["load", "domcontentloaded", "networkidle", "commit"]),
    default="networkidle",
    help="Page load wait strategy.",
)
@click.option("--timeout", type=int, default=30000, help="Navigation timeout in milliseconds.")
@click.option("--delay", type=float, default=0.5, help="Extra delay (seconds) after page load.")
@click.option("--scroll-delay", type=float, default=0.3, help="Delay between scroll steps (seconds).")
@click.option("--max-height", type=int, default=50000, help="Maximum capture height in pixels.")
@click.option("--no-full-page", is_flag=True, help="Capture only the visible viewport.")
@click.option("--dark", is_flag=True, help="Use dark color scheme.")
@click.option("--no-hide-fixed", is_flag=True, help="Keep fixed/sticky elements visible.")
@click.option("--hide", multiple=True, help="CSS selector(s) of elements to hide.")
@click.option("--wait-for", default=None, help="Wait for a specific CSS selector before capture.")
@click.option("--css", default=None, help="Inject custom CSS into the page.")
@click.option("--js", default=None, help="Execute custom JavaScript before capture.")
@click.option("--browser", type=click.Choice(["chromium", "firefox", "webkit"]), default="chromium", help="Browser engine.")
def capture(
    url: str,
    output: str,
    device: str,
    width: int | None,
    height: int | None,
    scale: float | None,
    fmt: str,
    quality: int,
    wait: str,
    timeout: int,
    delay: float,
    scroll_delay: float,
    max_height: int,
    no_full_page: bool,
    dark: bool,
    no_hide_fixed: bool,
    hide: tuple[str, ...],
    wait_for: str | None,
    css: str | None,
    js: str | None,
    browser: str,
) -> None:
    """Capture a full-page screenshot of a URL.

    \b
    Examples:
      longshot capture https://github.com
      longshot capture https://news.ycombinator.com -o hn.png
      longshot capture https://apple.com --device iphone-14 --dark
      longshot capture https://example.com -f jpeg -q 85
      longshot capture https://example.com --hide ".cookie-banner" --hide "#popup"
    """
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    options = CaptureOptions(
        url=url,
        output=output,
        device=device,
        width=width,
        height=height,
        scale=scale,
        format=OutputFormat(fmt),
        quality=quality,
        wait=WaitStrategy(wait),
        wait_timeout=timeout,
        delay=delay,
        scroll_delay=scroll_delay,
        max_height=max_height,
        full_page=not no_full_page,
        dark_mode=dark,
        hide_fixed=not no_hide_fixed,
        hide_selectors=list(hide),
        wait_for_selector=wait_for,
        extra_css=css,
        javascript=js,
        browser_type=browser,
    )

    console.print(
        Panel(
            f"[bold blue]URL:[/] {url}\n"
            f"[bold blue]Device:[/] {device}\n"
            f"[bold blue]Format:[/] {fmt.upper()}\n"
            f"[bold blue]Browser:[/] {browser}",
            title="[bold green]LongShot[/]",
            border_style="green",
        )
    )

    try:
        result = run_capture(
            options,
            on_progress=lambda msg: console.print(f"  [dim]→[/] {msg}"),
        )
    except RuntimeError as e:
        console.print(f"\n[bold red]Error:[/] {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Unexpected error:[/] {e}")
        sys.exit(1)

    console.print()
    table = Table(title="Screenshot Result", border_style="green")
    table.add_column("Property", style="bold")
    table.add_column("Value")
    table.add_row("File", str(result.path.absolute()))
    table.add_row("Dimensions", f"{result.width} × {result.height} px")
    table.add_row("File size", _human_size(result.file_size))
    table.add_row("Time", f"{result.elapsed:.2f}s")
    console.print(table)


@main.command(name="devices")
def list_devices_cmd() -> None:
    """List all available device presets."""
    table = Table(title="Device Presets", border_style="blue")
    table.add_column("Name", style="bold cyan")
    table.add_column("Description")
    table.add_column("Viewport", justify="right")
    table.add_column("Scale", justify="right")
    table.add_column("Mobile", justify="center")

    for name, profile in DEVICE_PRESETS.items():
        table.add_row(
            name,
            profile.name,
            f"{profile.width}×{profile.height}",
            f"{profile.device_scale_factor}x",
            "✓" if profile.is_mobile else "",
        )

    console.print(table)


@main.command()
@click.argument("urls", nargs=-1, required=True)
@click.option("-o", "--output-dir", default=".", help="Output directory for screenshots.")
@click.option("-d", "--device", default="desktop", help="Device preset name.")
@click.option("-f", "--format", "fmt", type=click.Choice(["png", "jpeg", "webp"]), default="png")
@click.option("--delay", type=float, default=0.5, help="Delay after page load (seconds).")
@click.option("--dark", is_flag=True, help="Use dark color scheme.")
def batch(
    urls: tuple[str, ...],
    output_dir: str,
    device: str,
    fmt: str,
    delay: float,
    dark: bool,
) -> None:
    """Capture screenshots of multiple URLs at once.

    \b
    Example:
      longshot batch https://github.com https://apple.com https://google.com
      longshot batch url1 url2 url3 -o ./screenshots -f jpeg
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    console.print(
        Panel(
            f"[bold]Capturing {len(urls)} URLs[/]\n"
            f"[blue]Output:[/] {output_path.absolute()}\n"
            f"[blue]Device:[/] {device}  [blue]Format:[/] {fmt.upper()}",
            title="[bold green]LongShot Batch[/]",
            border_style="green",
        )
    )

    results = []
    for i, url in enumerate(urls, 1):
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        console.print(f"\n[bold][{i}/{len(urls)}][/] {url}")

        options = CaptureOptions(
            url=url,
            output="",
            device=device,
            format=OutputFormat(fmt),
            delay=delay,
            dark_mode=dark,
        )
        resolved = options.resolve_output_path()
        options.output = str(output_path / resolved.name)

        try:
            result = run_capture(
                options,
                on_progress=lambda msg: console.print(f"  [dim]→[/] {msg}"),
            )
            results.append((url, result, None))
            console.print(f"  [green]✓[/] {result.path} ({_human_size(result.file_size)})")
        except Exception as e:
            results.append((url, None, str(e)))
            console.print(f"  [red]✗[/] Failed: {e}")

    console.print()
    succeeded = sum(1 for _, r, _ in results if r is not None)
    failed = len(results) - succeeded
    console.print(
        f"[bold green]{succeeded} succeeded[/]"
        + (f", [bold red]{failed} failed[/]" if failed else "")
    )


@main.command()
def install() -> None:
    """Install browser dependencies needed for screenshots."""
    import subprocess

    console.print("[bold]Installing Playwright browsers...[/]")
    try:
        subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            check=True,
        )
        console.print("[green]✓ Chromium installed successfully[/]")
    except subprocess.CalledProcessError as e:
        console.print(f"[red]Failed to install browsers: {e}[/]")
        sys.exit(1)

    console.print("\n[bold green]All browser dependencies installed![/]")
    console.print("[dim]You can now use: longshot capture <url>[/]")


def _human_size(size_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes //= 1024
    return f"{size_bytes:.1f}TB"


if __name__ == "__main__":
    main()
