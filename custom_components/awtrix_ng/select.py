"""Select entities: brightness mode, clock style, app, overlay, transition."""

from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import AwtrixApiError
from .const import DOMAIN, clock_styles
from .coordinator import AwtrixCoordinator
from .entity import AwtrixEntity, sync_entity_support

_LOGGER = logging.getLogger(__name__)

OPTION_AUTO = "Automatic"
OPTION_MANUAL = "Manual"
OPTION_OVERLAY_OFF = "Off"

_TRANSITIONS_FALLBACK = [
    "Random", "Slide", "Dim", "Zoom", "Rotate", "Pixelate", "Curtain",
    "Ripple", "Blink", "Reload", "Fade", "Cover", "Uncover", "Split",
    "Blinds", "Blocks", "Flash", "Diamond", "Wave", "Rain", "Melt",
    "Interlace",
]
_OVERLAYS_FALLBACK = ["drizzle", "frost", "rain", "snow", "storm", "thunder"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the select entities."""
    store = hass.data[DOMAIN][entry.entry_id]
    coordinator: AwtrixCoordinator = store["coordinator"]
    uid = entry.data.get("uid", entry.entry_id)
    entities = [
        AwtrixClockStyleSelect(coordinator, uid),
        AwtrixActiveAppSelect(coordinator, uid, store["pushed_apps"].apps),
        AwtrixOverlaySelect(coordinator, uid),
        AwtrixTransitionEffectSelect(coordinator, uid),
    ]
    if sync_entity_support(hass, "select", f"{uid}_brightness_mode", coordinator.supports_auto_brightness):
        entities.append(AwtrixBrightnessModeSelect(coordinator, uid))
    async_add_entities(entities)


class AwtrixBrightnessModeSelect(AwtrixEntity, SelectEntity):
    """Auto or manual brightness."""

    _attr_translation_key = "brightness_mode"
    _attr_options = [OPTION_AUTO, OPTION_MANUAL]

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_brightness_mode"

    @property
    def current_option(self) -> str | None:
        """Auto when auto-brightness is on."""
        auto = self.coordinator.settings.get("autoBrightness")
        return OPTION_AUTO if auto else OPTION_MANUAL

    async def async_select_option(self, option: str) -> None:
        """Switch auto-brightness on or off."""
        try:
            await self.coordinator.apply_settings(
                {"autoBrightness": option == OPTION_AUTO}
            )
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err


class AwtrixClockStyleSelect(AwtrixEntity, SelectEntity):
    """The clock layout exposed by this device."""

    _attr_translation_key = "clock_style"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_clock_style"

    @property
    def options(self) -> list[str]:
        """List the styles supported by the clock."""
        _, styles = clock_styles(self.coordinator.settings, self.coordinator.capabilities)
        return list(styles.values())

    @property
    def current_option(self) -> str | None:
        """Read the selected style from the clock."""
        settings = self.coordinator.settings
        key, styles = clock_styles(settings, self.coordinator.capabilities)
        return styles.get(settings.get(key))

    async def async_select_option(self, option: str) -> None:
        """Write the selected style to the clock."""
        key, styles = clock_styles(self.coordinator.settings, self.coordinator.capabilities)
        for value, name in styles.items():
            if name == option:
                try:
                    await self.coordinator.apply_settings({key: value})
                except AwtrixApiError as err:
                    raise HomeAssistantError(f"AWTRIX NG: {err}") from err
                return


class AwtrixActiveAppSelect(AwtrixEntity, SelectEntity):
    """Jump straight to any app in the list."""

    _attr_translation_key = "active_app"
    _attr_icon = "mdi:apps"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str, saved_apps: dict) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._saved_apps = saved_apps
        self._attr_unique_id = f"{uid}_active_app"

    @property
    def _labels(self) -> dict[str, str]:
        """Map each app ID on the clock to a unique, readable name."""
        present = [
            app["name"]
            for app in self.coordinator.apps
            if isinstance(app, dict) and app.get("name") and app.get("present", True)
        ]
        labels = {app_id: app_id for app_id in present if app_id not in self._saved_apps}
        used = set(labels.values())
        for app_id in present:
            if app_id not in self._saved_apps:
                continue
            label = self._saved_apps[app_id]["name"]
            if label in used:
                label = f"{label} ({app_id})"
            labels[app_id] = label
            used.add(label)
        return labels

    @property
    def options(self) -> list[str]:
        """Every app that currently exists on the clock, using HA names."""
        return list(self._labels.values())

    @property
    def current_option(self) -> str | None:
        """The app the clock shows right now."""
        return self._labels.get(self.coordinator.device.get("currentApp"))

    async def async_select_option(self, option: str) -> None:
        """Switch the clock to this app."""
        app_id = next((key for key, label in self._labels.items() if label == option), None)
        if app_id is None:
            raise HomeAssistantError(f"AWTRIX NG: Unknown app {option}")
        try:
            await self.coordinator.client.set_active_app(app_id)
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self.coordinator.set_device_state("currentApp", app_id)


class AwtrixOverlaySelect(AwtrixEntity, SelectEntity):
    """Weather overlay over the whole display."""

    _attr_translation_key = "overlay"
    _attr_icon = "mdi:weather-snowy-rainy"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_overlay"

    @property
    def options(self) -> list[str]:
        """Off plus the overlays this clock knows."""
        overlays = self.coordinator.capabilities.get("overlays")
        if not isinstance(overlays, list) or not overlays:
            overlays = _OVERLAYS_FALLBACK
        return [OPTION_OVERLAY_OFF] + [str(o) for o in overlays]

    @property
    def current_option(self) -> str | None:
        """The active overlay, or Off."""
        overlay = self.coordinator.display.get("overlay")
        if overlay is None:
            return OPTION_OVERLAY_OFF
        return str(overlay)

    async def async_select_option(self, option: str) -> None:
        """Set or remove the overlay."""
        name = None if option == OPTION_OVERLAY_OFF else option
        try:
            await self.coordinator.client.set_overlay(name)
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self.coordinator.set_display_state("overlay", name)


class AwtrixTransitionEffectSelect(AwtrixEntity, SelectEntity):
    """The animation between two apps."""

    _attr_translation_key = "transition_effect"
    _attr_icon = "mdi:transition"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_transition_effect"

    @property
    def options(self) -> list[str]:
        """The transition names this clock knows, in its own order."""
        transitions = self.coordinator.capabilities.get("transitions")
        if not isinstance(transitions, list) or not transitions:
            transitions = _TRANSITIONS_FALLBACK
        return [str(t) for t in transitions]

    @property
    def current_option(self) -> str | None:
        """The active transition effect."""
        current = self.coordinator.settings.get("transitionEffect")
        return str(current) if current else None

    async def async_select_option(self, option: str) -> None:
        """Set the transition effect."""
        try:
            await self.coordinator.apply_settings({"transitionEffect": option})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
