# Eingebaute Digimodes (FT8, CW, RTTY, SSTV)

Switch language to EN: [🇬🇧 English](DIGIMODES_INTERN.md) · Zurück zur [README](README_DE.md) · Externe Programme: [DIGIMODES_EXTERN_DE.md](DIGIMODES_EXTERN_DE.md)

FT8, CW und RTTY laufen **direkt in der AE5900 Remote**, auf dem Raspberry Pi. Kein zweites Programm mit Fenster, kein virtuelles Audiokabel, kein Browser-Audio. Die App hört auf die Soundkarte des Pi, dekodiert, und sendet, indem sie Audio zum Funkgerät abspielt und selbst die PTT schaltet.

Geöffnet wird mit dem Knopf **⚙ DIGIMODES** unten rechts (neben ⚙ SETUP & SYNC). Das Panel öffnet sich zwischen Display und Tasten; **die Tasten bleiben bedienbar**, Kanal und Frequenz lassen sich also weiter ändern. Der Knopf heißt dann **✕ DIGIMODES**; damit schließt du das Panel.

> **Stand:** vom Autor entwickelt und mit einem zweiten Empfänger (OpenWebRX) und Testsignalen geprüft. CW und RTTY wurden bisher mit simulierten Signalen getestet, die Erfahrung auf dem Band ist noch dünn. Rückmeldungen sind willkommen. Prüfe die Gesetze deines Landes, bevor du auf deinem Band digitale Betriebsarten sendest; die App wählt keine Frequenz für dich.

## Was du brauchst

| Modus | Programme auf dem Pi | Installation |
|---|---|---|
| FT8 | `jt9`, `ft8code`, `arecord`, `aplay` | `sudo apt install wsjtx-improved alsa-utils` (der Paketname unterscheidet sich je nach Distribution; auch `wsjtx` enthält `jt9` und `ft8code`) |
| CW | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| RTTY | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| SSTV | `arecord`, `aplay`, Python-Modul PIL | `sudo apt install alsa-utils python3-pil` |

Alles zusammen, dazu WSJT-X und JS8Call, installiert `bash install.sh --with-datamodes` (Debian-Paket `hamradio-datamodes`; groß). Der Installer fügt `alsa-utils` und `python3-pil` immer hinzu.

Prüfen: `which jt9 ft8code arecord aplay`. Ein Tab erscheint nur, wenn seine Programme gefunden werden. Nach der Installation die Seite neu laden.

Der Tab **WSPR** ist noch ein Platzhalter („controls follow in the next stage“). Er erscheint nur, wenn `wsprd` installiert ist.

## Audio und Funkgerät

- Die App nutzt das **Standard-Audiogerät des Pi** (`default`). Das muss die Soundkarte sein, die am Funkgerät hängt (dieselbe wie bei WebAudio). Mit PipeWire `default` verwenden; ein direktes `plughw:`-Gerät ist meist belegt.
- Anderes Gerät: in der `config.json` eintragen (App neu starten), zum Beispiel `"digi_ft8_in": "plughw:1,0"`. Die Schlüssel heißen `digi_ft8_in/out`, `digi_cw_in/out`, `digi_rtty_in/out`. `arecord -l`, `aplay -L` und `pactl list short sources` zeigen, was es gibt.
- Das Funkgerät auf **USB (SSB)** stellen. Alle drei Modi senden einen Audioton über den Mikrofonweg; das ist **nicht** der CW-Modus des Funkgeräts.
- Die Wiedergabelautstärke (`alsamixer` oder `wpctl`) so einstellen, dass das Signal sauber ist: keine ALC-Regelung, keine Spritzer. Weniger ist mehr.
- **Den ersten Test mit dem Antennenschalter auf Dummy** (oder an einer Dummy-Load) und einem zweiten Empfänger machen, zum Beispiel deinem OpenWebRX. Lass ihn dein eigenes Signal dekodieren, bevor du auf Sendung gehst.
- Die PTT schaltet die App. Der 30-s-Timeout bei Verbindungsverlust gilt nicht für Digimode-Sendungen (die können lang sein); der PTT-Timeout (Setup & Sync) begrenzt sie weiterhin. **Halt** beendet das Senden sofort.
- Immer nur **ein Digimode gleichzeitig** (FT8, CW, RTTY, JS8). Zuerst im laufenden Tab Stop drücken.
- **Frequenz und Kanal wählst du selbst**, mit den Tasten der WebUI. Die App stellt sie nicht ein.

## FT8

