# External digimode programs (WSJT-CB, WSJT-X, JS8Call)

[🇩🇪 Deutsch](DIGIMODES_EXTERN_DE.md) · Back to the [README](README.md) · Built-in modes (FT8, CW, RTTY, PSK31, SSTV, FreeDV): [DIGIMODES_INTERN.md](DIGIMODES_INTERN.md)

Everything that is **not** built into the app runs as a program on the computer you browse with: WSJT-CB, WSJT-X (FT4, FT8, WSPR and more), JS8Call and others. Audio travels through the browser and a virtual audio cable; the radio is controlled through Hamlib. For FT8, CW, RTTY, SSTV and WSPR without any extra program see [DIGIMODES_INTERN.md](DIGIMODES_INTERN.md). Only one digimode at a time: stop the built-in modes before you use an external program.

FT4 is available only through these external programs. PSK31 and SSTV are built into the app, WSPR too (hidden by default; see DIGIMODES_INTERN.md). If you prefer WSJT-X or WSJT-CB for WSPR, use them as described here instead.

## Option A: any program through a virtual audio cable

The browser can play the received audio to a chosen device and take the microphone from a chosen device (Setup & Sync -> Audio: "Audio output" and "Microphone"). With a virtual audio cable between the browser and the digimode program no extra bridge program is needed. Tested on Ubuntu (PipeWire) with Brave, Chrome and Firefox together with WSJT-CB and JS8Call. Choosing the output works in Chrome, Edge, Brave and current Firefox on the desktop, not on iPhone/Safari. Transmitting needs the HTTPS address (port 5443), see Troubleshooting.

**1. Create the virtual cable (Linux, PipeWire)**

A small script does it, for example [PipeWire-Audio-Router by majoranimal](https://github.com/majoranimal/PipeWire-Audio-Router):

```
./Virtual-Cable.sh -c -i out2in -o in2out
```

This creates a cable with the playback end `out2in` and the recording end `in2out` (the names are free to choose). Everything played to `out2in` comes out of `in2out`.

![Creating the virtual cable](/pictures/wsjt-cb1.png)

**2. WebUI (Setup & Sync -> Audio)**

- Audio output: `out2in`
- Microphone: `in2out`

Press the speaker button and the microphone button, then both show "Activated".

**3. Digimode program (here WSJT-CB, Settings -> Audio)**

- Input: `in2out`
- Output: `out2in`
- Radio: Hamlib NET rigctl, hostname:4532 (see the HAMLIB page)

One cable is enough because the radio works half-duplex: while receiving, the audio flows from the WebUI to the program; while transmitting, the program's audio flows to the WebUI microphone.

![WSJT-CB audio settings and the WebUI](/pictures/wsjt-cb2.png)

That's it. Received stations appear in the program, and what it transmits goes to the radio.

![WSJT-CB in operation](/pictures/wsjt-cb3.png)

The cable disappears when the computer (or its audio service) is restarted; run the command again, or start it automatically at login. WSJT-CB: [github.com/vash909/WSJT-CB](https://github.com/vash909/WSJT-CB)

## Option B: JS8Call driven by the app (JS8 tab)

The JS8 tab controls a JS8Call that runs **on the Raspberry Pi** through its JSON API.

- Install JS8Call on the Pi and start it **once** with a screen (or VNC) to set callsign, grid, audio device and radio (Hamlib NET rigctl, `localhost:4532`).
- In JS8Call (File > Settings > Reporting) enable the TCP server API and set **TCP Max Connections** to at least 2. The app expects port `2241`. JS8Call itself proposes `2442`: either change it to `2241` in JS8Call, or put `"digi_js8_port": 2442` into `config.json` (the app's own UDP port 2442 does not collide with JS8Call's TCP port 2442).
- The app looks for the binary `JS8Call` or `js8call`; for an AppImage set `digi_js8_path` in `config.json`. The port is `digi_js8_port` (default 2241).
- The app starts JS8Call without a window (`QT_QPA_PLATFORM=offscreen`).
- One digimode at a time.

