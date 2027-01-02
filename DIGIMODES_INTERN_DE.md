# Eingebaute Digimodes (FT8, CW, RTTY, PSK31, SSTV, FreeDV, WSPR)

Switch language to EN: [🇬🇧 English](DIGIMODES_INTERN.md) · Zurück zur [README](README_DE.md) · Externe Programme: [DIGIMODES_EXTERN_DE.md](DIGIMODES_EXTERN_DE.md)

FT8, CW, RTTY, PSK31, SSTV, FreeDV und WSPR laufen **direkt in der AE5900 Remote**, auf dem Raspberry Pi. Kein zweites Programm mit Fenster, kein virtuelles Audiokabel, kein Browser-Audio. Die App hört auf die Soundkarte des Pi, dekodiert, und sendet, indem sie Audio zum Funkgerät abspielt und selbst die PTT schaltet.

Geöffnet wird mit dem Knopf **⚙ DIGIMODES** unten rechts (neben ⚙ SETUP & SYNC). Das Panel öffnet sich zwischen Display und Tasten; **die Tasten bleiben bedienbar**, Kanal und Frequenz lassen sich also weiter ändern. Der Knopf heißt dann **✕ DIGIMODES**; damit schließt du das Panel. Ein laufender Modus ist markiert: Sein Tab bekommt einen grünen Rahmen und einen Punkt, und der Knopf zeigt grün „● DIGIMODES“, auch bei geschlossenem Panel.

> **Stand:** vom Autor entwickelt und mit einem zweiten Empfänger (OpenWebRX) und Testsignalen geprüft. CW und RTTY wurden bisher mit simulierten Signalen getestet, die Erfahrung auf dem Band ist noch dünn. Rückmeldungen sind willkommen. Prüfe die Gesetze deines Landes, bevor du auf deinem Band digitale Betriebsarten sendest; die App wählt keine Frequenz für dich.

## Was du brauchst

| Modus | Programme auf dem Pi | Installation |
|---|---|---|
| FT8 | `jt9`, `ft8code`, `arecord`, `aplay` | `sudo apt install wsjtx-improved alsa-utils` (der Paketname unterscheidet sich je nach Distribution; auch `wsjtx` enthält `jt9` und `ft8code`) |
| CW | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| RTTY | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| PSK31 | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| FreeDV | Bibliothek `libcodec2` (kein Programm) | `sudo apt install libcodec2-1.2` (der Paketname ist je nach Version verschieden) |
| SSTV | `arecord`, `aplay`, Python-Modul PIL | `sudo apt install alsa-utils python3-pil` |
| WSPR (standardmäßig ausgeblendet, siehe unten) | `wsprd`, `arecord`, `aplay` | `sudo apt install wsjtx-improved alsa-utils` (`wsprd` gehört zum WSJT-X-Paket) |

Alles zusammen, dazu WSJT-X und JS8Call, installiert `bash install.sh --with-datamodes` (Debian-Paket `hamradio-datamodes`; groß). Der Installer fügt `alsa-utils` und `python3-pil` immer hinzu.

Prüfen: `which jt9 ft8code arecord aplay`. Ein Tab erscheint nur, wenn seine Programme gefunden werden. Nach der Installation die Seite neu laden.

## Audio und Funkgerät

- Die App nutzt das **Standard-Audiogerät des Pi** (`default`). Das muss die Soundkarte sein, die am Funkgerät hängt (dieselbe wie bei WebAudio). Mit PipeWire `default` verwenden; ein direktes `plughw:`-Gerät ist meist belegt.
- Anderes Gerät: in der `config.json` eintragen (App neu starten), zum Beispiel `"digi_ft8_in": "plughw:1,0"`. Die Schlüssel heißen `digi_ft8_in/out`, `digi_cw_in/out`, `digi_rtty_in/out`, `digi_wspr_in/out`. `arecord -l`, `aplay -L` und `pactl list short sources` zeigen, was es gibt.
- Das Funkgerät auf **USB (SSB)** stellen. Alle drei Modi senden einen Audioton über den Mikrofonweg; das ist **nicht** der CW-Modus des Funkgeräts.
- Die Wiedergabelautstärke (`alsamixer` oder `wpctl`) so einstellen, dass das Signal sauber ist: keine ALC-Regelung, keine Spritzer. Weniger ist mehr.
- **Den ersten Test mit dem Antennenschalter auf Dummy** (oder an einer Dummy-Load) und einem zweiten Empfänger machen, zum Beispiel deinem OpenWebRX. Lass ihn dein eigenes Signal dekodieren, bevor du auf Sendung gehst.
- Die PTT schaltet die App. Der 30-s-Timeout bei Verbindungsverlust gilt nicht für Digimode-Sendungen (die können lang sein); der PTT-Timeout (Setup & Sync) begrenzt sie weiterhin. **Halt** beendet das Senden sofort.
- Immer nur **ein Digimode gleichzeitig** (FT8, CW, RTTY, PSK31, FreeDV, JS8). Zuerst im laufenden Tab Stop drücken.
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