1. **Rufzeichen** und **Locator** (4 oder 6 Zeichen) eintragen, **Save** drücken, dann **Start**. Der Tab hört jetzt in 15-s-Slots.
2. Die Zeitleiste: **blau** = empfangen, **grün** = an dich gerichtet, **gelb** = von dir gesendet. Die Liste „Stations“ zeigt, wer gehört wurde. Station antippen wählt sie aus.
3. Das Dropdown „Message to the selected station“ füllt das Textfeld mit CQ, Call, Report, Report + R, RRR, RR73 oder 73. Text prüfen, **Send** drücken. Die Nachricht wartet auf den nächsten Slot mit der richtigen Parität (gerade :00/:30 oder ungerade :15/:45) und steht als „Queued“ da.
4. **Halt** bricht eine eingereihte oder laufende Sendung ab.
5. **Auto reply** (Schalter unter den Knöpfen; nach jedem Start aus): antwortet einer Station, die dich ruft, mit Rapport, R-Rapport, RR73 und 73 im richtigen Slot. Nach 60 s ohne Antwort wiederholt sie bis zu 3-mal, sie führt immer nur ein QSO, und Halt, Stop, Fehler oder ein manuelles Senden schalten sie aus. Auf fremde CQ antwortet sie nicht von selbst.
6. Die **Uhr** muss stimmen (NTP). Der Tab warnt gelb/rot, wenn sie nicht synchron ist oder mehr als 200 ms abweicht.

**CB-Rufzeichen.** FT8 ist für Amateurrufzeichen gebaut. Bei anderen Rufzeichen (CB) geht die Nachricht als „Nonstandard Call“ hinaus. Zwei Grenzen stammen vom FT8-Protokoll, nicht von der App:
- das Rufzeichen darf höchstens 11 Zeichen haben;
- zwischen zwei Nonstandard-Rufzeichen kann FT8 keinen Rapport übertragen. Die App sendet dann einen kurzen Freitext wie `CALL +28` (höchstens 13 Zeichen, dein eigenes Rufzeichen gehört nicht dazu).
Lässt sich eine Nachricht nicht genau wie getippt kodieren, sendet die App sie nicht und sagt, warum.

Das Dekodieren dauert auf dem Pi einige Sekunden, bei starken Signalen bis zu 10 s. Die Antwort an eine Station kann deshalb einen Slot später hinausgehen als mit einem PC-Programm. Stationen wiederholen ihre Nachricht, daher klappt das normalerweise.

Einstellungen in der `config.json` (alle optional): `ft8_call`, `ft8_grid` (im Tab gesetzt), `digi_ft8_txfreq` (Audiofrequenz deiner Sendung, Vorgabe 1500), `digi_ft8_txadv` (Audio so viele Sekunden früher starten, Vorgabe 0; nützlich, wenn andere dir ein gleichbleibendes DT um +0,3 melden), `digi_ft8_jt9`, `digi_ft8_code` (Pfade der Programme).

FT4 gehört nicht zum eingebauten Tab; dafür ein externes Programm nutzen (siehe [DIGIMODES_EXTERN_DE.md](DIGIMODES_EXTERN_DE.md)).

## CW

1. Rufzeichen, **WPM** (5 bis 40) und die Töne eintragen, **Save** drücken, dann **Start**.
2. **Senden:** Text tippen, **Send** drücken. Prosigns in spitzen Klammern: `<AR> <SK> <BT> <KN> <AS> <BK> <CT>`. Das Dropdown „Text template“ bietet CQ, Anruf, Rapport, QRZ?, TU 73 SK und mehr (es füllt das Feld, du drückst Send). Das Feld „DX call“ nutzen die Vorlagen. Die PTT bleibt für den ganzen Text an. Ein Sendeauftrag ist auf 2 Minuten begrenzt.
3. **TX tone** ist die Tonhöhe, mit der du sendest (Vorgabe 700 Hz). **RX tone** ist die Tonhöhe, auf die der Decoder hört. Mit „Find“ sucht die App den lautesten Ton der letzten 2 s und setzt den RX-Ton.
4. **Empfangen:** Der Decoder zeigt die Wörter, wie sie kommen, mit geschätztem Tempo und Signalabstand. Das Tempo lernt er selbst; die ersten Zeichen nach einer Pause können falsch sein. Wörter mit deinem Rufzeichen sind grün.
5. Der Decoder ist ein Hilfsmittel zum Mitlesen. Saubere, gleichmäßige Signale liest er gut; handgegebenes CW mit unregelmäßigem Rhythmus oder im Rauschen ergibt Fehler, wie bei jedem CW-Decoder.

