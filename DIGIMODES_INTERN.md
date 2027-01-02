# Built-in digimodes (FT8, CW, RTTY, PSK31, SSTV, FreeDV, WSPR)

Wechsle Sprache zu DE: [🇩🇪 Deutsch](DIGIMODES_INTERN_DE.md) · Back to the [README](README.md) · External programs: [DIGIMODES_EXTERN.md](DIGIMODES_EXTERN.md)

FT8, CW, RTTY, PSK31, SSTV, FreeDV and WSPR run **inside the AE5900 Remote itself**, on the Raspberry Pi. No second program with a window, no virtual audio cable, no browser audio. The app listens to the sound card of the Pi, decodes, and sends by playing audio to the radio and switching PTT itself.

Open them with the button **⚙ DIGIMODES** at the bottom right (next to ⚙ SETUP & SYNC). The panel opens between the display and the keys; **the keys stay usable**, so you can still change channel and frequency. The button turns into **✕ DIGIMODES**; press it to close the panel. A running mode is marked: its tab gets a green frame and a dot, and the button shows "● DIGIMODES" in green, also when the panel is closed.

> **Status:** developed and tested by the author with a second receiver (OpenWebRX) and test signals. CW and RTTY have so far been tested with simulated signals; on-air experience is still thin. Feedback is welcome. Check the laws of your country before transmitting digital modes on your band; the app does not choose a frequency for you.

## What you need

| Mode | Programs on the Pi | Install |
|---|---|---|
| FT8 | `jt9`, `ft8code`, `arecord`, `aplay` | `sudo apt install wsjtx-improved alsa-utils` (the package name differs between distributions; `wsjtx` also contains `jt9` and `ft8code`) |
| CW | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| RTTY | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| PSK31 | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| FreeDV | library `libcodec2` (no program) | `sudo apt install libcodec2-1.2` (the package name differs between releases) |
| SSTV | `arecord`, `aplay`, Python module PIL | `sudo apt install alsa-utils python3-pil` |
| WSPR (hidden by default, see below) | `wsprd`, `arecord`, `aplay` | `sudo apt install wsjtx-improved alsa-utils` (`wsprd` is part of the WSJT-X package) |

All of it, plus WSJT-X and JS8Call, comes with `bash install.sh --with-datamodes` (Debian package `hamradio-datamodes`; large). The installer always adds `alsa-utils` and `python3-pil`.

Check: `which jt9 ft8code arecord aplay`. A tab only appears when its programs are found. After installing, reload the page.

## Audio and radio

- The app uses the **default sound device of the Pi** (`default`). That must be the sound card that is wired to the radio (the same one the WebAudio uses). With PipeWire use `default`; a direct `plughw:` device is usually busy.
- Another device: set it in `config.json` (restart the app), for example `"digi_ft8_in": "plughw:1,0"`. The keys are `digi_ft8_in/out`, `digi_cw_in/out`, `digi_rtty_in/out`, `digi_wspr_in/out`. `arecord -l`, `aplay -L` and `pactl list short sources` show what exists.
- Put the radio in **USB (SSB)** mode. All three modes send an audio tone through the microphone path; this is **not** the radio's own CW mode.
- Set the playback volume (`alsamixer` or `wpctl`) so the signal is clean: no ALC action, no splatter. Less is more.
- **First test with the antenna switch on Dummy** (or a dummy load) and a second receiver, for example your OpenWebRX. Let it decode your own signal before you go on the air.
- PTT is switched by the app. The 30 s connection-loss cut-off does not apply to digimode transmissions (they can be long); the PTT timeout (Setup & Sync) still limits them. **Halt** stops sending at once.
- Only **one digimode at a time** (FT8, CW, RTTY, PSK31, FreeDV, JS8). Press Stop in the running tab first.
- The **frequency and channel are yours to choose**, with the keys of the WebUI. The app does not set them.

## FT8

1. Enter your **call sign** and **grid** (4 or 6 characters), press **Save**, then **Start**. The tab now listens in 15 s slots.
2. The timeline: **blue** = received, **green** = addressed to you, **yellow** = what you sent. The list "Stations" shows who was heard. Tap a station to select it.
3. The dropdown "Message to the selected station" fills the text field with CQ, Call, Report, Report + R, RRR, RR73 or 73. Check the text, press **Send**. The message waits for the next slot of the right parity (even :00/:30 or odd :15/:45) and shows as "Queued".
4. **Halt** cancels a queued or running transmission.
5. **Auto reply** (switch below the buttons; off after every start): answers a station that calls you with report, R-report, RR73 and 73 in the correct slot. It repeats up to 3 times after 60 s of silence, handles one QSO at a time, and Halt, Stop, errors or a manual Send switch it off. It does not answer other stations' CQ by itself.
6. The **clock** must be right (NTP). The tab warns in yellow/red if it is not synchronised or off by more than 200 ms.

