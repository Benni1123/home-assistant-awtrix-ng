"""On-demand dashboard preview of the AWTRIX framebuffer."""

import struct
import zlib

from homeassistant.components.camera import Camera
from homeassistant.exceptions import HomeAssistantError

from .api import AwtrixApiError
from .const import DOMAIN
from .entity import AwtrixEntity


async def async_setup_entry(hass, entry, async_add_entities):
    """Add the framebuffer camera."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    async_add_entities(
        [AwtrixScreen(coordinator, entry.data.get("uid", entry.entry_id))]
    )


def screen_png(screen):
    """Encode the RGB pixels without blurring the edges of the LEDs."""
    width, height, pixels = screen["width"], screen["height"], screen["pixels"]
    if (
        not isinstance(width, int)
        or not isinstance(height, int)
        or not 1 <= width <= 256
        or not 1 <= height <= 64
        or len(pixels) != width * height
    ):
        raise ValueError("Invalid screen dimensions")
    scale = max(1, 256 // width)
    rows = bytearray()
    for y in range(height):
        row = b"".join(
            pixel.to_bytes(3, "big") * scale
            for pixel in pixels[y * width : (y + 1) * width]
        )
        rows.extend((b"\0" + row) * scale)

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width * scale, height * scale, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    )


class AwtrixScreen(AwtrixEntity, Camera):
    """Expose the current logical image as a camera snapshot."""

    _attr_translation_key = "screen"

    def __init__(self, coordinator, uid):
        super().__init__(coordinator, uid)
        Camera.__init__(self)
        self.content_type = "image/png"
        self._attr_unique_id = f"{uid}_screen"

    async def async_camera_image(self, width=None, height=None):
        """Read a fresh image when requested by the dashboard."""
        try:
            screen = await self.coordinator.client.get_screen()
            if self.coordinator.device.get("matrixPower") is False:
                screen["pixels"] = [0] * len(screen["pixels"])
            return screen_png(screen)
        except (AwtrixApiError, KeyError, ValueError, TypeError, OverflowError) as err:
            raise HomeAssistantError("Could not read the AWTRIX display image") from err
