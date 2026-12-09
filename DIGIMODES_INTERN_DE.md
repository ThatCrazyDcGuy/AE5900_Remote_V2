# Eingebaute Digimodes (FT8, CW, RTTY)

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

Prüfen: `which jt9 ft8code arecord aplay`. Ein Tab erscheint nur, wenn seine Programme gefunden werden. Nach der Installation die Seite neu laden.

Die Tabs **SSTV** und **WSPR** sind Platzhalter („controls follow in the next stage“). Sie erscheinen nur, wenn das passende externe Programm installiert ist.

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

## Testton

Die Zeile **Test tone** unten im Digimodes-Panel sendet einen gleichbleibenden Ton über denselben Audioweg wie die Digimodes: **Single tone** (Frequenz in Hz) oder **Two-tone** (700 und 1900 Hz), Pegel in % der Vollaussteuerung, Dauer in Sekunden (höchstens 15). **Test** startet, **Halt** bricht sofort ab. Nützlich zum Einstellen der Audiopegel, zum Abstimmen eines Antennentuners und zum Prüfen des Leistungsverhaltens. Der Testton läuft nicht, solange ein Digimode läuft, die Tastensperre aktiv ist oder ein Geräte-Menü offen ist. Das Audiogerät lässt sich mit `digi_tt_out` in der `config.json` ändern (Vorgabe `default`). Warum Dauertöne nur einen Teil der Nennleistung erreichen können, steht in [SSBPOWER_DE.md](SSBPOWER_DE.md).

## Logs und Fehlersuche

Jeder Modus schreibt ein Log neben `ae_5900_v2.py`: `ft8.log`, `cw.log`, `rtty.log`. Der Knopf **Log** im Tab zeigt die letzten Zeilen. Bei Fehlern bitte diese Zeilen mitschicken.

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
