# AWTRIX NG for Home Assistant

**English** | [Deutsch](#deutsch)

An unofficial Home Assistant integration for [AWTRIX NG](https://blueforcer.github.io/awtrix-ng/) pixel clocks such as the Ulanzi TC001.

The integration talks to the clock over its local HTTP API. MQTT is optional for physical controls and the dashboard button that starts Assist.

## Screenshots

| | |
| --- | --- |
| ![Device settings](screenshots/settings.png) | ![Custom app editor](screenshots/app-edit.png) |
| Integration settings | Custom app editor |
| ![Physical buttons configuration with MQTT](screenshots/buttons.png) | ![Display preview of the clock](screenshots/display-preview.png) |
| Physical buttons via MQTT | Display preview |
| ![Clock color light](screenshots/clock-color.png) | |
| Clock color with its own intensity slider | |

## Features

**Setup**

- Automatic discovery via mDNS, or manual entry of host, port and optional web login (HTTP Basic Auth)
- Change the IP address or replace the clock via *Reconfigure* without losing entities or automations

**Display control**

- Matrix light: power and default text color. Its brightness slider changes the intensity of the text color, not the display brightness
- Clock color as a separate light. Its brightness slider only changes the intensity of the clock color. Turn it off to follow the default text color again
- Display brightness is controlled separately by the *Brightness* slider (1–100 %) and the *Brightness mode* select (manual or automatic with the clock's light sensor). The brightness sliders of all lights, including the mood light, change only the intensity of their color
- Clock style select: time only, calendar layouts, large clock or binary clock
- Night mode switch with a fully configurable profile: display power, brightness, rotation, clock style, weekday bar and colors. It is applied when you turn it on, restored when you turn it off, and can be edited while active
- Mood light, weather overlay, transition effect and the three indicator lights on the right edge of the display (top, middle, bottom)
- Volume, app rotation, an active app select that shows the names from Home Assistant, and buttons for next/previous app, show time, dismiss notification, replay last notification and restart

**Custom apps from Home Assistant**

- Define display apps in the integration's options: text, an icon, a sensor value with unit and optional decimal places, and a display time in seconds
- Fixed text color per app, or a rule-based text color driven by any numeric sensor with your own thresholds (for example power consumption)
- Optional progress bar from any numeric sensor with a custom value range
- Every app gets its own switch. Active apps are sent to the clock again automatically after it restarts
- Actions to show an app, hide an app, or briefly spotlight an app over the running rotation

**Notifications**

- `awtrix_ng.notify` with simple fields for text, icon, color and duration. Additional API fields can be passed as a payload
- Send to one selected clock or to all configured clocks
- Quiet hours per clock: mute sounds or hide notifications entirely, with a priority option to bypass them
- A sensor for the last notification, an `awtrix_ng_notification` event for automations, and a replay button

**Sensors and diagnostics**

- Temperature, humidity, air pressure, battery, light level, Wi‑Fi signal, uptime, free RAM, reset reason, current app, version and more, depending on the hardware
- A camera entity with a live preview of the display for a Picture Entity card
- A diagnostics download with the complete device state

**TC002 features**

- Knob presses and a separate rotation event (`clockwise`/`counterclockwise` with a `steps` attribute) with physical MQTT controls enabled.
- USB power and low-battery sensors, plus switches for calendar animation, seconds on the large clock face, and app enlargement.
- Internet radio with station selection, playback and volume. Use **AWTRIX NG → Configure → Radio stations** to add, edit or remove stations. The list is stored on the clock and shared with its web interface. Radio, app and alert volumes are percentages of the master volume.
- **Home Assistant Assist:** In the clock's web interface, open **System → Voice assistant**, choose **Home Assistant**, then enter your Home Assistant URL and a long-lived access token. Select a pipeline with speech-to-text and text-to-speech. Once ready, hold the knob or enable “Hey AWTRIX”. With MQTT connected, the integration's **Start Assist** button also starts listening, without enabling MQTT discovery. The spoken reply uses the alert volume.

**Optional: physical buttons via MQTT**

- When MQTT is enabled on the clock, the left, middle and right buttons become binary sensors and device triggers. The MQTT prefix is read from the clock automatically

**Blueprints** (in `blueprints/automation/awtrix_ng`)

- *Sensor display*: keep an app visible while its sensor has a value
- *Doorbell notification*: send a message to a selected clock
- *Night mode schedule*: switch night mode at fixed times
- *Knob brightness or volume*: use TC002 knob rotation to dim a light or adjust a media player's volume

## Installation

### HACS (recommended)

1. Add `https://github.com/Benni1123/home-assistant-awtrix-ng` as a custom repository in HACS (category: *Integration*)
2. Install **AWTRIX NG** and restart Home Assistant

### Manual

1. Copy `custom_components/awtrix_ng` to the `custom_components` folder of your Home Assistant configuration
2. Restart Home Assistant

### Blueprints

Copy `blueprints/automation/awtrix_ng` to the same path in your Home Assistant configuration. The blueprints then appear under *Settings → Automations & scenes → Blueprints*.

### Setup

1. Open *Settings → Devices & services*. A discovered clock appears as **AWTRIX NG**. Otherwise, add the integration manually
2. Enter the host (and the port, if it is not 80) and, if the clock has a web login enabled, the username and password
3. The device page then shows all entities

## Compatibility

- Developed and tested with an Ulanzi TC001 running AWTRIX NG and Home Assistant 2026.12. Other AWTRIX NG clocks use the same API and should work, but have not been tested
- The brand images in the integration require Home Assistant 2026.3 or newer
- The official [AWTRIX Script Host](https://blueforcer.github.io/awtrix-ng/guides/script-host/) can run alongside this integration, and the clock's own MQTT discovery can stay enabled. To avoid duplicate entities, turn off *HA discovery* in the clock's MQTT settings

## Credits and license

- The code in this repository is licensed under the [MIT License](LICENSE)
- The brand images in `custom_components/awtrix_ng/brand` originate from the [AWTRIX NG](https://github.com/Blueforcer/awtrix-ng) project by Stephan Mühl (Blueforcer) and are **not** covered by this repository's MIT license
- This is an unofficial community project. It is not affiliated with or endorsed by Ulanzi or the AWTRIX NG project
- Found a bug? Please open an [issue](https://github.com/Benni1123/home-assistant-awtrix-ng/issues)

---

## Deutsch

[English](#awtrix-ng-for-home-assistant) | **Deutsch**

Eine inoffizielle Home-Assistant-Integration für [AWTRIX-NG](https://blueforcer.github.io/awtrix-ng/)-Pixeluhren wie die Ulanzi TC001.

Die Integration spricht die Uhr über ihre lokale HTTP-API an. MQTT ist optional und wird für die Bedienelemente an der Uhr und den Dashboard-Knopf zum Starten von Assist benötigt.

## Screenshots

| | |
| --- | --- |
| ![Einstellungen der Integration](screenshots/settings-de.png) | ![Editor für eigene Apps](screenshots/app-edit-de.png) |
| Einstellungen der Integration | Editor für eigene Apps |
| ![Physische Tasten über MQTT](screenshots/buttons-de.png) | ![Display-Vorschau der Uhr](screenshots/display-preview.png) |
| Physische Tasten über MQTT | Display-Vorschau |
| ![Uhrzeitfarbe](screenshots/clock-color.png) | |
| Uhrzeitfarbe mit eigenem Intensitätsregler | |

## Funktionen

**Einrichtung**

- Automatische Erkennung per mDNS oder manuelle Eingabe von Host, Port und optionalem Web-Login (HTTP Basic Auth)
- IP-Adresse ändern oder Uhr ersetzen über *Neu konfigurieren*, ohne Entitäten oder Automationen zu verlieren

**Anzeigesteuerung**

- Matrix-Licht: An/Aus und globale Textfarbe. Sein Helligkeitsregler ändert die Intensität der Textfarbe, nicht die Display-Helligkeit
- Uhrzeitfarbe als eigenes Licht. Ihr Helligkeitsregler ändert nur die Intensität der Uhrzeitfarbe. Ausgeschaltet folgt sie wieder der globalen Textfarbe
- Die Display-Helligkeit steuern der Regler *Helligkeit* (1–100 %) und die Auswahl *Helligkeitsmodus* (manuell oder automatisch über den Lichtsensor der Uhr). Die Helligkeitsregler aller Lichter, auch des Stimmungslichts, ändern ausschließlich die Intensität ihrer Farbe
- Uhrstil-Auswahl: Nur Uhrzeit, Kalender-Layouts, Große Uhr oder Binäruhr
- Nachtmodus-Schalter mit frei konfigurierbarem Profil: Display, Helligkeit, Rotation, Uhrstil, Wochentagsleiste und Farben. Das Profil wird beim Einschalten angewendet, beim Ausschalten wiederhergestellt und lässt sich auch bei aktivem Nachtmodus ändern
- Stimmungslicht, Wetter-Overlay, Übergangseffekt und die drei Indikatoren am rechten Displayrand (oben, mittig, unten)
- Lautstärke, App-Rotation, eine Auswahl der aktiven App mit den Namen aus Home Assistant sowie Buttons für nächste und vorherige App, Uhrzeit anzeigen, Benachrichtigung schließen, letzte Meldung wiederholen und Neustart

**Eigene Apps aus Home Assistant**

- Eigene Anzeige-Apps in den Integrationsoptionen anlegen: Text, Icon, Sensorwert mit Einheit und optionalen Nachkommastellen sowie Anzeigedauer in Sekunden
- Feste Schriftfarbe pro App oder eine regelbasierte Schriftfarbe nach einem beliebigen Zahlensensor mit eigenen Grenzen (z. B. Stromverbrauch)
- Optionaler Fortschrittsbalken aus einem beliebigen Zahlensensor mit eigenem Wertebereich
- Jede App erhält einen eigenen Schalter. Aktive Apps werden nach einem Neustart der Uhr automatisch erneut gesendet
- Aktionen zum Anzeigen, Ausblenden und kurzen Einblenden einer App über der laufenden Rotation

**Benachrichtigungen**

- `awtrix_ng.notify` mit einfachen Feldern für Text, Icon, Farbe und Dauer. Weitere API-Felder können als Payload übergeben werden
- Versand an eine ausgewählte Uhr oder an alle eingerichteten Uhren
- Ruhezeiten pro Uhr: Töne stummschalten oder Benachrichtigungen ausblenden, mit einer Prioritätsoption zum Umgehen
- Ein Sensor für die letzte Benachrichtigung, das Ereignis `awtrix_ng_notification` für Automationen und ein Button zum Wiederholen

**Sensoren und Diagnose**

- Temperatur, Luftfeuchtigkeit, Luftdruck, Akku, Lichtwert, WLAN-Signalstärke, Laufzeit, freier RAM, Neustartgrund, aktuelle App, Version und mehr, je nach Hardware
- Eine Kamera-Entität mit Live-Vorschau des Displays für eine Bildentitäts-Karte
- Ein Diagnose-Download mit dem vollständigen Gerätestatus

**Funktionen für TC002**

- Drehknopf drücken und Drehungen als eigene Ereignisse (`clockwise`/`counterclockwise` mit dem Attribut `steps` für Rastschritte), wenn die physischen MQTT-Bedienelemente aktiviert sind.
- USB-Strom und Akkuwarnung als Binärsensoren sowie Schalter für Kalenderanimation, Sekunden bei großer Uhr und vergrößerte Apps.
- Internetradio mit Senderwahl, Wiedergabe und Lautstärke. Unter **AWTRIX NG → Konfigurieren → Radiosender** kannst du Sender hinzufügen, bearbeiten oder entfernen. Die Liste liegt auf der Uhr und ist auch im AWTRIX-Webinterface verfügbar. Radio-, App- und Meldungslautstärke sind Anteile der Gesamtlautstärke.
- **Home Assistant Assist:** Im AWTRIX-Webinterface unter **System → Voice assistant** den Assistenten **Home Assistant** wählen, die Home-Assistant-Adresse und ein langlebiges Zugriffstoken eintragen. Eine Pipeline mit Sprach­erkennung und Sprachausgabe auswählen. Sobald Assist bereit ist, den Drehknopf gedrückt halten oder „Hey AWTRIX“ aktivieren. Wenn MQTT verbunden ist, startet auch **Assist starten** in der Integration das Zuhören, ohne MQTT-Discovery. Die Sprachausgabe verwendet die Meldungslautstärke.

**Optional: physische Tasten über MQTT**

- Ist MQTT auf der Uhr aktiviert, werden die linke, mittlere und rechte Taste zu Binärsensoren und Geräteauslösern. Das MQTT-Präfix liest die Integration automatisch von der Uhr ab

**Blueprints** (in `blueprints/automation/awtrix_ng`)

- *Sensor display*: Eine App sichtbar halten, solange ihr Sensor einen Wert liefert
- *Doorbell notification*: Eine Nachricht an eine ausgewählte Uhr senden
- *Night mode schedule*: Den Nachtmodus zu festen Zeiten schalten
- *Knob brightness or volume*: Mit dem TC002-Drehknopf eine Lampe dimmen oder die Lautstärke eines Mediaplayers ändern

## Installation

### HACS (empfohlen)

1. `https://github.com/Benni1123/home-assistant-awtrix-ng` in HACS als benutzerdefiniertes Repository hinzufügen (Kategorie: *Integration*)
2. **AWTRIX NG** installieren und Home Assistant neu starten

### Manuell

1. `custom_components/awtrix_ng` in den Ordner `custom_components` deiner Home-Assistant-Konfiguration kopieren
2. Home Assistant neu starten

### Blueprints

`blueprints/automation/awtrix_ng` in denselben Pfad deiner Home-Assistant-Konfiguration kopieren. Die Vorlagen erscheinen danach unter *Einstellungen → Automationen & Szenen → Blueprints*.

### Einrichtung

1. *Einstellungen → Geräte & Dienste* öffnen. Eine erkannte Uhr erscheint als **AWTRIX NG**. Andernfalls die Integration manuell hinzufügen
2. Host (und Port, falls er nicht 80 ist) eintragen. Ist auf der Uhr ein Web-Login aktiviert, zusätzlich Benutzername und Passwort
3. Die Geräteseite zeigt danach alle Entitäten

## Kompatibilität

- Entwickelt und getestet mit einer Ulanzi TC001 mit AWTRIX NG und Home Assistant 2026.12. Andere AWTRIX-NG-Uhren nutzen dieselbe API und sollten funktionieren, wurden aber nicht getestet
- Die Markenbilder der Integration benötigen Home Assistant 2026.3 oder neuer
- Der offizielle [AWTRIX Script Host](https://blueforcer.github.io/awtrix-ng/guides/script-host/) kann parallel zu dieser Integration laufen, und die MQTT-Discovery der Uhr darf aktiv bleiben. Um doppelte Entitäten zu vermeiden, schalte *HA discovery* in den MQTT-Einstellungen der Uhr aus

## Credits und Lizenz

- Der Code in diesem Repository steht unter der [MIT-Lizenz](LICENSE)
- Die Markenbilder in `custom_components/awtrix_ng/brand` stammen aus dem Projekt [AWTRIX NG](https://github.com/Blueforcer/awtrix-ng) von Stephan Mühl (Blueforcer) und sind **nicht** von der MIT-Lizenz dieses Repositorys abgedeckt
- Dies ist ein inoffizielles Community-Projekt ohne Verbindung zu Ulanzi oder dem AWTRIX-NG-Projekt
- Fehler gefunden? Bitte öffne ein [Issue](https://github.com/Benni1123/home-assistant-awtrix-ng/issues)
