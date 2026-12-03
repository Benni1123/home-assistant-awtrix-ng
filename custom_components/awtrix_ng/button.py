"""Button entities: app navigation, reboot, dismiss notification."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import AwtrixApiError
from .const import APP_TIME, DOMAIN
from .coordinator import AwtrixCoordinator
from .entity import AwtrixEntity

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
        ]
    )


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
