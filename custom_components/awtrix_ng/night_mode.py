"""Apply a per-clock night profile and restore the settings it replaced."""

import asyncio

from homeassistant.helpers.storage import Store

from .api import AwtrixApiError
from .const import APP_TIME, DEFAULT_NIGHT_COLOR, DOMAIN, clock_styles

CONF_NIGHT_MODE = "night_mode"
DEFAULT_NIGHT_PROFILE = {
    "brightness_mode": "manual",
    "brightness": 2,
    "rotation": "off",
    "show_time": True,
    "color_mode": "global",
    "color": list(bytes.fromhex(DEFAULT_NIGHT_COLOR[1:])),
}


def night_profile(options):
    """Read the profile, converting the previous two color fields if needed."""
    profile = dict(options.get(CONF_NIGHT_MODE, DEFAULT_NIGHT_PROFILE))
    clock_color = profile.pop("clock_color", None)
    text_color = profile.pop("text_color", None)
    if "color_mode" not in profile:
        if clock_color is not None:
            profile.update(color_mode="clock", color=clock_color)
        elif text_color is not None:
            profile.update(color_mode="global", color=text_color)
        else:
            profile["color_mode"] = "keep"
    return profile


class NightMode:
    """Keep the original settings across integration reloads and restarts."""

    def __init__(self, hass, entry, coordinator):
        self.coordinator = coordinator
        self.profile = night_profile(entry.options)
        self._legacy_uid = entry.data["uid"]
        self._device_uid = entry.data.get("device_uid", self._legacy_uid)
        self.store = Store(hass, 1, f"{DOMAIN}.night_mode.{entry.entry_id}")
        self.snapshot = None
        self.lock = asyncio.Lock()

    async def async_load(self):
        """Recover the restore point and apply edits to an active profile."""
        async with self.lock:
            snapshot = await self.store.async_load()
            if snapshot is None:
                return
            if snapshot.get("device_uid", self._legacy_uid) != self._device_uid:
                await self.store.async_remove()
                return
            self.snapshot = snapshot
            await self._sync_profile()

    def _plan(self, settings):
        profile = self.profile
        patch = {}
        mode = profile.get("brightness_mode", "keep")
        if self.coordinator.supports_auto_brightness and mode in ("manual", "automatic"):
            patch["autoBrightness"] = mode == "automatic"
        if mode == "manual" and "brightness" in profile:
            patch["brightness"] = round(profile["brightness"] * 255 / 100)
        if (rotation := profile.get("rotation", "keep")) != "keep":
            patch["autoTransition"] = rotation == "on"
        key, styles = clock_styles(settings, self.coordinator.capabilities)
        for value in styles:
            if str(value) == str(profile.get("clock_style", "keep")):
                patch[key] = value
                break
        color_mode = profile.get("color_mode")
        if "color" in profile:
            if color_mode == "global":
                patch.update(textColor=profile["color"], timeColor=None)
            elif color_mode == "clock":
                patch["timeColor"] = profile["color"]
        if key == "clockFace" and patch.get(key, settings.get(key)) == "big":
            # The TC002 has no visibility setting for the Big clock footer.
            date_mode = profile.get("clock_date_mode", "hide")
            date_color = "#000000" if date_mode == "hide" else profile.get("clock_date_color")
            if date_mode in ("hide", "custom") and date_color is not None:
                patch.update(dateColor=date_color, calendarHeaderColor=date_color)
        plan = {"settings": {key: value for key, value in patch.items() if key in settings}}
        if (weekday_bar := profile.get("weekday_bar", "keep")) != "keep":
            plan["weekday_bar"] = weekday_bar == "on"
        if profile.get("show_time"):
            plan["app"] = APP_TIME
        if (power := profile.get("power", "keep")) != "keep":
            plan["power"] = power == "on"
        return plan

    async def _sync_profile(self):
        snapshot = self.snapshot
        if (
            snapshot is not None
            and snapshot["applied"]
            and snapshot["plan"] == self._plan(self.coordinator.settings)
        ):
            return

        client = self.coordinator.client
        settings = await client.get_settings()
        plan = self._plan(settings)
        before = dict(snapshot["before"]) if snapshot is not None else {"settings": {}}
        before["settings"] = {
            # Keep the daytime values for settings already managed by night mode.
            **{key: settings[key] for key in plan["settings"]},
            **before["settings"],
        }
        if "weekday_bar" in plan and "weekday_bar" not in before:
            before["weekday_bar"] = await client.get_time_weekday_bar()
        if "app" in plan and "app" not in before:
            before["app"] = (await client.get_device()).get("currentApp")
        if "power" in plan and "power" not in before:
            before["power"] = (await client.get_display())["power"]

        # Save both the old and newly managed values before any writes. A retry
        # can then finish the edit or restore daytime settings after a partial write.
        pending = {
            "device_uid": self._device_uid,
            "plan": plan,
            "before": before,
            "applied": False,
        }
        await self.store.async_save(pending)
        self.snapshot = pending
        changes = {
            **before,
            **plan,
            "settings": {
                key: plan["settings"].get(key, value)
                for key, value in before["settings"].items()
            },
        }
        await self._apply(changes, restoring="app" not in plan)

        # Settings removed from the profile have already been restored.
        restore_point = {key: before[key] for key in plan}
        restore_point["settings"] = {
            key: before["settings"][key] for key in plan["settings"]
        }
        updated = {**pending, "before": restore_point, "applied": True}
        await self.store.async_save(updated)
        self.snapshot = updated

    async def _apply(self, values, *, restoring=False):
        coordinator = self.coordinator
        if values["settings"]:
            await coordinator.apply_settings(values["settings"])
        if "weekday_bar" in values:
            await coordinator.client.set_time_weekday_bar(values["weekday_bar"])
        if app := values.get("app"):
            try:
                await coordinator.client.set_active_app(app, fast=True)
            except AwtrixApiError as err:
                if not restoring or err.status != 404:
                    raise
            else:
                coordinator.set_device_state("currentApp", app)
        if "power" in values:
            power = values["power"]
            await coordinator.client.set_display_power(power)
            coordinator.set_device_state("matrixPower", power)

    async def async_enable(self):
        """Apply the night profile and preserve the original daytime settings."""
        async with self.lock:
            await self._sync_profile()

    async def async_disable(self):
        """Restore the saved settings and keep the restore point if a write fails."""
        async with self.lock:
            if self.snapshot is not None:
                await self._apply(self.snapshot["before"], restoring=True)
                await self.store.async_remove()
                self.snapshot = None
