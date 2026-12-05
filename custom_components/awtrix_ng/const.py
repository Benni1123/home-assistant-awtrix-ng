"""Constants for the AWTRIX NG integration."""

DOMAIN = "awtrix_ng"
CONF_MQTT_BUTTONS = "mqtt_buttons"
MANUFACTURER = "Blueforcer"

CONF_HOST = "host"

UPDATE_INTERVAL_SECONDS = 10

DEFAULT_NIGHT_COLOR = "#FF2800"

APP_TIME = "Time"

# timeMode -> readable name (Settings reference)
CLOCK_STYLES: list[tuple[int, str]] = [
    (0, "Time only"),
    (1, "Calendar box"),
    (2, "Calendar box, top bar"),
    (3, "Rounded calendar box"),
    (4, "Rounded calendar box, top bar"),
    (5, "Large clock"),
    (6, "Binary clock"),
]

CLOCK_FACES = {
    "sheet": "Calendar sheet",
    "ring": "Ring calendar",
    "flap": "Split-flap",
    "month": "Month sheet",
    "big": "Big clock",
}


def clock_styles(settings, capabilities=None):
    """Return the setting key and firmware values for the available clock styles."""
    if "clockFace" in settings:
        faces = (capabilities or {}).get("clockFaces") or CLOCK_FACES
        return "clockFace", {
            face: CLOCK_FACES.get(face, face) for face in faces
        }
    return "timeMode", dict(CLOCK_STYLES)
