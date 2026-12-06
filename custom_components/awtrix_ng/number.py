"""Number entities: the clock's volume and brightness."""

from __future__ import annotations

import logging

from homeassistant.components.number import NumberEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import AwtrixApiError
from .const import DOMAIN
from .coordinator import AwtrixCoordinator
from .entity import AwtrixEntity, sync_entity_support

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the number entities."""
    coordinator: AwtrixCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    uid = entry.data.get("uid", entry.entry_id)
    async_add_entities(
        [
            AwtrixVolumeNumber(coordinator, uid),
            AwtrixBrightnessNumber(coordinator, uid),
            *(
                AwtrixVolumeNumber(coordinator, uid, key, setting)
                for key, setting in (
                    ("radio_volume", "radioVolume"),
                    ("app_volume", "appVolume"),
                    ("alert_volume", "alertVolume"),
                )
                if sync_entity_support(
                    hass, "number", f"{uid}_{key}",
                    setting in coordinator.settings
                    and (key != "radio_volume" or coordinator.supports_radio),
                )
            ),
        ]
    )


class AwtrixVolumeNumber(AwtrixEntity, NumberEntity):
    """The master or a group volume, 0-100 %."""

    _attr_translation_key = "volume"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:volume-high"
    _attr_mode = "slider"

    def __init__(
        self, coordinator: AwtrixCoordinator, uid: str, key: str = "volume",
        setting: str = "volume",
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_{key}"
        self._attr_translation_key = key
        self._setting = setting

    @property
    def native_value(self) -> float | None:
        """The stored volume."""
        value = self.coordinator.settings.get(self._setting)
        return float(value) if value is not None else None

    async def async_set_native_value(self, value: float) -> None:
        """Set the volume."""
        try:
            await self.coordinator.apply_settings({self._setting: int(value)})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err


class AwtrixBrightnessNumber(AwtrixEntity, NumberEntity):
    """Display brightness in percent, 1-100 %."""

    _attr_translation_key = "brightness"
    _attr_native_min_value = 1
    _attr_native_max_value = 100
    _attr_native_step = 5
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:brightness-6"
    _attr_mode = "slider"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_brightness"

    @property
    def native_value(self) -> float | None:
        """The stored brightness, as a percentage of 255."""
        value = self.coordinator.settings.get("brightness")
        if value is None:
            return None
        return round(max(1, int(value)) * 100 / 255)

    async def async_set_native_value(self, value: float) -> None:
        """Set brightness in percent. Only effective in manual mode."""
        raw = max(1, round(int(value) * 255 / 100))
        patch = {"brightness": raw}
        if self.coordinator.supports_auto_brightness:
            patch["autoBrightness"] = False
        try:
            await self.coordinator.apply_settings(patch)
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err