## PSK31

PSK31 ist ein langsamer Tastatur-Modus (31 Baud, rund 60 Hz breit), der auf Kurzwelle beliebt ist; **PSK63** ist doppelt so schnell. Die App sendet und dekodiert **BPSK31 und BPSK63** selbst.

1. Rufzeichen eintragen, **PSK31** oder **PSK63** wählen, den **Ton** (Audiofrequenz, Vorgabe 1000 Hz) einstellen und **Save** drücken, dann **Start**.
2. **Find** setzt den Ton aus dem stärksten Signal der letzten 3 s. Der Decoder sucht das Signal auch selbst im Bereich ±35 Hz um den eingestellten Ton und folgt kleinen Abweichungen (**Follow frequency**; bei einem sehr vollen Band ausschalten). Die Anzeige zeigt die tatsächliche Frequenz, die Signalstärke und die Zahl guter und fehlerhafter Zeichen.
3. **Senden:** Groß- und Kleinbuchstaben, Ziffern und die üblichen Satzzeichen (ASCII). Andere Zeichen werden entfernt. Das Signal beginnt mit etwa einer Sekunde Leerlauf und endet mit einem kurzen Träger. Textbausteine füllen zuerst das Feld; gesendet wird erst mit **Send**.
4. **Empfangen:** Wörter erscheinen, sobald sie dekodiert sind (blau), Wörter mit deinem Rufzeichen grün, dein eigener Text gelb. Am Ende einer Aussendung kann Rauschen ein paar Zufallszeichen erzeugen, wie bei jedem PSK31-Programm.
5. Nimm einen niedrigen Audiopegel: PSK31 ist ein linearer Modus, ein verzerrtes Signal ist breit und stört die Nachbarn. Zuerst an einer Dummy Load prüfen.

Log: `psk.log` (Knopf **Log**). Einstellungen in der `config.json`: `psk_call`, `psk_tone`, `psk_baud` (`31` oder `63`), `psk_afc`, `digi_psk_in`, `digi_psk_out`.

> **Getestet:** Encoder und Decoder gegeneinander mit Rauschen (bis etwa 5 dB in 2,5 kHz), einem Abstimmfehler bis 25 Hz und einem Taktfehler von ±300 ppm. Tests gegen andere PSK31-Programme und auf Sendung stehen noch aus.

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

## FreeDV

FreeDV ist ein digitaler **Sprach**-Modus: Deine Sprache wird komprimiert, als schmales digitales Signal durch den SSB-Audiopfad gesendet und von der Gegenstation wieder dekodiert. Es klingt anders als analoges SSB (etwas „roboterhaft“), bleibt aber bei deutlich schwächeren Signalen verständlich. Die App nutzt die Systembibliothek `libcodec2` direkt. Der Tab erscheint, wenn die Bibliothek gefunden wird (`sudo apt install libcodec2-1.2`; der Paketname ist je nach Version verschieden, der Installer kümmert sich darum).

1. **Modus** wählen (beide Stationen müssen denselben benutzen) und **TX level** einstellen, **Save** drücken, dann **Start**.
   - **700D** ist die übliche Wahl, **700E** ist robuster gegen Fading, **700C**, **1600** und **800XA** sind ältere oder spezielle Modi.
