"""The AWTRIX NG integration: local HTTP control for the clock."""

from __future__ import annotations

import json
import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AwtrixApiClient, AwtrixApiError
from .const import DOMAIN
from .coordinator import AwtrixCoordinator
from .notifications import CONF_QUIET_HOURS, Notifications
from .pushed_apps import PushedApps

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.LIGHT,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.CAMERA,
    Platform.BINARY_SENSOR,
]

_NOTIFY_SCHEMA = vol.Schema(
    {
        vol.Optional("text"): str,
        vol.Optional("icon"): str,
        vol.Optional("textColor"): str,
        vol.Optional("durationMs"): vol.Coerce(int),
        vol.Optional("payload"): vol.Any(dict, str),
        vol.Optional("priority", default=False): bool,
        vol.Optional("device_id"): str,
    }
)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register actions independently of individual device entries."""
    hass.data.setdefault(DOMAIN, {})
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one clock from its IP address."""
    client = AwtrixApiClient(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        entry.data.get(CONF_USERNAME, ""),
        entry.data.get(CONF_PASSWORD, ""),
    )
    coordinator = AwtrixCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()
    pushed_apps = PushedApps(hass, entry, coordinator)
    await pushed_apps.async_load()

    hosts = hass.data.setdefault(DOMAIN, {}).setdefault("_hosts", {})
    hosts[entry.data.get("uid", entry.entry_id)] = entry.data[CONF_HOST]

    hass.data[DOMAIN][entry.entry_id] = {
        "client": client,
        "coordinator": coordinator,
        "pushed_apps": pushed_apps,
        "notifications": Notifications(
            coordinator, entry.options.get(CONF_QUIET_HOURS, {})
        ),
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    pushed_apps.start()
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Load changes to the saved apps."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload one clock."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        store = hass.data[DOMAIN].pop(entry.entry_id)
        await store["pushed_apps"].async_stop()
    return unload_ok


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict:
    """Return the full state of the clock for a diagnostics download."""
    store = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if not isinstance(store, dict) or "coordinator" not in store:
        return {"error": "integration not loaded"}
    coordinator: AwtrixCoordinator = store["coordinator"]
    return {
        "entry": {"host": entry.data.get(CONF_HOST)},
        "device": coordinator.device,
        "settings": coordinator.settings,
        "display": coordinator.display,
        "apps": coordinator.apps,
        "capabilities": coordinator.capabilities,
    }


def _register_services(hass: HomeAssistant) -> None:
    """Register the awtrix_ng.notify service (all configured clocks)."""

    async def handle_notify(call: ServiceCall) -> None:
        """Send a notification to every configured AWTRIX NG clock."""
        raw = call.data.get("payload")
        if raw is None:
            payload = {}
        elif isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError as err:
                raise ServiceValidationError(
                    "Payload is not valid JSON"
                ) from err
            if not isinstance(raw, dict):
                raise ServiceValidationError("Payload must be a JSON object")
            payload = dict(raw)
        else:
            payload = dict(raw)
        # single fields win over the payload
        for key in ("text", "icon", "textColor", "durationMs"):
            value = call.data.get(key)
            if value is not None:
                payload[key] = value
        if not payload:
            raise ServiceValidationError(
                "Provide text, an icon, or a payload"
            )
        entries = set(hass.data[DOMAIN]) - {"_hosts"}
        if device_id := call.data.get("device_id"):
            device = dr.async_get(hass).async_get(device_id)
            entries.intersection_update(device.config_entries if device else ())
            if not entries:
                raise ServiceValidationError("The selected AWTRIX clock is not loaded")
        record = None
        failures = []
        for entry_id in sorted(entries):
            store = hass.data[DOMAIN].get(entry_id)
            if store is None:
                continue
            try:
                delivered = await store["notifications"].async_send(
                    payload, priority=call.data["priority"]
                )
            except AwtrixApiError as err:
                failures.append(str(err))
            else:
                if delivered is None:
                    continue
                record = delivered
        if record is not None:
            hass.bus.async_fire(f"{DOMAIN}_notification", record)
        if failures:
            raise HomeAssistantError(f"AWTRIX NG notification failed: {'; '.join(failures)}")

    hass.services.async_register(DOMAIN, "notify", handle_notify, _NOTIFY_SCHEMA)

    async def handle_app(call: ServiceCall) -> None:
        entity = er.async_get(hass).async_get(call.data["app"])
        if entity is not None and entity.platform == DOMAIN:
            store = hass.data[DOMAIN].get(entity.config_entry_id)
            if store and entity.unique_id in store["pushed_apps"].apps:
                apps = store["pushed_apps"]
                if call.service == "spotlight_app":
                    payload = apps.payload(entity.unique_id)
                    payload["durationMs"] = call.data["durationMs"]
                    try:
                        await store["notifications"].async_send(
                            payload, priority=call.data["priority"], remember=False
                        )
                    except AwtrixApiError as err:
                        raise HomeAssistantError(f"AWTRIX NG: {err}") from err
                else:
                    await apps.async_set_visible(
                        entity.unique_id, call.service == "show_app"
                    )
                return
        raise ServiceValidationError("Select a configured AWTRIX app")

    schema = vol.Schema({vol.Required("app"): str})
    for service in ("show_app", "hide_app"):
        hass.services.async_register(DOMAIN, service, handle_app, schema)
    hass.services.async_register(
        DOMAIN,
        "spotlight_app",
        handle_app,
        schema.extend(
            {
                vol.Optional("durationMs", default=10000): vol.All(
                    vol.Coerce(int), vol.Range(min=100, max=120000)
                ),
                vol.Optional("priority", default=False): bool,
            }
        ),
    )
