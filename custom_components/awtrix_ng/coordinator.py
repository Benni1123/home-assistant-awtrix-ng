"""Data coordinator: polls device state, settings, display and apps."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AwtrixApiClient, AwtrixApiError
from .const import UPDATE_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class AwtrixCoordinator(DataUpdateCoordinator[dict]):
    """Poll the clock every few seconds."""

    def __init__(
        self, hass: HomeAssistant, client: AwtrixApiClient, entry: ConfigEntry
    ) -> None:
        """Create the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name="AWTRIX NG",
            config_entry=entry,
            update_interval=timedelta(seconds=UPDATE_INTERVAL_SECONDS),
        )
        self.client = client
        self._capabilities: dict | None = None
        self._last_notification: dict | None = None

    async def _async_update_data(self) -> dict:
        """Fetch device, settings, display and apps from the clock."""
        try:
            if self._capabilities is None:
                try:
                    self._capabilities = await self.client.get_capabilities()
                except AwtrixApiError as err:
                    _LOGGER.debug("Capabilities not read yet: %s", err)
            device = await self.client.get_device()
            settings = await self.client.get_settings()
            display = await self.client.get_display()
            apps = await self.client.get_apps()
        except AwtrixApiError as err:
            if err.status == 401:
                raise ConfigEntryAuthFailed("AWTRIX web login was rejected") from err
            raise UpdateFailed(str(err)) from err
        return {
            "device": device,
            "settings": settings,
            "display": display,
            "apps": apps if isinstance(apps, list) else [],
            "capabilities": self._capabilities or {},
            "last_notification": self._last_notification,
        }

    async def apply_settings(self, patch: dict) -> dict:
        """Send a settings PATCH and adopt the returned settings at once."""
        try:
            settings = await self.client.patch_settings(patch)
        except AwtrixApiError as err:
            _LOGGER.warning("Settings patch failed: %s", err)
            raise
        new_data = dict(self.data)
        new_data["settings"] = settings
        self.async_set_updated_data(new_data)
        return settings

    def store_last_notification(self, record: dict) -> None:
        """Remember the last notification sent through the service."""
        self._last_notification = record
        new_data = dict(self.data)
        new_data["last_notification"] = record
        self.async_set_updated_data(new_data)

    def set_device_state(self, key: str, value) -> None:
        """Optimistically apply a device change until the next poll confirms it."""
        self._patch_state("device", key, value)

    def set_display_state(self, key: str, value) -> None:
        """Optimistically apply a display change until the next poll confirms it."""
        self._patch_state("display", key, value)

    def _patch_state(self, section: str, key: str, value) -> None:
        new_data = dict(self.data)
        section_data = dict(new_data.get(section, {}))
        section_data[key] = value
        new_data[section] = section_data
        self.async_set_updated_data(new_data)
        # confirm with a real poll right after, debounced by the coordinator
        self.hass.async_create_task(self.async_request_refresh())

    @property
    def device(self) -> dict:
        """Current device state."""
        return self.data.get("device", {})

    @property
    def settings(self) -> dict:
        """Current settings."""
        return self.data.get("settings", {})

    @property
    def display(self) -> dict:
        """Current display state (power, overlay, mood light)."""
        return self.data.get("display", {})

    @property
    def apps(self) -> list:
        """Current app list."""
        return self.data.get("apps", [])

    @property
    def capabilities(self) -> dict:
        """Capabilities of the clock, fetched once."""
        return self.data.get("capabilities", {})
