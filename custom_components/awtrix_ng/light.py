"""Light entities: matrix, clock color, indicators and the mood light."""

from __future__ import annotations

import logging

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import AwtrixApiError
from .const import DEFAULT_NIGHT_COLOR, DOMAIN
from .coordinator import AwtrixCoordinator
from .entity import (
    AwtrixEntity,
    apply_color_level,
    color_hue,
    color_level,
    hex_to_rgb,
    rgb_to_hex,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the light entities."""
    coordinator: AwtrixCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    uid = entry.data.get("uid", entry.entry_id)
    async_add_entities(
        [
            AwtrixMatrixLight(coordinator, uid),
            AwtrixClockColorLight(coordinator, uid),
            AwtrixIndicatorLight(coordinator, uid, 0),
            AwtrixIndicatorLight(coordinator, uid, 1),
            AwtrixIndicatorLight(coordinator, uid, 2),
            AwtrixMoodLight(coordinator, uid),
        ]
    )


class AwtrixColorLight(AwtrixEntity, LightEntity):
    """Expose an app's RGB color and its intensity as a Home Assistant light."""

    _settings_key = "timeColor"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_{self._settings_key}"
        self._attr_supported_color_modes = {ColorMode.RGB}

    @property
    def is_on(self) -> bool:
        """'On' means: this app has its own color."""
        return self.coordinator.settings.get(self._settings_key) is not None

    @property
    def _stored_rgb(self) -> tuple[int, int, int] | None:
        return hex_to_rgb(self.coordinator.settings.get(self._settings_key))

    @property
    def brightness(self) -> int | None:
        """Report the intensity of the color, not the display brightness."""
        rgb = self._stored_rgb
        return color_level(rgb) if rgb is not None else None

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Report the hue at full intensity for the color picker."""
        return color_hue(self._stored_rgb)

    @property
    def color_mode(self) -> ColorMode:
        """Always RGB."""
        return ColorMode.RGB

    async def async_turn_on(self, **kwargs) -> None:
        """Change the color; the brightness slider scales only this color."""
        level = kwargs.get(ATTR_BRIGHTNESS)
        text_color = hex_to_rgb(self.coordinator.settings.get("textColor"))
        fallback = text_color if level is not None and text_color else hex_to_rgb(DEFAULT_NIGHT_COLOR)
        rgb = apply_color_level(
            self._stored_rgb, kwargs.get(ATTR_RGB_COLOR), level, fallback
        )
        try:
            await self.coordinator.apply_settings({self._settings_key: rgb_to_hex(rgb)})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err

    async def async_turn_off(self, **kwargs) -> None:
        """'Off' means: follow the global text color again."""
        try:
            await self.coordinator.apply_settings({self._settings_key: None})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err


class AwtrixClockColorLight(AwtrixColorLight):
    """Color of the clock only (settings key timeColor)."""

    _settings_key = "timeColor"
    _attr_translation_key = "clock_color"


class AwtrixMatrixLight(AwtrixEntity, LightEntity):
    """The display: power and the default text color with its intensity."""

    _attr_name = "Matrix"
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_matrix"

    @property
    def _text_rgb(self):
        return hex_to_rgb(self.coordinator.settings.get("textColor"))

    @property
    def is_on(self) -> bool:
        """The display power state."""
        return bool(self.coordinator.device.get("matrixPower", True))

    @property
    def brightness(self) -> int:
        """Report the intensity of the default text color."""
        return color_level(self._text_rgb)

    @property
    def rgb_color(self):
        """The hue of the default text color at full intensity."""
        return color_hue(self._text_rgb)

    @property
    def color_mode(self) -> ColorMode:
        """Always RGB."""
        return ColorMode.RGB

    async def async_turn_on(self, **kwargs) -> None:
        """Power on, and scale the default text color when asked."""
        rgb = kwargs.get(ATTR_RGB_COLOR)
        level = kwargs.get(ATTR_BRIGHTNESS)
        patch = {}
        if rgb is not None or level is not None:
            if level is not None:
                level = max(1, int(level))
            color = apply_color_level(self._text_rgb, rgb, level)
            patch["textColor"] = rgb_to_hex(color)
        try:
            if patch:
                await self.coordinator.apply_settings(patch)
            if not self.is_on:
                await self.coordinator.client.set_display_power(True)
                self.coordinator.set_device_state("matrixPower", True)
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err

    async def async_turn_off(self, **kwargs) -> None:
        """Switch the display off, and show it at once."""
        try:
            await self.coordinator.client.set_display_power(False)
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self.coordinator.set_device_state("matrixPower", False)


class AwtrixIndicatorLight(AwtrixEntity, LightEntity):
    """One of the three small pixel groups on the right edge."""

    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, coordinator: AwtrixCoordinator, uid: str, index: int) -> None:
        """index is 0-based: 0 top, 1 middle, 2 bottom."""
        super().__init__(coordinator, uid)
        self._index = index
        self._attr_unique_id = f"{uid}_indicator_{index + 1}"
        self._attr_translation_key = f"indicator_{index + 1}"

    @property
    def _state(self) -> dict:
        """The clock's entry for this indicator, if it sends one."""
        indicators = self.coordinator.device.get("indicators") or []
        if self._index < len(indicators):
            return indicators[self._index] or {}
        return {}

    @property
    def is_on(self) -> bool:
        """Whether this indicator lights up."""
        return bool(self._state.get("on"))

    @property
    def rgb_color(self):
        """The stored color."""
        return hex_to_rgb(self._state.get("color"))

    @property
    def color_mode(self) -> ColorMode:
        """Always RGB."""
        return ColorMode.RGB

    def _apply(self, on: bool, color) -> None:
        """Optimistically update the indicators array in the device state."""
        indicators = [
            dict(e) if isinstance(e, dict) else {}
            for e in (self.coordinator.device.get("indicators") or [])
        ]
        while len(indicators) <= self._index:
            indicators.append({})
        entry = indicators[self._index]
        if color:
            entry["color"] = color
        entry["on"] = on
        self.coordinator.set_device_state("indicators", indicators)

    async def async_turn_on(self, **kwargs) -> None:
        """Set the color and switch the indicator on."""
        rgb = kwargs.get(ATTR_RGB_COLOR)
        if rgb is not None and not any(rgb):
            await self.async_turn_off()
            return
        color = rgb_to_hex(rgb) if rgb is not None else "#FFFFFF"
        try:
            await self.coordinator.client.set_indicator(
                self._index + 1, {"color": color}
            )
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self._apply(True, color)

    async def async_turn_off(self, **kwargs) -> None:
        """Switch it off, keeping the stored color."""
        try:
            await self.coordinator.client.set_indicator(
                self._index + 1, {"color": 0}
            )
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self._apply(False, None)


class AwtrixMoodLight(AwtrixEntity, LightEntity):
    """The mood light: the whole display as one colored surface."""

    _attr_translation_key = "mood_light"
    _attr_icon = "mdi:lightbulb-outline"
    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_moodlight"
        self._last_rgb = None

    @property
    def _mood(self) -> dict:
        """The current mood light, {} when off."""
        mood = self.coordinator.display.get("moodlight")
        return mood if isinstance(mood, dict) else {}

    @property
    def _effective_rgb(self):
        """The displayed color: the stored color scaled by the clock's mood brightness."""
        rgb = hex_to_rgb(self._mood.get("color"))
        if rgb is None:
            return None
        factor = max(0, min(255, int(self._mood.get("brightness", 255)))) / 255
        return tuple(round(channel * factor) for channel in rgb)

    @property
    def is_on(self) -> bool:
        """On when the clock reports a mood light."""
        return bool(self._mood)

    @property
    def brightness(self) -> int | None:
        """Report the intensity of the mood light color."""
        rgb = self._effective_rgb
        return color_level(rgb) if rgb is not None else None

    @property
    def rgb_color(self):
        """The hue of the mood light at full intensity."""
        return color_hue(self._effective_rgb)

    @property
    def color_mode(self) -> ColorMode:
        """Always RGB."""
        return ColorMode.RGB

    async def async_turn_on(self, **kwargs) -> None:
        """Scale only the mood color; the clock's mood brightness stays at maximum."""
        rgb = kwargs.get(ATTR_RGB_COLOR)
        level = kwargs.get(ATTR_BRIGHTNESS)
        if rgb is None and level is None and self.is_on:
            return
        if level is not None:
            level = max(1, int(level))
        current = self._effective_rgb or self._last_rgb
        color = apply_color_level(current, rgb, level)
        try:
            await self.coordinator.client.set_moodlight(
                {"color": rgb_to_hex(color), "brightness": 255}
            )
            display = await self.coordinator.client.get_display()
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self._last_rgb = color
        self.coordinator.set_display_state("moodlight", display.get("moodlight"))

    async def async_turn_off(self, **kwargs) -> None:
        """Turn the mood light off, remembering its color for the next time."""
        self._last_rgb = self._effective_rgb or self._last_rgb
        try:
            await self.coordinator.client.reset_moodlight()
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self.coordinator.set_display_state("moodlight", None)
