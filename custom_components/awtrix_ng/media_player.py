"""Internet radio over the AWTRIX HTTP API."""

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .api import AwtrixApiError
from .const import DOMAIN
from .entity import AwtrixEntity, sync_entity_support


async def async_setup_entry(hass, entry, async_add_entities):
    """Add the radio only where the firmware advertises it."""
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    uid = entry.data["uid"]
    if sync_entity_support(hass, "media_player", f"{uid}_radio", coordinator.supports_radio):
        async_add_entities([AwtrixRadio(coordinator, uid)])


class AwtrixRadio(AwtrixEntity, MediaPlayerEntity):
    """Select and play stations saved on the clock."""

    _attr_translation_key = "radio"
    _attr_media_content_type = MediaType.MUSIC
    _attr_supported_features = (
        MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.VOLUME_SET
    )

    def __init__(self, coordinator, uid):
        super().__init__(coordinator, uid)
        self._attr_unique_id = f"{uid}_radio"
        self._last_source = None

    @property
    def available(self) -> bool:
        return super().available and "radio" in self.coordinator.audio

    @property
    def state(self) -> MediaPlayerState:
        return MediaPlayerState.PLAYING if self._radio.get("playing") else MediaPlayerState.IDLE

    @property
    def _radio(self) -> dict:
        return self.coordinator.audio.get("radio", {})

    @property
    def source_list(self) -> list[str]:
        return [station["name"] for station in self.coordinator.audio.get("stations", [])]

    @property
    def source(self) -> str | None:
        return self._radio.get("station") or self._last_source

    @property
    def media_title(self) -> str | None:
        if self.state == MediaPlayerState.PLAYING:
            return self._radio.get("title") or self.source
        return None

    @property
    def volume_level(self) -> float | None:
        volume = self.coordinator.settings.get("radioVolume")
        return volume / 100 if volume is not None else None

    async def async_set_volume_level(self, volume: float) -> None:
        try:
            await self.coordinator.apply_settings({"radioVolume": round(volume * 100)})
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err

    async def async_select_source(self, source: str) -> None:
        if source not in self.source_list:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="radio_station_missing",
            )
        try:
            await self.coordinator.client.play_radio(source)
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self._last_source = source
        await self.coordinator.async_request_refresh()

    async def async_media_play(self) -> None:
        stations = self.source_list
        if not stations:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="radio_station_missing",
            )
        await self.async_select_source(self.source if self.source in stations else stations[0])

    async def async_media_stop(self) -> None:
        station = self.source
        try:
            await self.coordinator.client.stop_radio()
        except AwtrixApiError as err:
            raise HomeAssistantError(f"AWTRIX NG: {err}") from err
        self._last_source = station
        await self.coordinator.async_request_refresh()
