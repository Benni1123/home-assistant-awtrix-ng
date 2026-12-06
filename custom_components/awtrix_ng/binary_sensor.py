"""Physical button states from the optional AWTRIX MQTT connection."""

import logging

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import callback

from .const import CONF_MQTT_BUTTONS, DOMAIN
from .entity import AwtrixEntity, sync_entity_support
from .mqtt_helpers import async_mqtt_connection

_LOGGER = logging.getLogger(__name__)
_BUTTONS = ("left", "select", "right")


async def async_setup_entry(hass, entry, async_add_entities):
    """Expose the physical buttons when MQTT support is enabled."""
    settings = entry.options.get(CONF_MQTT_BUTTONS, {})
    uid = entry.data["uid"]
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    connection = None
    if settings.get("enabled"):
        connection = await async_mqtt_connection(hass, entry, coordinator)
        if connection is None:
            _LOGGER.warning("MQTT is not configured; AWTRIX physical buttons were not loaded")
    entities = [
        AwtrixStatusBinarySensor(coordinator, uid, key, field, device_class)
        for key, field, device_class in (
            ("usb_power", "usbPower", BinarySensorDeviceClass.PLUG),
            ("low_battery", "lowBattery", BinarySensorDeviceClass.BATTERY),
        )
        if sync_entity_support(
            hass, "binary_sensor", f"{uid}_{key}",
            isinstance(coordinator.device.get(field), bool),
        )
    ]
    has_knob = sync_entity_support(
        hass, "binary_sensor", f"{uid}_physical_button_knob",
        coordinator.is_tc002 and connection is not None,
    )
    if connection is not None:
        mqtt, prefix = connection
        buttons = (*_BUTTONS, "knob") if has_knob else _BUTTONS
        entities.extend(
            AwtrixPhysicalButton(coordinator, uid, prefix, button, mqtt.async_subscribe)
            for button in buttons
        )
    async_add_entities(entities)


class AwtrixStatusBinarySensor(AwtrixEntity, BinarySensorEntity):
    """Report a boolean status from the clock."""

    def __init__(self, coordinator, uid, key, field, device_class):
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_{key}"
        self._attr_translation_key = key
        self._attr_device_class = device_class
        self._field = field

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.device.get(self._field)
        return value if isinstance(value, bool) else None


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