**CB call signs.** FT8 is built for amateur call signs. For other call signs (CB) the message goes out as a "nonstandard call". Two limits come from the FT8 protocol, not from the app:
- the call sign may have at most 11 characters;
- between two nonstandard call signs FT8 cannot carry a report. The app then sends a short free text such as `CALL +28` (13 characters at most, your own call sign is not part of it).
If a message cannot be encoded exactly as typed, the app refuses to send it and says why.

Decoding takes a few seconds on the Pi; with strong signals up to 10 s. The reply to a station can therefore go out one slot later than with a PC program. Stations repeat their message, so this normally works.

Settings in `config.json` (all optional): `ft8_call`, `ft8_grid` (set in the tab), `digi_ft8_txfreq` (audio frequency of your transmission, default 1500), `digi_ft8_txadv` (start the audio this many seconds earlier, default 0; use it if other stations report a constant DT around +0.3), `digi_ft8_jt9`, `digi_ft8_code` (paths of the programs).

FT4 is not part of the built-in tab; use an external program for it (see [DIGIMODES_EXTERN.md](DIGIMODES_EXTERN.md)).

## CW

1. Enter your call sign, **WPM** (5 to 40) and the tones, press **Save**, then **Start**.
2. **Sending:** type the text, press **Send**. Prosigns in angle brackets: `<AR> <SK> <BT> <KN> <AS> <BK> <CT>`. The dropdown "Text template" offers CQ, call, report, QRZ?, TU 73 SK and more (it fills the field, you press Send). The field "DX call" is used by the templates. PTT stays on for the whole text. One send job is limited to 2 minutes.
3. **TX tone** is the pitch you send (default 700 Hz). **RX tone** is the pitch the decoder listens to. With "Find" the app searches the loudest tone of the last 2 s and sets the RX tone.
4. **Receiving:** the decoder shows words as they come, with the estimated speed and the signal-to-noise ratio. The speed is learned automatically; the first characters after a pause can be wrong. Words with your call sign are green.
5. The decoder is an aid for reading along. Clean, steady signals are read well; hand-keyed CW with an uneven rhythm or in noise gives errors, as with every CW decoder.

