# Änderungsübersicht

English: [CHANGELOG.md](CHANGELOG.md) · Zurück zur [README_DE](README_DE.md)

Aktualisieren immer mit `git pull`, danach das Programm neu starten.

Hinweis: Einige Versionsbezeichnungen in älteren Einträgen wurden korrigiert (der Datumsteil ist TTMMJJ).

### V-020127 WXS (aktuell)

Gewitter- und Sturmanzeige.

1. Neu: Unter dem S-Meter zwei Anzeigen mit je drei Balken (grün / gelb / rot) für **Gewitter** (TS) und **Wind** (WS), Vorhersage für die nächsten 6 Stunden (neue Datei `ae_weather.py`). Locator unter Setup & Sync eintragen (leer = FT8-Locator), am besten 6-stellig. Ohne Locator erscheint nichts; pro Gerät abschaltbar.
2. Gewitter: rot = in den nächsten 2 Stunden vorhergesagt, gelb = in 3 bis 6 Stunden oder gewitteranfällige Luft. Wind: gelb ab 50 km/h, rot ab 75 km/h Böen. Leere Balken = keine Daten.
3. **Keine Blitzortung** und kein Ersatz für den Blitzschutz. Wetterdaten von [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0, gratis nur nicht-kommerziell); der Server braucht dafür Internet und übermittelt die Koordinaten des Locators an Open-Meteo.

### V-020127 SSL

Sperrliste für den Suchlauf.

1. Neu: Setup & Sync → **Scan does not stop on CH**. Auf den eingetragenen Kanälen (z. B. `13, 14`) hält S-SCAN bei einem Signal nicht an, sondern sucht weiter. Gedacht für Dauerträger, etwa um 27,120 MHz. Die Kanäle werden weiterhin kurz durchlaufen; Multi-Watch ist nicht betroffen. Leeres Feld = wie bisher.
2. Doku: Tipp zu Mikrofon und Umgebung bei RADE.

### V-271226 RV2

RADE V2, und kein Rogerbeep bei Digimodes.

