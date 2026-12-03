"""Switch entities: app rotation and the night mode."""

from __future__ import annotations

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, PlatformNotReady
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import AwtrixApiError
from .const import DOMAIN
from .coordinator import AwtrixCoordinator
from .entity import AwtrixEntity
from .night_mode import NightMode
from .pushed_apps import PushedApps

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the switch entities."""
    store = hass.data[DOMAIN][entry.entry_id]
    coordinator: AwtrixCoordinator = store["coordinator"]
    apps: PushedApps = store["pushed_apps"]
    uid = entry.data.get("uid", entry.entry_id)
    night_mode = NightMode(hass, entry, coordinator)
    try:
        await night_mode.async_load()
    except AwtrixApiError as err:
        raise PlatformNotReady(f"Could not update the active AWTRIX night profile: {err}") from err
    async_add_entities(
        [
            AwtrixRotationSwitch(coordinator, uid),
            AwtrixNightModeSwitch(coordinator, uid, night_mode),
            *(
                AwtrixAppSwitch(coordinator, uid, apps, app_id)
                for app_id in apps.apps
            ),
        ]
    )


class AwtrixAppSwitch(AwtrixEntity, SwitchEntity):
    """Include a Home Assistant app in the display rotation."""

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_icon = "mdi:apps"

    def __init__(self, coordinator, uid, apps, app_id):
        super().__init__(coordinator, uid)
        self._apps = apps
        self._attr_unique_id = app_id
        self._attr_name = apps.apps[app_id]["name"]

    @property
    def is_on(self) -> bool:
        """Return the desired visibility of the app."""
        return self.unique_id in self._apps.active

    async def async_turn_on(self, **kwargs) -> None:
        await self._apps.async_set_visible(self.unique_id, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._apps.async_set_visible(self.unique_id, False)


class AwtrixRotationSwitch(AwtrixEntity, SwitchEntity):
    """Whether the apps rotate by themselves (autoTransition)."""

    _attr_translation_key = "app_rotation"
    _attr_icon = "mdi:swap-horizontal-circle"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_rotation"

    @property
    def is_on(self) -> bool:
        """autoTransition setting."""
        return bool(self.coordinator.settings.get("autoTransition"))

    async def async_turn_on(self, **kwargs) -> None:
        """Let the apps rotate."""
        try:
            await self.coordinator.apply_settings({"autoTransition": True})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err

    async def async_turn_off(self, **kwargs) -> None:
        """Stop the rotation on the current app."""
        try:
            await self.coordinator.apply_settings({"autoTransition": False})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err


class AwtrixNightModeSwitch(AwtrixEntity, SwitchEntity):
    """One switch for the whole night setup."""

    _attr_translation_key = "night_mode"
    _attr_icon = "mdi:weather-night"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str, night_mode: NightMode) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_night_mode"
        self._night_mode = night_mode

    @property
    def is_on(self) -> bool:
        """Indicate whether the profile has a saved restore point."""
        return self._night_mode.snapshot is not None

    async def async_turn_on(self, **kwargs) -> None:
        """Apply the configured profile."""
        try:
            await self._night_mode.async_enable()
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        finally:
            self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        """Restore the settings saved at activation."""
        try:
            await self._night_mode.async_disable()
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        finally:
            self.async_write_ha_state()