2. **Senden:** Mikrofon auf der Webseite wie gewohnt starten und PTT drücken (oder VOX nutzen). Deine Stimme geht als FreeDV-Signal hinaus statt als analoge Sprache. Die Anzeige zeigt **active**, solange das Mikrofon läuft, und **sending**, solange das Funkgerät sendet.
3. **Empfangen:** **Listen** drücken. Die Sprache empfangener FreeDV-Stationen wird dekodiert und abgespielt; die Anzeige zeigt **in sync** und die Signalqualität. „Listen“ muss in den Einstellungen eingeschaltet sein; der Tab weist darauf hin, wenn es aus ist.
4. **TX-Pegel:** Die Vorgabe von 30 % ist ein Startwert. An der Dummy Load mit Leistungsmesser prüfen: Das Funkgerät darf keine ALC-Wirkung zeigen und muss in seiner Leistungsgrenze bleiben (das Signal ist ein gleichmäßiges Tongemisch, keine Sprachspitze).
5. **Silence when there is no signal** schaltet die Ausgabe stumm, bis ein Signal synchron ist. Bei 800XA fehlt dadurch die erste Sekunde einer Aussendung (1600: 0,4 s), weil diese Modi im Rauschen kurz falschen Sync melden.

Halbduplex: Senden und Empfangen wechseln sich ab. Nicht enthalten: 2400A/2400B (FM-Modi mit 48-kHz-Modem) und 2020 (braucht LPCNet).

> **Regeln:** Bitte prüfe die aktuellen Regeln deines Landes. Oft sind nur wenige Kanäle für Digimodes vorgesehen. Auf jedem anderen Kanal zuerst fragen, ob die Frequenz frei ist, dein Rufzeichen nennen und den folgenden Test ankündigen.

Einstellungen in der `config.json`: `freedv_mode`, `freedv_level`, `freedv_squelch`.

### RADE (optional)

