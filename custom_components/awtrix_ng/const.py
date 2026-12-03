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

CLOCK_STYLE_NAMES = [name for _, name in CLOCK_STYLES]
