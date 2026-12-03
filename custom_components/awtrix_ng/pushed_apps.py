"""Manage saved Home Assistant display apps."""

import asyncio
import logging
import math

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store

from .api import AwtrixApiError
from .const import DOMAIN

CONF_APPS = "pushed_apps"
_LOGGER = logging.getLogger(__name__)


class PushedApps:
    """Keep the desired app state in HA and synchronize it with the clock."""

    def __init__(self, hass, entry, coordinator):
        self.hass = hass
        self.coordinator = coordinator
        self.apps = entry.options.get(CONF_APPS, {})
        self.store = Store(hass, 1, f"{DOMAIN}.apps.{entry.entry_id}")
        self.active = set()
        self.pending_removal = set()
        self.sent = {}
        self.lock = asyncio.Lock()
        self.task = None
        self.unsubscribers = []

    async def async_load(self):
        """Recover desired visibility and pending deletions."""
        saved = await self.store.async_load() or {}
        self.active = set(saved.get("active", []))
        self.pending_removal = set(saved.get("pending_removal", []))
        removed = self.active - self.apps.keys()
        if removed:
            self.active.difference_update(removed)
            self.pending_removal.update(removed)
            await self._save()

    @callback
    def start(self):
        """Follow source entities and regular clock updates."""
        if not (self.apps or self.pending_removal):
            return
        self.unsubscribers.append(
            self.coordinator.async_add_listener(self._schedule_sync)
        )
        sources = {
            app[key]
            for app in self.apps.values()
            for key in ("sensor", "progress_sensor", "color_sensor")
            if app.get(key)
        }
        if sources:
            self.unsubscribers.append(
                async_track_state_change_event(self.hass, sources, self._schedule_sync)
            )
        self._schedule_sync()

    async def async_stop(self):
        """Stop background updates before unloading the entry."""
        for unsubscribe in self.unsubscribers:
            unsubscribe()
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    @callback
    def _schedule_sync(self, _event=None):
        if self.task is None or self.task.done():
            self.task = self.hass.async_create_task(self._sync())

    async def _save(self):
        await self.store.async_save(
            {
                "active": sorted(self.active),
                "pending_removal": sorted(self.pending_removal),
            }
        )

    def payload(self, app_id):
        """Render the saved app with current Home Assistant states."""
        app = self.apps[app_id]
        text = app.get("text", "")
        sensor = app.get("sensor")
        if sensor:
            state = self.hass.states.get(sensor)
            value = "–"
            if state is not None and state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                shown = state.state
                if "decimals" in app and (number := self._number(sensor)) is not None:
                    shown = f"{number:.{int(app['decimals'])}f}"
                unit = state.attributes.get("unit_of_measurement") or ""
                value = f"{shown}{unit}" if unit == "%" else f"{shown} {unit}".rstrip()
            text = f"{text} {value}".strip()
        payload = {"text": text}
        if icon := app.get("icon"):
            payload["icon"] = icon
        if duration := app.get("duration"):
            payload["durationMs"] = round(float(duration) * 1000)
        if (value := self._number(app.get("progress_sensor"))) is not None:
            start = float(app.get("progress_min", 0))
            end = float(app.get("progress_max", 100))
            if end > start:
                payload["progress"] = round(max(0, min(100, (value - start) * 100 / (end - start))))
        if (level := self._number(app.get("color_sensor"))) is not None:
            if level < app.get("color_low_threshold", 25):
                payload["textColor"] = app.get("color_low", [255, 0, 0])
            elif level >= app.get("color_high_threshold", 100):
                payload["textColor"] = app.get("color_high", [0, 255, 0])
            else:
                payload["textColor"] = app.get("color_mid", [255, 192, 0])
        elif (fixed := app.get("text_color")):
            payload["textColor"] = fixed
        return payload

    def _number(self, entity_id):
        if not entity_id or (state := self.hass.states.get(entity_id)) is None:
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        return value if math.isfinite(value) else None

    async def _apply(self, app_id):
        app_on_clock = next(
            (
                app for app in self.coordinator.apps
                if app.get("name") == app_id and app.get("present", True)
            ),
            None,
        )
        if app_on_clock and app_on_clock.get("origin") != "pushed":
            raise AwtrixApiError(f"App ID {app_id} is already in use on the clock")
        if app_id in self.active:
            payload = self.payload(app_id)
            if self.sent.get(app_id) != payload or not app_on_clock:
                await self.coordinator.client.put_pushed_app(app_id, payload)
                self.sent[app_id] = payload
        elif app_id in self.pending_removal:
            await self.coordinator.client.delete_pushed_app(app_id)
            self.sent.pop(app_id, None)
            self.pending_removal.remove(app_id)
            await self._save()

    async def _sync(self):
        async with self.lock:
            if not self.coordinator.last_update_success:
                return
            for app_id in sorted(self.pending_removal | self.active):
                try:
                    await self._apply(app_id)
                except AwtrixApiError as err:
                    _LOGGER.debug("Could not update display app %s: %s", app_id, err)

    async def async_set_visible(self, app_id, visible):
        """Persist the choice and send it immediately if possible."""
        async with self.lock:
            if visible:
                self.active.add(app_id)
                self.pending_removal.discard(app_id)
            else:
                self.active.discard(app_id)
                self.pending_removal.add(app_id)
            await self._save()
            try:
                await self._apply(app_id)
            except AwtrixApiError as err:
                raise HomeAssistantError(
                    f"AWTRIX NG: {err}. The integration will retry the app update."
                ) from err
            finally:
                self.coordinator.async_update_listeners()
