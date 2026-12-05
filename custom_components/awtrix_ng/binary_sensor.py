"""Physical button states from the optional AWTRIX MQTT connection."""

import logging

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import callback
from homeassistant.exceptions import PlatformNotReady
from homeassistant.helpers.importlib import async_import_module

from .api import AwtrixApiError
from .const import CONF_MQTT_BUTTONS, DOMAIN
from .entity import AwtrixEntity

_LOGGER = logging.getLogger(__name__)
_BUTTONS = ("left", "select", "right")


async def async_setup_entry(hass, entry, async_add_entities):
    """Expose the three buttons when MQTT support is enabled for this clock."""
    settings = entry.options.get(CONF_MQTT_BUTTONS, {})
    if not settings.get("enabled"):
        return
    if not hass.config_entries.async_has_entries("mqtt", include_disabled=False):
        _LOGGER.warning("MQTT is not configured; AWTRIX physical buttons were not loaded")
        return
    mqtt = await async_import_module(hass, "homeassistant.components.mqtt")
    if not await mqtt.async_wait_for_mqtt_client(hass):
        _LOGGER.warning("MQTT is unavailable; AWTRIX physical buttons were not loaded")
        return
    uid = entry.data["uid"]
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    prefix = settings.get("prefix")
    if not prefix:
        try:
            prefix = await coordinator.client.get_mqtt_prefix(entry.data.get("device_uid", uid))
        except AwtrixApiError as err:
            raise PlatformNotReady("Could not read the AWTRIX MQTT prefix") from err
    async_add_entities(
        [
            AwtrixPhysicalButton(coordinator, uid, prefix, button, mqtt.async_subscribe)
            for button in _BUTTONS
        ]
    )


class AwtrixPhysicalButton(AwtrixEntity, BinarySensorEntity):
    """Provide on/off device triggers for a physical button."""

    _attr_icon = "mdi:gesture-tap-button"
    _attr_is_on = False

    def __init__(self, coordinator, uid, prefix, button, subscribe):
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_physical_button_{button}"
        self._attr_translation_key = f"physical_button_{button}"
        self._prefix = prefix
        self._button = button
        self._subscribe = subscribe
        self._online = False

    @property
    def available(self) -> bool:
        """Track the MQTT availability of the clock."""
        return self._online

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            await self._subscribe(
                self.hass, f"{self._prefix}/state/buttons/{self._button}", self._receive
            )
        )
        self.async_on_remove(
            await self._subscribe(
                self.hass, f"{self._prefix}/availability", self._receive_availability
            )
        )

    @callback
    def _receive(self, message):
        if not message.retain and message.payload in ("0", "1"):
            self._attr_is_on = message.payload == "1"
            self.async_write_ha_state()

    @callback
    def _receive_availability(self, message):
        self._online = message.payload == "online"
        if not self._online:
            self._attr_is_on = False
        self.async_write_ha_state()