There is no real key input (no paddle, no keying of the radio's CW mode); the tone goes out as SSB.

## RTTY

1. Enter your call sign, **baud** (45.45, 50 or 75), **low tone**, **shift** (85, 170, 200, 425, 850) and press **Save**, then **Start**. Usual amateur setting: 45.45 baud, 170 Hz, low tone 2125 Hz.
2. **Reverse** swaps the two tones (some stations transmit the other way round). If you only get garbage, try Reverse first.
3. **Find** sets the low tone from the loudest tone of the last 3 s (the idle tone of a station).
4. **Sending:** letters, digits and the characters `- ? : $ ! & # ( ) ' " , . / ;`. Other characters are removed. The letter/figure shift is repeated after every space so all receivers read it correctly. Line end and a short mark tone follow the text.
5. **Receiving:** words appear as decoded; the display shows speed, signal-to-noise ratio and the number of good and bad characters. Weak signals and fading give errors.

## PSK31

PSK31 is a slow keyboard mode (31 baud, about 60 Hz wide) that is popular on HF; **PSK63** is twice as fast. The app sends and decodes **BPSK31 and BPSK63** by itself.

1. Enter your call sign, choose **PSK31** or **PSK63**, set the **tone** (audio frequency, default 1000 Hz) and press **Save**, then **Start**.
2. **Find** sets the tone from the strongest signal of the last 3 s. The decoder also looks for the signal by itself within ±35 Hz of the set tone and follows small drifts (**Follow frequency**; switch it off for a very crowded band). The display shows the real frequency, the signal strength and the number of good and bad characters.
3. **Sending:** upper and lower case letters, digits and the usual punctuation (ASCII). Other characters are removed. The signal starts with about one second of idle and ends with a short carrier. Text templates fill the field first; nothing is sent before you press **Send**.
4. **Receiving:** words appear as decoded (blue), words with your call green, your own text yellow. Noise can produce a few stray characters at the end of a transmission, as in every PSK31 program.
5. Use a low audio level: PSK31 is a linear mode, a distorted signal is wide and disturbs the neighbours. Check with a dummy load first.

Log: `psk.log` (button **Log**). Settings in `config.json`: `psk_call`, `psk_tone`, `psk_baud` (`31` or `63`), `psk_afc`, `digi_psk_in`, `digi_psk_out`.

> **Tested:** encoder and decoder against each other with noise (down to about 5 dB in 2.5 kHz), a tuning error of up to 25 Hz and a clock error of ±300 ppm. Tests against other PSK31 programs and on the air are still open.

## SSTV

Slow-scan TV: pictures over the radio. The tab has a **receive** part (gallery of received pictures) and a **send** part. Modes: Martin M1 (115 s), Martin M2 (59 s), Scottie S1 (111 s), Scottie S2 (72 s), Robot 36 (37 s), PD90 (91 s), PD120 (127 s). The mode of a received picture is detected automatically.

**Receiving**
1. Press **Start**. The tab listens; when a transmission begins, the picture builds up line by line with a progress bar.
2. Finished pictures are stored as PNG files on the Raspberry Pi (folder `sstv/rx` next to `ae_5900_v2.py`) and appear in the gallery. A picture that was cut off is kept and marked "incomplete".
3. Tap a picture to see it large. **Download** saves it on the device you are browsing with, **Delete** removes it from the server. **Delete all** empties the gallery. The server keeps at most 300 pictures (the oldest are removed first).
4. The decoder follows the tuning error (about +-100 Hz) and a small clock difference between the stations by itself.

**Sending**
1. **Choose file**: the picture is uploaded to the server (up to 12 MB; the metadata is stripped and the picture is reduced to at most 1280 pixels). It stays there only until it has been sent or removed, then it is deleted. The server, not the device, sends the picture.
2. Choose the **mode**. The picture is fitted to the mode's size: **Crop to fill**, **Fit (black bars)** or **Stretch**. **Brightness**, **Contrast**, **Colour** and **B/W** change the picture; **Reset** puts them back.
3. The preview shows the picture as the receiver will get it: size and colour resolution of the mode (Robot 36 and PD share colour between lines, so fine coloured details soften). It does not show noise or fading on the radio path.
4. Set the **Level** (percent of full scale, default 80), press **Send**. **Halt** stops at once. The PTT is set by the app. The picture and the audio file are deleted when the transmission ends or is halted.
5. A mode is refused when its transmission time does not fit into the PTT timeout (Setup & Sync).

Only one digimode at a time: stop the other modes first. While sending, reception is paused.

> **Status:** the encoder and decoder were checked against each other and with simulated noise, tuning errors and clock differences, and the mode timings were compared with the published specifications. Tests with other SSTV programs and real radio signals are still open. Please report pictures that look wrong together with the mode and `sstv.log`.

**Power:** an SSTV transmission is a steady tone like FT8; see [SSBPOWER.md](SSBPOWER.md) if the radio regulates the power down after a short time.

Settings in `config.json` (optional): `digi_sstv_in`, `digi_sstv_out` (audio devices, default `default`), `sstv_level` (percent).

Requirements: `arecord`, `aplay` (`sudo apt install alsa-utils`) and the Python image library (`sudo apt install python3-pil`).

## FreeDV

FreeDV is a digital **voice** mode: your speech is compressed, sent as a narrow digital signal through the SSB audio path, and decoded again by the receiving station. It sounds different from analog SSB (a bit "robotic") but stays readable at much weaker signals. The app uses the system library `libcodec2` directly. The tab appears when the library is found (`sudo apt install libcodec2-1.2`; the package name differs between releases, the installer takes care of it).

1. Choose the **mode** (both stations must use the same one) and the **TX level**, press **Save**, then **Start**.
   - **700D** is the usual choice, **700E** is more robust against fading, **700C**, **1600** and **800XA** are older or special modes.
2. **Sending:** start the microphone in the web page as usual and press PTT (or use VOX). Your voice goes out as a FreeDV signal instead of analog speech. The status shows **active** while the microphone is running and **sending** while the radio transmits.
3. **Receiving:** press **Listen**. The speech of received FreeDV stations is decoded and played; the status shows **in sync** and the signal quality. "Listen" must be switched on in the settings; the tab says so if it is off.
4. **TX level:** the default of 30 % is a starting point. Test on the dummy load with a power meter: the radio must show no ALC action and stay within its power limit (the signal is a continuous tone mixture, not a speech peak).
5. **Silence when there is no signal** mutes the output until a signal is in sync. For 800XA the first second of a transmission is cut by this (1600: 0.4 s), because those modes report short false syncs in noise.

Half duplex: send and receive take turns. Not included: 2400A/2400B (FM modes with a 48 kHz modem) and 2020 (needs LPCNet).

> **Rules:** please check the current rules for your country. Often only a few channels are intended for digital modes. On any other channel first ask whether the frequency is free, give your call sign and announce the test that will follow.

Settings in `config.json`: `freedv_mode`, `freedv_level`, `freedv_squelch`.

### RADE (optional)

**RADE** (Radio Autoencoder) is the neural voice mode of the FreeDV project, available here as **RADE V1** and **RADE V2**. It is **not** part of `libcodec2`: you build the programs of [rade_c](https://github.com/freedv/rade_c) (BSD-2-Clause) yourself, once. Without them nothing changes, the modes are simply not offered.

| | RADE V1 | RADE V2 |
|---|---|---|
| Signal width | about 1.5 kHz | about 820 Hz |
| Weak signals | good | about 2 dB better |

The figures for V2 are those of the FreeDV project ([release notes](https://freedv.org/rade-v2-release/)). **V1 and V2 do not understand each other**: both stations have to choose the same one.

**Tip:** RADE sounds best with a good microphone in quiet surroundings.

**Required:** Raspberry Pi 4 or newer (a Pi 3 was not tested and is probably too slow). For FreeDV in general a Pi 4 is likely the better choice. The build needs an internet connection (it downloads the Opus library) and takes a while.

```bash
sudo apt install git cmake build-essential autoconf automake libtool
cd ~
git clone https://github.com/freedv/rade_c
cd rade_c && git checkout v2.0.0
mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Release ..
make -j2
```

`v2.0.0` is the version the app was made for. **Built rade_c before?** Check with `~/rade_c/build/src/rade_tx_iq --help`: if `--v2` is listed, there is nothing to do. Otherwise: `cd ~/rade_c && git fetch --tags && git checkout v2.0.0 && cmake -S . -B build && cmake --build build -j2`.

Then restart the AE5900 Remote, open the FreeDV tab, choose **RADE V1** or **RADE V2**, press **Save** and **Start**.

- The programs are searched in `~/rade_c/build/src` and in `rade_c/build/src` inside the program folder. Somewhere else (or if the server runs as another user): `"rade_path": "/full/path/to/rade_c/build/src"` in `config.json`.
- Test without the radio, with a WAV file (16 kHz, mono, 16 bit): `arecord -r 16000 -c 1 -f S16_LE -d 30 ~/test.wav`, then in the program folder `python3 ae_rade.py ~/test.wav` (for V2: `python3 ae_rade.py ~/test.wav v2`) and `aplay rade_test_out.wav`.
- Delay with V1: about 2 seconds from speaking to hearing (measured with two Pi 4).
- After you release PTT, RADE sends an end-of-over signal first, so PTT drops a little later (up to about 1.5 s).
- Breathing or a beard scratching the microphone can come out as short voice-like sounds: the codec turns everything into "speech".
- "Silence when there is no signal" and the CPU display do not apply to RADE.

## WSPR

> **WSPR is hidden by default.** WSPR is made for licensed amateurs (standard call signs, fixed power steps). To show the tab, set `"digi_wspr_enable": true` in `config.json` and reload the page.

WSPR (Weak Signal Propagation Reporter) sends a very narrow signal (6 Hz) in **2-minute slots** that start at every **even UTC minute**. It is meant for slow, low-power propagation tests.

**Receive:** after you press **Start** the app records the first 114 s of each slot and decodes it with `wsprd`; the result appears about 2 minutes after the slot began. Each line shows time (UTC), SNR, DT, frequency, drift, call sign, locator and power in dBm. If you enter your **Dial (MHz)** the list shows the full frequency; without it the audio frequency in Hz. The dial value is only used for this display, the app does not tune the radio.

**Transmit:** the message is built from your **call sign, locator and power** (the call sign and locator of the FT8 tab are used if the WSPR fields are empty). Two ways to send:
- **Transmit in next slot (once)** sends one message in the next 2-minute slot.
- **TX share** sends in that percentage of all slots, chosen at random (0 % = listen only). **Halt** stops a transmission at once and sets the share back to 0 %.

A transmission starts 1 s after the even minute and lasts about 111 s **without a break**. The PTT timeout in Setup & Sync must therefore be at least 117 s (the default is 300 s); otherwise the app refuses. Use a dummy load or a low **Audio level** (default 60 %) and watch the temperature of the radio: this is a long, continuous transmission. WSPR needs the clock to be right within about 1 s (NTP, see FT8).

**Call signs:** WSPR can only send standard call signs: at most 6 characters with a digit as 2nd or 3rd character, for example `DL1ABC`, `K1ABC`, `OE3XYZ`, and compound call signs such as `DL1ABC/P` or `PJ4/K1ABC` (those are sent without a locator). **CB-style call signs such as `15GZ62` cannot be sent**, WSPR has no format for them. The tab shows "Not transmitting: ..." in that case. Receiving is not affected: whatever `wsprd` decodes is shown.

The spots stay on your Pi; nothing is uploaded to wsprnet.org. The log is `wspr.log` (button **Log**). Settings in `config.json`: `digi_wspr_in`, `digi_wspr_out` (sound devices, like the other modes), `digi_wspr_txfreq` (audio frequency of the signal, default 1500 Hz), `wspr_wide` (`1` = decode ±150 Hz around the centre instead of ±100 Hz), `wspr_deep` (`1` = deeper search, default).

> **Tested:** the encoder produces exactly the same symbols as the reference program of WSJT-X (`wsprsim`) for all message types, and `wsprd` decodes the app's own test signals down to about -20 dB. On-air and radio tests are still open.

## Tools: test tone and burst

Both are in **Setup & Sync → Tools**. They use the same audio path as the digimodes and only start when no digimode is running.

**Test tone:** a steady tone, **Single tone** (frequency in Hz) or **Two-tone** (700 and 1900 Hz), level in % of full scale, duration in seconds (at most 15). **Test tone** starts it, **Halt** stops it at once. Useful for setting audio levels, for tuning an antenna tuner and for checking the radio's power: see [SSBPOWER.md](SSBPOWER.md).

**Burst (range tests):** sends the chosen tone again and again, e.g. a 2 s tone every 20 s, while you drive around with a second device and check where you can still receive it. Settings: tone length (1-10 s), interval (5-600 s, longer than tone plus call sign), **maximum duration in minutes** (1-720, default 30; the burst ends by itself after that time), and an optional checkbox **call sign in CW after each tone** ("DE <call>", taken from the CW or FT8 call sign; off by default). Every burst is a separate PTT cycle, PTT is off between them. The status line shows count, time to the next burst and remaining time.

Important: during a burst the radio transmits **by itself, without you pressing anything**. It runs on the server, so it keeps going when the browser is closed; stop it with **Halt** from any device. Do not operate it while driving: start it before you leave and let someone else watch, or choose a maximum duration that matches the trip. A burst also stops if the key lock or a radio menu blocks transmitting, or if a digimode is started. Use the call sign option where your licence or local rules require identification.

## Logs and troubleshooting

Each mode writes a log next to `ae_5900_v2.py`: `ft8.log`, `cw.log`, `rtty.log`, `sstv.log`. The button **Log** in the tab shows the last lines. For errors please send these lines.

| Message / behaviour | Cause and remedy |
|---|---|
| Tab missing | program not found: `which jt9 ft8code arecord aplay`, install, reload the page |
| "Recording failed" / "no audio" | wrong or busy device: use `default`, check `arecord -l`; look at the log |
| "Another digimode is running" | press Stop in the other tab first |
| "Message cannot be sent as typed" | FT8 would change the text (call sign too long, report not allowed between nonstandard call signs); see CB call signs above |
| nothing decoded | radio not in USB mode, wrong tone, audio level too low or too high; FT8: check the clock |
| others read your FT8 signal with a large DT | clock off, or a constant delay: try `digi_ft8_txadv` |
| "Engine stalled - restarted" / "restarted" | the app caught a hanging part and restarted it; send the log if it repeats |

Terminal of the app: `journalctl --user -u ae5900.service -f` (the name of your service may differ).