**RADE** (Radio Autoencoder) ist der neuronale Sprachmodus des FreeDV-Projekts, hier als **RADE V1** und **RADE V2**. RADE steckt **nicht** in `libcodec2`: Die Programme von [rade_c](https://github.com/freedv/rade_c) (BSD-2-Clause) baust du einmal selbst. Ohne sie ändert sich nichts, die Modi werden dann einfach nicht angeboten.

| | RADE V1 | RADE V2 |
|---|---|---|
| Signalbreite | etwa 1,5 kHz | etwa 820 Hz |
| Schwache Signale | gut | etwa 2 dB besser |

Die Angaben zu V2 stammen vom FreeDV-Projekt ([Ankündigung](https://freedv.org/rade-v2-release/)). **V1 und V2 verstehen sich nicht**: Beide Stationen müssen dasselbe wählen.

**Tipp:** RADE klingt am besten mit einem guten Mikrofon in ruhiger Umgebung.

**Voraussetzung:** Raspberry Pi 4 oder neuer (ein Pi 3 wurde nicht getestet und ist vermutlich zu langsam). Auch für FreeDV allgemein dürfte ein Pi 4 die bessere Wahl sein. Der Bau braucht Internet (er lädt die Opus-Bibliothek) und dauert eine Weile.

```bash
sudo apt install git cmake build-essential autoconf automake libtool
cd ~
git clone https://github.com/freedv/rade_c
cd rade_c && git checkout v2.0.0
mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Release ..
make -j2
```

Für `v2.0.0` ist die App gemacht. **rade_c schon früher gebaut?** Prüfen mit `~/rade_c/build/src/rade_tx_iq --help`: Steht dort `--v2`, ist nichts zu tun. Sonst: `cd ~/rade_c && git fetch --tags && git checkout v2.0.0 && cmake -S . -B build && cmake --build build -j2`.

Danach die AE5900 Remote neu starten, im FreeDV-Tab **RADE V1** oder **RADE V2** wählen, **Save** und **Start** drücken.

- Gesucht wird in `~/rade_c/build/src` und in `rade_c/build/src` im Programmordner. Anderer Ort (oder Server läuft unter einem anderen Benutzer): `"rade_path": "/voller/pfad/zu/rade_c/build/src"` in der `config.json`.
- Test ohne Funkgerät mit einer WAV-Datei (16 kHz, mono, 16 Bit): `arecord -r 16000 -c 1 -f S16_LE -d 30 ~/test.wav`, dann im Programmordner `python3 ae_rade.py ~/test.wav` (für V2: `python3 ae_rade.py ~/test.wav v2`) und `aplay rade_test_out.wav`.
- Verzögerung mit V1: etwa 2 Sekunden vom Sprechen bis zum Hören (gemessen mit zwei Pi 4).
- Nach dem Loslassen der PTT sendet RADE zuerst ein Ende-Signal, die PTT fällt deshalb etwas später (bis etwa 1,5 s).
- Schnauben oder ein Bart am Mikrofon können als kurze stimmenähnliche Laute ankommen: Der Codec macht aus allem „Sprache“.
- „Silence when there is no signal“ und die CPU-Anzeige gelten nicht für RADE.

## WSPR

> **WSPR ist standardmäßig ausgeblendet.** WSPR ist für lizenzierte Funkamateure gedacht (Standard-Rufzeichen, feste Leistungsstufen). Um den Tab anzuzeigen, setze `"digi_wspr_enable": true` in der `config.json` und lade die Seite neu.

WSPR (Weak Signal Propagation Reporter) sendet ein sehr schmales Signal (6 Hz) in **2-Minuten-Slots**, die bei jeder **geraden UTC-Minute** beginnen. Es ist für langsame Ausbreitungstests mit kleiner Leistung gedacht.

**Empfang:** Nach **Start** nimmt die App von jedem Slot die ersten 114 s auf und dekodiert sie mit `wsprd`; das Ergebnis erscheint etwa 2 Minuten nach dem Beginn des Slots. Jede Zeile zeigt Zeit (UTC), SNR, DT, Frequenz, Drift, Rufzeichen, Locator und Leistung in dBm. Trägst du **Dial (MHz)** ein, zeigt die Liste die volle Frequenz, sonst die Tonfrequenz in Hz. Der Dial-Wert dient nur dieser Anzeige, die App stellt das Funkgerät nicht ein.

**Senden:** Die Nachricht entsteht aus **Rufzeichen, Locator und Leistung** (sind die WSPR-Felder leer, werden Rufzeichen und Locator vom FT8-Tab genommen). Zwei Möglichkeiten:
- **Transmit in next slot (once)** sendet einmal im nächsten 2-Minuten-Slot.
- **TX share** sendet in diesem Prozentsatz aller Slots, zufällig gewählt (0 % = nur hören). **Halt** bricht eine Sendung sofort ab und setzt den Anteil wieder auf 0 %.

Eine Sendung beginnt 1 s nach der geraden Minute und dauert etwa 111 s **ohne Pause**. Der PTT-Timeout in Setup & Sync muss deshalb mindestens 117 s betragen (Vorgabe 300 s), sonst verweigert die App das Senden. Nimm eine Dummy-Load oder einen niedrigen **Audio level** (Vorgabe 60 %) und beobachte die Temperatur des Funkgeräts: Das ist eine lange, durchgehende Sendung. WSPR braucht eine auf etwa 1 s genaue Uhr (NTP, siehe FT8).

**Rufzeichen:** WSPR kann nur Standard-Rufzeichen senden: höchstens 6 Zeichen mit einer Ziffer als 2. oder 3. Zeichen, zum Beispiel `DL1ABC`, `K1ABC`, `OE3XYZ`, außerdem zusammengesetzte wie `DL1ABC/P` oder `PJ4/K1ABC` (die werden ohne Locator gesendet). **CB-Rufzeichen wie `15GZ62` lassen sich nicht senden**, WSPR hat dafür kein Format. Der Tab zeigt dann „Not transmitting: ...“. Der Empfang ist nicht betroffen: Alles, was `wsprd` dekodiert, wird angezeigt.

Die Spots bleiben auf deinem Pi; es wird nichts zu wsprnet.org hochgeladen. Das Log ist `wspr.log` (Knopf **Log**). Einstellungen in `config.json`: `digi_wspr_in`, `digi_wspr_out` (Soundgeräte, wie bei den anderen Modi), `digi_wspr_txfreq` (Tonfrequenz des Signals, Vorgabe 1500 Hz), `wspr_wide` (`1` = ±150 Hz um die Mitte dekodieren statt ±100 Hz), `wspr_deep` (`1` = tiefere Suche, Vorgabe).

> **Getestet:** Der Encoder erzeugt für alle Nachrichtentypen genau dieselben Symbole wie das Referenzprogramm von WSJT-X (`wsprsim`), und `wsprd` dekodiert die eigenen Testsignale der App bis etwa -20 dB. Tests über Funk und mit dem Funkgerät stehen noch aus.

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