1. Neu (optional): FreeDV-Modus **RADE V2** auf dem Albrecht AE-5900, zusätzlich zu RADE V1. Er ist schmaler (etwa 820 Hz) und empfängt laut FreeDV-Projekt etwa 2 dB schwächere Signale. Er braucht `rade_c` v2.0.0 oder neuer: siehe [DIGIMODES_INTERN_DE.md](DIGIMODES_INTERN_DE.md#rade-optional). V1 und V2 verstehen sich nicht.
2. Korrektur: Kein Rogerbeep, solange FreeDV oder JS8 läuft (er ging am FreeDV-Encoder vorbei hinaus).

### V-251226 RDF

RADE V1 in FreeDV und weniger Verzögerung im Sendeweg.

1. Neu (optional): FreeDV-Modus **RADE V1**, der neuronale Sprachmodus des FreeDV-Projekts (neue Datei `ae_rade.py`). Er braucht die selbst gebauten Programme von [rade_c](https://github.com/freedv/rade_c) und einen **Raspberry Pi 4 oder neuer**: siehe [DIGIMODES_INTERN_DE.md](DIGIMODES_INTERN_DE.md#rade-optional). Ohne rade_c ändert sich nichts.
2. Neu (RADE): Beim Loslassen der PTT wird zuerst das Ende-Signal gesendet, die PTT fällt deshalb etwa 0,5 bis 1,5 s später. PTT-Timeout und Not-Abschaltung schalten weiterhin sofort ab.
3. Änderung: Noch wartendes Sende-Audio wird nach jedem Loslassen der PTT und beim Start und Stopp von FreeDV verworfen, damit sich keine Verzögerung aufbaut.

Getestet auf zwei Anlagen des Autors (Raspberry Pi 4, im Keller, auch mit schwachem Signal): etwa 2 s Verzögerung. Noch nicht über eine echte HF-Strecke getestet und nicht auf einem Pi 3.

### V-211226 OPT

Feinschliff: Tastenfeedback, deutlichere Anzeige des laufenden Digimodes, zwei Korrekturen und eine Webseite.

1. Neu (Tastenfeedback): Setup & Sync → „Key feedback on this device“ mit **off / short / strong**. Das Handy vibriert kurz, wenn eine Taste gedrückt wird (15 ms oder 40 ms). Die Einstellung wird pro Gerät und Browser gespeichert, ist standardmäßig aus und reagiert nur auf Touch (nicht auf die Maus). Sie funktioniert unter Android (Chrome, Firefox); Apple-Browser (iPhone/iPad) erlauben Webseiten keine Vibration, die Einstellung weist dort darauf hin.
2. Neu (Digimodes): Ein laufender Digimode wird jetzt markiert. Sein Tab bekommt einen grünen Rahmen und einen kleinen grünen Punkt, auch wenn ein anderer Tab angezeigt wird, und die Taste **DIGIMODES** wird grün mit Punkt („● DIGIMODES“), sobald irgendein Modus läuft, auch bei geschlossenem Panel. Neuer Endpoint `/api/digi/active`, alle 2 s abgefragt; er deckt JS8, FT8, CW, RTTY, PSK31, FreeDV, SSTV und WSPR ab.
3. Korrektur (Digimode-Tabs): Die Tasten Start und Stop flackerten (die Taste, die gesperrt sein sollte, war kurz frei). Die allgemeine Tastenverwaltung gab mit jeder Statusmeldung des Funkgeräts jede Taste mit `onclick` frei, auch die Tasten des Digimode-Panels, und der Tab sperrte sie beim nächsten Sekunden-Poll wieder. Das Digimode-Panel ist jetzt von dieser Verwaltung ausgenommen; nur der Tab setzt den Zustand seiner Tasten. Gefunden mit einer Bildschirmaufnahme des Autors; in einer Browser-Simulation nachgestellt und geprüft.
4. Korrektur (Passwortmanager): Browser wie Brave boten beim Antippen eines Textfelds im Digimode-Panel gespeicherte Zugangsdaten an („Kein Nutzername“ mit den Passwortpunkten), weil die Seite Passwortfelder ohne Benutzernamenfeld hat und der Browser sie dem nächsten Textfeld zuordnete. Das Anmeldefenster und „Passwort ändern“ haben jetzt ein verstecktes Benutzernamenfeld, und die Textfelder der Digimode-Tabs sind mit `autocomplete="off"` markiert (auch mit den Ignorier-Markierungen von Bitwarden, 1Password und LastPass). Im Seitenaufbau geprüft; wie ein bestimmter Browser reagiert, muss am Gerät ausprobiert werden.
5. Neu (Webseite): Das Projekt hat jetzt eine Webseite mit der Anleitung und allen Dokumenten auf Deutsch und Englisch: https://thatcrazydcguy.github.io/AE5900_Remote_V2/de/index.html

### V-141226 DFV

FreeDV und eine Korrektur für springende Digimode-Anzeigen.

1. Neu (Digimodes): **FreeDV**-Tab (neue Datei `ae_freedv.py`). Digitale Sprache über den SSB-Audiopfad: Deine Stimme vom Browser-Mikrofon wird als FreeDV-Signal gesendet, die Sprache empfangener FreeDV-Stationen wird dekodiert und über den normalen **Listen**-Stream wiedergegeben. Modi **700D** (Vorgabe), **700E**, **700C**, **1600** und **800XA**; im Tab lassen sich der TX-Pegel (Vorgabe 30 %) und eine optionale Stille ohne Signal einstellen. Der Tab zeigt, ob das Funkgerät synchron ist, die Signalqualität und die CPU-Last. Er nutzt die Systembibliothek `libcodec2` direkt (keine Zusatzprogramme, kein Compiler) und erscheint nur, wenn die Bibliothek installiert ist. Halbduplex mit PTT wie gewohnt; VOX funktioniert. Immer nur ein Digimode gleichzeitig (auch mit FreeDV). 2400A/2400B (FM-Modi mit 48-kHz-Modem) und 2020 (braucht LPCNet) sind nicht enthalten. Getestet mit aufgenommener Sprache durch die ganze Kette (alle fünf Modi) und auf drei Anlagen des Autors; die Feineinstellung des TX-Pegels am eigenen Funkgerät bleibt dir überlassen (erst Dummy Load und Leistungsmesser). Der Tab enthält einen kurzen Hinweis, vor der Nutzung die Regeln des eigenen Landes zu prüfen.
2. Änderung (Stille bei FreeDV): Die FSK-Modi 1600 und 800XA melden im Rauschen hin und wieder kurz ein falsches „Sync“. Die Sprache wird deshalb erst nach einer Mindestzeit ununterbrochenen Syncs freigegeben (800XA 1,0 s, 1600 0,4 s). In 240 s reinem Rauschen blieb die Stummschaltung bei beiden Modi geschlossen. Die Folge: Die erste Sekunde einer 800XA-Aussendung fehlt. Die Stille lässt sich im Tab abschalten.
3. Korrektur (Digimode-Tabs): Die Anzeigen mit wechselndem Inhalt (Statuszeile, die Zeile mit dem gerade empfangenen Wort bei CW/RTTY/PSK31, die FreeDV-Information) haben jetzt eine feste Höhe. Vorher schoben sie alles darunter um 15 bis 80 Pixel nach unten, sobald etwas empfangen wurde, und die PTT-Taste wanderte mit. Gemessen auf drei Bildschirmbreiten: Die Verschiebung beträgt jetzt in allen für den Test verfügbaren Tabs (CW, RTTY, PSK31, FreeDV, SSTV) 0 px; die Tabs JS8, FT8 und WSPR verwenden dieselbe Regel für ihre Statuszeile.
4. Änderung (Installer): `install.sh` installiert zusätzlich die Bibliothek `libcodec2` (der Paketname ist je nach Debian-Version verschieden), wenn die Distribution sie hat.
5. Änderung (`.gitignore`): `ae_freedv.py` gehört zum Repository.

### V-131226 CLU

Jahresendputz.

1. Neu (Digimodes): WSPR-Tab, in die App eingebaut (neue Datei `ae_wspr.py`). Empfang: 2-Minuten-Slots zu geraden UTC-Minuten, dekodiert mit `wsprd`; die Liste zeigt Zeit, SNR, DT, Frequenz (mit dem optionalen „Dial“-Wert), Drift, Rufzeichen, Locator und Leistung. Senden: eigener Encoder und 4-FSK-Synthese für alle WSPR-Nachrichtentypen, einmal im nächsten Slot oder als Anteil der Slots (TX share, zufällig); 111 s am Stück, der PTT-Timeout muss also mindestens 117 s betragen. Halt bricht sofort ab und setzt den Anteil auf 0 %. Gesendet werden können nur Standard-Rufzeichen (zum Beispiel DL1ABC); CB-Rufzeichen wie 15GZ62 werden mit Erklärung abgelehnt. Der Encoder liefert für alle Nachrichtentypen dieselben Symbole wie das WSJT-X-Referenzprogramm, und `wsprd` dekodiert die eigenen Testsignale der App bis etwa -20 dB; Tests über Funk stehen noch aus. Braucht `wsprd` (Paket wsjtx-improved) und alsa-utils. Kein Upload zu wsprnet.org. Solange WSPR läuft, lässt sich kein anderer Digimode, Testton oder Burst starten, und umgekehrt.
2. Aus der Weboberfläche entfernt (nicht gelöscht, im Code ausgeklammert): die Taste SUPER SYNC. Sie stammt aus der Anfangszeit, als das starke Polling die Anzeige verschieben konnte. Der Text ist aus der README und den Handbüchern entfernt.
3. Korrektur (Setup & Sync): Der Knopf „⚙ DIGIMODES“ sitzt jetzt auf allen Bildschirmgrößen genau auf einer Linie mit „⚙ SETUP & SYNC“ (vorher auf den meisten Handys ein paar Pixel tiefer).
4. Korrektur (Audiotasten): Die Texte der Tasten für RX-Audio und TX-Mikrofon brechen um, statt auf schmalen Displays über die Taste hinauszuragen (zwei Tasten nebeneinander).
5. Korrektur (Handbücher DE/EN/FR/PL): Die Tasten P1–P4 kommen nicht mehr vor; die vierte Reihe heißt „Modulation (FM AM USB LSB)“, die Modulations-Schnellwahl. Die Einträge P-Label und Super Sync sind entfernt.
6. Änderung (FT8): `jt9` bekommt jetzt dein Rufzeichen (`-c`) und das Rufzeichen der Station, mit der du sprichst (`-x`). Die Hash-Rufzeichen eines QSO (zum Beispiel `<15GZ62>`) erscheinen im Klartext, wie in WSJT-X. Stationen, mit denen du nicht im Kontakt bist, können weiterhin als `<...>` erscheinen. Die Stationsliste zeigt außerdem den Locator, wenn die Station einen gesendet hat (CB-Rufzeichen senden in FT8 keinen).
7. Neu (Digimodes): PSK31-Tab, in die App eingebaut (neue Datei `ae_psk.py`), neben RTTY. BPSK31 und BPSK63 mit dem Standard-Varicode (Tabelle aus dem fldigi-Quellcode übernommen und geprüft), Text → PSK31 über die Soundkarte im USB-Modus und PSK31 → Text mit eigenem Decoder: automatische Suche des Signals im Bereich ±35 Hz um den eingestellten Ton, Frequenznachführung (abschaltbar), Symboltakt-Rückgewinnung. Bedienung wie CW/RTTY: Call, Ton mit „Find“, Textbausteine, empfangene Wörter blau, dein Call grün, eigener Text gelb; Log `psk.log`. Braucht nur `alsa-utils`. Mit simulierten Signalen getestet (Rauschen bis etwa 5 dB in 2,5 kHz, Abstimmfehler bis 25 Hz, Taktfehler ±300 ppm); Tests auf Sendung stehen noch aus. Immer nur ein Digimode gleichzeitig (auch mit dem neuen Tab).
8. Änderung (WSPR): Der WSPR-Tab ist standardmäßig ausgeblendet, weil WSPR für lizenzierte Funkamateure gedacht ist (Standard-Rufzeichen, feste Leistungsstufen, die die AE-5900 nicht einstellen kann). Einschalten mit `"digi_wspr_enable": true` in der `config.json`, danach die Seite neu laden. Das Modul selbst ist unverändert.
9. Neu (Logbuch): Setup & Sync → **Logbook**. Eine QSO-Liste auf dem Pi (Datei `logbook.json`, gehört nicht ins Repository): Datum und Zeit (UTC), Rufzeichen, Name, QTH, Locator, CB-Kanal, Frequenz, Modus, RST gegeben/erhalten, Notiz, QSL gesendet/erhalten. Kanal, Frequenz, Modus und Zeit werden vom Funkgerät vorbelegt; **Neu**, **Bearbeiten**, **Löschen**, Suche; ein Hinweis, wenn dasselbe Rufzeichen in den letzten 24 Stunden schon geloggt wurde. In jedem Digimode-Tab öffnet der Knopf **+ Log QSO** das Logbuch mit den Daten des Tabs (FT8/JS8: die gewählte Station mit Locator und SNR; CW/RTTY/PSK31: das DX-Call-Feld mit RST 599). Export als **ADIF** (für Logprogramme der Funkamateure; CB-Kanal im privaten Feld `APP_AE5900_CHANNEL`, kein BAND, weil ADIF kein 27-MHz-CB-Band kennt) und als **CSV** (öffnet in Excel/LibreOffice). Die Datei wird sicher geschrieben (Sicherung `logbook.json.bak`).

### V-111226 DTV

1. Neu (Digimodes): SSTV-Tab, in die App eingebaut. Empfang: automatische Modus-Erkennung (Martin M1/M2, Scottie S1/S2, Robot 36, PD90, PD120), das Bild baut sich Zeile für Zeile auf, fertige Bilder werden auf dem Server gespeichert und in einer Galerie gezeigt. Ein Tipp öffnet ein Bild groß; Download speichert es auf dem Gerät, mit dem du im Browser arbeitest, Delete löscht es vom Server, Delete all leert die Galerie (es bleiben höchstens 300 Bilder). Senden: ein Bild auf deinem Gerät wählen, es wird auf den Server hochgeladen, an den Modus angepasst (zuschneiden, schwarze Balken oder verzerren), Helligkeit/Kontrast/Farbe/S-W einstellbar, mit Vorschau, wie der Empfänger es bekommt. Der Server sendet das Bild (Audio + PTT) und löscht es samt Audiodatei, wenn die Sendung endet oder abgebrochen wird. Ein Modus wird abgelehnt, wenn er nicht in den PTT-Timeout passt. Neue Datei: ae_sstv.py; braucht alsa-utils und python3-pil. Encoder und Decoder wurden gegeneinander getestet (Rauschen, Abstimmfehler, Taktunterschied); Tests mit anderen SSTV-Programmen und echten Funksignalen stehen noch aus.
2. Neu (Installer): Option `--with-datamodes` installiert das Debian-Paket `hamradio-datamodes` (WSJT-X mit jt9/ft8code, JS8Call, fldigi, QSSTV und mehr; groß). `alsa-utils` und `python3-pil` werden jetzt immer installiert.
3. Änderung (Dokumentation): Abschnitt SSTV in DIGIMODES_INTERN.md / _DE.md; der SSTV-Tab ist kein Platzhalter mehr.
4. Neu (Setup & Sync → Tools): Der Testton ist aus dem Digimodes-Panel in den neuen Abschnitt „Tools“ umgezogen. Neu dort: **Burst**-Modus für Reichweitentests (Ton von 1–10 s alle 5–600 s, z. B. bei der Fahrt mit einem zweiten Gerät). Die Höchstdauer ist einstellbar (1–720 min, Standard 30); optional Rufzeichen in CW nach jedem Ton (Haken, standardmäßig aus); jeder Burst ist ein eigener PTT-Zyklus; er läuft auf dem Server bis zum Ablauf der Zeit oder bis Halt und stoppt, wenn Tastensperre oder ein Menü das Senden blockiert. Solange Testton oder Burst läuft, kann kein Digimode gestartet werden.

### V-091226 DGP

1. Änderung (Digimode-PTT): Solange ein Digimode-Programm (JS8Call, WSJT-X über CAT „T 1“ oder den TX-curl-Befehl) PTT hält, gilt der 30-s-Timeout bei Verbindungsverlust nicht mehr, weil einzelne Frames viel länger dauern können (JS8 Slow 30 s, WSPR 110 s). Obergrenze bleibt der PTT-Timeout im Setup. Sicherheit: Bricht die CAT-Verbindung des Programms ab, während es PTT hält, wird PTT sofort gelöst.
2. Änderung (CAT, Frequenzbefehl F): Die Frequenz wird nicht mehr ins Funkgerät getippt, solange es sendet, die Tastensperre aktiv ist oder ein Geräte-Menü offen bzw. belegt ist. Das anfragende Programm bekommt eine Fehlerantwort (RPRT -1) statt einer stillen falschen Frequenz.
3. Neu (Digimodes, Stufe 2): Button „⚙ DIGIMODES“ rechts von „⚙ SETUP & SYNC“. Er ist ein Schalter: Der Tastenbereich wird ausgeblendet und unter dem Display erscheint ein Digimode-Panel (PTT bleibt sichtbar); „◀ KEYS“ schaltet zurück. Das Panel prüft und bietet Tabs nur für Programme, die auf dem Pi gefunden werden (JS8: js8call; FT8: wsjtx oder jt9; WSPR: wsprd oder wsjtx; SSTV: qsstv oder slowrx). JS8Call wird auch unter dem Namen „JS8Call“ (Großbuchstaben, wie in der GitHub-Version) gefunden; ein AppImage oder anderer Pfad lässt sich in der config.json als „digi_js8_path“ eintragen. Ohne Programm erscheint ein Installationshinweis. Die Tabs haben noch keine Bedienelemente; sie folgen in den nächsten Stufen.
4. Neu (Digimodes, Stufe 3): JS8-Tab. Der Tab startet und stoppt JS8Call ohne Fenster (QT_QPA_PLATFORM=offscreen), verbindet sich mit dessen JSON-API und zeigt Frequenz, Offset, Geschwindigkeit, empfangene Nachrichten und die Stationsliste. Du kannst Text senden (Enter oder Send), ein CQ senden, die Sendung abbrechen (Halt), Tune auslösen und die Geschwindigkeit ändern. Ein Tipp auf eine Station trägt deren Rufzeichen ins Textfeld ein. Senden und Tune werden abgelehnt, solange die Tastensperre aktiv ist oder ein Geräte-Menü offen ist. Neue Datei: ae_js8.py (zusammen mit den anderen Dateien kopieren). Nötige JS8Call-Einstellungen (File > Settings > Reporting): „TCP Server“ aktivieren mit Port 2241 (oder „digi_js8_port“ in der config.json setzen) und „TCP Max Connections“ mindestens 2; CAT: Hamlib NET rigctl 127.0.0.1:4532, PTT-Methode CAT mit dem Befehl curl -s http://127.0.0.1:5000/api/cmd/TX?state=%1 . Es läuft immer nur ein Digimode-Programm. Die Konsolenausgabe des Programms landet in js8call.log. Schnellbefehle: Nach dem Antippen einer Station tragen die zwei Dropdowns „Ask the station ...“ (SNR?, GRID?, INFO?, STATUS?, HEARING?, QSL?, AGN?, HW CPY?) und „Reply ...“ (SNR mit gemessenem Wert, GRID mit eigenem Grid, ACK, NACK, RR, QSL, YES, NO, FB, 73, SK) „RUFZEICHEN BEFEHL“ ins Textfeld ein. Gesendet wird erst mit Send. Auf Desktop und im Querformat ist das Panel so breit wie das Display. Farben der Zeitleiste (als gemeinsames Schema für alle Digimode-Tabs gedacht): empfangen = blau, von dir gesendet = gelb (wird beim Drücken von Send in die Liste kopiert, mit „TX“ markiert; das Programm meldet den gesendeten Text nicht zurück), an dich gerichtet = grün. Die Einstellungen der Programme (Rufzeichen, Grid, Audio, CAT) werden in den Programmen selbst vorgenommen: Jedes Programm vor der Nutzung hier einmal für sich starten und einrichten.
5. Neu (Digimodes, Stufe 4): FT8-Tab ohne WSJT-X. Die App empfängt mit `jt9` (jeder 15-s-Slot, Aufnahme per `arecord`) und sendet mit `ft8code` plus eigener GFSK-Synthese (`aplay`), damit gehen auch CB-Rufzeichen. Installation: `sudo apt install wsjtx-improved alsa-utils`. Im Tab Rufzeichen und Locator eintragen, Start drücken. Empfang in denselben Farben wie die anderen Tabs; Antippen einer Station wählt sie aus, das Dropdown trägt Rapport, R-Rapport, RRR, RR73, 73 oder CQ ins Textfeld ein. Send reiht die Nachricht im nächsten Slot mit passender Gerade/Ungerade ein, Halt bricht ab. Audiogeräte: `digi_ft8_in`/`digi_ft8_out` in config.json (Vorgabe `default`, nötig mit PipeWire). Immer nur ein Digimode-Programm/Tab gleichzeitig. Bisher nur mit simulierten Programmen getestet: erste Sendungen mit dem Antennenschalter auf Dummy. Auto-Antwort (Schalter im Tab, nach dem Start immer aus): antwortet Stationen, die dich rufen, mit Rapport, R-Rapport, RR73 und 73 im richtigen Slot; wiederholt bis zu 3-mal nach 60 s ohne Antwort; immer nur ein QSO; Halt, Stop, ein Fehler oder ein manuelles Senden schalten sie aus. Alles steht in `ft8.log` (Knopf "Log" im Tab, neben ae_5900_v2.py). Uhr-Prüfung: Der FT8-Tab warnt (gelb/rot), wenn die Systemuhr nicht per NTP synchron ist oder mehr als 200 ms abweicht; der Zustand steht beim Start auch im `ft8.log`.
6. Änderung: Hinweise unter den Listen („Queued ...“, „starting ...“) verschwinden nach einigen Sekunden; „starting ...“ verschwindet, sobald das Programm verbunden ist.
7. Neu (Digimodes, Stufe 5): CW-Tab. Text -> CW: Die App erzeugt den Ton selbst (Vorgabe 700 Hz, 5-40 WPM, weiche Flanken, Prosigns wie <AR> <SK> <BT> <KN>) und spielt ihn im USB/SSB-Betrieb über die Soundkarte ab; PTT bleibt für den ganzen Text gehalten. Textvorlagen (CQ, Anruf, 599, QRZ?, TU 73 SK ...) füllen zuerst das Feld, gesendet wird erst mit Send. CW -> Text: eigener Decoder (kein weiteres Programm), Ton von Hand oder mit "Find" (sucht den lautesten Ton der letzten 2 s), das Tempo lernt er selbst. Empfangene Wörter blau, Wörter mit deinem Rufzeichen grün, eigener Text gelb. Braucht nur `alsa-utils`. Handgegebenes CW mit Rauschen ergibt Fehler; der Decoder ist ein Hilfsmittel zum Mitlesen. Log in `cw.log` (Knopf "Log"). Immer nur ein Digimode gleichzeitig (CW, FT8, JS8).
8. Neu (Digimodes, Stufe 6): RTTY-Tab. Text -> RTTY: Baudot (ITA2), AFSK über die Soundkarte im USB-Betrieb, Vorgabe 45,45 Baud, 170 Hz Shift, tiefer Ton 2125 Hz (50/75 Baud und Shifts 85-850 Hz wählbar, "Reverse" tauscht die Töne); die Umschaltung Buchstaben/Ziffern wird nach jedem Leerzeichen neu gesendet, damit alle Empfänger sie richtig lesen. Dieselben Textvorlagen wie bei CW (auch der AE5900-Remote-Testtext). RTTY -> Text: eigener Decoder mit zwei Korrelatoren und Startbit-Flankenerkennung, "Find" setzt den tiefen Ton aus dem lautesten Ton der letzten 3 s, die Anzeige zeigt gelesene und fehlerhafte Zeichen. Empfangene Wörter blau, dein Rufzeichen grün, eigener Text gelb; Log in `rtty.log`. Nur `alsa-utils` nötig. Immer nur ein Digimode gleichzeitig (RTTY, CW, FT8, JS8). Die CW- und RTTY-Engine starten sich selbst neu, wenn ein Thread stirbt oder die Soundkarte keine Daten mehr liefert.
9. Änderung (Layout Digimodes): Die Tasten verschwinden nicht mehr. Das Digimode-Panel öffnet sich zwischen Display/Wasserfall und Steuertasten (Handy), am Desktop unter dem Display zwischen Display und Tasten; Zahlenfeld und rechte Spalte bleiben, wo sie sind. Der Knopf „⚙ DIGIMODES“ wird bei geöffnetem Panel zu „✕ DIGIMODES“; Kanal und Frequenz bleiben so auch im Digimode-Betrieb steuerbar.
10. Neu (Digimodes): Zeile „Test tone“ im Digimodes-Panel: Einzelton oder Zweiton (700 + 1900 Hz), Pegel in %, Dauer bis 15 s, Halt-Knopf. Zum Einstellen der Pegel, zum Abstimmen eines Antennentuners und zum Prüfen der Leistung. Neue Seite SSBPOWER_DE.md: Dauertöne erreichen an der AE-5900 wegen der SSB-ALC nur einen Teil der Nennleistung; ein Test mit dem Servicemenü-Eintrag SBMOL, mit Warnung, auf eigene Gefahr.
11. Änderung (CW-Decoder): robuster gegen Fading und kurze Aussetzer im Ton. Ein kurzer Aussetzer teilt einen Strich nicht mehr in zwei Punkte, und der Signalpegel folgt dem Fading schneller, sodass schwächere Töne nach einem Einbruch noch erkannt werden. In einer Simulation mit 6 dB Fading (0,4 Hz) sank die Fehlerrate von etwa 53 % auf unter 1 %; bei reinem Rauschen wurde das Ergebnis ebenfalls besser. Mit echten Signalen noch nicht bestätigt.

### V-071226 VFK

1. Änderung: Im VFO-Modus zeigt das Kanalfeld „VFO“ (wie die Anzeige des Funkgeräts) statt „- -“. Wird ein CB-Kanal angeklickt oder getroffen, erscheint stattdessen dessen Nummer.
2. Änderung: Farben. VFO-Modus: Frequenz und Kanal-/VFO-Feld blau. Kanalmodus: grün.
3. Neu: „VFO / CH - Correct status“ in „Status correction override“ (im selben Stil wie MODE und ASQ) korrigiert nur die Weboberfläche, wenn sie nicht zum Funkgerät passt. Es werden keine Tasten ans Funkgerät gesendet. Nach „Check display“ bietet bei Abweichung ein Knopf „Adopt display state“ dieselbe Korrektur an.
4. Neu: Einstellbarer Timeout bei Verbindungsverlust (PTT-Abschaltung), 5 bis 45 s, Vorgabe 30 s, gespeichert in config.json. Sendet der Browser beim Senden so lange kein Lebenszeichen, wird der Sender abgeschaltet. Ein zu kurzer Wert kann bei kurzen Mobilfunk-Aussetzern eine Sendung abschneiden.

### V-301126 VFK

1. Neu: VFO-Taste. Im Setup & Sync gibt es eine Taste „CH > VFO“ / „VFO > CH“, die das Funkgerät und die Weboberfläche gemeinsam zwischen Kanalmodus und VFO umschaltet. Sie erzwingt Kanal 01 (beim Wechsel in den Kanalmodus, im zuletzt benutzten Ländercode) oder 27,555 MHz (beim Wechsel zu VFO), damit beide Seiten danach im gleichen, bekannten Zustand sind. Sie bedient die Gerätetaste P4, die auf VFO stehen muss (siehe 3). VFO ist nicht mehr Teil der Liste „Multinorm bands“; die Liste ist gesperrt, solange VFO aktiv ist, und die Taste führt zum gemerkten Ländercode zurück.
2. Änderung (Sicherheit): Die Tasten P1-P4 werden in der Weboberfläche nicht mehr angeboten (im Code auskommentiert, nicht gelöscht). Grund: Über eine P-Taste am Gerät ließe sich die VOX des Funkgeräts einschalten, was mit dem T/R-Umschalter nicht tragbar ist. Benutzt wird nur P4, und nur über die VFO-Taste. Die Tastenreihe „AMM-500 default (P1-P4)“ entfällt in der Auswahl; war sie gewählt, erscheint stattdessen REC/PLAY. Die P1-P4-Labels werden nicht mehr gebraucht.
3. Neu: Setup & Sync -> „Radio key P4 and firmware“. „Set P4 to VFO“ bedient das Geräte-Menü und stellt P4 auf VFO (braucht Mikrofontyp TYPE 2 und das Funkgerät im HF-Modus). Mit Kamera und „Display read allowed“ fotografiert „Status check (camera)“ die Firmware-Anzeige (V 1.1 oder V 1.12) und die P4-Anzeige. Die Bilder liest du selbst und stellst die beiden Auswahlfelder ein; in diesem Schritt gibt es keine Texterkennung.
4. Neu: VFO-Schrittweite am Funkgerät mit der Kamera lesen und setzen: „Read (camera)“ zeigt das Geräte-Display, du wählst den Wert unter „VFO step on the radio“; „Set“ klickt auf die neue Schrittweite (mit Kontrollbild) und gleicht die „VFO freq. step“ der Weboberfläche an. Die Schrittweite wirkt nur auf die Tasten UP/DOWN und das Rad; getippte Frequenzen sind immer exakt.
5. Neu: „Check display“ liest mit der Kamera, ob das Funkgerät VFO-Modus, Kanalmodus oder ein Menü anzeigt, und vergleicht das mit der Weboberfläche. Die VFO-Taste richtet sich dann nach dem Display. Das ist der einzige Schritt mit Texterkennung (tesseract).
6. Neu: HF-Wasserfall: Der aktuelle Kanal erscheint nur noch als große Zahl; die Nachbarkanäle sind kleine Zahlen und anklickbar (Kanalmodus: wechselt auf diesen Kanal; VFO: setzt genau diese Kanalfrequenz, unabhängig von der VFO-Schrittweite). Im VFO-Modus werden alle 11-m-Kanäle gezeigt (EU 1-40, DE 41-80, UK als U01-U40).
7. Änderung: Die neuen Setup-Bereiche sind farbige Abschnitte wie VOX und T/R-Umschalter, und die Bilder sind überall gleich groß.
8. Alle Kamerafunktionen brauchen „Display read allowed“ (Setup & Sync -> Camera) und eine eingeschaltete Kamera. Tipps: siehe README, Abschnitt „Kamera: das Geräte-Display lesen“.

### V-271126 WHL

1. Neu: VFO-Rad. Im VFO-Band werden die Tasten S-SCAN und MW durch ein waagerechtes Rad ersetzt (nach links/rechts wischen, am Desktop auch mit dem Mausrad; nach rechts wischen = Frequenz hoch). Ein Rastpunkt entspricht der „VFO freq. step“ in Setup & Sync. Wenige Rastpunkte gehen als einzelne UP/DOWN-Tipps ans Funkgerät; wer schneller dreht (6 Rastpunkte oder mehr auf einmal), dem sammelt das Programm die Schritte und schickt die fertige Frequenz wie eine getippte Eingabe. Das gleicht auch Funkgerät und Anzeige wieder ab. Die Frequenz im Display läuft dem Rad sofort nach. Beim Senden, im PA-Modus, bei LOCK und bei offenem Geräte-Menü ist das Rad abgedunkelt. In allen anderen Regionen bleiben S-SCAN und MW wie bisher. Wichtig: Die Schrittweite in „VFO freq. step“ und die am Funkgerät eingestellte müssen gleich sein, siehe README.
2. Neu: Auto-Ergänzung beim Tastenfeld im VFO-Modus. 1-2 Ziffern wählen weiter einen Kanal, 7 Ziffern werden sofort gesendet; jetzt werden 3-6 Ziffern nach der kurzen Wartezeit mit Nullen aufgefüllt (27555 ergibt 27,555 MHz, 275 ergibt 27,5 MHz). Liegt das Ergebnis außerhalb von 24,715-30,105 MHz, wird die Eingabe wie bisher verworfen.
3. Neu: Der HF-Wasserfall „around the channel“ kann jetzt auch 300 oder 400 kHz breit sein (400 kHz sind etwa 40 CB-Kanäle). Bei OpenWebRX muss das Profil breit genug sein, sonst zeigt das Display die Wartemeldung.
4. Fehlerbehebung: Die PTT-Taste leuchtet beim Loslassen nicht mehr kurz orange. Orange („VOX TRANSMITTING“) erscheint nur noch, wenn die Software-VOX selbst sendet; Senden mit der PTT-Taste ist immer rot. Außerdem merkt sich das Programm jetzt jedes Loslassen, damit die „sendet“-Meldung des Funkgeräts während des Rogerbeeps nicht für VOX gehalten wird.
5. Sanfteres Aussehen, solange eine Taste verarbeitet wird: Die Tasten behalten bei der kurzen Sperre nach einem Tastendruck ihre Farbe (nur leicht abgedunkelt), die Oberfläche flackert beim schnellen Drücken nicht mehr. Die längeren Sperren (MUTE, ASQ, Squelch-Reset) bleiben grau, blenden aber weich ein und aus.
6. Fehlerbehebung: Android: Die Auswahlliste „WebAudio rate“ flackerte etwa im Sekundentakt, solange sie offen war, weil bei jedem Status-Update ein Eintrag neu geschrieben wurde. Es wird jetzt nur noch bei einer Änderung geschrieben.

### V-201126 CTL

1. Neu: Fernbedienung des Funkgerät-Menüs. Unter dem Kamerabild (Setup & Sync -> Camera und auf der reinen Bildseite `/cam`) gibt es fünf Tasten: BACK, UP, DOWN, ENTER und MENU. MENU wird wie am Gerät 2 Sekunden gehalten und öffnet das Menü. Danach sind BACK/UP/DOWN/ENTER aktiv; jeder Tastendruck hält das Menüfenster weitere 10 Sekunden offen. Solange das Menü offen ist, sind die normalen Gerätetasten gesperrt (in der Weboberfläche und auf dem Server), damit man beim Navigieren nicht versehentlich den Kanal ändert. Das Programm zählt die Menüebenen (Menüliste, Untermenü, Wert ändern; ENTER auf dem Wert übernimmt ihn und geht eine Ebene zurück) und zeigt, wie oft BACK das Menü schließt („Menu open, level 2: BACK 2x closes it“). Ein BACK auf der obersten Ebene schließt das Menü: die Menütasten werden wieder grau und die normalen Tasten sind sofort frei. Verzählt sich das Programm (zum Beispiel bei einem Eintrag ohne Untermenü), beendet das 10-Sekunden-Fenster es. Bitte nicht öfter BACK drücken als angezeigt, am Funkgerät bedient ein BACK im geschlossenen Menü die EMG-Taste. Die Tasten brauchen keine Kamera, ohne sie sieht man aber das Menü nicht.
2. Neu: Modulations-Schnellreihe FM / AM / USB / LSB (blau, orange, violett, rosa). Sie lässt sich wie P1-P4 oder REC/CQ als 4. Tastenreihe wählen (Wischen oder Pfeile, bzw. Setup & Sync). Ein Tipp schaltet mit der bewährten Methode (Mode-Tastenklicks, wie bei OpenWebRX/Hamlib) direkt in die gewünschte Modulation und beachtet die Einstellungen Skip PA / Skip CW (FW 1.12), dort sind also weniger Klicks nötig. Modulationen, die mit den aktuellen Einstellungen nicht erreichbar sind, sind grau. Die aktuelle ist hervorgehoben. Der erste Druck nach einer versehentlichen ersten Ziffer („0-“) beendet nur die Eingabe, wie bei den anderen Gerätetasten.
3. Getestet mit einem Funkgerät ohne FW 1.12 (Modulationsreihe) und in einer Simulation (Menüebenen). Rückmeldungen mit FW 1.12 und zu den Menüebenen sind willkommen.

### V-181126 CID

1. Sicherheit: Der PTT-Kill-Schalter beobachtet jetzt das Gerät, das gerade sendet. Jeder Browser-Tab bekommt eine eigene ID. Verschwindet das Gerät, das PTT in der Weboberfläche hält (Absturz, Verbindungsverlust, Browser geschlossen), wird TX nach 30 Sekunden getrennt, auch wenn andere Browser oder Handys verbunden bleiben, zum Beispiel ein vergessener Rechner zu Hause. Die Weboberfläche kann daher auf mehreren Geräten gleichzeitig offen sein; jedes Gerät kann PTT trotzdem jederzeit loslassen. Programme ohne ID (JS8Call/`curl`, Hamlib/rigctl, Tastenbox) verhalten sich wie bisher. Die Software-VOX hat ihren eigenen Schutz (TX endet, wenn der Mikrofonstrom abreißt).
2. Fehlerbehebung: Kanaleingabe am Tastenfeld. Wurde versehentlich eine erste Ziffer getroffen (Anzeige „0-“) und dann eine Gerätetaste gedrückt (Kanal hoch/runter, Modus, A/SQ +/-, ASQ, LOCK, MUTE, P1-P4 oder PTT), verlässt das Funkgerät nur die Eingabe und führt die Taste nicht aus. Die Weboberfläche führte sie aber aus und zeigte „0-“ bis zum Ende der Wartezeit, sodass Gerät und Weboberfläche danach einen Schritt auseinanderlagen. Jetzt beendet der erste Tastendruck die Eingabe auf beiden Seiten (die Taste geht weiterhin ans Funkgerät); erst der nächste wirkt auf beide. PTT loslassen ist nie betroffen, ebenso wenig Programme wie JS8Call oder Hamlib/rigctl.
3. „Status correction override“: Die Checkbox „VOX - Reverse status“ entfällt (die VOX ist jetzt Software und spiegelt keinen Gerätezustand mehr), und der Schraubenschlüssel im Titel ist weg, damit das Menü wie die anderen aussieht.

### V-151126 VOX

1. Neu: Die VOX ist jetzt eine Software-Funktion des Programms. Der VOX-Knopf sendet keinen Befehl mehr an das Funkgerät; stattdessen löst das Mikrofon des Browsers PTT aus, wenn der Pegel über eine Schwelle geht. Setup & Sync -> Radio & keys -> „VOX (software)“: Sensitivity (mit Live-Pegelbalken und Auslöse-Linie), Delay after speech (200-5000 ms, Standard 800) und „Do not key while a signal is received“. Das Audio der ersten Silbe wird zurückgehalten, bis PTT wirklich steht, so geht der Wortanfang nicht verloren. Am Ende wird der Rogerbeep gesendet und PTT losgelassen. Beim Ausschalten der VOX wird PTT sofort losgelassen, auch bei Lärm. Weil derselbe PTT-Weg wie sonst benutzt wird, läuft die VOX auch über den T/R-Umschalter. Das Browser-Mikrofon muss laufen („Talk (mic)“).
2. Die VOX des Funkgeräts selbst wird nicht mehr benutzt. Nach dem Update startet die VOX ausgeschaltet. Falls sie vorher an war, bitte im Menü des AE-5900 prüfen, dass die VOX des Funkgeräts aus ist (ein von selbst sendendes Funkgerät wird vom Programm weiterhin gestoppt, würde aber jedes Mal kurz senden).
3. T/R-Umschalter: Lange Portnamen in der Statuszeile werden jetzt umgebrochen.

### V-141126 TRS

1. Neu, optional: T/R-Umschalter. Ein ESP32-C3 mit Relais erdet den SDR-Zweig, solange das AE-5900 sendet, und verbindet ihn zum Empfangen wieder. So ist ein RTL-SDR an der gleichen Antenne geschützt. Setup & Sync -> Radio & keys -> „T/R switch“: Ein/Aus-Schalter, Vor- und Nachlaufzeit (Standard 50 ms), Port (standardmäßig automatisch), Statuszeile mit Verbindungsprüfung und ein Knopf „Test relay“. Einschalten geht nur, solange der ESP32 verbunden ist. Bestätigt der ESP32 die Erdung nicht, wird nicht gesendet (rote Meldung). Das Relais ist in der geerdeten Stellung stromlos, deshalb enden Stromausfall, Absturz oder eine verlorene Verbindung immer sicher; der ESP32 fällt auch von selbst zurück, wenn der Heartbeat des Programms ausbleibt. Sketch, Teileliste und Schaltung: [TRSWITCH_DE.md](TRSWITCH_DE.md). Aufgebaut und getestet mit einem ESP32-C3 Super Mini und einem HK19F-5V-Relais. VOX ausgeschaltet lassen.
2. Intern: Das gesamte PTT-Schalten (Weboberfläche, Hamlib/rigctl, Digimode-Gateway, CQ/QSO-Wiedergabe, PTT-Timeout und Kill-Switch) läuft jetzt über eine zentrale Funktion.

### V-111126 ADR

OpenWebRX-Adresse pro Funktion: HF-Wasserfall und S-Meter haben je eine eigene OpenWebRX-Adresse (Standard 127.0.0.1:8073), in Setup & Sync unter "Display & background" (Wasserfall) und "S-meter & RF waterfall" (S-Meter). So lassen sich zwei verschiedene OpenWebRX-Server gleichzeitig nutzen, zum Beispiel einer pro Antenne, oder das ESP32-S-Meter zusammen mit dem Wasserfall eines beliebigen OpenWebRX im Netz. Bei gleicher Adresse wird nur eine Verbindung geöffnet. Der Eintrag "RF waterfall" im Anzeigemodus nennt die gewählte Quelle und Adresse.
Die S-Meter-Statuszeile zeigt den Wert jetzt auch in Prozent und weist darauf hin, wenn er unter "Floor" oder über "Full" liegt. Eine noch nicht kalibrierte Quelle wirkt so nicht mehr tot.
"Status correction override" ist jetzt ein eigener einklappbarer Abschnitt zwischen "Camera" und "Security".
Dokumentation: neuer Abschnitt "Digimodes (WSJT-CB, WSJT-X, JS8Call)" mit virtuellem Audiokabel und Bildern.

### V-291026 AUD

1. Fix: "CQ REC" nahm nur eine leere Datei auf (44 Byte). Die Aufnahme suchte die alte Mumble-Verbindung und fand den Mikrofon-Stream der WebUI nie, also nahm sie Stille auf. Jetzt verbindet sie sich mit dem Mikrofon-Stream (und versucht es während der Aufnahme weiter), und das Log meldet, wenn sie keinen findet. Das Browser-Mikrofon (🎤) muss dafür laufen.
2. Neu: Mikrofonauswahl (Setup & Sync -> Audio). "Device microphone" nimmt das eigene Mikrofon von Handy oder Computer, damit ein Bluetooth-Headset beim Start des Mikrofons nicht mehr ins Freisprechprofil (schlechter Ton) gezwungen wird. Alternativ lässt sich jedes einzelne Eingabegerät wählen. Wird pro Gerät gespeichert; ist das gewählte Gerät nicht verfügbar, gilt der Systemstandard. Getestet mit Android und Desktop; Browser ohne Auswahlmöglichkeit (iPhone/Safari) bleiben beim Standard - Rückmeldungen von iPhone-Nutzern stehen noch aus.
3. Neu: Auswahl des Audio-Ausgabegeräts (Setup & Sync -> Audio). Der Empfangston kann auf ein gewähltes Gerät des Computers gespielt werden, z. B. den Monitor der Soundkarte oder ein virtuelles Audiokabel, so dass WSJT-X oder JS8Call auf demselben Computer ihn ohne weitere Hilfsprogramme dekodieren. Getestet mit WSJT-X und JS8Call unter Ubuntu mit Brave, Chrome und Firefox. Braucht einen Browser, der die Wahl der Ausgabe unterstützt (Chrome, Edge, Brave, aktuelles Firefox am Desktop).

### V-281026 WFS

1. HF-Wasserfall und S-Meter sind jetzt unabhängig: ESP32-S-Meter zusammen mit dem Wasserfall von OpenWebRX (oder vom SDR-Dongle) ist möglich. Neue Auswahl "RF waterfall source" in Setup & Sync -> Display & background, dort liegen jetzt auch alle Wasserfall-Optionen (ein/aus, Spanne, "beim Senden weiterlaufen"). Das Umschalten der S-Meter-Quelle ändert den Wasserfall nicht mehr, der Anzeigemodus muss nicht ein zweites Mal umgestellt werden. OpenWebRX wird nur kontaktiert, solange der Wasserfall eingeschaltet ist und jemand zuschaut. Bestehende Installationen behalten ihr bisheriges Verhalten (Wasserfall nutzt die S-Meter-Quelle), bis eine Quelle gewählt wird.
2. Die Wasserfall-Meldung auf dem Display nennt jetzt die gewählte Quelle und ihren Zustand (z. B. "waiting for OpenWebRX data ... (connected, waiting for config)").

### V-281026 SET

1. S-Meter, Hardware-Mod (ESP32): neue Kalibrierung. In Setup & Sync -> S-meter & RF waterfall gibt es jetzt Floor (0 %) und Full (100 %) mit der Live-Anzeige des ESP32 und den "= now"-Knöpfen, dazu RESET (60 / 98). Vorher waren die Werte 60 und 98 fest im Programm. Der ESP32 sendet selbst nur 0-100, die Auflösung beträgt also etwa 38 Stufen; die Firmware bleibt unverändert.
2. Roger-Beep: eigene Töne lassen sich hochladen (UPLOAD neben der Auswahl). Gängige Audiodateien (WAV, MP3, OGG, M4A, bis 5 Sekunden) werden im Browser in eine kleine Mono-WAV umgewandelt. Mit der Abspieltaste hört man einen Beep auf dem benutzten Gerät; eigene Beeps können wieder gelöscht werden. Sie liegen als `beeps/user_NAME.wav` (`beeps/user_*.wav` in die `.gitignore` eintragen). Die Beep-Einstellung wird jetzt auf dem Server geprüft (nur vorhandene Dateien).
3. Setup & Sync ist in einklappbare Abschnitte aufgeräumt: Radio & keys, Audio, Display & background, S-meter & RF waterfall, Camera, Security und die Statuskorrektur. Mehrere Abschnitte können gleichzeitig offen sein, so bleibt z. B. die Kamera-Vorschau beim Einstellen im Blick. Welche Abschnitte offen sind, merkt sich jedes Gerät. Es wurde nichts entfernt.
4. 4. Tastenreihe: Auf der Reihe nach links/rechts wischen oder die beiden schmalen Pfeile daneben benutzen, um zwischen P1-P4, REC/CQ und den eigenen Tasten umzuschalten. Die Wahl wird auf dem Server gespeichert und gilt für alle Geräte gleichzeitig; ohne Neuladen der Seite. Funktioniert gleich auf Handy, Tablet und Desktop.

### V-231026 PWD

1. Sicherheit: Die Weboberfläche ist jetzt mit einem Passwort geschützt. Nach dem Update fordert die Seite beim ersten Besuch dazu auf, eines zu setzen (nur aus dem eigenen Netz möglich: LAN, Tailscale oder der Raspberry Pi selbst). Bis zur Anmeldung liegt ein halbtransparentes Fenster über der Oberfläche. Das Passwort wird nur als Hash in der `config.json` gespeichert (neue Einträge `auth_hash`, `auth_secret`, `api_key`), die Anmeldung gilt pro Gerät 30 Tage, falsche Passwörter werden gebremst (5 Versuche, dann 30 s, 60 s, 120 s ... bis zu 15 Minuten je Adresse). Setup & Sync hat einen neuen Block „Security": Passwort ändern (meldet alle anderen Geräte ab), Abmelden und der Schlüssel für andere Programme. Der Installer kann ebenfalls danach fragen (`bash install.sh --with-password`, oder die Frage am Ende beantworten). Vergessen: auf dem Raspberry Pi `python3 ae_auth.py --set-password` (vorher das Programm stoppen: `systemctl --user stop ae5900`).
2. Was geschützt ist: alles außer der Seite selbst, also alle `/api/...`-Aufrufe, der WebSocket (Audio, Mikrofon, Wasserfall) und die Kamera. Die Kameraseite `/cam` und der Pop-out-Link funktionieren, nachdem du dich auf dem jeweiligen Gerät angemeldet hast. Anfragen, die eine Webseite von einer anderen Seite in deinem Browser schickt, werden immer abgewiesen (das schließt den Weg für „Drive-by"-Angriffe aus dem Internet beim Surfen, auch ohne Passwort). Die Terminal-Befehle der Custom-Tasten werden nicht mehr an Unangemeldete ausgeliefert und lassen sich nur nach der Anmeldung ändern.
3. Programme auf **anderen** Rechnern: Die PTT-Aufrufe (`/api/rig/ptt/0|1` und `/api/cmd/TX?state=...`) brauchen jetzt einen Schlüssel, weil sie sich nicht anmelden können: `?key=SCHLÜSSEL` (bzw. `&key=SCHLÜSSEL`) anhängen oder als Header `X-API-Key` senden. Den Schlüssel findest du in Setup & Sync -> Security (SHOW). Er erlaubt nur PTT, sonst nichts. Programme auf dem Raspberry Pi selbst (127.0.0.1), zum Beispiel `curl` aus JS8Call auf dem Pi, arbeiten wie bisher ohne Schlüssel. Der OpenWebRX-PTT-Knopf im Hamlib/OpenWebRX-Handbuch hat jetzt eine Zeile `ALBRECHT_KEY` für den Schlüssel.
4. Nicht geschützt, weil diese Protokolle keine Anmeldung kennen: der Hamlib/rigctl-Port 4532 und der Digimode-UDP-Port 2442. Niemals aus dem Internet erreichbar machen. Die README listet jetzt alle Ports und ihren Zweck.
5. Das Geheimnis, mit dem die Anmeldung signiert wird (ersetzt das feste Wort im Programm), wird auf jeder Installation einzeln erzeugt. Die `config.json` ist nur noch für den Besitzer lesbar.

### V-221026 LAY

1. Die Drei-Spalten-Ansicht, die den Usern am Handy im Querformat so gut gefällt, ist jetzt auch die Desktop-Ansicht (Zahlenfeld links, Display und Funktionstasten in der Mitte, PTT und Audio-Tasten rechts). Auf großen Bildschirmen steht sie mittig und ist auf 1560 px begrenzt, mit deutlich größerer Schrift und größeren Tasten (rund 20 % größer als am Handy, damit man es auch aus der Entfernung gut lesen kann). Die Vergrößerung gilt nur für echte Desktop-Bildschirme (Maus); Handys und Tablets im Querformat behalten ihre Größe, das Hochformat bleibt unverändert.

### V-221026 TLS

1. Fehlerbehebung: HTTPS (Port 5443) stirbt nach einem Netzwechsel, einem Verbindungsabbruch oder einem Tailscale-Neuladen am Handy nicht mehr. Ursache: Der Webserver machte den TLS-Handshake in der Schleife, die Verbindungen annimmt. Eine einzige halbfertige Verbindung blockierte damit jede weitere HTTPS-Verbindung (reines HTTP lief weiter, nur ein Neustart half). Jetzt macht jede Verbindung ihren Handshake im eigenen Thread mit 10 s Zeitlimit, tote Verbindungen räumt TCP-Keepalive auf. Mit einem Testaufbau nachgestellt und geprüft (hängende, kaputte und halb geöffnete Verbindungen). Der echte WebSocket-/Mikrofon-Teil über HTTPS muss noch auf einem echten Gerät geprüft werden.
2. Mikrofon-Absicherung: Fällt das Mikrofon bei aktivem „Talk (mic)" weg (eingehender Anruf, anderes Programm belegt das Mikrofon, Berechtigung entzogen), schaltet der Browser das Mikrofon jetzt aus und gibt PTT frei, statt ohne Modulation weiterzusenden. Der Knopf zeigt dann „Mic lost (call?)".

### V-211026 UIS

1. Anzeige-Einstellungen werden jetzt in der `config.json` gespeichert und gelten auf allen Geräten, sobald man sie einmal ändert: der Display-Modus (Bars / Waterfall / Both / RF waterfall), Kontrast und Tempo des Audio-Wasserfalls und der Kontrast des HF-Wasserfalls. Solange das Programm noch keinen Wert gespeichert hat, gilt weiterhin der Wert, den sich der Browser gemerkt hatte, es geht also nichts verloren. Die S-Meter-Quelle und die Schalter des HF-Wasserfalls lagen schon in der `config.json`. Audio-Einstellungen und Tastenkürzel bleiben bewusst pro Gerät.

### V-211026 OWF

1. HF-Wasserfall mit OpenWebRX als S-Meter-Quelle: Das Programm übernimmt die Wasserfall-Zeilen jetzt auch aus deinem OpenWebRX (Spektrum des ganzen Profils, auf das Fenster um den Kanal zugeschnitten). So geht es ohne eigenen Dongle, z. B. wenn OpenWebRX den Dongle schon belegt. Anzeige-Modus „RF waterfall" und Einstellungen (Breite, Kontrast) sind dieselben wie beim Dongle. Eigene Sendungen werden immer angezeigt (rot markiert), weil OpenWebRX nur mithört. Die Auflösung hängt vom OpenWebRX-Profil ab (Abtastrate / FFT-Größe) und kann gröber sein als beim eigenen Dongle. Noch nicht gegen ein echtes OpenWebRX getestet.

### V-211026 RFF

1. RF-Wasserfall-Anzeige: Die grüne Linie auf dem aktuellen Kanal entfällt (sie verdeckte das Signal). Das Dreieck oben markiert die Mitte, die Kanalnummer und die grauen Nachbarlinien bleiben.

### V-211026 RFE

1. Fehlerbehebung: Im Display-Modus „RF waterfall" scrollt der Wasserfall jetzt auf dieselbe Weise wie der normale Wasserfall (die neuen Zeilen blieben auf manchen Geräten nicht sichtbar). Das Dreieck oben (Fenstermitte = aktueller Kanal) wird wie bei „Both" wieder angezeigt.

### V-211026 RFD

1. Der HF-Wasserfall ist jetzt ein vierter ANZEIGE-MODUS (SETUP & SYNC -> Display mode -> „RF waterfall (SDR dongle)"). Er füllt das gesamte Display von Rand zu Rand, das Kanalraster ist markiert (aktueller Kanal grün, Nummer über dem S-Meter-Balken). Eigene Sendungen erscheinen bei eingeschaltetem „keep running while transmitting" rot am linken Rand. Die Wahl wird je Browser gemerkt. Das Auswählen schaltet den Wasserfall im Programm ein (gerechnet wird weiterhin nur, solange ein Browser zuschaut). Nötig ist die S-Meter-Quelle „SDR dongle", sonst weist das Display darauf hin. Breite und Kontrast stellst du im SDR-Bereich ein.

### V-211026 WFL

1. HF-Wasserfall (optional, standardmäßig aus) in SETUP & SYNC: Mit der S-Meter-Quelle „SDR dongle" zeigt eine zweite Anzeige das Funkspektrum um den aktuellen Kanal, sodass man QSOs auf den Nachbarkanälen sieht. Das Fenster (40 / 60 / 100 / 200 kHz breit) liegt mittig auf dem Kanal. Das Kanalraster ist markiert, der aktuelle Kanal grün. Die Farben folgen dem Rauschteppich automatisch, „Contrast" stellt den Bereich ein. Genutzt werden die IQ-Daten, die das S-Meter ohnehin vom Dongle liest. Bei ausgeschaltetem oder nicht geöffnetem Wasserfall wird nichts gerechnet und nichts gesendet. Während er offen ist, braucht er grob 10-15 % eines Raspberry-Pi-3-Kerns (Schätzung, nicht gemessen).
2. Optional „keep running while transmitting": Der Dongle wird beim Senden nicht freigegeben, dein eigenes Signal erscheint im Wasserfall (rot am linken Rand markiert). Nur mit einer eigenen Empfangsantenne in einigem Abstand. Den Dongle niemals an die Sendeantenne oder den Antennenanschluss des Funkgeräts hängen. Der S-Meter-Wert wird beim Senden nicht aktualisiert.

### V-201026 CAM

1. Kamera in SETUP & SYNC (optional, standardmäßig aus): Das AE5900 lässt sich mit einer USB-Webcam beobachten. Ein Dropdown listet die gefundenen Kameras, dazu Auflösung (320x240 / 640x480 / 1280x720), horizontal spiegeln und vertikal spiegeln. VORSCHAU zeigt das Bild an Ort und Stelle, `/cam` zeigt nur das Bild (für einen zweiten Bildschirm oder als Lesezeichen). Es braucht kein OpenCV, nur das Paket `ffmpeg` (`sudo apt install ffmpeg` oder `bash install.sh --with-cam`). ffmpeg läuft nur, solange jemand zuschaut. Eine ausgeschaltete Kamera verursacht daher weder Last noch Netzwerkverkehr. Die Kamera muss MJPEG liefern (praktisch jede USB-Webcam tut das).
2. Startprüfung: Fehlt ein benötigtes Python-Paket, zeigt das Programm jetzt die genaue Zeile `sudo apt install ...` statt eines Tracebacks. Optionale Programme (ffmpeg, rigctld, rtl_sdr) werden beim Start nur gemeldet, wenn die zugehörige Funktion eingeschaltet ist.

### V-181026 LSC

1. Smartphone-Querformat: Im Querformat gibt es drei Spalten. Links das Zahlenfeld mit CLAR +/STEP/CLAR - über MIC +/RB/MIC -, in der Mitte Display und Funktionstasten, rechts PTT und die beiden Audio-Tasten. SETUP & SYNC bleibt darunter. Hochformat und Desktop-Ansicht bleiben unverändert.

### V-151026 INS

1. Installer: neue Option `--with-sdr` für einen RTL-SDR-Dongle als S-Meter (installiert `rtl-sdr`, sperrt den DVB-Treiber, prüft den Dongle und ob ihn ein anderes Programm wie OpenWebRX benutzt). Der Log-Hinweis am Ende zeigt jetzt einen Befehl, der funktioniert. Der Installer wird mit `bash install.sh` gestartet (kein `chmod +x` nötig) und setzt `core.fileMode false`, damit `git pull` nicht mehr an Dateirechten scheitert.
2. README: Installer-Optionen, Fehlersuche, Kontakt/Feedback (Telegram). Handbücher: Hinweise zu Mikrofonverstärkung, Log und Kontakt.

### V-151026 SVC

1. Fehlerbehebung: Das Programm startet jetzt auch als Systemdienst (`ae5900.service`, z. B. nach dem Installer). Ohne Terminal brach es mit „The Werkzeug web server is not designed to run in production“ ab und startete in einer Schleife neu (weder HTTP noch HTTPS erreichbar). Nur von Hand im Terminal lief es.

### V-141026 BGD

1. Hintergrundbild: Das Repository enthält `static/bgr_default.jpg`. Dein eigenes Bild (CHANGE im Setup & Sync) wird als `static/bgr.jpg` gespeichert. Diese Datei wird von Git ignoriert, ein `git pull` kollidiert also nie damit. RESET stellt das Standardbild wieder her.

### V-141026 MOD

1. Korrektur des Hamlib/Rigctl Code bei Verwendung von Openwebrx als Client und S-SMETER
2. Moduswechsel über Hamlib/Rigctl beachten die Einstellungen Skip PA / Skip CW und springen nicht mehr in einen falschen Modus

### V-131026 SMT / BGR

1. Zusätzliche Implementierung: Verwendung eines RTL-SDR-Dongles mit dedizierter Antenne als S-Meter (nur das Paket `rtl-sdr` ist erforderlich)
2. Zusätzliche Implementierung: Verwendung eines OpenWebRX-Servers als S-Meter (ein dedizierter, privater, nicht öffentlicher OpenWebRX-Server ist erforderlich)
3. Upload-Funktion für Hintergrundbilder hinzugefügt (just for fun)

### V-121026 BAR

1. Bugfix - Firefox Mobile stocken beim Laden der Seite & IOS Freeze - Bitte testen
2. Anpassung der Audio-Tasten

### V-061026 CLS

1. Fehlerbehebung beim Clarifier

### V-051026 NDG – WebAudio-Update – BITTE TESTEN

1. WebAudio für weniger Verzögerungen (Lags) in mobilen Browsern neu konfiguriert
2. Kleine Fehlerbehebungen bei Puffer und Timing
3. Versuch, ein AudioWorklet/Ringpuffer-System zu implementieren (ähnlich wie bei OpenWebRX)

Bitte gib bei Rückmeldungen folgende Informationen an:
1. Soundkarte (oder die Ausgabe von: `pactl list short sources`)
2. Die Zeile „[AUDIO-ROUTING] Karte: ...“ aus dem Log
3. Browser und Version sowie die Info, ob der Ton in den ersten Sekunden ruckelt
4. Die Zeilen „Live:“ und „net:“ aus „Setup & Sync“ (Screenshot ist auch in Ordnung)
5. Hintergrundbetrieb / ausgeschalteter Bildschirm: Läuft der Ton weiter?

### V-041026 RMF *MEILENSTEIN UPDATE*

1. Neue Audio-Engine: ruhiger, weniger Verzögerung, korrigiert sich selbst. Rate und Puffer sind im Setup & Sync einstellbar.
2. Neue Soundkarten-Erkennung: funktioniert jetzt mit den meisten USB-Soundkarten, nicht nur mit C-Media.
3. S-SCAN / MW wartet nach Signalende 3 Sekunden, bevor es weitersucht. Das Tempo von SCROLL ist einstellbar.
4. Tasten- und Boxsteuerung (optional, standardmäßig aus): U/D = Kanal, M = Mode, A = ASQ, S = Scan (lang = Scroll), F7/F8 = Senden an/aus.
5. Weniger Datenverkehr beim Wasserfall.
6. Neuer Installer (install.sh): startet automatisch beim Booten, Mumble ist jetzt optional.

Zusatz: Bitte ae_5900_v2.py, index.html und install.sh aktualisieren und das Programm neu starten. Neue Stellschrauben findet ihr im Setup & Sync.

### V-300926 SWX

1. RX Audio - rebuild. Läuft auch im Hintergrund weiter.
2. S-SCAN / MW um SCROLL-Funktion erweitert. (Kanaldurchlauf bei offenem Squelch) Dazu lange auf die S-SCAN oder MW Taste drücken.

Zusatz: Bitte schaut euch im Setup & Sync um. Da sind neue Stellschrauben auch für den Wasserfall.

### V-290926 AFX

1. Audio Lautstärke Fix
Laute Peaks beim Verbinden wurden entfernt 

Zusatz: Bitte schaut euch im Setup & Sync um. Da sind neue Stellschrauben auch für den Wasserfall.

### V-270926 WBA

1. Wasserfall angepasst
2. Fehler beseitigt
3. WebAudio integriert über https/port 5443. Die Schalter für das Webaudio befinden sich im Setup & Sync Bereeich.

Zusatz: Bitte schaut euch im Setup & Sync um. Da sind neue Stellschrauben auch für den Wasserfall.

### V-250926 WFB

TESTING! Ich muss selber erst sehen, ob mir das gefällt.

1. Schüttel-Fehler in der Desktopansicht korrigiert.
2. Die Audio-Balken sind jetzt feiner dargestellt.
3. Im Setup & Sync kann man zwischen Audiobalken, so etwas ähnlichem wie einem Wasserfall oder beidem wählen.

### V-240926 BGF

Nach längerer, notwendiger Pause, hier zumindest einige Bugfixes.

1. S-Scan optimiert
2. Fehler in den CLAR +/- UP/DOWN behoben
3. A/SQ Res. gibt jetzt wieder ein visuelles Feedback.
4. Im PA stehen nun UP/DOWN zur Verfügung. Damit lässt sich blind die Lautstärke der physichen Gerätes korrigieren, falls zu leise oder zu laut.

### V-200726 BTVO

1. S-Meter über BT-Option
2. Stabilerer VFO
3. CH50-Bugfix

### V-090726 i3/a6 B-VFO

1. VFO-Modus hinzugefügt.
2. Video-Tutorials hinzugefügt.
3. Diverse Fehlerbehebungen in der Benutzeroberfläche.

### V-050726 i1/a9 RIGC

1. hamlib/rigctl-Funktionen hinzugefügt.
Abhängigkeiten installieren (sudo apt install libhamlib-utils)

2. Openwebrx TX-Button ist in openwebrx_ptt_code.txt verfügbar // zum Kopieren/Einfügen bereit.
3. install.sh angepasst.

### V-300626 i4/a1 DSPx

1. Automatische Anpassung der Anzeigegröße zwischen Smartphone und Computer.

### V-280626 i1/a1 BF

1. Fehlerbehebungen der V-240626

### V-240626 i1/a4 JS8

1. Neuimplementierung der JS8call-Steuerung.

Als Trigger in JS8call in Radio/Rigoptions (schaltet automatisch ein/aus) verwende:

```bash
curl -s http://127.0.0.1:5000/api/cmd/TX?state=%1
```
In anderen Digitalmodi verwende für TX:

```bash
curl -s http://127.0.0.1:5000/api/cmd/TX?state=%1
```
Für RX:

```bash
curl -s http://127.0.0.1:5000/api/cmd/TX?state=%0

```
2. VOX Bugfixes

### V-210626 i6/a9 BPLC

1. Alle Ländercodes hinzugefügt. Grüße an meine Tester in Polen und Großbritannien.
2. Erneut einige Fehlerbehebungen für FW 1.12-Nutzer.

### V-190626 i2/a5 CQRP

1. Neue Terminaltasten können unter „Einstellungen & Synchronisierung“ ausgewählt und bearbeitet werden.
2. Mit den Tasten können QSOs aufgezeichnet und wiedergegeben sowie CQ-Rufzeichen aufgezeichnet und wiederholt werden. Diese Funktion kann unter „Einstellungen & Synchronisierung“ aktiviert werden.
3. Fehlerbehbungen

### V-170626 i4/a1 FLK

1. Einige Bugfixes in der Benutzeroberfläche
2. A/SQ-Ebene zur Anzeige hinzugefügt. Bitte verwende zunächst A/SQ Res. (dauert etwa 25 Sekunden) und verwende dann die Tasten A/SQ +/-.
3. Unschöne Tastenbewegung behoben.

### V-150626 i4/a5 BTN

1. Fehlerbehebungen für Schaltflächen.

### V-120626 i1/a1 LN-RB

1. Roger-Piepton-Schalter hinzugefügt

### V-110626 i9/a9 LNG

1. Die Sprache des Handbuchs unter „Einrichtung & Synchronisierung“ ändert sich entsprechend der Browsersprache.

### V-110626 i8/a9 VX-RB-SM-MW

1. VOX-Funktion korrigiert
2. Rogebeep-Funktion implementiert
3. Simulationsmodus für Tests ohne Box hinzugefügt
4. MultiWatch-Fehler behoben
