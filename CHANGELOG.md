# Changelog

Deutsch: [CHANGELOG_DE.md](CHANGELOG_DE.md) · Back to the [README](README.md)

Always update with `git pull`, then restart the program.

Note: some version labels in older entries were corrected (the date part is DDMMYY).

### V-020127 WXS (current)

Thunderstorm and wind indicator.

1. New: two indicators with three bars each (green / yellow / red) below the S-meter for **thunderstorm** (TS) and **wind** (WS), forecast for the next 6 hours (new file `ae_weather.py`). Enter your locator in Setup & Sync (empty = FT8 locator), 6 characters are best. Without a locator nothing is shown; can be switched off per device.
2. Thunderstorm: red = forecast within 2 hours, yellow = in 3 to 6 hours or unstable air. Wind: yellow from 50 km/h, red from 75 km/h gusts. Empty bars = no data.
3. **Not a lightning detector** and no substitute for lightning protection. Weather data by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0, free for non-commercial use only); the server needs internet access and sends the coordinates of the locator to Open-Meteo.

### V-020127 SSL

Ignore list for the scan.

1. New: Setup & Sync → **Scan does not stop on CH**. On the listed channels (e.g. `13, 14`) S-SCAN does not halt on a signal and keeps searching. Meant for permanent carriers, for example around 27.120 MHz. The channels are still stepped through briefly; Multi-Watch is not affected. Empty field = as before.
2. Docs: tip about microphone and surroundings for RADE.

### V-271226 RV2

RADE V2, and no roger beep with digimodes.

