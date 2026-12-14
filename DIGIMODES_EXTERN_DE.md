# Externe Digimode-Programme (WSJT-CB, WSJT-X, JS8Call)

[🇬🇧 English](DIGIMODES_EXTERN.md) · Zurück zur [README](README_DE.md) · Eingebaute Modi (FT8, CW, RTTY, PSK31, SSTV, FreeDV): [DIGIMODES_INTERN_DE.md](DIGIMODES_INTERN_DE.md)

Alles, was **nicht** in der App eingebaut ist, läuft als Programm auf dem Computer, mit dem du im Browser arbeitest: WSJT-CB, WSJT-X (FT4, FT8, WSPR und mehr), JS8Call und andere. Der Ton läuft über den Browser und ein virtuelles Audiokabel; das Funkgerät wird über Hamlib gesteuert. FT8, CW, RTTY, SSTV und WSPR ohne Zusatzprogramm stehen in [DIGIMODES_INTERN_DE.md](DIGIMODES_INTERN_DE.md). Immer nur ein Digimode gleichzeitig: eingebaute Modi vorher stoppen.

FT4 gibt es nur über diese externen Programme. PSK31 und SSTV sind in die App eingebaut, WSPR ebenfalls (standardmäßig ausgeblendet; siehe DIGIMODES_INTERN_DE.md). Wer für WSPR lieber WSJT-X oder WSJT-CB nimmt, nutzt sie wie hier beschrieben.

## Variante A: beliebiges Programm über ein virtuelles Audiokabel

Der Browser kann den Empfangston auf ein gewähltes Gerät abspielen und das Mikrofon von einem gewählten Gerät nehmen (Setup & Sync -> Audio: "Audio output" und "Microphone"). Mit einem virtuellen Audiokabel zwischen Browser und Digimode-Programm braucht es kein zusätzliches Brückenprogramm. Getestet unter Ubuntu (PipeWire) mit Brave, Chrome und Firefox zusammen mit WSJT-CB und JS8Call. Die Wahl der Ausgabe funktioniert in Chrome, Edge, Brave und aktuellem Firefox am Desktop, nicht auf iPhone/Safari. Zum Senden wird die HTTPS-Adresse (Port 5443) benötigt, siehe Fehlersuche.

**1. Virtuelles Kabel erstellen (Linux, PipeWire)**

Ein kleines Skript erledigt das, zum Beispiel der [PipeWire-Audio-Router von majoranimal](https://github.com/majoranimal/PipeWire-Audio-Router):

```
./Virtual-Cable.sh -c -i out2in -o in2out
```

Das erstellt ein Kabel mit dem Wiedergabe-Ende `out2in` und dem Aufnahme-Ende `in2out` (die Namen sind frei wählbar). Alles, was auf `out2in` abgespielt wird, kommt aus `in2out` heraus.

![Virtuelles Kabel erstellen](/pictures/wsjt-cb1.png)

**2. WebUI (Setup & Sync -> Audio)**

- Audio output: `out2in`
- Microphone: `in2out`

Lautsprecher-Taste und Mikrofon-Taste drücken, beide zeigen dann "Activated".

**3. Digimode-Programm (hier WSJT-CB, Settings -> Audio)**

- Input: `in2out`
- Output: `out2in`
- Radio: Hamlib NET rigctl, Hostname:4532 (siehe HAMLIB-Seite)

Ein Kabel genügt, weil das Funkgerät im Wechselbetrieb arbeitet: Beim Empfang fließt der Ton von der WebUI zum Programm, beim Senden der Ton des Programms zum Mikrofon der WebUI.

![WSJT-CB Audio-Einstellungen und die WebUI](/pictures/wsjt-cb2.png)

Das war's. Empfangene Stationen erscheinen im Programm, und was es sendet, geht zum Funkgerät.

![WSJT-CB im Betrieb](/pictures/wsjt-cb3.png)

Das Kabel verschwindet nach einem Neustart des Computers (oder seines Audiodienstes); den Befehl dann erneut ausführen oder beim Anmelden automatisch starten. WSJT-CB: [github.com/vash909/WSJT-CB](https://github.com/vash909/WSJT-CB)

## Variante B: JS8Call, von der App gesteuert (Tab JS8)

Der Tab JS8 steuert über die JSON-API ein JS8Call, das **auf dem Raspberry Pi** läuft.

- JS8Call auf dem Pi installieren und **einmal** mit Bildschirm (oder VNC) starten, um Rufzeichen, Locator, Audiogerät und Funkgerät (Hamlib NET rigctl, `localhost:4532`) einzustellen.
- In JS8Call (File > Settings > Reporting) die TCP-Server-API aktivieren und **TCP Max Connections** auf mindestens 2 setzen. Die App erwartet Port `2241`. JS8Call schlägt selbst `2442` vor: entweder in JS8Call auf `2241` ändern, oder `"digi_js8_port": 2442` in die `config.json` eintragen (der eigene UDP-Port 2442 der App kollidiert nicht mit dem TCP-Port 2442 von JS8Call).
- Die App sucht das Programm `JS8Call` oder `js8call`; bei einem AppImage `digi_js8_path` in der `config.json` setzen. Der Port heißt `digi_js8_port` (Standard 2241).
- Die App startet JS8Call ohne Fenster (`QT_QPA_PLATFORM=offscreen`).
- Immer nur ein Digimode gleichzeitig.

