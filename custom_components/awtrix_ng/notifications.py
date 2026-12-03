"""Handle notification delivery and quiet hours for a clock."""

from datetime import time

from homeassistant.util import dt as dt_util

CONF_QUIET_HOURS = "quiet_hours"


def quiet_payload(payload, quiet, priority, now):
    """Return the payload allowed by the local time window, or None."""
    mode = quiet.get("mode")
    if priority or mode not in ("silent", "hide"):
        return payload
    start = time.fromisoformat(quiet["start"])
    end = time.fromisoformat(quiet["end"])
    inside = start <= now < end if start <= end else now >= start or now < end
    if not inside:
        return payload
    if mode == "hide":
        return None
    return {key: value for key, value in payload.items() if key != "sound"}


class Notifications:
    """Apply preferences and remember deliveries for the replay button."""

    def __init__(self, coordinator, quiet):
        self.coordinator = coordinator
        self.quiet = quiet

    async def async_send(self, payload, *, priority=False, remember=True):
        """Send an allowed notification and return its record."""
        outgoing = quiet_payload(payload, self.quiet, priority, dt_util.now().time())
        if not outgoing:
            return None
        await self.coordinator.client.send_notification(outgoing)
        sent_at = dt_util.utcnow().isoformat()
        record = {
            "text": str(outgoing.get("text", "")),
            "icon": outgoing.get("icon"),
            "name": outgoing.get("name"),
            "sent_at": sent_at,
            "gesendet_um": sent_at,
            "payload": outgoing,
        }
        if remember:
            self.coordinator.store_last_notification(record)
        return record

    async def async_replay(self):
        """Send the latest notification again, respecting quiet hours."""
        record = self.coordinator.data.get("last_notification")
        if record:
            await self.async_send(record["payload"])