Einen echten Tasteneingang (Paddle, Tastung des CW-Modus des Funkgeräts) gibt es nicht; der Ton geht als SSB hinaus.

## RTTY

1. Rufzeichen, **Baud** (45,45, 50 oder 75), **Low tone**, **Shift** (85, 170, 200, 425, 850) eintragen, **Save** drücken, dann **Start**. Übliche Amateureinstellung: 45,45 Baud, 170 Hz, tiefer Ton 2125 Hz.
2. **Reverse** tauscht die beiden Töne (manche Stationen senden andersherum). Bekommst du nur Müll, probiere zuerst Reverse.
3. **Find** setzt den tiefen Ton aus dem lautesten Ton der letzten 3 s (der Ruheton einer Station).
4. **Senden:** Buchstaben, Ziffern und die Zeichen `- ? : $ ! & # ( ) ' " , . / ;`. Andere Zeichen werden entfernt. Die Umschaltung Buchstaben/Ziffern wird nach jedem Leerzeichen wiederholt, damit alle Empfänger sie richtig lesen. Zeilenende und ein kurzer Mark-Ton folgen dem Text.
5. **Empfangen:** Wörter erscheinen, sobald sie dekodiert sind; die Anzeige zeigt Tempo, Signalabstand und die Zahl guter und fehlerhafter Zeichen. Schwache Signale und Fading ergeben Fehler.

## SSTV

Slow-Scan-TV: Bilder über Funk. Der Tab hat einen **Empfangsteil** (Galerie der empfangenen Bilder) und einen **Sendeteil**. Modi: Martin M1 (115 s), Martin M2 (59 s), Scottie S1 (111 s), Scottie S2 (72 s), Robot 36 (37 s), PD90 (91 s), PD120 (127 s). Der Modus eines empfangenen Bildes wird automatisch erkannt.

**Empfangen**
1. **Start** drücken. Der Tab hört zu; beginnt eine Sendung, baut sich das Bild Zeile für Zeile mit Fortschrittsbalken auf.
2. Fertige Bilder werden als PNG-Dateien auf dem Raspberry Pi gespeichert (Ordner `sstv/rx` neben `ae_5900_v2.py`) und erscheinen in der Galerie. Ein abgebrochenes Bild bleibt erhalten und ist als „incomplete“ markiert.
3. Ein Bild antippen zeigt es groß. **Download** speichert es auf dem Gerät, mit dem du im Browser arbeitest, **Delete** löscht es vom Server. **Delete all** leert die Galerie. Der Server behält höchstens 300 Bilder (die ältesten werden zuerst entfernt).
4. Der Decoder gleicht den Abstimmfehler (etwa ±100 Hz) und einen kleinen Taktunterschied zwischen den Stationen selbst aus.

**Senden**
1. **Datei wählen**: Das Bild wird auf den Server hochgeladen (bis 12 MB; die Metadaten werden entfernt und das Bild auf höchstens 1280 Pixel verkleinert). Es bleibt dort nur, bis es gesendet oder entfernt wurde, dann wird es gelöscht. Der Server sendet das Bild, nicht das Endgerät.
2. **Modus** wählen. Das Bild wird an die Größe des Modus angepasst: **Crop to fill** (zuschneiden), **Fit (black bars)** (mit schwarzen Balken) oder **Stretch** (verzerren). **Brightness**, **Contrast**, **Colour** und **B/W** verändern das Bild; **Reset** setzt sie zurück.
3. Die Vorschau zeigt das Bild so, wie der Empfänger es bekommt: Größe und Farbauflösung des Modus (Robot 36 und PD teilen die Farbe zwischen Zeilen, feine bunte Details werden weicher). Rauschen und Schwund auf der Funkstrecke zeigt sie nicht.
4. **Level** einstellen (Prozent der Vollaussteuerung, Vorgabe 80), **Send** drücken. **Halt** bricht sofort ab. Die PTT schaltet die App. Bild und Audiodatei werden gelöscht, wenn die Sendung endet oder abgebrochen wird.
5. Ein Modus wird abgelehnt, wenn seine Sendezeit nicht in den PTT-Timeout (Setup & Sync) passt.

Immer nur ein Digimode zugleich: die anderen vorher stoppen. Beim Senden pausiert der Empfang.

> **Stand:** Encoder und Decoder wurden gegeneinander und mit simuliertem Rauschen, Abstimmfehlern und Taktunterschieden geprüft, die Modus-Zeiten mit den veröffentlichten Spezifikationen verglichen. Tests mit anderen SSTV-Programmen und echten Funksignalen stehen noch aus. Bilder, die falsch aussehen, bitte mit Modus und `sstv.log` melden.

