"""Device presets for common screen sizes and user agents."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DeviceProfile:
    name: str
    width: int
    height: int
    device_scale_factor: float
    user_agent: str
    is_mobile: bool = False


DESKTOP_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/17.0 Mobile/15E148 Safari/604.1"
)

IPAD_UA = (
    "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/17.0 Mobile/15E148 Safari/604.1"
)


DEVICE_PRESETS: dict[str, DeviceProfile] = {
    "desktop": DeviceProfile(
        name="Desktop (1440px)",
        width=1440,
        height=900,
        device_scale_factor=2.0,
        user_agent=DESKTOP_UA,
    ),
    "desktop-hd": DeviceProfile(
        name="Desktop HD (1920px)",
        width=1920,
        height=1080,
        device_scale_factor=2.0,
        user_agent=DESKTOP_UA,
    ),
    "desktop-sm": DeviceProfile(
        name="Desktop Small (1280px)",
        width=1280,
        height=800,
        device_scale_factor=2.0,
        user_agent=DESKTOP_UA,
    ),
    "iphone-14": DeviceProfile(
        name="iPhone 14 Pro",
        width=393,
        height=852,
        device_scale_factor=3.0,
        user_agent=IPHONE_UA,
        is_mobile=True,
    ),
    "iphone-se": DeviceProfile(
        name="iPhone SE",
        width=375,
        height=667,
        device_scale_factor=2.0,
        user_agent=IPHONE_UA,
        is_mobile=True,
    ),
    "ipad": DeviceProfile(
        name="iPad Pro 12.9",
        width=1024,
        height=1366,
        device_scale_factor=2.0,
        user_agent=IPAD_UA,
        is_mobile=True,
    ),
    "ipad-mini": DeviceProfile(
        name="iPad Mini",
        width=768,
        height=1024,
        device_scale_factor=2.0,
        user_agent=IPAD_UA,
        is_mobile=True,
    ),
}


def get_device(name: str) -> DeviceProfile:
    """Get a device profile by name. Falls back to 'desktop' if not found."""
    return DEVICE_PRESETS.get(name, DEVICE_PRESETS["desktop"])


def list_devices() -> list[str]:
    """Return all available device preset names."""
    return list(DEVICE_PRESETS.keys())
