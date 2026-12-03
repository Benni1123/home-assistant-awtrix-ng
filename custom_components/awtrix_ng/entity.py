"""Shared entity base class and color helpers."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import AwtrixCoordinator


def rgb_to_hex(rgb) -> str:
    """Convert an (r, g, b) tuple to '#RRGGBB'."""
    r, g, b = (max(0, min(255, int(c))) for c in rgb[:3])
    return f"#{r:02X}{g:02X}{b:02X}"


def hex_to_rgb(value: str | None):
    """Convert '#RRGGBB' to an (r, g, b) tuple, or None."""
    if not value:
        return None
    h = value.lstrip("#")
    if len(h) == 8:  # ignore possible alpha
        h = h[:6]
    if len(h) != 6:
        return None
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return None


def color_level(rgb) -> int:
    """Return the intensity of a color: its brightest channel (0-255)."""
    return max(rgb) if rgb else 0


def color_hue(rgb):
    """Return the same hue at full intensity, as the color picker expects."""
    if not rgb or not any(rgb):
        return rgb
    peak = max(rgb)
    return tuple(round(channel * 255 / peak) for channel in rgb)


def apply_color_level(current, rgb=None, level=None, fallback=(255, 255, 255)):
    """Return a color after applying a picked color and/or an intensity.

    The brightness slider of a light changes only the intensity of its color.
    A new color keeps the current intensity unless a level is given.
    """
    base = rgb if rgb is not None else current
    if base is None or (level is not None and not any(base)):
        base = fallback
    peak = max(base)
    if level is None:
        current_level = color_level(current)
        level = min(peak, current_level) if current_level else peak
    if peak:
        return tuple(round(channel * level / peak) for channel in base)
    return (level, level, level) if level else (0, 0, 0)


class AwtrixEntity(CoordinatorEntity[AwtrixCoordinator]):
    """Base class for all AWTRIX NG entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Store coordinator and device uid."""
        super().__init__(coordinator)
        self._uid = uid

    @property
    def device_info(self) -> DeviceInfo:
        """Describe the clock as a device."""
        device = self.coordinator.device
        info = DeviceInfo(
            identifiers={(DOMAIN, self._uid)},
            name="AWTRIX NG",
            manufacturer=MANUFACTURER,
            model="AWTRIX NG",
            sw_version=device.get("version"),
        )
        hosts = self.coordinator.hass.data.get(DOMAIN, {}).get("_hosts", {})
        if hosts.get(self._uid):
            info["configuration_url"] = f"http://{hosts[self._uid]}"
        return info