1. New (optional): FreeDV mode **RADE V2** on the Albrecht AE-5900, next to RADE V1. It is narrower (about 820 Hz) and, according to the FreeDV project, copies about 2 dB weaker signals. It needs `rade_c` v2.0.0 or newer: see [DIGIMODES_INTERN.md](DIGIMODES_INTERN.md#rade-optional). V1 and V2 do not understand each other.
2. Fix: no roger beep while FreeDV or JS8 is running (it went out past the FreeDV encoder).

### V-251226 RDF

RADE V1 in FreeDV, and less delay in the transmit path.

1. New (optional): FreeDV mode **RADE V1**, the neural voice mode of the FreeDV project (new file `ae_rade.py`). It needs the programs of [rade_c](https://github.com/freedv/rade_c), which you build yourself, and a **Raspberry Pi 4 or newer**: see [DIGIMODES_INTERN.md](DIGIMODES_INTERN.md#rade-optional). Without rade_c nothing changes.
2. New (RADE): when PTT is released, the end-of-over signal is sent first, so PTT drops about 0.5 to 1.5 s later. A PTT timeout or emergency cut-off still switches off at once.
3. Change: audio still waiting to be sent is discarded after every PTT release and when FreeDV starts or stops, so that no delay builds up.

Tested on two installations of the author (Raspberry Pi 4, in the cellar, also with a weak signal): about 2 s delay. Not yet tested over a real HF path, and not on a Pi 3.

### V-211226 OPT

Fine tuning: key feedback, a clearer display of the running digimode, two fixes and a website.

1. New (key feedback): Setup & Sync → "Key feedback on this device" with **off / short / strong**. The phone vibrates briefly when a button is pressed (15 ms or 40 ms). The setting is stored per device and browser, off by default, and only reacts to touch (not to the mouse). It works on Android (Chrome, Firefox); Apple browsers (iPhone/iPad) do not allow web pages to vibrate, and the setting says so there.
2. New (digimodes): a running digimode is now marked. Its tab gets a green frame and a small green dot, also when another tab is shown, and the button **DIGIMODES** turns green with a dot ("● DIGIMODES") as soon as any mode runs, also with the panel closed. New endpoint `/api/digi/active`, polled every 2 s; it covers JS8, FT8, CW, RTTY, PSK31, FreeDV, SSTV and WSPR.
3. Fix (digimode tabs): the keys Start and Stop flickered (the key that should be locked was released for a moment). The general key handling released every key with an `onclick` with each status message of the radio, including the keys of the digimode panel, and the tab locked them again at its next 1-second poll. The digimode panel is now excluded from that general handling; only the tab sets the state of its keys. Found with a screen recording by the author; reproduced and checked in a browser simulation.
4. Fix (password manager): browsers such as Brave offered saved logins ("No user name" with the password dots) when a text field of the digimode panel was tapped, because the page has password fields without a user name field and the browser paired them with the nearest text field. The login window and "Change password" now have a hidden user name field, and the text fields of the digimode tabs are marked `autocomplete="off"` (also with the ignore markers of Bitwarden, 1Password and LastPass). Checked in the page structure; how a given browser reacts has to be tried on the device.
5. New (website): the project now has a website with the manual and all documents in English and German: https://thatcrazydcguy.github.io/AE5900_Remote_V2/

### V-141226 DFV

FreeDV, and a fix for jumping digimode displays.

1. New (digimodes): **FreeDV** tab (new file `ae_freedv.py`). Digital voice over the SSB audio path: your voice from the browser microphone is sent as a FreeDV signal, and the speech of received FreeDV stations is decoded and played through the normal **Listen** stream. Modes **700D** (default), **700E**, **700C**, **1600** and **800XA**; the TX level (default 30 %) and an optional silence when there is no signal can be set in the tab. The tab shows whether the radio is in sync, the signal quality and the CPU load. It uses the system library `libcodec2` directly (no extra programs, no compiler) and appears only when the library is installed. Half duplex with PTT as usual; VOX works. Only one digimode at a time (also with FreeDV). 2400A/2400B (FM modes with a 48 kHz modem) and 2020 (needs LPCNet) are not included. Tested with recorded speech through the whole chain (all five modes) and on three stations of the author; the fine tuning of the TX level on your own radio is up to you (dummy load and a power meter first). The tab carries a short hint to check the rules of your country before use.
2. Change (silence in FreeDV): the FSK modes 1600 and 800XA report a short false "sync" in noise now and then. The speech is therefore released only after a minimum time of steady sync (800XA 1.0 s, 1600 0.4 s). In 240 s of pure noise the mute stayed closed in both modes. The consequence: the first second of an 800XA transmission is cut. The silence can be switched off in the tab.
3. Fix (digimode tabs): the displays that change their content (status line, the line with the word being received in CW/RTTY/PSK31, the FreeDV information) now have a fixed height. Before, they pushed everything below them down by 15 to 80 pixels as soon as something was received, and the PTT key moved with it. Measured on three screen widths: the shift is now 0 px in all tabs that were available for the test (CW, RTTY, PSK31, FreeDV, SSTV); the JS8, FT8 and WSPR tabs use the same rule for their status line.
4. Change (installer): `install.sh` also installs the library `libcodec2` (the package name differs between Debian releases) if the distribution has it.
5. Change (`.gitignore`): `ae_freedv.py` is part of the repository.

### V-131226 CLU

Cleanup at the end of the year.

1. New (digimodes): WSPR tab, built into the app (new file `ae_wspr.py`). Receive: 2-minute slots at even UTC minutes, decoded with `wsprd`; the list shows time, SNR, DT, frequency (with the optional "Dial" value), drift, call sign, locator and power. Transmit: own encoder and 4-FSK synthesis for all WSPR message types, once in the next slot or as a share of the slots (TX share, at random); 111 s continuous, so the PTT timeout must be at least 117 s. Halt stops at once and sets the share to 0 %. Only standard call signs can be sent (for example DL1ABC); CB-style call signs such as 15GZ62 are refused with an explanation. The encoder gives the same symbols as the WSJT-X reference program for all message types, and `wsprd` decodes the app's own test signals down to about -20 dB; on-air tests are still open. Needs `wsprd` (package wsjtx-improved) and alsa-utils. No upload to wsprnet.org. While WSPR runs, no other digimode, test tone or burst can be started, and the other way round.
2. Removed from the web interface (not deleted, commented out in the code): the SUPER SYNC button. It dates from the early days, when strong polling made the display drift. The text is gone from the README and the handbooks.
3. Fix (Setup & Sync): the "⚙ DIGIMODES" button now sits exactly on the line of "⚙ SETUP & SYNC", on every screen size (before it was a few pixels lower on most phones).
4. Fix (audio keys): the texts of the RX audio and TX microphone keys wrap instead of sticking out of the key on narrow displays (two keys side by side).
5. Fix (handbooks DE/EN/FR/PL): the P1-P4 keys no longer appear; the fourth row is described as "Modulation (FM AM USB LSB)", the quick modulation selection. The P label and Super Sync entries are removed.
6. Change (FT8): `jt9` now receives your call sign (`-c`) and the call sign of the station you are talking to (`-x`). The hashed call signs of a QSO (for example `<15GZ62>`) are shown in plain text, as in WSJT-X. Stations you are not in contact with can still appear as `<...>`. The station list also shows the locator when the station sent one (CB-style call signs send none in FT8).
7. New (digimodes): PSK31 tab, built into the app (new file `ae_psk.py`), shown next to RTTY. BPSK31 and BPSK63 with the standard Varicode (table taken from the fldigi source and checked), text -> PSK31 through the sound card in USB mode and PSK31 -> text with an own decoder: automatic search of the signal within ±35 Hz of the set tone, frequency tracking (can be switched off), symbol clock recovery. Same operation as CW/RTTY: call, tone with "Find", text templates, received words blue, your call green, own text yellow; log `psk.log`. Needs only `alsa-utils`. Tested with simulated signals (noise down to about 5 dB in 2.5 kHz, tuning error up to 25 Hz, clock error ±300 ppm); on-air tests are still open. Only one digimode at a time (also with the new tab).
8. Change (WSPR): the WSPR tab is hidden by default, because WSPR is meant for licensed amateurs (standard call signs, fixed power steps that the AE-5900 cannot set). Enable it with `"digi_wspr_enable": true` in `config.json`, then reload the page. The module itself is unchanged.
9. New (logbook): Setup & Sync → **Logbook**. A QSO list on the Pi (file `logbook.json`, not part of the repository): date and time (UTC), call sign, name, QTH, locator, CB channel, frequency, mode, RST sent/received, note, QSL sent/received. Channel, frequency, mode and time are filled in from the radio; **new**, **edit**, **delete**, search; a hint if the same call sign was already logged in the last 24 h. In every digimode tab the button **+ Log QSO** opens the logbook with the data of that tab (FT8/JS8: the selected station with locator and SNR; CW/RTTY/PSK31: the DX call field with RST 599). Export as **ADIF** (for amateur radio logging programs; CB channel in the private field `APP_AE5900_CHANNEL`, no BAND because ADIF has no 27 MHz CB band) and as **CSV** (opens in Excel/LibreOffice). The file is written safely (a backup `logbook.json.bak` is kept).

### V-111226 DTV

1. New (digimodes): SSTV tab, built into the app. Receive: automatic mode detection (Martin M1/M2, Scottie S1/S2, Robot 36, PD90, PD120), the picture builds up line by line, finished pictures are saved on the server and shown in a gallery. A tap opens a picture large; Download saves it on the device you browse with, Delete removes it from the server, Delete all empties the gallery (at most 300 pictures are kept). Send: choose a picture on your device, it is uploaded to the server, fitted to the mode (crop, black bars or stretch), brightness/contrast/colour/B&W adjustable, with a preview as the receiver will get it. The server sends the picture (audio + PTT) and deletes it, together with the audio file, when the transmission ends or is halted. A mode is refused when it does not fit into the PTT timeout. New file: ae_sstv.py; needs alsa-utils and python3-pil. Encoder and decoder were tested against each other (noise, tuning error, clock difference); tests with other SSTV programs and real radio signals are still open.
2. New (installer): option `--with-datamodes` installs the Debian package `hamradio-datamodes` (WSJT-X with jt9/ft8code, JS8Call, fldigi, QSSTV and more; large). `alsa-utils` and `python3-pil` are now always installed.
3. Change (documentation): the SSTV section in DIGIMODES_INTERN.md / _DE.md; the SSTV tab is no longer a placeholder.
4. New (Setup & Sync → Tools): the test tone moved from the Digimodes panel into a new section "Tools". New there: **Burst** mode for range tests (a tone of 1-10 s every 5-600 s, e.g. while driving with a second device). The maximum duration is adjustable (1-720 min, default 30); optional call sign in CW after each tone (checkbox, off by default); each burst is its own PTT cycle; it runs on the server until the time is up or Halt is pressed and stops if the key lock or a menu blocks transmitting. While a test tone or burst runs, no digimode can be started.

### V-091226 DGP

1. Change (digimode PTT): while a digimode program (JS8Call, WSJT-X via CAT "T 1" or the TX curl command) holds PTT, the 30 s connection-loss cut-off no longer applies, because single frames can last much longer (JS8 Slow 30 s, WSPR 110 s). The PTT timeout in Setup stays as the upper limit. Safety: if the program's CAT connection breaks while it holds PTT, PTT is released at once.
2. Change (CAT, frequency command F): the frequency is no longer typed into the radio while it is transmitting, the key lock is on, or a radio menu is open or busy. The program that asked gets an error reply (RPRT -1) instead of a silent wrong frequency.
3. New (digimodes, stage 2): button "⚙ DIGIMODES" right of "⚙ SETUP & SYNC". It is a switch: the key area is hidden and a digimode panel appears under the display (PTT stays visible); "◀ KEYS" switches back. The panel runs a check and offers tabs only for programs found on the Pi (JS8: js8call; FT8: wsjtx or jt9; WSPR: wsprd or wsjtx; SSTV: qsstv or slowrx). JS8Call is also found under the name "JS8Call" (capital letters, as in the GitHub version); an AppImage or other path can be set in config.json as "digi_js8_path". Without any program it shows an install hint. The tabs have no controls yet; they follow in the next stages.
4. New (digimodes, stage 3): JS8 tab. The tab starts and stops JS8Call without a window (QT_QPA_PLATFORM=offscreen), connects to its JSON API and shows frequency, offset, speed, received messages and the station list. You can send text (Enter or Send), send a CQ, halt the transmission, tune and change the speed. A tap on a station puts its call sign into the text field. Sending and tuning are refused while the key lock is on or a radio menu is open. New file: ae_js8.py (copy it together with the other files). Needed JS8Call settings (File > Settings > Reporting): enable "TCP Server" with port 2241 (or set "digi_js8_port" in config.json) and "TCP Max Connections" of at least 2; CAT: Hamlib NET rigctl 127.0.0.1:4532, PTT method CAT with the command curl -s http://127.0.0.1:5000/api/cmd/TX?state=%1 . Only one digimode program at a time. The program writes its console output to js8call.log. Quick commands: after tapping a station, the two drop-downs "Ask the station ..." (SNR?, GRID?, INFO?, STATUS?, HEARING?, QSL?, AGN?, HW CPY?) and "Reply ..." (SNR with the measured value, GRID with your own grid, ACK, NACK, RR, QSL, YES, NO, FB, 73, SK) put "CALL COMMAND" into the text field. Nothing is sent until you press Send. On desktop and landscape screens the panel is as wide as the display. Timeline colours (meant as the common scheme for all digimode tabs): received = blue, sent by you = yellow (copied into the list when you press Send, marked "TX"; the program does not report the sent text back), addressed to you = green. Settings of the programs (call sign, grid, audio, CAT) are made in the programs themselves: start each program once on its own and set it up before using it here.
5. New (digimodes, stage 4): FT8 tab without WSJT-X. The app receives with `jt9` (every 15 s slot, recorded with `arecord`) and transmits with `ft8code` plus its own GFSK synthesis (`aplay`), so CB call signs work too. Install: `sudo apt install wsjtx-improved alsa-utils`. Enter your call and grid in the tab, press Start. Decodes use the same colours as the other tabs; tapping a station selects it and the dropdown fills reports, R-report, RRR, RR73, 73 or CQ into the message field. Send queues the message for the next slot of the opposite parity, Halt cancels. Audio devices: `digi_ft8_in`/`digi_ft8_out` in config.json (default `default`, needed with PipeWire). Run only one digimode program/tab at a time. Only tested with simulated programs so far: first transmissions with the antenna switch on Dummy. Auto reply (switch in the tab, always off after start): answers stations that call you with report, R-report, RR73 and 73 in the correct slot; repeats up to 3 times after 60 s of silence; one QSO at a time; Halt, Stop, an error or a manual Send switch it off. Everything is written to `ft8.log` (button "Log" in the tab, next to ae_5900_v2.py). Clock check: the FT8 tab warns (yellow/red) when the system clock is not NTP-synchronised or off by more than 200 ms; the state is also written to `ft8.log` at Start.
6. Change: notes below the lists ("Queued ...", "starting ...") disappear after a few seconds; "starting ..." disappears as soon as the program is connected.
7. New (digimodes, stage 5): CW tab. Text -> CW: the app generates the tone (default 700 Hz, 5-40 WPM, soft edges, prosigns such as <AR> <SK> <BT> <KN>) and plays it through the sound card in USB/SSB mode; PTT is held for the whole text. Text templates (CQ, call, 599, QRZ?, TU 73 SK ...) fill the field first, sent only with Send. CW -> text: own decoder (no extra program), tone set by hand or with "Find" (searches the loudest tone of the last 2 s), speed is learned automatically. Received words are blue, words with your call green, own text yellow. Needs only `alsa-utils`. Hand-keyed CW with noise gives errors; the decoder is an aid for reading along. Log in `cw.log` (button "Log"). Only one digimode at a time (CW, FT8, JS8).
8. New (digimodes, stage 6): RTTY tab. Text -> RTTY: Baudot (ITA2), AFSK through the sound card in USB mode, default 45.45 baud, 170 Hz shift, low tone 2125 Hz (50/75 baud and shifts 85-850 Hz selectable, "Reverse" swaps the tones); the letter/figure shift is re-sent after every space so all receivers decode it. Same templates as CW (incl. the AE5900 Remote test text). RTTY -> text: own decoder with two correlators and start-bit edge detection, "Find" sets the low tone from the loudest tone of the last 3 s, the display shows decoded/faulty characters. Received words blue, your call green, own text yellow; log in `rtty.log`. Only `alsa-utils` needed. Only one digimode at a time (RTTY, CW, FT8, JS8). CW and RTTY engines restart themselves if a thread dies or the sound card stops delivering.
9. Change (digimodes layout): the keys no longer disappear. The Digimodes panel opens between the display/waterfall and the control keys (phone), and on the desktop under the display, between display and keys, while the number pad and the right column stay where they are. The button "⚙ DIGIMODES" becomes "✕ DIGIMODES" while the panel is open; so channel and frequency stay controllable during digimode operation.
10. New (digimodes): Test tone row in the Digimodes panel: single tone or two-tone (700 + 1900 Hz), level in %, duration up to 15 s, Halt button. For setting levels, tuning an antenna tuner and checking power. New page SSBPOWER.md: steady tones reach only part of the rated power on the AE-5900 because of the SSB ALC; a test with the service menu entry SBMOL, with warning, at your own risk.
11. Change (CW decoder): more robust against fading and short drop-outs inside a tone. A short drop-out no longer splits a dash into two dots, and the signal level follows fading faster, so weaker tones after a fade are still detected. In a simulation with 6 dB fading (0.4 Hz) the error rate fell from about 53 % to under 1 %; in noise-only signals the result got better too. Not yet confirmed with real signals.

### V-071226 VFK

1. Change: in VFO mode the channel field shows "VFO" (as the radio's own display does) instead of "- -"; if a CB channel is clicked or hit, its number is shown instead.
2. Change: colours. VFO mode: frequency and channel/VFO field are blue. Channel mode: green.
3. New: "VFO / CH - Correct status" in "Status correction override" (same style as MODE and ASQ) corrects only the web interface when it is out of sync with the radio. No keys are sent to the radio. After "Check display", if the display and the WebUI disagree, a button "Adopt display state" offers the same correction.
4. New: adjustable connection-loss timeout (PTT cut-off), 5 to 45 s, default 30 s, stored in config.json. If the browser sends no sign of life for this long while transmitting, the transmitter is switched off. A too short value can cut a transmission on short mobile-network dropouts.

### V-301126 VFK

1. New: VFO key. In Setup & Sync there is a key "CH > VFO" / "VFO > CH" that switches the radio and the web interface together between channel mode and VFO. It forces channel 01 (when going to channel mode, in the country band you used last) or 27.555 MHz (when going to VFO), so both sides are in the same, known state afterwards. It operates the radio key P4, which has to be set to VFO (see 3). VFO is no longer part of the list "Multinorm bands"; the list is locked while VFO is active, and the key brings you back to the remembered country band.
2. Change (safety): the P1-P4 keys are no longer offered in the web interface (they are commented out in the code, not deleted). Reason: with a P key on the radio the radio's own VOX could be switched on, which is not acceptable with the T/R switch. Only P4 is used, and only through the VFO key. The key row "AMM-500 default (P1-P4)" is gone from the selection; if it was selected, REC/PLAY is shown instead. The P1-P4 labels are not needed any more.
3. New: Setup & Sync -> "Radio key P4 and firmware". "Set P4 to VFO" drives the radio menu and sets P4 to VFO (needs mic type TYPE 2 and the radio in HF mode). With a camera and "Display read allowed", "Status check (camera)" takes a picture of the firmware display (V 1.1 or V 1.12) and of the P4 display. You read the pictures and set the two selections yourself; there is no text recognition in this step.
4. New: VFO step on the radio, readable and settable with the camera: "Read (camera)" shows the radio display, you choose the value under "VFO step on the radio"; "Set" clicks to the new step (with a check picture) and adjusts the "VFO freq. step" of the web interface. The step only affects the UP/DOWN keys and the wheel; typed frequencies are always exact.
5. New: "Check display" reads with the camera whether the radio shows VFO mode, channel mode or a menu, and compares that with the web interface. The VFO key then goes by the display. This is the only step that uses text recognition (tesseract).
6. New: RF waterfall: the current channel is shown only as the big number; the neighbouring channels are small numbers and can be clicked (channel mode: switches to that channel; VFO: sets exactly that channel frequency, independent of the VFO step). In VFO mode all 11 m channels are shown (EU 1-40, DE 41-80, UK as U01-U40).
7. Change: the new Setup areas are coloured sections like VOX and T/R switch, and the pictures have the same size everywhere.
8. All camera functions need "Display read allowed" (Setup & Sync -> Camera) and a switched-on camera. Tips: see the README, section "Camera: reading the radio display".

### V-271126 WHL

1. New: VFO wheel. In the VFO band the buttons S-SCAN and MW are replaced by a horizontal wheel (swipe left/right, or the mouse wheel on a desktop; swipe right = frequency up). One notch is the "VFO freq. step" of Setup & Sync. A few notches are sent to the radio as single UP/DOWN presses; if you turn faster (6 notches or more at once) the program collects them and sends the finished frequency like a typed entry, which also brings the radio and the display back in line. The frequency in the display follows the wheel at once. The wheel is dimmed while transmitting, in PA mode, with LOCK and while the radio menu is open. In all other regions S-SCAN and MW stay as they were. Important: the step in "VFO freq. step" and the step set on the radio must be the same, see the README.
2. New: auto-completion in the VFO keypad. 1-2 digits still select a channel, 7 digits are sent at once; now 3-6 digits are filled with zeros after the short wait (27555 gives 27.555 MHz, 275 gives 27.5 MHz). A result outside 24.715-30.105 MHz is dropped as before.
3. New: RF waterfall "around the channel" can be 300 or 400 kHz wide now (400 kHz is about 40 CB channels). With an OpenWebRX the profile must be wide enough, otherwise the display shows the waiting message.
4. Fix: the PTT key no longer lights up orange for a moment when you release it. Orange ("VOX TRANSMITTING") now only appears when the software VOX itself transmits; transmitting with the PTT key is always red. The program also notes every release now, so the radio's own "transmitting" report during the roger beep is not taken for a VOX.
5. Softer look while a key is being processed: the keys keep their colour during the short lock after a key press (they are only slightly dimmed), so the interface no longer flickers when you press quickly. The longer locks (MUTE, ASQ, squelch reset) stay grey, but fade in and out.
6. Fix: Android: the selection list "WebAudio rate" flickered about once a second while it was open, because an entry was rewritten with every status update. It is only written when something changes now.

### V-201126 CTL

1. New: remote control of the radio menu. Under the camera picture (Setup & Sync -> Camera, and on the picture-only page `/cam`) there are five keys: BACK, UP, DOWN, ENTER and MENU. MENU is held for 2 seconds, like on the radio, and opens the menu. After that BACK/UP/DOWN/ENTER are active; each key press keeps the menu window open for 10 seconds. While the menu is open, the normal device keys are locked (in the web interface and on the server), so nobody changes the channel by accident while navigating the menu. The program counts the menu levels (menu list, sub menu, changing a value; ENTER on the value confirms it and goes one level back) and shows how many BACK presses close the menu ("Menu open, level 2: BACK 2x closes it"). A BACK on the top level closes the menu: the menu keys turn grey again and the normal keys are free at once. If the program loses count (an entry without a sub menu, for example), the 10-second window ends it. Please do not press BACK more often than shown, on the radio a BACK in the closed menu operates the EMG key. The camera is not required for the keys, but without it you do not see the menu.
2. New: modulation quick row FM / AM / USB / LSB (blue, orange, violet, pink). Select it as the 4th key row (swipe or arrows, or Setup & Sync) like P1-P4 or REC/CQ. A tap switches directly to the wanted mode with the proven method (mode key clicks, as OpenWebRX/Hamlib do), and it respects the settings Skip PA / Skip CW (FW 1.12), so fewer clicks are needed there. Modes that cannot be reached with the current settings are greyed. The current mode is highlighted. The first press after a wrong first digit ("0-") only ends the input, as for the other device keys.
3. Tested on a radio without FW 1.12 (modulation row) and in a simulation (menu levels). Feedback with FW 1.12 and on the menu levels is welcome.

### V-181126 CID

1. Security: the PTT kill switch now watches the device that is transmitting. Every browser tab gets its own ID. If the device that holds PTT in the web interface disappears (crash, lost connection, closed browser), TX is cut after 30 seconds, even if other browsers or phones stay connected, for example a forgotten computer at home. So the web interface can be open on several devices at the same time; any device can still release PTT at any time. Programs without an ID (JS8Call/`curl`, Hamlib/rigctl, key box) behave as before. The software VOX has its own protection (TX ends when the microphone stream stops).
2. Fix: channel entry on the keypad. When a first digit was hit by mistake (the display shows "0-") and then a device key is pressed (channel up/down, mode, A/SQ +/-, ASQ, LOCK, MUTE, P1-P4 or PTT), the radio only leaves the input and does not execute the key, but the web interface executed it and kept showing "0-" until the wait time was over, so radio and web interface ended up one step apart. Now the first press only ends the input on both sides (the key is still sent to the radio); the next press acts on both. Releasing PTT is never affected, and neither are programs such as JS8Call or Hamlib/rigctl.
3. "Status correction override": the checkbox "VOX - Reverse status" is gone (the VOX is software now and no longer mirrors a radio state), and the wrench icon in the title is removed, so the menu looks like the others.

### V-151126 VOX

1. New: the VOX is now a software function of the program. The VOX button no longer sends a command to the radio; instead the microphone of the browser triggers PTT when the level goes above a threshold. Setup & Sync -> Radio & keys -> "VOX (software)": Sensitivity (with a live level bar and the trigger line), Delay after speech (200-5000 ms, default 800) and "Do not key while a signal is received". The audio of the first syllable is held back until PTT is really on, so the beginning of the speech is not cut off. At the end the roger beep is sent and PTT is released. Switching VOX off releases PTT at once, also while there is noise. Because it uses the same PTT path as everything else, the VOX also goes through the T/R switch. The browser microphone must be running ("Talk (mic)").
2. The VOX of the radio itself is not used any more. After the update the VOX starts switched off. If it was switched on before, check in the AE-5900 menu that the VOX of the radio is off (a self-transmitting radio is still stopped by the program, but it would transmit briefly each time).
3. T/R switch: long port names in the status line wrap now.

### V-141126 TRS

1. New, optional: T/R switch. An ESP32-C3 with a relay grounds the SDR branch while the AE-5900 transmits and connects it again for receiving, so an RTL-SDR on the same antenna is protected. Setup & Sync -> Radio & keys -> "T/R switch": on/off switch, lead and hold time (default 50 ms), port (automatic by default), status line with connection check and a "Test relay" button. It can only be switched on while the ESP32 is connected. If the ESP32 does not confirm the grounding, the radio does not transmit (red message). The relay is de-energised in the grounded position, so power loss, a crash or a lost connection always end safe; the ESP32 also falls back by itself without the heartbeat of the program. Sketch, parts list and schematic: [TRSWITCH.md](TRSWITCH.md). Built and tested with an ESP32-C3 Super Mini and an HK19F-5V relay. Keep VOX off.
2. Internal: all PTT switching (web interface, Hamlib/rigctl, digimode gateway, CQ/QSO playback, PTT timeout and kill switch) now goes through one central function.

### V-111126 ADR

OpenWebRX address per function: the RF waterfall and the S-meter each have their own OpenWebRX address (default 127.0.0.1:8073), Setup & Sync -> "Display & background" (waterfall) and "S-meter & RF waterfall" (S-meter). So you can use two different OpenWebRX servers at the same time, for example one per antenna, or a ESP32 S-meter together with the waterfall of any OpenWebRX in your network. With the same address on both only one connection is opened. The entry "RF waterfall" in the display mode shows the selected source and address.
The S-meter status line now shows the reading in percent and tells you when it is below "Floor" or above "Full", so a not yet calibrated source no longer looks dead.
"Status correction override" moved into its own collapsible section between "Camera" and "Security".
Documentation: new section "Digimodes (WSJT-CB, WSJT-X, JS8Call)" with a virtual audio cable and pictures.

### V-291026 AUD

1. Fix: "CQ REC" recorded only an empty file (44 bytes). The recorder looked for the old Mumble connection and never found the microphone stream of the WebUI, so it recorded silence. It now connects to the microphone stream (it keeps trying while recording) and the log tells you if it cannot find one. The browser microphone (🎤) must be running while you record.
2. New: microphone selection (Setup & Sync -> Audio). "Device microphone" uses the phone's or computer's own microphone, so a Bluetooth headset is no longer forced into hands-free mode (poor sound) when you start the microphone. You can also pick any single input. Stored per device; falls back to the system default if the chosen one is not available. Tested on Android and desktop; browsers that do not allow a choice (iPhone/Safari) keep using the default - feedback from iPhone users is still pending.
3. New: audio output selection (Setup & Sync -> Audio). The received audio can be played on a chosen device of the computer, for example the monitor of the sound card or a virtual audio cable, so WSJT-X or JS8Call on the same computer can decode it without further tools. Tested with WSJT-X and JS8Call on Ubuntu with Brave, Chrome and Firefox. Needs a browser that supports choosing the output (Chrome, Edge, Brave, current Firefox on the desktop).

### V-281026 WFS

1. RF waterfall and S-meter are independent now: you can use the ESP32 S-meter together with the OpenWebRX (or SDR dongle) waterfall. A new selection "RF waterfall source" sits in Setup & Sync -> Display & background, together with all waterfall options (on/off, span, "keep running while transmitting"). Switching the S-meter source no longer touches the waterfall, so the display mode does not have to be changed a second time. OpenWebRX is only contacted while the waterfall is switched on and someone is watching it. Existing installations keep the behaviour they had (the waterfall uses the S-meter source) until you choose a source.
2. The waterfall message on the display now names the chosen source and shows its state (for example "waiting for OpenWebRX data ... (connected, waiting for config)").

### V-281026 SET

1. S-meter, hardware mod (ESP32): new calibration. In Setup & Sync -> S-meter & RF waterfall you now find Floor (0 %) and Full (100 %) with the live reading of the ESP32 and the "= now" buttons, plus RESET (60 / 98). Before, the values 60 and 98 were fixed in the program. The ESP32 itself sends only 0-100, so the resolution is about 38 steps; the firmware is unchanged.
2. Roger beep: your own sounds can be uploaded (UPLOAD next to the selection). Any common audio file (WAV, MP3, OGG, M4A, up to 5 seconds) is converted in the browser to a small mono WAV. A play button lets you listen to a beep on the device you use; your own beeps can be deleted again. They are stored as `beeps/user_NAME.wav` (add `beeps/user_*.wav` to `.gitignore`). The beep setting is now checked on the server (only existing files).
3. Setup & Sync is tidied up into collapsible sections: Radio & keys, Audio, Display & background, S-meter & RF waterfall, Camera, Security, and the status correction. Several sections can be open at the same time, so you can keep the camera preview in view while adjusting settings. Which sections are open is remembered per device. Nothing was removed.
4. 4th key row: swipe left/right on the row, or use the two slim arrows beside it, to switch between P1-P4, REC/CQ and the custom keys. The choice is stored on the server and applies to all devices at once; no page reload any more. Works the same on phone, tablet and desktop.

### V-231026 PWD

1. Security: the web interface is now protected by a password. After the update the page asks you to set one at the first visit (only possible from your own network: LAN, Tailscale or the Raspberry Pi itself). A semi-transparent window sits above the interface until you have logged in. The password is stored only as a hash in `config.json` (new keys `auth_hash`, `auth_secret`, `api_key`), the login is remembered for 30 days per device, and wrong passwords are slowed down (5 tries, then 30 s, 60 s, 120 s ... up to 15 minutes per address). Setup & Sync has a new "Security" block: change the password (this logs out all other devices), log out, and the key for other programs. The installer can ask for the password too (`bash install.sh --with-password`, or answer the question at the end). Forgotten: `python3 ae_auth.py --set-password` on the Raspberry Pi (stop the program first: `systemctl --user stop ae5900`).
2. What is protected: everything except the page itself, i.e. all `/api/...` calls, the WebSocket (audio, microphone, waterfall) and the camera. The camera page `/cam` and the pop-out link work after you have logged in on that device. Requests that a web page from another site sends in your browser are always refused (this closes the way for "drive-by" attacks from the internet while you browse, also without a password). The terminal commands of the custom keys are no longer sent to anyone who is not logged in, and can only be changed after logging in.
3. Tools on **other** computers: the PTT calls (`/api/rig/ptt/0|1` and `/api/cmd/TX?state=...`) need a key now, because they cannot log in: add `?key=KEY` (or `&key=KEY`), or send it as the header `X-API-Key`. You find the key in Setup & Sync -> Security (SHOW). The key allows PTT only, nothing else. Programs on the Raspberry Pi itself (127.0.0.1), for example `curl` from JS8Call on the Pi, work as before without a key. The OpenWebRX PTT button in the Hamlib/OpenWebRX handbook now has a `ALBRECHT_KEY` line for the key.
4. Not protected, because these protocols have no login: the Hamlib/rigctl port 4532 and the digimode UDP port 2442. Never make them reachable from the internet. The README now lists all ports and what they do.
5. The secret that signs the login (replacing the fixed word in the program) is created individually on each installation. `config.json` is set to readable by the owner only.

### V-221026 LAY

1. The three-column layout that users liked on the phone in landscape mode is now also the desktop layout (number pad left, display and function keys in the middle, PTT and audio buttons on the right). On large screens it is centred and limited to 1560 px, with clearly larger text and buttons (about 20 % larger than on the phone, so it is easy to read from a distance). The enlargement applies only to real desktop screens (mouse); phones and tablets in landscape keep their size, portrait is unchanged.

### V-221026 TLS

1. Fix: HTTPS (port 5443) no longer dies after a network change, a dropped connection or a Tailscale reload on a phone. The cause: the web server did the TLS handshake in the loop that accepts connections, so one half-finished connection blocked every further HTTPS connection (plain HTTP kept working, only a restart helped). Now every connection does its handshake in its own thread with a 10 s time limit, and dead connections are cleaned up by TCP keep-alive. Reproduced and checked with a test setup (stalled, garbage and half-open connections); the live WebSocket/microphone part over HTTPS still has to be checked on a real device.
2. Microphone safety: if the microphone disappears while "Talk (mic)" is active (incoming phone call, another app takes the microphone, permission revoked), the browser now switches the microphone off and releases PTT, instead of carrying on without modulation. The button then shows "Mic lost (call?)".

### V-211026 UIS

1. Display settings are now stored in `config.json` and apply on all your devices as soon as you change them once: the display mode (Bars / Waterfall / Both / RF waterfall), the contrast and speed of the audio waterfall and the contrast of the RF waterfall. Until the program has stored a value, the value your browser had remembered is still used, so nothing is lost. The S-meter source and the RF waterfall switches were already stored in `config.json`. Audio settings and keyboard shortcuts stay per device on purpose.

### V-211026 OWF

1. RF waterfall with OpenWebRX as S-meter source: the program now also takes the waterfall rows from your OpenWebRX (spectrum of its whole profile, cut to the window around the channel). So it works without a dongle of its own, e.g. when OpenWebRX already uses the dongle. The display mode "RF waterfall" and the settings (width, contrast) are the same as with the dongle. Your own transmissions are always shown (marked red), because OpenWebRX is only listening. The resolution depends on the OpenWebRX profile (sample rate / FFT size), so it can be coarser than with a dongle of its own. Not tested against a real OpenWebRX yet.

### V-211026 RFF

1. RF waterfall display: the green line on the current channel is gone (it covered the signal). The triangle at the top marks the centre; the channel number and the grey neighbour lines stay.

### V-211026 RFE

1. Fix: in the display mode "RF waterfall" the waterfall now scrolls the same way as the normal waterfall (the new rows did not stay visible on some devices). The triangle marker at the top (centre of the window = the current channel) is shown again, as in "Both".

### V-211026 RFD

1. The RF waterfall is now a fourth DISPLAY MODE (SETUP & SYNC -> Display mode -> "RF waterfall (SDR dongle)"). It fills the whole display from edge to edge, with the channel grid marked (current channel green, number above the S-meter bar) and your own transmissions marked red at the left edge when "keep running while transmitting" is on. The choice is remembered per browser; selecting it switches the waterfall on in the program (it still only calculates while a browser is watching). It needs the S-meter source "SDR dongle" - otherwise the display says so. Width and contrast are set in the SDR section.

### V-211026 WFL

1. RF waterfall (optional, off by default) in SETUP & SYNC: with the S-meter source "SDR dongle" a second display shows the radio spectrum around the current channel, so you can see QSOs on the neighbouring channels. The window (40 / 60 / 100 / 200 kHz wide) is centred on the channel; the channel grid is marked, the current channel in green. The colours follow the noise floor automatically, "Contrast" sets the range. It uses the IQ data the S-meter already reads from the dongle; nothing is calculated and nothing is sent while the waterfall is switched off or not open. Needs roughly 10-15 % of one Raspberry Pi 3 core while open (estimate, not measured).
2. Optional "keep running while transmitting": the dongle is then not released during TX, so your own signal appears in the waterfall (marked red at the left edge). Only with a separate receive antenna at some distance. Never connect the dongle to the transmit antenna or the antenna socket of the radio. The S-meter value is not updated during TX.

### V-201026 CAM

1. Camera in SETUP & SYNC (optional, off by default): watch your radio with a USB webcam. A drop-down lists the cameras found, plus resolution (320x240 / 640x480 / 1280x720), horizontal flip and vertical flip. PREVIEW shows the picture in place; `/cam` shows the picture only (for a second screen or a bookmark). It needs no OpenCV, only the package `ffmpeg` (`sudo apt install ffmpeg`, or `bash install.sh --with-cam`). ffmpeg only runs while someone is watching, so a switched-off camera causes no load and no network traffic. The camera has to deliver MJPEG (practically every USB webcam does).
2. Start check: if a required Python package is missing, the program now prints the exact `sudo apt install ...` line instead of a traceback. Optional programs (ffmpeg, rigctld, rtl_sdr) are reported at start only when the matching function is switched on.

### V-181026 LSC

1. Smartphone landscape mode: in landscape orientation the layout has three columns. Left: keypad with CLAR +/STEP/CLAR - above MIC +/RB/MIC -. Middle: display and function keys. Right: PTT and the two audio buttons. SETUP & SYNC stays below the layout. Portrait mode and the desktop layout are unchanged.

### V-151026 INS

1. Installer: new option `--with-sdr` for an RTL-SDR dongle as S-meter (installs `rtl-sdr`, blocks the DVB driver, checks the dongle and whether another program such as OpenWebRX uses it). The log hint at the end now shows a command that works. The installer is started with `bash install.sh` (no `chmod +x` needed) and sets `core.fileMode false`, so `git pull` is no longer blocked by file permissions.
2. README: installer options, a troubleshooting section, contact/feedback (Telegram). Handbooks: notes on microphone gain, log and contact.

### V-151026 SVC

1. Bugfix: the program now also starts as a system service (`ae5900.service`, e.g. after the installer). Without a terminal it stopped with "The Werkzeug web server is not designed to run in production" and restarted in a loop (HTTP and HTTPS both missing). It worked only when started by hand in a terminal.

### V-141026 BGD

1. Background image: the repository ships `static/bgr_default.jpg`. Your own image (CHANGE in Setup & Sync) is stored as `static/bgr.jpg`, which is ignored by git, so `git pull` never conflicts with it. RESET returns to the default image.

### V-141026 MOD

1. Correction of Hamlib/Rigctl code when using Openwebrx as client and S-SMETER
2. Mode changes via Hamlib/Rigctl respect the Skip PA / Skip CW settings and no longer jump to a wrong mode

### V-131026 SMT / BGR

1. Additional implementation: Use RTL-SDR dongle with dedicated antenna as an S-meter (only the `rtl-sdr` package is required)
2. Additional implementation: Use OpenWebRX server as an S-meter (a dedicated, private, non-public OpenWebRX server is required)
3. Added a background image uploader (just for fun)

### V-121026 BAR

1. Bug fix – Firefox Mobile stuttering during page load & iOS freeze – Please test
2. Audio button adjustments

### V-061026 CLS

1. Clarifier bugfix

### V-051026 NDG - WebAudio update - PLEASE TEST

1. WebAudio reconfigured for less lags on mobile browsers
2. Small bugfixes in buffer and timing
3. Tried to implement an AudioWorklet/Ringpuffer like you might know from openwebrx

When you report, please include:
1. Sound card (or the output of: pactl list short sources)
2. The "[AUDIO-ROUTING] Karte: ..." line from the log
3. Browser + version, and whether audio stutters in the first seconds
4. The "Live:" and "net:" lines from Setup & Sync (screenshot is fine)
5. Background / screen-off: does the audio keep running?

### V-041026 RMF *MILESTONE UPDATE*

1. New audio engine: smoother, lower latency, self-correcting. Rate and buffer settings are adjustable in "Setup & Sync."
2. New sound card detection: now works with most USB sound cards, not just C-Media devices.
3. S-SCAN / MW: waits 3 seconds after the signal ends before resuming the search. SCROLL speed is adjustable.
4. Key and control box support (optional; disabled by default): U/D = Channel, M = Mode, A = ASQ, S = Scan (long press = Scroll), F7/F8 = TX on/off.
5. Reduced data traffic for the waterfall display.
6. New installer (install.sh): starts automatically on boot; Mumble is now optional.

Note: Please update ae_5900_v2.py, index.html, and install.sh, then restart the program. You can find new configuration options in "Setup & Sync."

### V-300926 SWX

1. RX audio rebuilt; continues running in the background.
2. SCROLL function added to S-SCAN / MW (channel scanning with squelch open). To activate, press and hold the S-SCAN or MW button.

Note: Please take a look at the Setup & Sync section. There are new settings available, including for the waterfall.

### V-290926 AFX

1. Audio volume fix
Loud spikes upon connecting have been removed.

Note: Please take a look at the "Setup & Sync" section. There are new settings available there, including options for the waterfall display.

### V-270926 WBA

1. Waterfall adjusted
2. Bug fixes
3. WebAudio integrated via HTTPS/port 5443. The controls for WebAudio are located in the Setup & Sync section.

Note: Please take a look around the Setup & Sync area. There are new settings there, including some for the waterfall.

### V-250926 WFB

TESTING! I need to see for myself if I like this.

1. Fixed a "shaking" glitch in the desktop view.
2. Audio bars are now rendered with finer detail.
3. In Setup & Sync, you can choose between audio bars, a waterfall-like display, or both.

### V-240926 BGF

After a long, necessary hiatus, here are at least a few bug fixes.

1. S-Scan optimized.
2. Fixed errors in CLAR +/- UP/DOWN controls.
3. A/SQ Res. now provides visual feedback again.
4. UP/DOWN controls are now available in PA mode. This allows for blind adjustment of the physical device's volume if it is too quiet or too loud.

### V-200726 BTVO

1. S-meter via BT option
2. More stable VFO
3. CH50 bug fix

### V-090726 i3/a6 B-VFO

1. VFO Mode added.
2. Video tutorials added
3. Some bugfixes in UI

### V-050726 i1/a9 RIGC

1. hamlib/rigctl functions added.
   install dependencies (sudo apt install libhamlib-utils)

2. Openwebrx TX-Button is available in openwebrx_ptt_code.txt // copy/paste ready.
3. New install.sh added.

### V-300626 i4/a1 DSPx

1. Automatic adjustment to the display size between smartphone and computer.

### V-280626 i1/a1 BF

1. Bugfixes für V-240626

### V-240626 i1/a4 JS8

1. Reimplementation of JS8call control.
   
 As trigger in JS8call in Radio / Rigoptions (will switch on/off automatically) use:

```bash
curl -s http://127.0.0.1:5000/api/cmd/TX?state=%1
```
 In other digimodes use for TX:
  ```bash
  curl -s http://127.0.0.1:5000/api/cmd/TX?state=%1
```
 For RX:
 
   ```bash
    curl -s http://127.0.0.1:5000/api/cmd/TX?state=%0
```

Replace 127.0.0.1 with your ip.
You can also build a on/off script with these commands.

2. VOX bugfixes

### V-210626 i6/a9 BPLC

1. ALL country codes added. Greetings to my testers in Poland and Great Britain.
2. Again, some Bugfixes for FW 1.12 users.

### V-190626 i2/a5 CQRP

1. New terminal keys can be selected and edited in Setup & Sync.
2. Keys can be used to record and play back QSOs, as well as to record and repeat CQ calls. This function can be selected in Setup & Sync.
3. Bugfixes

### V-170626 i4/a1 FLK

1. Some bugfixes in UI.
2. A/SQ level to display added. Please first use A/SQ Res. (will run about 25sec) then use the A/SQ +/- buttons.
3. Ugly movement of buttons fixed.

### V-150626 i4/a5 BTN

1. Button bugfixes.

### V-120626 i1/a1 LN-RB

1. Roger beep switch added.

### V-110626 i9/a9 LNG

1. The language of the manual under Setup & Sync changes according to the browser language setting.

### V-110626 i8/a9 VX-RB-SM-MW

1. VOX function fixed.
2. Rogebeep function implemented.
3. Simulation mode added for testing without the box.
4. MultiWatch fixed.
