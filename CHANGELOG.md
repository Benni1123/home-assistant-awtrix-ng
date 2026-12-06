# Changelog

## 1.0.2

### Added

- **TC002 controls:** MQTT knob presses and rotation events, USB power and low-battery sensors, and switches for calendar animation, seconds on the large clock, and app enlargement.
- **Internet radio:** Choose and play stations from a media player entity. Add, edit, or remove stations in the integration options. The station list is stored on the clock.
- **Audio mixer:** Adjust radio, app, and alert volume separately from the master volume.
- **Home Assistant Assist:** See the clock's Assist status and start listening from Home Assistant over MQTT. Set up the Home Assistant voice pipeline in the clock's web interface first.
- **Knob blueprint:** Dim a light or adjust a media player's volume with the TC002 knob.

### Fixed

- Hide unsupported controls such as automatic brightness on TC002. When replacing a clock, unsupported entities are disabled and their IDs are retained for compatible hardware.
- On the TC002 large clock face, Night mode can hide the date and weekday in black, keep their original colors, or use a custom color. It restores the daytime colors when turned off.

### Deutsch

- **TC002:** Drehknopf drücken und drehen (MQTT), USB-Strom und Akkuwarnung abfragen sowie Kalenderanimation, Sekunden bei großer Uhr und App-Vergrößerung schalten.
- **Internetradio und Mixer:** Sender im Mediaplayer auswählen und abspielen, in den Integrationsoptionen verwalten und Radio-, App- sowie Meldungslautstärke separat einstellen. Die Senderliste liegt auf der Uhr.
- **Home Assistant Assist:** Den Status sehen und das Zuhören über MQTT starten. Die Assist-Pipeline wird vorher im Webinterface der Uhr eingerichtet.
- **Blueprint:** Mit dem Drehknopf eine Lampe dimmen oder die Lautstärke eines Mediaplayers ändern.
- **Korrekturen:** Nicht unterstützte Funktionen wie die automatische Helligkeit werden ausgeblendet. Beim Gerätetausch bleiben die Entitäts-IDs erhalten. Der Nachtmodus kann Datum und Wochentag bei „Große Uhr“ ausblenden, unverändert lassen oder einfärben und stellt beim Ausschalten die Tagesfarben wieder her.

## Earlier versions

See the [GitHub releases](https://github.com/Benni1123/home-assistant-awtrix-ng/releases) for earlier release notes.
