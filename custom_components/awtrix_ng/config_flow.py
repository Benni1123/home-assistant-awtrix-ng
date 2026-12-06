"""Config flow: add the clock by its IP address."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import voluptuous as vol
from homeassistant import data_entry_flow
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult, section
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.util import slugify
from homeassistant.exceptions import HomeAssistantError

from .api import AwtrixApiClient, AwtrixApiError
from .const import CONF_MQTT_BUTTONS, DOMAIN, clock_styles
from .night_mode import CONF_NIGHT_MODE, night_profile
from .notifications import CONF_QUIET_HOURS
from .pushed_apps import CONF_APPS

_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): selector.TextSelector(),
        vol.Optional(CONF_USERNAME): selector.TextSelector(),
        vol.Optional(CONF_PASSWORD): selector.TextSelector({"type": "password"}),
    }
)
_REPLACE_DEVICE = "replace_device"
_RECONFIGURE_SCHEMA = _SCHEMA.extend(
    {vol.Optional(_REPLACE_DEVICE, default=False): selector.BooleanSelector()}
)

_PROGRESS_FIELDS = ("progress_sensor", "progress_min", "progress_max")
_COLOR_FIELDS = (
    "color_sensor",
    "color_low_threshold",
    "color_high_threshold",
    "color_low",
    "color_mid",
    "color_high",
)
_PROGRESS_DEFAULTS = {"progress_min": 0, "progress_max": 100}
_COLOR_DEFAULTS = {
    "color_low": [255, 0, 0],
    "color_mid": [255, 192, 0],
    "color_high": [0, 255, 0],
}


def _flatten_app_input(user_input):
    """Merge collapsible form sections into the stored flat app settings."""
    flat = {}
    for key, value in user_input.items():
        flat.update(value if isinstance(value, dict) else {key: value})
    app = {
        key: value.strip() if isinstance(value, str) else value
        for key, value in flat.items()
        if value is not None and (not isinstance(value, str) or value.strip())
    }
    for sensor, fields in (("progress_sensor", _PROGRESS_FIELDS), ("color_sensor", _COLOR_FIELDS)):
        if not app.get(sensor):
            for key in fields:
                app.pop(key, None)
    if app.get("text_color") and app.get("color_sensor"):
        app.pop("text_color", None)
    if not app.get("sensor"):
        app.pop("decimals", None)
    return app


def _app_form_values(app):
    """Nest stored app settings for form sections and show useful defaults."""
    values = {key: app[key] for key in ("name", "text", "icon", "sensor", "decimals", "duration") if key in app}
    values["text_color"] = app.get("text_color")
    values["progress"] = {
        key: app.get(key, default) for key, default in _PROGRESS_DEFAULTS.items()
    }
    values["colors"] = {
        key: app.get(key, default) for key, default in _COLOR_DEFAULTS.items()
    }
    for section_name, fields in (("progress", ("progress_sensor",)), ("colors", ("color_sensor", "color_low_threshold", "color_high_threshold"))):
        for key in fields:
            if key in app:
                values[section_name][key] = app[key]
    return values


def _validate_app_rules(app):
    """Return field errors for progress ranges and color thresholds."""
    errors = {}
    if app.get("progress_sensor") and app["progress_min"] >= app["progress_max"]:
        errors["progress"] = "invalid_progress_range"
    if app.get("color_sensor"):
        low = app.get("color_low_threshold")
        high = app.get("color_high_threshold")
        if low is None or high is None:
            errors["colors"] = "thresholds_required"
        elif low > high:
            errors["colors"] = "invalid_thresholds"
    return errors


class CannotConnect(HomeAssistantError):
    """Error while connecting to the clock."""


def _normalize_uid(uid: str) -> str:
    return uid.lower().replace(":", "")


def _connection_data(user_input, previous=None):
    host = user_input[CONF_HOST].strip()
    parsed = urlsplit(f"//{host}")
    if (
        not parsed.hostname
        or parsed.username is not None
        or any(char.isspace() or char in "/\\?#@" for char in host)
        or host.endswith(":")
        or parsed.port == 0
    ):
        raise ValueError("Invalid host")
    username = user_input.get(CONF_USERNAME, "").strip()
    password = user_input.get(CONF_PASSWORD, "")
    if previous and username and username == previous.get(CONF_USERNAME) and not password:
        password = previous.get(CONF_PASSWORD, "")
    if ":" in username:
        raise ValueError("Invalid username")
    return {
        CONF_HOST: host,
        CONF_USERNAME: username,
        CONF_PASSWORD: password if username else "",
    }


async def _validate(hass: HomeAssistant, data: dict) -> dict:
    """Check that an AWTRIX NG clock answers at this host."""
    client = AwtrixApiClient(async_get_clientsession(hass), **data)
    device = await client.get_device()
    if (
        not isinstance(device, dict)
        or device.get("boardType") not in ("awtrixng", "tc002")
        or not isinstance(device.get("uid"), str)
        or not device["uid"]
    ):
        raise CannotConnect("no AWTRIX NG device")
    return device


class AwtrixConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the AWTRIX NG config flow."""

    VERSION = 1
    _discovered_host = ""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        """Open the display app manager."""
        return AwtrixOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the host and validate it."""
        return await self._connection_step("user", user_input)

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Offer a clock found via the AWTRIX-specific mDNS service."""
        address = next(
            (ip for ip in discovery_info.ip_addresses if ip.version == 4),
            discovery_info.ip_address,
        )
        host = f"[{address}]" if address.version == 6 else str(address)
        self._discovered_host = host if discovery_info.port == 80 else f"{host}:{discovery_info.port}"
        advertised_id = discovery_info.properties.get("id")
        if advertised_id:
            unique_id = _normalize_uid(advertised_id)
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()
            self._abort_if_clock_configured(unique_id)
        self.context["title_placeholders"] = {
            "name": discovery_info.properties.get("name") or host
        }
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(self, user_input=None) -> ConfigFlowResult:
        """Confirm the discovered device and optionally enter its login."""
        return await self._connection_step("discovery_confirm", user_input)

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        """Update the connection without recreating the config entry."""
        return await self._connection_step(
            "reconfigure", user_input, self._get_reconfigure_entry()
        )

    async def async_step_reauth(self, entry_data) -> ConfigFlowResult:
        """Ask for new credentials after an authentication failure."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        return await self._connection_step(
            "reauth_confirm", user_input, self._get_reauth_entry()
        )

    async def _connection_step(self, step_id, user_input, entry=None):
        errors: dict[str, str] = {}
        previous = entry.data if entry else None
        if user_input is not None:
            try:
                data = _connection_data(user_input, previous)
            except ValueError:
                errors[CONF_HOST] = "invalid_connection"
            else:
                try:
                    device = await _validate(self.hass, data)
                except AwtrixApiError as err:
                    errors["base"] = "invalid_auth" if err.status == 401 else "cannot_connect"
                except CannotConnect:
                    errors["base"] = "cannot_connect"
        if user_input is not None and not errors:
            uid = device["uid"]
            unique_id = _normalize_uid(uid)
            if entry is not None:
                if unique_id == _normalize_uid(entry.data.get("device_uid", entry.data["uid"])):
                    return self.async_update_reload_and_abort(entry, data_updates=data)
                if step_id != "reconfigure" or not user_input.get(_REPLACE_DEVICE):
                    errors["base"] = (
                        "confirm_replacement" if step_id == "reconfigure" else "different_device"
                    )
                else:
                    self._abort_if_clock_configured(unique_id, exclude_entry=entry)
                    options = dict(entry.options)
                    if CONF_MQTT_BUTTONS in options:
                        options[CONF_MQTT_BUTTONS] = {**options[CONF_MQTT_BUTTONS], "prefix": ""}
                    return self.async_update_reload_and_abort(
                        entry,
                        unique_id=unique_id,
                        data_updates={**data, "device_uid": uid},
                        options=options,
                    )
            elif self.context.get("unique_id") not in (None, unique_id):
                errors["base"] = "different_device"
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                self._abort_if_clock_configured(unique_id)
                # A replaced clock's old UID may still identify its HA entities.
                if any(
                    _normalize_uid(other.data["uid"]) == unique_id
                    for other in self._async_current_entries(include_ignore=False)
                ):
                    data = {**data, "device_uid": uid}
                    uid = uuid4().hex
                return self.async_create_entry(
                    title=f"AWTRIX NG ({device.get('hostname') or unique_id})",
                    data={**data, "uid": uid},
                )
        suggested = dict(user_input or {
            CONF_HOST: previous[CONF_HOST] if previous else self._discovered_host,
            CONF_USERNAME: previous.get(CONF_USERNAME, "") if previous else "",
        })
        suggested.pop(CONF_PASSWORD, None)
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                _RECONFIGURE_SCHEMA if step_id == "reconfigure" else _SCHEMA, suggested
            ),
            errors=errors,
        )

    def _abort_if_clock_configured(self, unique_id, *, exclude_entry=None):
        """Check the physical UID, including entries created before UID normalization."""
        for entry in self._async_current_entries(include_ignore=False):
            if entry is not exclude_entry and unique_id == _normalize_uid(
                entry.data.get("device_uid", entry.data["uid"])
            ):
                raise data_entry_flow.AbortFlow("already_configured")


class AwtrixOptionsFlow(OptionsFlowWithReload):
    """Create, edit and remove display apps in the integration UI."""

    _app_id: str | None = None
    _radio_stations: list[dict] | None = None
    _radio_station_name: str | None = None

    @property
    def _radio_coordinator(self):
        store = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        if store and store["coordinator"].supports_radio:
            return store["coordinator"]
        return None

    async def async_step_init(self, user_input=None) -> FlowResult:
        """Show the app management menu."""
        options = ["add_app", "night_mode", "quiet_hours", "mqtt_buttons"]
        if self.config_entry.options.get(CONF_APPS):
            options.extend(("edit_app", "remove_app"))
        if self._radio_coordinator is not None:
            options.append("radio_stations")
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_radio_stations(self, user_input=None) -> FlowResult:
        """Fetch the stations from the clock and show available edits."""
        coordinator = self._radio_coordinator
        if coordinator is None:
            return self.async_abort(reason="radio_unavailable")
        try:
            self._radio_stations = await coordinator.client.get_radio_stations()
        except AwtrixApiError:
            return self.async_abort(reason="radio_unavailable")
        options = []
        if len(self._radio_stations) < 32:
            options.append("add_radio_station")
        if self._radio_stations:
            options.extend(("edit_radio_station", "remove_radio_station"))
        return self.async_show_menu(step_id="radio_stations", menu_options=options)

    async def async_step_add_radio_station(self, user_input=None) -> FlowResult:
        """Enter a station name and stream URL."""
        return await self._radio_station_form("add_radio_station", user_input)

    async def async_step_edit_radio_station(self, user_input=None) -> FlowResult:
        """Pick the station to edit."""
        if user_input is None:
            return self._pick_radio_station("edit_radio_station")
        self._radio_station_name = user_input["station"]
        return await self.async_step_edit_radio_station_details()

    async def async_step_edit_radio_station_details(self, user_input=None) -> FlowResult:
        """Change the selected station without moving it in the list."""
        return await self._radio_station_form(
            "edit_radio_station_details", user_input, self._radio_station_name
        )

    async def async_step_remove_radio_station(self, user_input=None) -> FlowResult:
        """Remove the selected station from the clock."""
        if user_input is None:
            return self._pick_radio_station("remove_radio_station")
        stations = [
            station for station in self._radio_stations
            if station["name"] != user_input["station"]
        ]
        return await self._save_radio_stations(stations)

    def _pick_radio_station(self, step_id):
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    vol.Required("station"): selector.SelectSelector(
                        {"options": [station["name"] for station in self._radio_stations]}
                    ),
                }
            ),
        )

    async def _radio_station_form(self, step_id, user_input, previous_name=None):
        original = self._radio_stations
        existing = next((station for station in original if station["name"] == previous_name), {})
        errors = {}
        if user_input is not None:
            name, url = user_input["name"].strip(), user_input["url"].strip()
            if not 1 <= len(name.encode("utf-8")) <= 24:
                errors["name"] = "radio_invalid_name"
            elif name != previous_name and any(station["name"] == name for station in original):
                errors["name"] = "radio_duplicate_name"
            try:
                parsed = urlsplit(url)
                valid_url = (
                    parsed.scheme in ("http", "https") and bool(parsed.hostname)
                    and len(url.encode("utf-8")) <= 255
                    and not any(char.isspace() for char in url)
                )
                # Accessing the port also validates it, if present.
                if parsed.port == 0:
                    valid_url = False
            except ValueError:
                valid_url = False
            if not valid_url:
                errors["url"] = "radio_invalid_url"
            if not errors:
                updated = {"name": name, "url": url}
                stations = [
                    updated if station["name"] == previous_name else station for station in original
                ]
                if previous_name is None:
                    stations.append(updated)
                return await self._save_radio_stations(stations)
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required("name"): selector.TextSelector(),
                        vol.Required("url"): selector.TextSelector(),
                    }
                ),
                user_input if user_input is not None else existing,
            ),
            errors=errors,
        )

    async def _save_radio_stations(self, stations):
        coordinator = self._radio_coordinator
        if coordinator is None:
            return self.async_abort(reason="radio_unavailable")
        try:
            if not await coordinator.async_replace_radio_stations(self._radio_stations, stations):
                return self.async_abort(reason="radio_stations_changed")
        except AwtrixApiError as err:
            reason = "radio_stations_not_persisted" if err.status == 507 else "radio_save_failed"
            return self.async_abort(reason=reason)
        return self.async_create_entry(title="", data=dict(self.config_entry.options))

    async def async_step_mqtt_buttons(self, user_input=None) -> FlowResult:
        """Configure optional MQTT button events for this clock."""
        errors = {}
        if user_input is not None:
            prefix = user_input.get("prefix", "").strip()
            if any(char in prefix for char in ("+", "#", "\0")):
                errors["prefix"] = "invalid_topic_prefix"
            elif user_input["enabled"] and not any(
                not entry.disabled_by for entry in self.hass.config_entries.async_entries("mqtt")
            ):
                errors["base"] = "mqtt_required"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        **self.config_entry.options,
                        CONF_MQTT_BUTTONS: {"enabled": user_input["enabled"], "prefix": prefix},
                    },
                )
        detected_prefix = "—"
        store = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        if store is not None:
            try:
                data = self.config_entry.data
                detected_prefix = await store["client"].get_mqtt_prefix(
                    data.get("device_uid", data["uid"])
                )
            except AwtrixApiError:
                pass
        return self.async_show_form(
            step_id="mqtt_buttons",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required("enabled", default=False): selector.BooleanSelector(),
                        vol.Optional("prefix"): selector.TextSelector(),
                    }
                ),
                user_input or self.config_entry.options.get(CONF_MQTT_BUTTONS, {}),
            ),
            errors=errors,
            description_placeholders={"detected_prefix": detected_prefix},
        )

    async def async_step_night_mode(self, user_input=None) -> FlowResult:
        """Configure the settings changed by the night switch."""
        store = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        coordinator = store["coordinator"] if store is not None else None
        style_key, styles = clock_styles(
            coordinator.settings if coordinator is not None else {},
            coordinator.capabilities if coordinator is not None else {},
        )
        errors = {}
        if user_input is not None:
            if user_input["color_mode"] != "keep" and user_input.get("color") is None:
                errors["color"] = "night_color_required"
            if (
                style_key == "clockFace"
                and user_input.get("clock_date_mode") == "custom"
                and user_input.get("clock_date_color") is None
            ):
                errors["clock_date_color"] = "night_color_required"
            if not errors:
                return self.async_create_entry(
                    title="",
                    data={**self.config_entry.options, CONF_NIGHT_MODE: user_input},
                )
        style_options = ["keep", *(str(value) for value in styles)]
        suggested = dict(user_input or night_profile(self.config_entry.options))
        saved_style = str(suggested.get("clock_style", "keep"))
        suggested["clock_style"] = saved_style if saved_style in style_options else "keep"
        brightness_modes = ["keep", "automatic", "manual"]
        if coordinator is not None and not coordinator.supports_auto_brightness:
            brightness_modes.remove("automatic")
            if suggested.get("brightness_mode") == "automatic":
                suggested["brightness_mode"] = "keep"
        date_option = {}
        if style_key == "clockFace":
            date_option = {
                vol.Required("clock_date_mode", default="hide"): selector.SelectSelector(
                    {"options": ["hide", "keep", "custom"], "translation_key": "night_clock_date_mode"}
                ),
                vol.Optional("clock_date_color"): selector.ColorRGBSelector(),
            }
        keep_on_off = selector.SelectSelector(
            {"options": ["keep", "on", "off"], "translation_key": "night_toggle"}
        )
        return self.async_show_form(
            step_id="night_mode",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required("brightness_mode", default="keep"): selector.SelectSelector(
                            {
                                "options": brightness_modes,
                                "translation_key": "night_brightness",
                            }
                        ),
                        vol.Optional("brightness"): selector.NumberSelector(
                            {"min": 1, "max": 100, "step": 1, "unit_of_measurement": "%"}
                        ),
                        vol.Required("rotation", default="keep"): keep_on_off,
                        vol.Required("show_time", default=False): selector.BooleanSelector(),
                        vol.Required("clock_style", default="keep"): selector.SelectSelector(
                            {
                                "options": style_options,
                                "translation_key": "night_clock_style",
                            }
                        ),
                        **date_option,
                        vol.Required("weekday_bar", default="keep"): keep_on_off,
                        vol.Required("color_mode", default="keep"): selector.SelectSelector(
                            {
                                "options": ["keep", "global", "clock"],
                                "translation_key": "night_color_mode",
                            }
                        ),
                        vol.Optional("color"): selector.ColorRGBSelector(),
                        vol.Required("power", default="keep"): keep_on_off,
                    }
                ),
                suggested,
            ),
            errors=errors,
        )

    async def async_step_quiet_hours(self, user_input=None) -> FlowResult:
        """Set the local time window for ordinary notifications."""
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={**self.config_entry.options, CONF_QUIET_HOURS: user_input},
            )
        return self.async_show_form(
            step_id="quiet_hours",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required("mode", default="off"): selector.SelectSelector(
                            {
                                "options": ["off", "silent", "hide"],
                                "translation_key": "quiet_mode",
                            }
                        ),
                        vol.Required("start", default="22:00:00"): selector.TimeSelector(),
                        vol.Required("end", default="07:00:00"): selector.TimeSelector(),
                    }
                ),
                self.config_entry.options.get(CONF_QUIET_HOURS, {}),
            ),
        )

    async def async_step_add_app(self, user_input=None) -> FlowResult:
        """Enter the settings for a new app."""
        return self._app_form("add_app", user_input)

    async def async_step_edit_app(self, user_input=None) -> FlowResult:
        """Choose the app to edit."""
        if user_input is None:
            return self._pick_app("edit_app")
        self._app_id = user_input["app"]
        return await self.async_step_edit_details()

    async def async_step_edit_details(self, user_input=None) -> FlowResult:
        """Edit an app without changing its ID or automation targets."""
        return self._app_form("edit_details", user_input)

    async def async_step_remove_app(self, user_input=None) -> FlowResult:
        """Delete the selected app configuration."""
        if user_input is None:
            return self._pick_app("remove_app")
        apps = dict(self.config_entry.options.get(CONF_APPS, {}))
        apps.pop(user_input["app"], None)
        return self._save_apps(apps)

    @staticmethod
    def _new_app_id(name, apps):
        """Create a readable, valid, unique app ID such as ha_power_total."""
        base = f"ha_{slugify(name) or 'app'}"[:32].rstrip("_") or "ha_app"
        app_id, number = base, 2
        while app_id in apps:
            suffix = f"_{number}"
            app_id = f"{base[:32 - len(suffix)]}{suffix}"
            number += 1
        return app_id

    def _pick_app(self, step_id):
        apps = self.config_entry.options.get(CONF_APPS, {})
        options = [{"value": key, "label": app["name"]} for key, app in apps.items()]
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {vol.Required("app"): selector.SelectSelector({"options": options})}
            ),
        )

    def _app_form(self, step_id, user_input):
        apps = dict(self.config_entry.options.get(CONF_APPS, {}))
        errors = {}
        if user_input is not None:
            app = _flatten_app_input(user_input)
            values = user_input
            if not app.get("name"):
                errors["name"] = "name_required"
            elif any(
                key != self._app_id and existing["name"].casefold() == app["name"].casefold()
                for key, existing in apps.items()
            ):
                errors["name"] = "duplicate_name"
            if not any(app.get(key) for key in ("text", "icon", "sensor", "progress_sensor")):
                errors["base"] = "content_required"
            if len(app.get("icon", "")) > 64:
                errors["icon"] = "icon_too_long"
            errors.update(_validate_app_rules(app))
            if not errors:
                app_id = self._app_id or self._new_app_id(app["name"], apps)
                apps[app_id] = app
                return self._save_apps(apps)
        else:
            values = _app_form_values(apps.get(self._app_id, {}))
        sensor = selector.EntitySelector({"domain": "sensor"})
        number = selector.NumberSelector({"mode": "box", "step": "any"})
        numeric_entity = selector.EntitySelector(
            {"domain": ["sensor", "input_number", "number"]}
        )
        color = selector.ColorRGBSelector()
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required("name"): selector.TextSelector(),
                        vol.Optional("text"): selector.TextSelector(),
                        vol.Optional("icon"): selector.TextSelector(),
                        vol.Optional("sensor"): sensor,
                        vol.Optional("decimals"): selector.NumberSelector(
                            {"min": 0, "max": 4, "step": 1, "mode": "box"}
                        ),
                        vol.Optional("duration"): selector.NumberSelector(
                            {
                                "min": 1,
                                "max": 300,
                                "step": "any",
                                "unit_of_measurement": "s",
                                "mode": "box",
                            }
                        ),
                        vol.Optional("text_color"): selector.ColorRGBSelector(),
                        vol.Required("progress"): section(
                            vol.Schema(
                                {
                                    vol.Optional("progress_sensor"): numeric_entity,
                                    vol.Optional("progress_min"): number,
                                    vol.Optional("progress_max"): number,
                                }
                            ),
                            {"collapsed": True},
                        ),
                        vol.Required("colors"): section(
                            vol.Schema(
                                {
                                    vol.Optional("color_sensor"): numeric_entity,
                                    vol.Optional("color_low_threshold"): number,
                                    vol.Optional("color_high_threshold"): number,
                                    vol.Optional("color_low"): color,
                                    vol.Optional("color_mid"): color,
                                    vol.Optional("color_high"): color,
                                }
                            ),
                            {"collapsed": True},
                        ),
                    }
                ),
                values,
            ),
            errors=errors,
        )

    def _save_apps(self, apps):
        return self.async_create_entry(
            title="", data={**self.config_entry.options, CONF_APPS: apps}
        )
