# Built-in digimodes (FT8, CW, RTTY)

Wechsle Sprache zu DE: [🇩🇪 Deutsch](DIGIMODES_INTERN_DE.md) · Back to the [README](README.md) · External programs: [DIGIMODES_EXTERN.md](DIGIMODES_EXTERN.md)

FT8, CW and RTTY run **inside the AE5900 Remote itself**, on the Raspberry Pi. No second program with a window, no virtual audio cable, no browser audio. The app listens to the sound card of the Pi, decodes, and sends by playing audio to the radio and switching PTT itself.

Open them with the button **⚙ DIGIMODES** at the bottom right (next to ⚙ SETUP & SYNC). The panel opens between the display and the keys; **the keys stay usable**, so you can still change channel and frequency. The button turns into **✕ DIGIMODES**; press it to close the panel.

> **Status:** developed and tested by the author with a second receiver (OpenWebRX) and test signals. CW and RTTY have so far been tested with simulated signals; on-air experience is still thin. Feedback is welcome. Check the laws of your country before transmitting digital modes on your band; the app does not choose a frequency for you.

## What you need

| Mode | Programs on the Pi | Install |
|---|---|---|
| FT8 | `jt9`, `ft8code`, `arecord`, `aplay` | `sudo apt install wsjtx-improved alsa-utils` (the package name differs between distributions; `wsjtx` also contains `jt9` and `ft8code`) |
| CW | `arecord`, `aplay` | `sudo apt install alsa-utils` |
| RTTY | `arecord`, `aplay` | `sudo apt install alsa-utils` |

Check: `which jt9 ft8code arecord aplay`. A tab only appears when its programs are found. After installing, reload the page.

The tabs **SSTV** and **WSPR** are placeholders ("controls follow in the next stage"). They appear only if the matching external program is installed.

## Audio and radio

- The app uses the **default sound device of the Pi** (`default`). That must be the sound card that is wired to the radio (the same one the WebAudio uses). With PipeWire use `default`; a direct `plughw:` device is usually busy.
- Another device: set it in `config.json` (restart the app), for example `"digi_ft8_in": "plughw:1,0"`. The keys are `digi_ft8_in/out`, `digi_cw_in/out`, `digi_rtty_in/out`. `arecord -l`, `aplay -L` and `pactl list short sources` show what exists.
- Put the radio in **USB (SSB)** mode. All three modes send an audio tone through the microphone path; this is **not** the radio's own CW mode.
- Set the playback volume (`alsamixer` or `wpctl`) so the signal is clean: no ALC action, no splatter. Less is more.
- **First test with the antenna switch on Dummy** (or a dummy load) and a second receiver, for example your OpenWebRX. Let it decode your own signal before you go on the air.
- PTT is switched by the app. The 30 s connection-loss cut-off does not apply to digimode transmissions (they can be long); the PTT timeout (Setup & Sync) still limits them. **Halt** stops sending at once.
- Only **one digimode at a time** (FT8, CW, RTTY, JS8). Press Stop in the running tab first.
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

## Test tone

The row **Test tone** at the bottom of the Digimodes panel sends a steady tone through the same audio path as the digimodes: **Single tone** (frequency in Hz) or **Two-tone** (700 and 1900 Hz), level in % of full scale, duration in seconds (at most 15). **Test** starts it, **Halt** stops it at once. It is useful for setting audio levels, for tuning an antenna tuner, and for checking the radio's power behaviour. It does not run while a digimode is running or while the keys are locked or a radio menu is open. The audio device can be changed with `digi_tt_out` in `config.json` (default `default`). To see why steady tones may reach only part of the rated power, see [SSBPOWER.md](SSBPOWER.md).

## Logs and troubleshooting

Each mode writes a log next to `ae_5900_v2.py`: `ft8.log`, `cw.log`, `rtty.log`. The button **Log** in the tab shows the last lines. For errors please send these lines.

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
