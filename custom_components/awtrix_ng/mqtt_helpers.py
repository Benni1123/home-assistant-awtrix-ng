"""Use Home Assistant's optional MQTT integration for the clock."""

from homeassistant.exceptions import PlatformNotReady
from homeassistant.helpers.importlib import async_import_module

from .api import AwtrixApiError
from .const import CONF_MQTT_BUTTONS


async def async_mqtt_connection(hass, entry, coordinator):
    """Return HA's MQTT integration and the clock's configured prefix."""
    if not hass.config_entries.async_has_entries("mqtt", include_disabled=False):
        return None
    mqtt = await async_import_module(hass, "homeassistant.components.mqtt")
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise PlatformNotReady("Home Assistant MQTT is unavailable")
    prefix = entry.options.get(CONF_MQTT_BUTTONS, {}).get("prefix")
    if not prefix:
        uid = entry.data["uid"]
        try:
            prefix = await coordinator.client.get_mqtt_prefix(entry.data.get("device_uid", uid))
        except AwtrixApiError as err:
            raise PlatformNotReady("Could not read the AWTRIX MQTT prefix") from err
    return mqtt, prefix
