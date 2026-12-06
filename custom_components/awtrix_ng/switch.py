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
from .entity import AwtrixEntity, sync_entity_support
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
                AwtrixDisplaySettingSwitch(coordinator, uid, key, setting)
                for key, setting in (
                    ("calendar_animation", "calendarAnimation"),
                    ("big_clock_seconds", "timeShowSeconds"),
                    ("enlarge_apps", "enlargeApps"),
                )
                if sync_entity_support(
                    hass, "switch", f"{uid}_{key}",
                    coordinator.is_tc002 and isinstance(coordinator.settings.get(setting), bool),
                )
            ),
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


class AwtrixDisplaySettingSwitch(AwtrixEntity, SwitchEntity):
    """Toggle a boolean setting on the display."""

    def __init__(self, coordinator, uid, key, setting):
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_{key}"
        self._attr_translation_key = key
        self._setting = setting

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.settings.get(self._setting)

    async def async_turn_on(self, **kwargs) -> None:
        await self._set_value(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set_value(False)

    async def _set_value(self, value: bool) -> None:
        try:
            await self.coordinator.apply_settings({self._setting: value})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err


class AwtrixRotationSwitch(AwtrixDisplaySettingSwitch):
    """Whether the apps rotate by themselves (autoTransition)."""

    _attr_icon = "mdi:swap-horizontal-circle"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        super().__init__(coordinator, uid, "rotation", "autoTransition")
        self._attr_translation_key = "app_rotation"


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



