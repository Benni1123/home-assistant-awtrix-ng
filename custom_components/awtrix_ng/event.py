"""MQTT events for turning the TC002 knob."""

import json

from homeassistant.components.event import EventEntity
from homeassistant.core import callback

from .const import CONF_MQTT_BUTTONS, DOMAIN
from .entity import AwtrixEntity, sync_entity_support
from .mqtt_helpers import async_mqtt_connection


async def async_setup_entry(hass, entry, async_add_entities):
    """Expose knob turns when physical MQTT controls are enabled."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    uid = entry.data["uid"]
    supported = sync_entity_support(
        hass, "event", f"{uid}_knob_turn",
        coordinator.is_tc002 and entry.options.get(CONF_MQTT_BUTTONS, {}).get("enabled", False),
    )
    if supported and (connection := await async_mqtt_connection(hass, entry, coordinator)):
        mqtt, prefix = connection
        async_add_entities([AwtrixKnobTurn(coordinator, uid, prefix, mqtt.async_subscribe)])


class AwtrixKnobTurn(AwtrixEntity, EventEntity):
    """Report each turn with direction and the number of detents."""

    _attr_translation_key = "knob_turn"
    _attr_event_types = ["clockwise", "counterclockwise"]

    def __init__(self, coordinator, uid, prefix, subscribe):
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_knob_turn"
        self._prefix = prefix
        self._subscribe = subscribe
        self._online = False

    @property
    def available(self) -> bool:
        return self._online

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            await self._subscribe(self.hass, f"{self._prefix}/event/knob", self._receive)
        )
        self.async_on_remove(
            await self._subscribe(
                self.hass, f"{self._prefix}/availability", self._receive_availability
            )
        )

    @callback
    def _receive_availability(self, message):
        self._online = message.payload == "online"
        self.async_write_ha_state()

    @callback
    def _receive(self, message):
        if message.retain:
            return
        try:
            payload = json.loads(message.payload)
        except (ValueError, TypeError):
            return
        turn = payload.get("turn") if isinstance(payload, dict) else None
        if type(turn) is int and turn:
            direction = "clockwise" if turn > 0 else "counterclockwise"
            self._trigger_event(direction, {"steps": abs(turn), "turn": turn})
            self.async_write_ha_state()
