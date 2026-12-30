# AE5900 Remote Control V2

Switch lang. to EN: [🇬🇧 English](https://github.com/ThatCrazyDcGuy/AE5900_Remote_V2/blob/main/README.md) · Webseite: [thatcrazydcguy.github.io/AE5900_Remote_V2](https://thatcrazydcguy.github.io/AE5900_Remote_V2/de/index.html)

## DEUTSCHE VERSION DER README:

Ein LAN/Web Remote Rig Control System für das Albrecht AE-5900 Funkgerät, das das AMM-500 Mikrofon simuliert. Das AE5900 wird so per Webbrowser in einem Webinterface bedienbar.

Eingebaute digitale Sprache: **FreeDV mit RADE V1 und RADE V2** (optional, ab Raspberry Pi 4), siehe [Einrichtung](DIGIMODES_INTERN_DE.md#rade-optional).

### Das Vorwort:

**WARNUNG!!!** Es besteht die Gefahr, dass die Nutzung je nach Landesbestimmung strafbar ist.
Klärt das mit eurem Gewissen. Ich bin nicht eure Mutti! Aber hier trotzdem einige Details:

#### Sicherheit

Eine solche Oberfläche darf unter keinen Umständen direkt aus dem Internet erreichbar sein. Nutze sie im eigenen Netzwerk oder über ein VPN, zum Beispiel Tailscale.

Die Weboberfläche ist mit einem Passwort geschützt. Nach dem Update (oder einer Neuinstallation) fordert die Seite beim ersten Besuch dazu auf, eines zu setzen. Auch der Installer kann danach fragen (`bash install.sh --with-password`). Vergessen? Auf dem Raspberry Pi: `python3 ae_auth.py --set-password`. Das Passwort schützt die Weboberfläche (Ports 5000 und 5443), **nicht** die übrigen Ports in der Tabelle.

Diese Ports dürfen niemals nach außen erreichbar sein:

| Port | Was es ist | Schutz |
|---|---|---|
| 5000/TCP | Weboberfläche (HTTP) | Passwort |
| 5443/TCP | Weboberfläche (HTTPS, Handy-Mikrofon), nur mit Tailscale | Passwort |
| 4532/TCP | Hamlib/rigctl-Proxy für fldigi, OpenWebRX, JS8Call, WSJT-X, ... Wer ihn erreicht, kann Kanal und Modus ändern und den Sender tasten. | **nicht möglich** (das rigctl-Protokoll kennt keine Anmeldung) |
| 2442/UDP | Digimode-Gateway: Statuspakete von JS8Call/WSJT-X schalten PTT. Ein gefälschtes Paket tastet den Sender. | **nicht möglich** |
| 4533/TCP | internes rigctld, lauscht nur auf 127.0.0.1 | von außen nicht erreichbar |
| 64738/TCP+UDP | Mumble-Server, nur wenn installiert (`--with-mumble`) | eigene Mumble-Einstellungen |
| 22/TCP | SSH (der Installer installiert `openssh-server`; gehört nicht zu diesem Projekt) | dein SSH-Setup, am besten nur mit Schlüsseln |

Gib keinen dieser Ports im Router frei und nutze für den Raspberry Pi weder Portweiterleitung noch DMZ oder UPnP.

Programme auf **anderen** Rechnern, die PTT über die Weboberfläche schalten (der PTT-Knopf in OpenWebRX, JS8Call mit `curl`), brauchen den Schlüssel, den du in Setup & Sync unter „Security" findest. Er erlaubt nur PTT, sonst nichts. Programme auf dem Raspberry Pi selbst (127.0.0.1) brauchen keinen Schlüssel.

#### Rechtliches

Als lizenzierter Funkamateur darfst du je nach regionalen Vorschriften möglicherweise eine Fernsteuerung nutzen.

Für nicht lizenzierte Funker, etwa im CB-Funk, ist eine „unbeaufsichtigte" (unbemannte) Funkstelle in der Regel nicht erlaubt. Betreibst du das System jedoch in deinem eigenen privaten Netzwerk, in unmittelbarer Nähe des Funkgeräts, sodass du es bei einer Störung jederzeit von Strom oder Netzwerk trennen könntest, und bleibst du auf deinem eigenen Grundstück, wird das normalerweise nicht als rechtliches Problem angesehen.

Die Regeln unterscheiden sich von Land zu Land. Das ist keine Rechtsberatung; informiere dich über die für dich geltenden Vorschriften.

### Schnellstart in fünf Schritten

1. Das Zusatzgerät bauen (Teileliste und Bilder weiter unten) und zwischen Raspberry Pi und Mikrofonbuchse des AE5900 hängen.
2. Auf dem Raspberry Pi diese Zeilen in die Konsole kopieren:

```bash
git clone https://github.com/ThatCrazyDcGuy/AE5900_Remote_V2
cd ~/AE5900_Remote_V2/
bash install.sh
reboot
```

Der Installer hat einige Optionen, siehe `bash install.sh --help`:

- `--with-sdr`: richtet zusätzlich einen RTL-SDR-Dongle als S-Meter ein
- `--with-datamodes`: installiert zusätzlich die Digimode-Programme (Debian-Paket `hamradio-datamodes`: WSJT-X, JS8Call, fldigi, QSSTV, ...; groß). Die eingebauten Modi CW, RTTY, PSK31 und SSTV brauchen nur `alsa-utils` und `python3-pil` (FreeDV braucht die Bibliothek `libcodec2`, die der Installer mitbringt), die immer installiert werden.
- `--with-password`: fragt schon bei der Installation nach dem Web-Passwort (sonst fragt die Seite beim ersten Besuch)
- `--with-mumble`: installiert zusätzlich Mumble (optional, WebAudio braucht es nicht)
- `--no-tailscale`: ohne Tailscale (dann nur HTTP auf Port 5000, kein HTTPS)
- `--no-service`: ohne Autostart-Dienst

Während der Installation zeigt Tailscale einen Anmelde-Link. Diesen im Browser öffnen und der Anleitung folgen. Der Installer lässt sich jederzeit erneut starten und ergänzt nur, was fehlt. Sein Log liegt unter `~/ae5900-install.log`.

3. Im Browser `http://IP-DES-RASPBERRY:5000` öffnen (oder `https://IP-DES-RASPBERRY:5443`, wenn auch gesendet werden soll). Beim ersten Besuch fordert die Seite dazu auf, ein Passwort zu setzen (einmal pro Gerät, mit dem du dich anmeldest).
4. Ganz unten auf "SETUP & SYNC" tippen (dort liegen alle Einstellungen).
5. Im Setup unter „Radio key P4 and firmware“ „Set P4 to VFO“ drücken (Mic Type 2, Funkgerät im HF-Modus), siehe Abschnitt „So funktioniert es“.

Aktualisieren später immer mit `git pull` und das Programm neu starten. Eigene Einstellungen und das eigene Hintergrundbild bleiben dabei erhalten.

> **Hinweis:** Die Weboberfläche kann auf mehreren Geräten gleichzeitig offen sein (zum Beispiel ein zweiter Bildschirm). Gesendet wird immer von einem Gerät. Verschwindet das Gerät, das PTT in der Weboberfläche hält (Absturz, Verbindungsverlust), trennt der PTT-Kill-Schalter TX nach 30 Sekunden (Vorgabe, im Setup 5-45 s einstellbar), auch wenn andere Geräte noch verbunden sind. Hamlib/Rigctl-Programme (z. B. OpenWebRX, fldigi) neben einem Browser sind in Ordnung.

### Hauptziel des Projekts:

Entwicklung einer LAN/Web-Fernsteuerung für das Albrecht AE-5900.
Sinn und Zweck ist schlussendlich auch, das Thema Funk wieder zu beleben und attraktiver zu machen.
Flexible Lösungen verschaffen besseren Zugang. Und genau das soll dieses Projekt ermöglichen.

### Ein Bild erzählt dir mehr als deine Ehefrau:

- Ein Screenshot vom aktuellen UI, im Browser, auf dem Smartphone

![AE5900_Remote_v2](/pictures/webui_last.jpg)

1. Visuelles Audiofeedback (Balken, Wasserfall oder beides)
2. Lautstärke des Mikrofons regelbar
3. Optimierte Scan-Funktion mit regelbarer Geschwindigkeit
4. Clarifier
5. Lock
6. Mute
7. VOX (Software: Empfindlichkeit und Nachlauf einstellbar)
8. MW (Multi-Channel-Scan)
9. Squelch // Autosquelch
10. PTT-Kill-Schalter: TX wird 30 Sekunden (einstellbar 5-45 s) nach dem Verlust des sendenden Geräts getrennt, auch wenn andere Geräte verbunden bleiben.
11. Eigene Rogerbeeps erstellen. Einfach zu den Bestätigungstönen im Ordner beeps hinzufügen.
12. Physische PTT-Taste/Sondertaste am Telefon oder an der Tastatur verwenden.
13. Ländercodes müssen im WebUI und am Gerät eingestellt werden.
14. Hamlib/Rigctl kompatibel (flrig, fldigi, rigctl, grig, openwebrx, js8call & wsjt-cb).
15. S-Meter aus einem RTL-SDR-Dongle oder vom eigenen OpenWebRX-Server
16. Wer sich traut, das Gerät zu öffnen und zu löten: externes S-METER per Bluetooth (ESP32).
17. Web-Audio HTTP nur RX / HTTPS RX und TX
18. Hintergrundbild für einen individuellen Stil ändern (einfach nur zum Spaß)
19. Menütasten des Funkgeräts (BACK/UP/DOWN/ENTER/MENU) unter dem Kamerabild und eine Modulations-Schnellreihe FM/AM/USB/LSB
20. VFO-Modus mit Tuning-Rad und Auto-Ergänzung getippter Frequenzen
21. Eine VFO-Taste, die Funkgerät und Weboberfläche zwischen Kanalmodus und VFO umschaltet, optionale Kamera-Unterstützung für das Geräte-Menü (P4-Taste, VFO-Schrittweite, Display-Prüfung) und anklickbare Kanalnummern im HF-Wasserfall
22. Tastenfeedback (Vibration) auf Touchgeräten, pro Gerät einstellbar

- Rundgang durch die Funktionen (45 Minuten), vor allem für alle, die das Projekt noch nicht kennen oder nicht selbst nutzen können. Nicht alles wird gezeigt, eine Kanne Kaffee hilft trotzdem.

[![AE5900 Webinterface V2 ](https://img.youtube.com/vi/nTr5Ha4Fk_A/0.jpg)](https://www.youtube.com/watch?v=nTr5Ha4Fk_A)

- Ein Foto vom neusten Prototyp ohne Klinkenstecker. Audio und Steuerung über RJ45.

![AE5900_Remote_v2](/pictures/v218mar2.jpeg)

### Mindestanforderung für dieses Projekt:

1. Die Fähigkeit zu lesen
2. Die Fähigkeit zu verstehen
3. Die Fähigkeit umzusetzen
4. Lötkolbenerfahrung
5. Raspberry Pi 3
6. Etwas Kleingeld für die Teile

### Die Hardware-Bastelei

Mit Bildern und allem, was man wissen muss.

- Vorab die Komponenten für den Audiofilter und was man so zum Basteln nutzen kann. Das meiste davon hatte ich in meiner Bastelkiste.

Für die Audiofilter nutzen wir hier nun:

1. 1x 600:600 Ohm Transformator
2. 1x 100 Ohm Widerstand
3. 1x 10 kOhm Widerstand
4. 1x Keramikkondensator 10nF (103) (mindestens einer, um die HF zu filtern)
5. 1x Elko 10µF (ca. 16 - 50 V)

Restliche Komponenten:

1. USB-Breakoutboard oder einen Hub
2. FT232RL FT232 FTDI USB 3,3 V / 5,5 V zu TTL Seriell Adapter
3. USB-Soundkarte
4. RJ45-Terminal
5. Ein Gehäuse aus Metall

![AE5900_Remote_v2](/pictures/allpartsv2.jpg)

- Ich habe euch ein schönes Bild gemalt. Sieht zwar aus wie von einem Dreijährigen, aber so versteht's vielleicht jeder Hobbybastler und Lötkolbenbesitzer.

![AE5900_Remote_v2](/pictures/overview_v3.png)

Man kann die USB-Geräte natürlich auch einfach in einen USB-Hub stecken, aber wo bleibt da der Spaß am "so klein wie möglich" bauen?
Die beiden Filter muss man aber dennoch löten.

#### Wie ist das eigentlich möglich?

Das AMM-500 sendet seriell HEX-Codes an das AE-5900 und das AE-5900 antwortet entsprechend. Damit ist so einiges möglich.
Um die Bastelei zu verwirklichen, musste ich zwischen den beiden Geräten mitlesen.
Prinzip: Man in the middle.

Da das AE-5900 selbst erst nach einem Handshake mit dem AMM-500 seine Codes freigibt, musste dieses erst gekauft und sehnlichst erwartet werden.

#### Benötigte Software // Installation

Mit dem Block im Schnellstart wird der Raspberry Pi zuerst mit dem Script und den System-Updates gefüttert.
Danach wird alles Notwendige wie Python, Audio, Tailscale (und auf Wunsch Mumble) installiert.

Wer Tailscale nutzen möchte: Den erzeugten Tailscale-Link in den Browser kopieren und der Anleitung folgen, dann neu starten.

### So funktioniert es:

1. Schließe das gebastelte Gerät an einen Raspberry Pi oder einen anderen Host-Rechner an, auf dem das Python-Skript ausgeführt werden kann. Dieses Gerät dient dann als Server.
2. Adapter mit dem Mikrofonport verbinden.
3. Um den Lautsprecher stummzuschalten, muss ein Klinkenstecker als Blindstecker in den PA/EXT-Ausgang eingesteckt werden.
4. Stelle die Ausgabelautstärke des AE5900 von 0 auf etwa 75 % am Lautstärkeregler hoch.
5. Sorge für eine ordnungsgemäße Erdung, um HF-Störungen zu vermeiden.
6. Bestenfalls ist das AE5900 bereits auf FM und den Kanal 1 gesetzt.
7. Stelle an deinem AE5900 Mikrofon TYPE 2 ein. Die Taste P4 des Funkgeräts dient als VFO-Taste (für den VFO-Modus); das Programm kann sie für dich setzen, siehe Schritt 11. Die Tasten P1 - P4 werden in der Weboberfläche nicht mehr angeboten: Alles andere wurde durch Software ersetzt (VOX, Suchlauf, ...), und eine VOX des Funkgeräts auf einer P-Taste könnte senden, ohne dass der T/R-Umschalter es merkt.
8. Führe `python3 ae_5900_v2.py` auf dem Hostrechner/Server aus (der Installer startet es beim Booten bereits automatisch).
9. Öffne auf dem Endgerät `http://HOSTNAMEIP:5000` oder `https://HOSTNAMEIP:5443` in deinem Browser. Beim ersten Besuch setzt du ein Passwort. Danach solltest du bereits Kontrolle über dein AE5900 haben.
10. Öffne ganz unten im WebUI das Setup (SETUP & SYNC), dort liegen alle Einstellungen.
11. Wähle im Setup & Sync unter „Radio key P4 and firmware“, was P4 gerade tut (Werkseinstellung: OFF), und drücke „Set P4 to VFO“. Das Programm bedient das Geräte-Menü (etwa 8 s, das Funkgerät nicht anfassen; das Funkgerät muss im HF-Modus sein: einschalten und dabei FUNC halten, dann HF-Modus wählen).
12. Auf dem Hostrechner solltest du im Lautstärkeregler (pavucontrol) gegebenenfalls Anpassungen machen. Typische Anpassung: Menüpunkt "Konfiguration", Standard-Soundkarte deine im Netzwerk angebundene Soundkarte.

Das Script ist für alle Regionen inkl. VFO-Mode ausgelegt.

Das ist eigentlich alles, und wer nicht komplett ahnungslos ist, bekommt das schon hin.

### VFO-Modus (optional):

Im Setup & Sync die **VFO-Taste** drücken („CH > VFO“). Sie schaltet das Funkgerät (über seine P4-Taste) und die Weboberfläche auf VFO und setzt 27,555 MHz; „VFO > CH“ geht zurück auf Kanal 01 im vorher benutzten Ländercode. Die Taste erzwingt diese beiden Werte mit Absicht, damit beide Seiten danach im gleichen Zustand sind. Der Bereich geht von 24,715 bis 30,105 MHz. Zeigen Funkgerät und Weboberfläche etwas Verschiedenes (zum Beispiel nach Bedienung von Hand), zuerst „Check display“ ausführen (Kamera); die Taste richtet sich dann nach dem Display.

- **Schrittweite:** „VFO freq. step“ im Setup & Sync und die am Funkgerät eingestellte Schrittweite **müssen gleich sein** (zum Beispiel beide 1 kHz). Sonst laufen Anzeige und Funkgerät beim Drehen des Rads oder bei UP/DOWN auseinander. Mit Kamera liest und setzt das Programm die Schrittweite am Funkgerät für dich („VFO step“ im Setup & Sync). Getippte Frequenzen und Klicks auf Kanalnummern sind immer exakt, egal welche Schrittweite eingestellt ist. Screenshot der Einstellung am Funkgerät: ![VFO-Einstellungen](/pictures/vfosettings.png)
- **Tastenfeld:** 1-2 Ziffern wählen einen CB-Kanal, 7 Ziffern setzen sofort eine Frequenz (Eingabe in 10-Hz-Einheiten: 2755500 = 27,555 MHz). Nach der kurzen Wartezeit werden 3-6 Ziffern mit Nullen aufgefüllt: 27555 ergibt 27,555 MHz, 275 ergibt 27,5 MHz.
- **Wasserfall:** In der HF-Wasserfall-Anzeige erscheint der aktuelle Kanal nur als große Zahl. Die kleinen Nachbarkanäle lassen sich anklicken: Im Kanalmodus wechselt das auf den Kanal, im VFO setzt es genau diese Frequenz. Im VFO werden alle 11-m-Kanäle gezeigt (EU 1-40, DE 41-80, UK als U01-U40).
- **VFO-Rad:** Es ersetzt in diesem Band S-SCAN und MW (alle anderen Regionen behalten sie). Nach rechts wischen = hoch, nach links = runter; mit der Maus das Mausrad benutzen. Ein Rastpunkt ist ein VFO-Schritt. Bis zu 5 Rastpunkte gehen als einzelne UP/DOWN-Tipps ans Funkgerät; wer schneller dreht, dem sammelt das Programm die Rastpunkte und schickt die fertige Frequenz (dauert etwa 1,4 s, egal wie weit man dreht). Beim Senden, im PA-Modus, bei LOCK und bei offenem Geräte-Menü ist das Rad abgedunkelt.

### Kamera: das Geräte-Display lesen (optional):

Das Funkgerät meldet über die serielle Verbindung nichts zurück, deshalb kann das Programm mit der Kamera aufs Display schauen (Setup & Sync -> Camera). Das funktioniert nur bei eingeschalteter Kamera und angehaktem Feld **„Display read allowed“**; ohne das erscheinen die Tasten dieses Abschnitts nicht.

- **Status check (camera):** Bilder der Firmware-Anzeige (V 1.1 / V 1.12) und der P4-Anzeige, damit du die Auswahlfelder richtig setzt.
- **VFO step:** am Display lesen, über das Geräte-Menü setzen.
- **Check display:** VFO-Modus, Kanalmodus oder Menü?

Auf dem Host nötig: `sudo apt install ffmpeg tesseract-ocr` (`bash install.sh --with-cam` installiert beides; `tesseract` dreht die Bilder richtig herum und liest das Display bei „Check display“).

**Kamera einrichten (wichtiger als man denkt):**

1. Kamera auf 1280x720 stellen.
2. Das Display sollte etwa ein Drittel bis die Hälfte der Bildbreite füllen, und die Tasten drumherum sollten gerade so lesbar sein.
3. Scharf, kein sichtbares Pixelraster des Displays. Näher ist nicht besser: Ganz nah stören Raster und Fokus, und das Lesen wird schlechter.
4. Das Display des Funkgeräts dimmen, wenn das Lesen unruhig ist.
5. Eine auf dem Kopf montierte Kamera wird automatisch gedreht.

Bei einem Menülauf (etwa 5 bis 45 s) das Funkgerät nicht anfassen. Das Funkgerät muss im **HF-Modus** sein (einschalten und dabei FUNC halten, dann HF-Modus wählen), und der Mikrofontyp muss **TYPE 2** sein.

### Audio Setup, besonders für jene, die Mumble anstatt WebAudio nutzen möchten:

[Audio-Setup (AUDIOSETUP_DE.md)](AUDIOSETUP_DE.md)

### HAMLIB / OpenWebRX Steuerungs-Setup:

[Hamlib / Rigctl / OpenWebRX (HAMLIBOWRX_DE.md)](HAMLIBOWRX_DE.md)

### Optional: T/R-Umschalter zum Schutz eines SDR an der gleichen Antenne:

Ein ESP32-C3 mit Relais erdet den SDR-Zweig, solange das Funkgerät sendet. Teile, Schaltung, Flashen und Einrichtung: [T/R-Umschalter (TRSWITCH_DE.md)](TRSWITCH_DE.md)

### Digimodes:

FT8, CW, RTTY, PSK31, SSTV und FreeDV (digitale Sprache) sind in die App eingebaut (WSPR ebenfalls, für lizenzierte Funkamateure: Schalter `digi_wspr_enable` in der `config.json`) und brauchen kein Zusatzprogramm auf deinem Computer (Raspberry Pi: `sudo apt install wsjtx-improved alsa-utils`). Geöffnet werden sie mit dem Knopf **⚙ DIGIMODES**. Details: [DIGIMODES_INTERN_DE.md](DIGIMODES_INTERN_DE.md) (🇬🇧 [EN](DIGIMODES_INTERN.md)).

Andere Programme (WSJT-CB, WSJT-X, FT4, JS8Call) laufen auf dem Computer, mit dem du im Browser arbeitest, über ein virtuelles Audiokabel und Hamlib. Details: [DIGIMODES_EXTERN_DE.md](DIGIMODES_EXTERN_DE.md) (🇬🇧 [EN](DIGIMODES_EXTERN.md)).

Unter Setup & Sync → **Tools** gibt es einen **Testton** (Einzelton oder Zweiton) und einen **Burst**-Modus (getakteter Ton für Reichweitentests, optional mit Rufzeichen, Höchstdauer einstellbar). Wenn Dauertöne nur einen Teil der Nennleistung erreichen: [SSBPOWER_DE.md](SSBPOWER_DE.md) (🇬🇧 [EN](SSBPOWER.md)).

Setup & Sync → **Logbook** führt deine QSOs auf dem Pi (Datum/Zeit UTC, Call, Name, QTH, Locator, Kanal, Frequenz, Modus, RST, Notiz, QSL), belegt Kanal, Frequenz, Modus und Zeit vom Funkgerät vor und exportiert **ADIF** und **CSV**. Der Knopf **+ Log QSO** in jedem Digimode-Tab übernimmt die Daten der gewählten Station.

### S-Meter (drei Quellen):

Die Quelle wird im "Setup & Sync" unter "S-Meter source" gewählt: ESP32-Hardware-Mod, RTL-SDR-Dongle oder der eigene OpenWebRX-Server.

[S-Meter einrichten (SMETER_DE.md)](SMETER_DE.md)

### Bluetooth-S-Meter Lötanleitung und Setup:

[Bluetooth-S-Meter (BTSMETER_DE.md)](BTSMETER_DE.md)

### Es empfiehlt sich, zu Hause einen WebSDR zu betreiben, um die Installation ggf. zu überprüfen (Kanal/Modulation).
Ein guter WebSDR lässt sich einfach mit OpenWebRX, einem Raspberry Pi, einem RTL-SDR-Dongle (z. B. RTL-SDR Blog V3 oder V4 / Nooelec NESDR V5) und einer Antenne aufbauen.

### Fehlersuche

- **Kein Sendeton?** Prüfe die Mikrofonverstärkung am AE5900 selbst. "MIC +/-" im Webinterface regelt nur die Soundkarte. Die Mikrofonverstärkung am Gerät darf nicht auf 0 stehen. Zum Senden mit dem Handy-Mikrofon wird HTTPS (Port 5443) benötigt.
- **Läuft das Programm?** `systemctl --user status ae5900`
- **Log lesen:** `sudo journalctl _SYSTEMD_USER_UNIT=ae5900.service -f` (ohne `sudo` bleibt `journalctl --user` auf dem Raspberry Pi OS leer)
- **Neu starten:** `systemctl --user restart ae5900`
- **`git pull` verweigert das Update ("lokale Änderungen" an `install.sh`)?** Einmal `git config core.fileMode false` ausführen (ein früheres `chmod +x` hat die Dateirechte geändert), dann `git pull` erneut. Wenn es weiter meckert: `git checkout -- install.sh`. Eigene Einstellungen (`config.json`) und Hintergrundbild bleiben unberührt.
- **Probleme bei der Installation:** Das Log liegt unter `~/ae5900-install.log`.
- **Hilfe holen:** Bitte im Telegram-Kanal schreiben (siehe Kontakt / Feedback unten): was du gemacht hast, die passenden Logzeilen (z. B. `[AUDIO-ROUTING] Karte: ...`), deine Soundkarte (`pactl list short sources`) sowie Browser und Version.

### Was noch fehlt // Was noch nicht funktioniert

1. Es fehlt immer irgendetwas. Was nicht da ist, das kommt noch.

### Versionsinformationen & Änderungsübersicht

Aktuell: **V-271226 RV2**. Aktualisieren immer mit `git pull`.

1. Neu (optional): **FreeDV RADE V2**, digitale Sprache auf dem Albrecht AE-5900, zusätzlich zu RADE V1. Braucht `rade_c` v2.0.0: [Anleitung](DIGIMODES_INTERN_DE.md#rade-optional).
2. Korrektur: Kein Rogerbeep, solange FreeDV oder JS8 läuft.
3. Außerdem neu seit V-251226 RDF: FreeDV-Modus **RADE V1** (neuronale digitale Sprache). Er braucht [rade_c](https://github.com/freedv/rade_c), selbst gebaut, und einen Raspberry Pi 4 oder neuer: [Bauanleitung](DIGIMODES_INTERN_DE.md#rade-optional).
4. Änderung: Wartendes Sende-Audio wird nach jedem Loslassen der PTT verworfen, damit sich keine Verzögerung aufbaut.
5. Außerdem neu seit V-211226 OPT: Tastenfeedback (Vibration) auf Touchgeräten, pro Gerät im Setup & Sync einstellbar (off / short / strong; Android). Ein laufender Digimode wird mit grünem Rahmen und Punkt am Tab und einer grünen Taste „● DIGIMODES“ markiert.
6. Korrektur: Die Tasten Start/Stop der Digimode-Tabs flackern nicht mehr, und der Passwortmanager des Browsers bietet in den Textfeldern der Digimodes keine gespeicherten Zugangsdaten mehr an. Neu: eine Webseite mit der Anleitung und allen Dokumenten.
7. Außerdem neu seit V-141226 DFV: FreeDV (digitale Sprache) als eingebauter Digimode (700D, 700E, 700C, 1600, 800XA; braucht die Bibliothek `libcodec2`), und die Digimode-Anzeigen springen nicht mehr, wenn etwas empfangen wird.
8. Außerdem neu seit V-131226 CLU: PSK31-Tab, das Logbuch (ADIF/CSV-Export), WSPR hinter einem Konfigurationsschalter, FT8-Hash-Rufzeichen im Klartext.
9. Neu: die VFO-Taste im Setup & Sync (schaltet Funkgerät und Weboberfläche zwischen Kanalmodus und VFO um, erzwingt Kanal 01 oder 27,555 MHz), die P4-Zuweisung über das Geräte-Menü, VFO-Schrittweite und Display-Prüfung mit der Kamera („Display read allowed“), anklickbare Kanalnummern im HF-Wasserfall und alle 11-m-Kanäle im VFO. Zur Sicherheit geändert: Die Tasten P1-P4 werden in der Weboberfläche nicht mehr angeboten. Siehe Abschnitt „Kamera: das Geräte-Display lesen“.
10. Neu: VFO-Rad statt S-SCAN/MW im VFO-Band (Wischen oder Mausrad; ein Rastpunkt = „VFO freq. step“; schnelles Drehen sendet die fertige Frequenz). Außerdem im VFO: 3-6 getippte Ziffern werden mit Nullen aufgefüllt (27555 ergibt 27,555 MHz). Siehe Abschnitt „VFO-Modus“. Die „VFO freq. step“ und die Schrittweite am Funkgerät müssen gleich sein.
11. Neu: HF-Wasserfall „around the channel“ bis 400 kHz (etwa 40 Kanäle).
12. Fehlerbehebung: Die PTT-Taste leuchtet beim Loslassen nicht mehr orange (Orange = Software-VOX sendet). Ruhigeres Aussehen, solange Tasten verarbeitet werden, und kein Flackern der Liste „WebAudio rate“ unter Android mehr.
13. Außerdem neu seit V-201126 CTL: Fernbedienung des Funkgerät-Menüs (BACK, UP, DOWN, ENTER, MENU) unter dem Kamerabild und auf `/cam`. MENU wird 2 Sekunden gehalten; solange das Menü offen ist, sind die normalen Tasten gesperrt, und das Programm zeigt, wie oft BACK das Menü schließt. Nicht öfter BACK drücken als angezeigt (im geschlossenen Menü bedient es die EMG-Taste des Funkgeräts).
14. Außerdem seit V-201126 CTL: Modulations-Schnellreihe FM / AM / USB / LSB als 4. Tastenreihe (beachtet Skip PA / Skip CW). Getestet ohne FW 1.12; Rückmeldungen mit FW 1.12 sind willkommen.
15. Außerdem neu seit V-181126 CID: Sicherheit: Der PTT-Kill-Schalter beobachtet jetzt das Gerät, das gerade sendet. Verschwindet das Gerät, das PTT in der Weboberfläche hält, wird TX nach 30 Sekunden getrennt, auch wenn andere Browser oder Handys verbunden bleiben (zum Beispiel ein vergessener Rechner zu Hause). Die Weboberfläche kann auf mehreren Geräten gleichzeitig offen sein.
16. Außerdem seit V-181126 CID: Fehlerbehebung: Kanaleingabe am Tastenfeld. Nach einer versehentlichen ersten Ziffer („0-“ im Display) beendet der erste Druck auf eine Gerätetaste (Kanal hoch/runter, Modus, A/SQ, ASQ, LOCK, MUTE, P1-P4, PTT) jetzt nur die Eingabe, am Funkgerät und in der Weboberfläche gleichermaßen; erst der nächste wirkt auf beide. Vorher lagen Weboberfläche und Funkgerät danach einen Schritt auseinander.
17. Außerdem seit V-181126 CID: „Status correction override“: Die Checkbox „VOX - Reverse status“ entfällt (die VOX ist jetzt Software).
18. Außerdem neu seit V-111126 ADR: Die VOX ist jetzt eine Software-Funktion (V-151126 VOX, Setup & Sync -> Radio & keys -> „VOX (software)“). Die VOX des Funkgeräts selbst wird nicht mehr benutzt. Nach dem Update startet die VOX ausgeschaltet; falls sie vorher an war, bitte im Menü des AE-5900 prüfen, dass die VOX des Funkgeräts aus ist.
19. Außerdem neu seit V-111126 ADR (V-141126 TRS): der optionale T/R-Umschalter, der einen SDR an der gleichen Antenne beim Senden erdet, siehe [TRSWITCH_DE.md](TRSWITCH_DE.md).

Die vollständige Historie steht in der [Änderungsübersicht](CHANGELOG_DE.md).

### Extras und Testläufe

1. WSJT-CB funktioniert damit recht gut. Die Einrichtung (virtuelles Audiokabel, Audio-Einstellungen, Hamlib) steht in [DIGIMODES_EXTERN_DE.md](DIGIMODES_EXTERN_DE.md).

![AE5900_Remote_v2](/pictures/wsjt-cb.jpg)

Link zu [WSJT-CB](https://github.com/vash909/WSJT-CB)

2. User-Feedback vom 30. April 2026: Linux Mint um die Version 21.3 und darunter versteht die Python-Vol- und Vol+ nicht.
Nur falls jemand auf so einem System testet. Ein Mint-Upgrade hilft, das Problem zu lösen.

### Was du sonst noch erwarten kannst:

Nichts weiter als meine Erfahrung.
Ich werde keinen persönlichen Support anbieten.
Aber ich werde einige Skripte, Bilder und Ideen hochladen, um sie mit anderen zu teilen.

Ich bin kein Programmierer, aber ich kann Texte lesen, verstehen, umsetzen und in meine Projekte einbauen.

Ich übernehme keine Verantwortung für eure Basteleien. Bei meinem lieben Betatester und bei mir funktionieren Software wie Hardware einwandfrei.
Das Audio bekam in QSOs durchweg gutes Feedback.

### Danke, Leute:

Ein besonderer Dank geht an alle verweisenden Seiten, die ich in letzter Zeit entdeckt habe:

- [blog.adafruit.com](https://blog.adafruit.com/2026/06/28/a-remote-web-rig-control-system-for-the-albrecht-ae-5900-radio-hamsunday/)
- [korben.info](https://korben.info/il-a-transforme-sa-radio-cb-en-station-pilotable-depuis-un-navigateur-web.html)
- [hackaday.com](https://hackaday.com/2026/06/03/web-based-control-for-a-cb-radio/)
- [daily.dev](https://daily.dev/posts/web-based-control-for-a-cb-radio-hvgarjfyn)
- [radiowalkietalkie.com](https://www.radiowalkietalkie.com/news/cb-radio-web-remote-control-solution-85555228.html)
- [bingo01](https://bingo01.de/)
- [simonthewizard.com](https://simonthewizard.com/)

Wo die Leute darüber sprechen:

- [cb-lounge.de](https://forum.cb-lounge.de/)
- [funkbasis.de](https://www.funkbasis.de/)
- [cbfunk.ch](https://cbfunk.ch/)
- [cbfunker.online](https://cbfunker.online/)
- [worldwidedx.com](https://www.worldwidedx.com/threads/web-control-of-cb-radio.271268/#post-872377)

### Das Projekt unterstützen

Wenn dir das Projekt nützt, kannst du mir einen Kaffee spendieren. Völlig freiwillig, die Software bleibt kostenlos.

<a href="https://buymeacoffee.com/thatcrazydcguy"><img src="/pictures/qr-code_bmac.png" width="200" alt="Buy me a coffee"></a>

[buymeacoffee.com/thatcrazydcguy](https://buymeacoffee.com/thatcrazydcguy)

### Kontakt / Feedback

Neuigkeiten, Updates und dein Feedback: [t.me/gz62cb](https://t.me/gz62cb)