**Leistung:** Eine SSTV-Sendung ist ein gleichbleibender Ton wie FT8; siehe [SSBPOWER_DE.md](SSBPOWER_DE.md), falls das Funkgerät die Leistung nach kurzer Zeit zurückregelt.

Einstellungen in der `config.json` (optional): `digi_sstv_in`, `digi_sstv_out` (Audiogeräte, Vorgabe `default`), `sstv_level` (Prozent).

Voraussetzungen: `arecord`, `aplay` (`sudo apt install alsa-utils`) und die Python-Bildbibliothek (`sudo apt install python3-pil`).

## Tools: Testton und Burst

Beides steht unter **Setup & Sync → Tools**. Es nutzt denselben Audioweg wie die Digimodes und startet nur, wenn kein Digimode läuft.

**Testton:** ein gleichbleibender Ton, **Single tone** (Frequenz in Hz) oder **Two-tone** (700 und 1900 Hz), Pegel in % der Vollaussteuerung, Dauer in Sekunden (höchstens 15). **Test tone** startet, **Halt** bricht sofort ab. Nützlich zum Einstellen der Audiopegel, zum Abstimmen eines Antennentuners und zum Prüfen der Sendeleistung: siehe [SSBPOWER_DE.md](SSBPOWER_DE.md).

**Burst (Reichweitentests):** sendet den gewählten Ton immer wieder, z. B. 2 s Ton alle 20 s, während du mit einem zweiten Gerät herumfährst und prüfst, wo du ihn noch empfängst. Einstellungen: Tonlänge (1–10 s), Abstand (5–600 s, länger als Ton plus Rufzeichen), **Höchstdauer in Minuten** (1–720, Standard 30; danach endet der Burst von selbst) und ein optionaler Haken **Rufzeichen in CW nach jedem Ton** („DE <Call>“, aus dem Rufzeichen im CW- bzw. FT8-Tab; standardmäßig aus). Jeder Burst ist ein eigener PTT-Zyklus, dazwischen ist PTT aus. Die Statuszeile zeigt Anzahl, Zeit bis zum nächsten Burst und Restzeit.

Wichtig: Während eines Bursts sendet das Funkgerät **von selbst, ohne dass du etwas drückst**. Er läuft auf dem Server und geht weiter, wenn der Browser geschlossen wird; mit **Halt** von jedem Gerät stoppen. Nicht während der Fahrt bedienen: vor der Abfahrt starten und von einer Beifahrerin/einem Beifahrer beobachten lassen oder eine Höchstdauer passend zur Fahrt wählen. Ein Burst stoppt auch, wenn Tastensperre oder ein Funkgeräte-Menü das Senden blockiert oder ein Digimode gestartet wird. Die Rufzeichen-Option nutzen, wo Lizenz oder Vorschriften eine Kennung verlangen.

## Logs und Fehlersuche

Jeder Modus schreibt ein Log neben `ae_5900_v2.py`: `ft8.log`, `cw.log`, `rtty.log`, `sstv.log`. Der Knopf **Log** im Tab zeigt die letzten Zeilen. Bei Fehlern bitte diese Zeilen mitschicken.

| Meldung / Verhalten | Ursache und Abhilfe |
|---|---|
| Tab fehlt | Programm nicht gefunden: `which jt9 ft8code arecord aplay`, installieren, Seite neu laden |
| „Recording failed“ / „no audio“ | falsches oder belegtes Gerät: `default` nutzen, `arecord -l` prüfen; ins Log schauen |
| „Another digimode is running“ | zuerst im anderen Tab Stop drücken |
| „Message cannot be sent as typed“ | FT8 würde den Text ändern (Rufzeichen zu lang, Rapport zwischen Nonstandard-Rufzeichen nicht erlaubt); siehe CB-Rufzeichen oben |
| nichts dekodiert | Funkgerät nicht auf USB, falscher Ton, Audiopegel zu niedrig oder zu hoch; FT8: Uhr prüfen |
| andere lesen dein FT8-Signal mit großem DT | Uhr falsch, oder eine gleichbleibende Verzögerung: `digi_ft8_txadv` probieren |
| „Engine stalled - restarted“ / „restarted“ | die App hat einen hängenden Teil bemerkt und neu gestartet; bei Wiederholung das Log schicken |

Terminal der App: `journalctl --user -u ae5900.service -f` (der Name deines Dienstes kann abweichen).
