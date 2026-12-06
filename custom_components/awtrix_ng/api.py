"""HTTP client for the AWTRIX NG local API."""

from __future__ import annotations

import logging

import aiohttp

_LOGGER = logging.getLogger(__name__)


class AwtrixApiError(Exception):
    """Error while talking to the AWTRIX NG clock."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class AwtrixApiClient:
    """Small wrapper around the AWTRIX NG HTTP API (http://<ip>/api/v1/...)."""

    def __init__(
        self, session: aiohttp.ClientSession, host: str,
        username: str = "", password: str = "",
    ) -> None:
        """Store the session and the base URL."""
        self._session = session
        self._base = f"http://{host}"
        self._auth = aiohttp.BasicAuth(username, password, encoding="utf-8") if username else None

    async def _request(
        self,
        method: str,
        path: str,
        payload: dict | list | str | None = None,
    ) -> dict | list:
        """Run a request and return the JSON response."""
        url = self._base + path
        try:
            async with self._session.request(
                method,
                url,
                json=payload,
                auth=self._auth,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                body = await resp.text()
                if not 200 <= resp.status < 300:
                    raise AwtrixApiError(
                        f"{method} {path} -> {resp.status}: {body[:300]}",
                        status=resp.status,
                    )
                if not body:
                    return {}
                try:
                    return await resp.json(content_type=None)
                except (ValueError, TypeError) as err:
                    raise AwtrixApiError(
                        f"{method} {path}: invalid JSON response"
                    ) from err
        except aiohttp.ClientError as err:
            raise AwtrixApiError(f"{method} {path}: {err}") from err
        except TimeoutError as err:
            raise AwtrixApiError(f"{method} {path}: timeout") from err

    # -- reads ---------------------------------------------------------

    async def get_device(self) -> dict:
        """GET /api/v1/device - full device state."""
        return await self._request("GET", "/api/v1/device")

    async def get_settings(self) -> dict:
        """GET /api/v1/settings - all settings keys."""
        return await self._request("GET", "/api/v1/settings")

    async def get_display(self) -> dict:
        """GET /api/v1/display - power, overlay and mood light."""
        return await self._request("GET", "/api/v1/display")

    async def get_apps(self) -> list:
        """GET /api/v1/apps - the list of all apps."""
        return await self._request("GET", "/api/v1/apps")

    async def get_screen(self) -> dict:
        """Read the current framebuffer."""
        return await self._request("GET", "/api/v1/display/screen")

    async def get_mqtt_prefix(self, uid: str) -> str:
        """Read the clock's MQTT prefix, which defaults to its UID."""
        system = await self._request("GET", "/api/v1/system")
        prefix = system.get("mqttPrefix", "") if isinstance(system, dict) else None
        if not isinstance(prefix, str) or any(char in prefix for char in ("+", "#", "\0")):
            raise AwtrixApiError("The clock returned an invalid MQTT prefix")
        return prefix or uid

    async def get_time_weekday_bar(self) -> bool:
        """Read the Time app's weekday bar without affecting the Date app."""
        config = await self._request("GET", "/api/v1/apps/builtin/Time/config")
        for field in config.get("fields", []):
            if field.get("key") == "weekdayBar.show" and isinstance(field.get("value"), bool):
                return field["value"]
        raise AwtrixApiError("The clock does not report a Time weekday bar setting")

    async def set_time_weekday_bar(self, visible: bool) -> None:
        """Set the weekday bar for the Time app only."""
        await self._request(
            "PATCH", "/api/v1/apps/builtin/Time/config", {"weekdayBar": {"show": visible}}
        )

    async def get_capabilities(self) -> dict:
        """GET /api/v1/capabilities - effects, transitions, overlays ..."""
        return await self._request("GET", "/api/v1/capabilities")

    async def get_audio(self) -> dict:
        """Read playback state and the saved radio stations."""
        return await self._request("GET", "/api/v1/audio")

    async def get_radio_stations(self) -> list[dict]:
        """Read the current station list before editing it."""
        response = await self._request("GET", "/api/v1/audio/stations")
        return response["stations"]

    async def set_radio_stations(self, stations: list[dict]) -> None:
        """Replace the station list stored by the clock."""
        await self._request("PUT", "/api/v1/audio/stations", {"stations": stations})

    async def get_voice(self) -> dict:
        """Read the selected assistant and its connection state."""
        return await self._request("GET", "/api/v1/voice")

    async def play_radio(self, station: str) -> None:
        """Play a saved radio station."""
        await self._request("POST", "/api/v1/audio/play", {"station": station})

    async def stop_radio(self) -> None:
        """Stop the radio without stopping other audio."""
        await self._request("POST", "/api/v1/audio/stop", {"group": "radio"})

    # -- writes --------------------------------------------------------

    async def patch_settings(self, patch: dict) -> dict:
        """PATCH /api/v1/settings, returns all settings after the change."""
        return await self._request("PATCH", "/api/v1/settings", payload=patch)

    async def set_display_power(self, power: bool) -> dict:
        """PATCH /api/v1/display - switch the matrix on or off."""
        return await self._request(
            "PATCH", "/api/v1/display", payload={"power": power}
        )

    async def set_overlay(self, name: str | None) -> dict:
        """PATCH /api/v1/display - weather overlay, None removes it."""
        return await self._request(
            "PATCH", "/api/v1/display", payload={"overlay": name}
        )

    async def set_moodlight(self, payload: dict) -> dict:
        """PUT /api/v1/display/moodlight."""
        return await self._request(
            "PUT", "/api/v1/display/moodlight", payload=payload
        )

    async def reset_moodlight(self) -> dict:
        """DELETE /api/v1/display/moodlight - turn it off."""
        return await self._request("DELETE", "/api/v1/display/moodlight")

    async def set_indicator(self, indicator_id: int, payload: dict) -> dict:
        """PUT /api/v1/indicators/{id} - color 0 switches off."""
        return await self._request(
            "PUT", f"/api/v1/indicators/{indicator_id}", payload=payload
        )

    async def next_app(self) -> dict:
        """POST /api/v1/apps/next."""
        return await self._request("POST", "/api/v1/apps/next")

    async def put_pushed_app(self, app_id: str, payload: dict) -> None:
        """Create or update one display app."""
        await self._request("PUT", f"/api/v1/apps/pushed/{app_id}", payload)

    async def delete_pushed_app(self, app_id: str) -> None:
        """Remove one display app."""
        await self._request("DELETE", f"/api/v1/apps/{app_id}")

    async def previous_app(self) -> dict:
        """POST /api/v1/apps/previous."""
        return await self._request("POST", "/api/v1/apps/previous")

    async def set_active_app(self, name: str, fast: bool = False) -> dict:
        """PUT /api/v1/apps/active."""
        return await self._request(
            "PUT", "/api/v1/apps/active", payload={"name": name, "fast": fast}
        )

    async def dismiss_notification(self) -> dict:
        """DELETE /api/v1/notifications/active."""
        return await self._request("DELETE", "/api/v1/notifications/active")

    async def reboot(self) -> dict:
        """POST /api/v1/device/reboot."""
        return await self._request("POST", "/api/v1/device/reboot")

    async def send_notification(self, payload: dict) -> dict:
        """POST /api/v1/notifications - same payload as over MQTT."""
        return await self._request(
            "POST", "/api/v1/notifications", payload=payload
        )
