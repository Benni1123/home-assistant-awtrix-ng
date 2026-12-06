"""Button entities: app navigation, reboot, dismiss notification."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import AwtrixApiError
from .const import APP_TIME, DOMAIN
from .coordinator import AwtrixCoordinator
from .entity import AwtrixEntity, sync_entity_support
from .mqtt_helpers import async_mqtt_connection

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the button entities."""
    store = hass.data[DOMAIN][entry.entry_id]
    coordinator: AwtrixCoordinator = store["coordinator"]
    uid = entry.data.get("uid", entry.entry_id)
    supported = sync_entity_support(
        hass, "button", f"{uid}_assist",
        coordinator.supports_voice
        and hass.config_entries.async_has_entries("mqtt", include_disabled=False),
    )
    assist = []
    if supported and (connection := await async_mqtt_connection(hass, entry, coordinator)):
        mqtt, prefix = connection
        assist.append(AwtrixAssistButton(coordinator, uid, prefix, mqtt.async_publish))
    async_add_entities(
        [
            AwtrixSimpleButton(
                coordinator,
                uid,
                "next_app",
                "mdi:skip-next",
                coordinator.client.next_app,
            ),
            AwtrixSimpleButton(
                coordinator,
                uid,
                "previous_app",
                "mdi:skip-previous",
                coordinator.client.previous_app,
            ),
            AwtrixSimpleButton(
                coordinator,
                uid,
                "show_time",
                "mdi:clock-outline",
                lambda: coordinator.client.set_active_app(APP_TIME),
            ),
            AwtrixSimpleButton(
                coordinator,
                uid,
                "dismiss_notification",
                "mdi:bell-off",
                coordinator.client.dismiss_notification,
            ),
            AwtrixSimpleButton(
                coordinator,
                uid,
                "replay_notification",
                "mdi:replay",
                store["notifications"].async_replay,
            ),
            AwtrixSimpleButton(
                coordinator,
                uid,
                "reboot",
                "mdi:restart",
                coordinator.client.reboot,
            ),
            *assist,
        ]
    )


class AwtrixAssistButton(AwtrixEntity, ButtonEntity):
    """Ask the AWTRIX microphone to start a Home Assistant Assist session."""

    _attr_translation_key = "assist"
    _attr_icon = "mdi:microphone"

    def __init__(self, coordinator, uid, prefix, publish):
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_assist"
        self._topic = f"{prefix}/cmd/voice/start"
        self._publish = publish

    async def async_press(self) -> None:
        voice = self.coordinator.voice
        mqtt = self.coordinator.device.get("mqtt", {})
        if (
            voice.get("assistant") != "ha"
            or voice.get("state") != "ready"
            or mqtt.get("state") != "connected"
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="assist_not_ready",
            )
        await self._publish(self.hass, self._topic, "", qos=0, retain=False)


class AwtrixSimpleButton(AwtrixEntity, ButtonEntity):
    """A button that runs one API call."""

    def __init__(
        self,
        coordinator: AwtrixCoordinator,
        uid: str,
        key: str,
        icon: str,
        action,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_{key}"
        self._attr_translation_key = key
        self._attr_icon = icon
        self._action = action

    async def async_press(self) -> None:
        """Run the API call."""
        try:
            await self._action()
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
