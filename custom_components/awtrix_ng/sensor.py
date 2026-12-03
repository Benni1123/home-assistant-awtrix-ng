"""Sensor entities from GET /api/v1/device."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricPotential,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import AwtrixCoordinator
from .entity import AwtrixEntity

_LOGGER = logging.getLogger(__name__)

# (device key, translation key, unit, device_class, state_class)
_SENSOR_DEFS = [
    ("temperature", "temperature", UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT),
    ("humidity", "humidity", PERCENTAGE, SensorDeviceClass.HUMIDITY, SensorStateClass.MEASUREMENT),
    ("pressureHpa", "air_pressure", "hPa", SensorDeviceClass.PRESSURE, SensorStateClass.MEASUREMENT),
    ("batteryPercent", "battery", PERCENTAGE, SensorDeviceClass.BATTERY, SensorStateClass.MEASUREMENT),
    ("batteryVoltage", "battery_voltage", UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT),
    ("lightLevel", "light_level", PERCENTAGE, None, SensorStateClass.MEASUREMENT),
    ("ldrRaw", "light_sensor_raw", None, None, SensorStateClass.MEASUREMENT),
    ("wifiRssi", "wifi_signal", SIGNAL_STRENGTH_DECIBELS_MILLIWATT, SensorDeviceClass.SIGNAL_STRENGTH, SensorStateClass.MEASUREMENT),
    ("uptimeSeconds", "uptime", UnitOfTime.SECONDS, SensorDeviceClass.DURATION, SensorStateClass.MEASUREMENT),
    ("freeHeapBytes", "free_ram", UnitOfInformation.BYTES, None, SensorStateClass.MEASUREMENT),
    ("minFreeHeapBytes", "minimum_free_ram", UnitOfInformation.BYTES, None, SensorStateClass.MEASUREMENT),
    ("largestFreeBlockBytes", "largest_free_ram_block", UnitOfInformation.BYTES, None, SensorStateClass.MEASUREMENT),
    ("messageCount", "mqtt_command_count", None, None, SensorStateClass.TOTAL_INCREASING),
    ("resetReason", "reset_reason", None, None, None),
    ("macAddress", "mac_address", None, None, None),
    ("fps", "frame_rate", None, None, SensorStateClass.MEASUREMENT),
    ("currentApp", "current_app", None, None, None),
    ("version", "version", None, None, None),
    ("ipAddress", "ip_address", None, None, None),
    ("hostname", "hostname", None, None, None),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create all sensors that this clock actually reports."""
    coordinator: AwtrixCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    uid = entry.data.get("uid", entry.entry_id)
    device = coordinator.device

    entities = []
    for key, translation_key, unit, device_class, state_class in _SENSOR_DEFS:
        if key in device:
            entities.append(
                AwtrixDeviceSensor(
                    coordinator, uid, key, translation_key, unit, device_class, state_class
                )
            )
    entities.append(AwtrixLastNotificationSensor(coordinator, uid))
    async_add_entities(entities)


class AwtrixDeviceSensor(AwtrixEntity, SensorEntity):
    """One value from the device state."""

    def __init__(
        self,
        coordinator: AwtrixCoordinator,
        uid: str,
        key: str,
        translation_key: str,
        unit: str | None,
        device_class: SensorDeviceClass | None,
        state_class: SensorStateClass | None,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._key = key
        self._attr_unique_id = f"{uid}_{key}"
        self._attr_translation_key = translation_key
        self._attr_native_unit_of_measurement = unit
        if device_class is not None:
            self._attr_device_class = device_class
        if state_class is not None:
            self._attr_state_class = state_class

    @property
    def native_value(self):
        """The current value, when the clock reports it."""
        return self.coordinator.device.get(self._key)


class AwtrixLastNotificationSensor(AwtrixEntity, SensorEntity):
    """Text of the last notification sent through awtrix_ng.notify."""

    _attr_translation_key = "last_notification"
    _attr_icon = "mdi:bell-badge"

    def __init__(self, coordinator: AwtrixCoordinator, uid: str) -> None:
        """Initialize."""
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_last_notification"

    @property
    def native_value(self) -> str | None:
        """The text of the last notification, if any was sent."""
        record = self.coordinator.data.get("last_notification")
        if not record:
            return None
        return record.get("text") or None

    @property
    def extra_state_attributes(self) -> dict:
        """Icon, name, time and the whole payload of the notification."""
        record = self.coordinator.data.get("last_notification")
        if not record:
            return {}
        return {
            "icon": record.get("icon"),
            "name": record.get("name"),
            "gesendet_um": record.get("gesendet_um"),
            "sent_at": record.get("sent_at"),
            "payload": record.get("payload"),
        }
