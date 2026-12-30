# AE5900 Remote Control V2

Wechsle Sprache zu DE: [🇩🇪 Deutsch](https://github.com/ThatCrazyDcGuy/AE5900_Remote_V2/blob/main/README_DE.md) · Website: [thatcrazydcguy.github.io/AE5900_Remote_V2](https://thatcrazydcguy.github.io/AE5900_Remote_V2/)

## ENGLISH VERSION OF README

A LAN/Web Remote Rig Control System for the Albrecht AE-5900 radio, simulating the AMM-500 microphone. This allows the AE5900 to be operated via a web browser in a webinterface.

Built-in digital voice: **FreeDV including RADE V1 and RADE V2** (optional, Raspberry Pi 4 or newer), see [how to set it up](DIGIMODES_INTERN.md#rade-optional).

### The Foreword:

**WARNING!!!** There is a risk that using this equipment may be illegal, depending on the laws of your country.
Consider this with your conscience. I'm not your mother! But anyway, here are some details:

#### Security

Under no circumstances should such an interface be made accessible directly over the internet. Use it within your local network or via a VPN, such as Tailscale.

The web interface is protected by a password. After the update (or a fresh installation) the page asks you to set one at the first visit; the installer can ask for it too (`bash install.sh --with-password`). Forgotten? On the Raspberry Pi: `python3 ae_auth.py --set-password`. The password protects the web interface (ports 5000 and 5443), **not** the other ports below.

The following ports must never be exposed to the outside world:

| Port | What it is | Protection |
|---|---|---|
| 5000/TCP | Web interface (HTTP) | password |
| 5443/TCP | Web interface (HTTPS, phone microphone), only with Tailscale | password |
| 4532/TCP | Hamlib/rigctl proxy for fldigi, OpenWebRX, JS8Call, WSJT-X, ... Anyone who reaches it can change channel and mode and key the transmitter. | **none possible** (the rigctl protocol has no login) |
| 2442/UDP | Digimode gateway: JS8Call/WSJT-X status packets switch PTT. A forged packet keys the transmitter. | **none possible** |
| 4533/TCP | internal rigctld, listens on 127.0.0.1 only | not reachable from outside |
| 64738/TCP+UDP | Mumble server, only if installed (`--with-mumble`) | Mumble's own settings |
| 22/TCP | SSH (the installer installs `openssh-server`; not part of this project) | your SSH setup, ideally keys only |

Do not forward any of these ports in your router, and do not use "port forwarding", "DMZ" or UPnP for the Raspberry Pi.

Programs on **other** computers that switch PTT through the web interface (the OpenWebRX PTT button, JS8Call with `curl`) need the key shown in Setup & Sync under "Security". It allows PTT only, nothing else. Programs on the Raspberry Pi itself (127.0.0.1) need no key.

#### Legal aspects

As a licensed radio operator, you may be permitted to use remote control, depending on regional regulations.

For an unlicensed operator, such as in the CB radio service, an "unattended" (or unmanned) radio station is generally not permitted. However, if you operate the system within your own private network, in close proximity to the radio equipment, such that you could physically disconnect it from the power or network at any moment should a malfunction occur, and you remain within the confines of your own property, this would typically not be considered a legal issue.

Rules differ from country to country. This is not legal advice; check the regulations that apply to you.

### Main Goal of the Project:

Development of a sophisticated LAN/web remote control for the Albrecht AE-5900.
Ultimately, the purpose is also to revive CB radio and make it more attractive.
Flexible solutions provide better access. And that's exactly what this project should enable.

### A picture will tell you more than your wife:

- A screenshot of the current UI, in the browser, on your smartphone

![AE5900_Remote_v2](/pictures/webui_last.jpg)

1. Visual audio feedback (bars, waterfall or both)
2. Adjustable microphone volume
3. Optimized scan function with adjustable speed
4. Clarifier
5. Lock
6. Mute
7. VOX (software: sensitivity and delay adjustable)
8. MW (multi channel scan)
9. Squelch // Autosquelch
10. PTT kill switch: TX is cut 30 seconds (adjustable 5-45 s in Setup) after the transmitting device is lost, even if other devices stay connected.
11. Own roger beeps. Just add them to folder beeps.
12. Physical PTT key / special key on phone or keyboard
13. Country codes must be set in the web interface and on the device.
14. Hamlib/Rigctl compatible (flrig, fldigi, rigctl, grig, openwebrx, js8call & wsjt-cb)
15. S-meter from an RTL-SDR dongle or from your own OpenWebRX server
16. If you decide to open and solder the device, an external S-METER can be used via Bluetooth (ESP32).
17. Web Audio HTTP RX only / HTTPS RX and TX
18. Change the background image for individual style (just for fun)
19. Radio menu keys (BACK/UP/DOWN/ENTER/MENU) under the camera picture, and a modulation quick row FM/AM/USB/LSB
20. VFO mode with a tuning wheel and auto-completion of typed frequencies
21. A VFO key that switches radio and web interface between channel mode and VFO, optional camera support for the radio menu (P4 key, VFO step, display check), clickable channel numbers in the RF waterfall
22. Key feedback (vibration) on touch devices, switchable per device

> **Note:** The web interface can be open on several devices at the same time (for example a second screen). Transmit from one device at a time. If the device that holds PTT in the web interface disappears (crash, lost connection), the PTT kill switch cuts TX after 30 seconds (default, adjustable 5-45 s in Setup), even if other devices are still connected. Hamlib/Rigctl software (e.g. OpenWebRX, fldigi) next to a browser is fine.

- A 45-minute tour of the features, mainly for those who don't know the project yet or can't use it themselves. It doesn't show everything, but a pot of coffee still helps.

[![AE5900 Webinterface V2 ](https://img.youtube.com/vi/nTr5Ha4Fk_A/0.jpg)](https://www.youtube.com/watch?v=nTr5Ha4Fk_A)

- A photo of the newest prototype without jack connector. All audio & control over RJ45.

![AE5900_Remote_v2](/pictures/v218mar2.jpeg)

### Minimum requirements for this project:

1. Ability to read
2. Ability to understand
3. Ability to implement
4. Soldering experience
5. Raspberry Pi 3
6. A little spare cash for the parts

### The Hardware Build

Includes pictures and everything you need to know.

- First, here are the components for the audio filter and what you can use for the build. I had most of these in my parts bin.

For the audio filter, we are using:

1. 1x 600:600 Ohm transformer
2. 1x 100 Ohm resistor
3. 1x 10 kOhm resistor
4. 1x 10nF (103) ceramic capacitor (at least one to filter out RF)
5. 1x 10µF electrolytic capacitor (approx. 16–50V)

Remaining components:

1. USB breakout board or a hub
2. FT232RL FTDI USB to TTL serial adapter (3.3V/5V)
3. USB sound card
4. RJ45 terminal
5. Metal enclosure

![AE5900_Remote_v2](/pictures/allpartsv2.jpg)

- I've drawn a nice picture for you. It might look like the work of a three-year-old, but this way, any hobbyist or soldering iron owner should be able to understand it.

![AE5900_Remote_v2](/pictures/overview_v3.png)

Of course, you could simply plug the USB devices into a USB hub, but where's the fun in building something as compact as possible?
You still have to solder the two filters, though.

#### How is this actually possible?

The AMM-500 sends serial HEX codes to the AE-5900, and the AE-5900 responds accordingly. This opens up a wide range of possibilities.
To realize this DIY project, I had to monitor the communication between the two devices.
Principle: Man-in-the-middle.

Since the AE-5900 only enables its codes after a handshake with the AMM-500, I first had to purchase the latter and eagerly await its arrival.

#### Required Software // Installation

This block loads the script and system updates onto the Raspberry Pi.
Then, all necessary components (Python, audio support, Tailscale and optionally Mumble) are installed.

Simply copy the entire block into the console.

```bash
git clone https://github.com/ThatCrazyDcGuy/AE5900_Remote_V2
cd ~/AE5900_Remote_V2/
bash install.sh
reboot
```

During the installation Tailscale shows a login link. Open it in a browser and follow the instructions.
The installer has a few options, see `bash install.sh --help`:

- `--with-sdr`: also set up an RTL-SDR dongle as S-meter
- `--with-datamodes`: also install the digimode programs (Debian package `hamradio-datamodes`: WSJT-X, JS8Call, fldigi, QSSTV, ...; large). The built-in CW, RTTY, PSK31 and SSTV only need `alsa-utils` and `python3-pil` (FreeDV needs the library `libcodec2`, which the installer adds), which are always installed.
- `--with-password`: ask for the web password during the installation (otherwise the page asks at the first visit)
- `--with-mumble`: also install Mumble (optional, WebAudio does not need it)
- `--no-tailscale`: skip Tailscale (then only HTTP on port 5000, no HTTPS)
- `--no-service`: no autostart service

You can run the installer again at any time; it only repairs what is missing. Its log is `~/ae5900-install.log`.

Update later with `git pull` and restart the program. Your own settings (`config.json`) and your own background image are not touched.

### How it works:

1. Connect the DIY device to a Raspberry Pi or another host computer capable of running the Python script. This device then acts as the server.
2. Connect the adapter to the microphone port.
3. To mute the speaker, insert a dummy jack plug into the PA/EXT output.
4. Turn up the AE-5900's output volume from 0 to approximately 75% using the volume control.
5. Ensure proper grounding to avoid RF interference.
6. Ideally, the AE5900 should already be set to FM and channel 1.
7. Set the microphone type to "TYPE 2" on your AE5900. The key P4 of the radio is used as the VFO key (needed for the VFO mode); the program can set it for you, see step 11. The P1–P4 keys are no longer offered in the web interface: everything else is replaced by software (VOX, scan, ...), and a radio VOX on a P key could transmit without the T/R switch noticing.
8. Run `python3 ae_5900_v2.py` on the host machine/server (the installer already starts it automatically at boot).
9. Open `http://HOSTNAMEIP:5000` or `https://HOSTNAMEIP:5443` in your browser on your client device. At the first visit the page asks you to set a password (once per device you log in with). Then you should have control over your AE5900.
10. Open the "Setup" section (SETUP & SYNC) at the very bottom of the WebUI, where all settings are.
11. In Setup & Sync under "Radio key P4 and firmware" choose what P4 does now (factory setting: OFF) and press "Set P4 to VFO". The program drives the radio menu (about 8 s, do not touch the radio; the radio must be in HF mode: power on while holding FUNC, then choose HF mode).
12. You may need to make adjustments in the volume control (pavucontrol) on the host machine. Typical adjustments include setting your network-connected sound card as the default sound card under the "Configuration" tab.

The script supports all regions, including VFO mode.

That's basically it; anyone with a basic level of technical knowledge should be able to get this working.

### VFO mode (optional):

Press the **VFO key** in Setup & Sync ("CH > VFO"). It switches the radio (with its P4 key) and the web interface to VFO and sets 27.555 MHz; "VFO > CH" goes back to channel 01 of the country band you used before. The key forces these two values on purpose, so both sides are in the same state afterwards. The range is 24.715 to 30.105 MHz. If the radio and the web interface show something different (for example after using the radio by hand), run "Check display" first (camera); the key then goes by the display.

- **Step:** "VFO freq. step" in Setup & Sync and the step set on the radio **must be the same** (for example 1 kHz on both). Otherwise the display and the radio drift apart when you turn the wheel or press UP/DOWN. With a camera the program reads and sets the step on the radio for you ("VFO step" in Setup & Sync). Typed frequencies and the clicks on channel numbers are always exact, whatever the step is. Screenshot of the setting on the radio: ![VFO settings](/pictures/vfosettings.png)
- **Keypad:** 1-2 digits select a CB channel, 7 digits set a frequency at once (entered in units of 10 Hz: 2755500 = 27.555 MHz). After the short wait, 3-6 digits are filled with zeros: 27555 gives 27.555 MHz, 275 gives 27.5 MHz.
- **Waterfall:** in the RF waterfall display the current channel shows only as the big number. The small neighbouring channels can be clicked: in channel mode this switches to the channel, in VFO it sets exactly that frequency. In VFO all 11 m channels are shown (EU 1-40, DE 41-80, UK as U01-U40).
- **VFO wheel:** it replaces S-SCAN and MW in this band (all other regions keep them). Swipe right = up, left = down; with a mouse use the mouse wheel. One notch is one VFO step. Up to 5 notches go to the radio as single UP/DOWN presses; if you turn faster, the program collects the notches and sends the finished frequency (takes about 1.4 s, however far you turn). The wheel is dimmed while transmitting, in PA mode, with LOCK and while the radio menu is open.

### Camera: reading the radio display (optional):

The radio gives no feedback over its serial connection, so the program can look at the display with the camera (Setup & Sync -> Camera). All of this works only with the camera switched on and the checkbox **"Display read allowed"** ticked; without it the keys of this section do not appear.

- **Status check (camera):** pictures of the firmware display (V 1.1 / V 1.12) and of the P4 display, to set the selections right.
- **VFO step:** read from the display, set through the radio menu.
- **Check display:** VFO mode, channel mode or menu?

Needed on the host: `sudo apt install ffmpeg tesseract-ocr` (`bash install.sh --with-cam` installs both; `tesseract` turns the pictures the right way up and reads the display for "Check display").

**Setting up the camera (matters more than you think):**

1. Set the camera to 1280x720.
2. The display should fill about a third to a half of the picture width, and the keys around it should be just readable.
3. Sharp, no visible pixel grid of the display. Closer is not better: very close the grid and the focus get in the way and the reading gets worse.
4. Dim the display of the radio if the reading is unsteady.
5. A camera that is mounted upside down is turned automatically.

During a menu run (about 5 to 45 s) do not touch the radio. The radio must be in **HF mode** (power on while holding FUNC, then choose HF mode) and the microphone type must be **TYPE 2**.

### Audio Setup (especially for those wishing to use Mumble instead of WebAudio):

[Audio setup (AUDIOSETUP.md)](AUDIOSETUP.md)

### HAMLIB / OpenWebRX Control Setup:

[Hamlib / Rigctl / OpenWebRX (HAMLIBOWRX.md)](HAMLIBOWRX.md)

### Optional: T/R switch to protect an SDR on the same antenna:

An ESP32-C3 with a relay grounds the SDR branch while the radio transmits. Parts, schematic, flashing and setup: [T/R switch (TRSWITCH.md)](TRSWITCH.md)

### Digimodes:

FT8, CW, RTTY, PSK31, SSTV and FreeDV (digital voice) are built into the app (WSPR too, for licensed amateurs: switch `digi_wspr_enable` in `config.json`) and need no extra program on your computer (Raspberry Pi: `sudo apt install wsjtx-improved alsa-utils`). Open them with the **⚙ DIGIMODES** button. Details: [DIGIMODES_INTERN.md](DIGIMODES_INTERN.md) (🇩🇪 [DE](DIGIMODES_INTERN_DE.md)).

Other programs (WSJT-CB, WSJT-X, FT4, JS8Call) run on the computer you browse with, through a virtual audio cable and Hamlib. Details: [DIGIMODES_EXTERN.md](DIGIMODES_EXTERN.md) (🇩🇪 [DE](DIGIMODES_EXTERN_DE.md)).

Setup & Sync → **Tools** has a **Test tone** (single tone or two-tone) and a **Burst** mode (timed tone for range tests, optional call sign, adjustable maximum duration). If steady tones reach only part of the rated power: [SSBPOWER.md](SSBPOWER.md) (🇩🇪 [DE](SSBPOWER_DE.md)).

Setup & Sync → **Logbook** keeps your QSOs on the Pi (date/time UTC, call, name, QTH, locator, channel, frequency, mode, RST, note, QSL), fills in channel, frequency, mode and time from the radio, and exports **ADIF** and **CSV**. The button **+ Log QSO** in every digimode tab takes over the data of the selected station.

### S-Meter (three sources):

Choose the source in "Setup & Sync" under "S-Meter source": the ESP32 hardware mod, an RTL-SDR dongle, or your own OpenWebRX server.

[S-meter setup (SMETER.md)](SMETER.md)

### Bluetooth S-Meter Soldering Instructions and Setup:

[Bluetooth S-meter (BTSMETER.md)](BTSMETER.md)

### It's a good idea to run a WebSDR at home to check your installation if necessary (channel/modulation).
A good WebSDR can be easily set up with OpenWebRX, a Raspberry Pi, an RTL-SDR dongle (e.g., RTL-SDR Blog V3 or V4 / Nooelec NESDR V5), and an antenna.

Check out OpenwebrxPlus: https://luarvique.github.io/ppa/ RTL-SDR Blog v4: https://www.rtl-sdr.com/v4/

### Troubleshooting

- **No transmit audio?** Check the microphone gain on the AE5900 itself. "MIC +/-" in the web interface only controls the sound card; the microphone gain of the device must not be set to 0. Transmitting with the phone microphone needs HTTPS (port 5443).
- **Is the program running?** `systemctl --user status ae5900`
- **Read the log:** `sudo journalctl _SYSTEMD_USER_UNIT=ae5900.service -f` (without `sudo`, `journalctl --user` stays empty on Raspberry Pi OS)
- **Restart:** `systemctl --user restart ae5900`
- **`git pull` refuses to update ("local changes" in `install.sh`)?** Run `git config core.fileMode false` once (an earlier `chmod +x` changed the file permissions), then `git pull` again. If it still complains: `git checkout -- install.sh`. Your own settings (`config.json`) and background image are not affected.
- **Installer problems:** the log is `~/ae5900-install.log`.
- **Asking for help:** please post in the Telegram channel (see Contact / Feedback below): what you did, the relevant log lines (e.g. `[AUDIO-ROUTING] Karte: ...`), your sound card (`pactl list short sources`) and your browser + version.

### What's Still Missing // What Doesn't Work Yet

1. There's always something missing. What isn't there, will come later.

### Version Info & Changelog

Current version: **V-271226 RV2**. Always update using `git pull`.

1. New (optional): **FreeDV RADE V2** digital voice on the Albrecht AE-5900, next to RADE V1. Needs `rade_c` v2.0.0: [instructions](DIGIMODES_INTERN.md#rade-optional).
2. Fix: no roger beep while FreeDV or JS8 is running.
3. Also new since V-251226 RDF: FreeDV mode **RADE V1** (neural digital voice). It needs [rade_c](https://github.com/freedv/rade_c), built by yourself, and a Raspberry Pi 4 or newer: [build instructions](DIGIMODES_INTERN.md#rade-optional).
4. Change: waiting transmit audio is discarded after every PTT release, so that no delay builds up.
5. Also new since V-211226 OPT: key feedback (vibration) on touch devices, switchable per device in Setup & Sync (off / short / strong; Android). A running digimode is marked with a green frame and dot on its tab and a green "● DIGIMODES" button.
6. Fix: the Start/Stop keys of the digimode tabs no longer flicker, and the browser password manager no longer offers saved logins in the digimode text fields. New: a website with the manual and all documents.
7. Also new since V-141226 DFV: FreeDV (digital voice) as a built-in digimode (700D, 700E, 700C, 1600, 800XA; needs the library `libcodec2`), and the digimode displays no longer jump when something is received.
8. Also new since V-131226 CLU: PSK31 tab, the Logbook (ADIF/CSV export), WSPR hidden behind a config switch, FT8 hash call signs in plain text.
9. New: the VFO key in Setup & Sync (switches radio and web interface between channel mode and VFO, forces channel 01 or 27.555 MHz), the P4 key assignment through the radio menu, VFO step and display check with the camera ("Display read allowed"), clickable channel numbers in the RF waterfall and all 11 m channels in VFO. Changed for safety: the P1-P4 keys are no longer offered in the web interface. See the section "Camera: reading the radio display".
10. New: VFO wheel instead of S-SCAN/MW in the VFO band (swipe or mouse wheel; one notch = "VFO freq. step"; fast turning sends the finished frequency). Also in VFO: 3-6 typed digits are filled with zeros (27555 gives 27.555 MHz). See the section "VFO mode". The "VFO freq. step" and the step on the radio must be the same.
11. New: RF waterfall "around the channel" up to 400 kHz (about 40 channels).
12. Fix: the PTT key no longer lights up orange when released (orange = software VOX transmits). Calmer look while keys are processed, and no more flickering of the "WebAudio rate" list on Android.
13. Also new since V-201126 CTL: remote control of the radio menu (BACK, UP, DOWN, ENTER, MENU) under the camera picture and on `/cam`. MENU is held for 2 seconds; while the menu is open the normal keys are locked, and the program shows how many BACK presses close the menu. Do not press BACK more often than shown (in the closed menu it operates the EMG key of the radio).
14. Also since V-201126 CTL: modulation quick row FM / AM / USB / LSB as 4th key row (respects Skip PA / Skip CW). Tested without FW 1.12; feedback with FW 1.12 is welcome.
15. Also new since V-181126 CID: Security: the PTT kill switch now watches the device that is transmitting. If the device that holds PTT in the web interface disappears, TX is cut after 30 seconds, even if other browsers or phones stay connected (for example a forgotten computer at home). The web interface can be open on several devices at the same time.
16. Also since V-181126 CID: fix: keypad channel entry. After a mistaken first digit ("0-" on the display) the first press of a device key (channel up/down, mode, A/SQ, ASQ, LOCK, MUTE, P1-P4, PTT) now only ends the input, on the radio and in the web interface alike; the next press acts on both. Before, the web interface and the radio ended up one step apart.
17. Also since V-181126 CID: "Status correction override": the checkbox "VOX - Reverse status" is gone (the VOX is software now).
18. Also new since V-111126 ADR: the VOX is now a software function (V-151126 VOX, Setup & Sync -> Radio & keys -> "VOX (software)"). The VOX of the radio itself is not used any more. After the update the VOX starts switched off; if it was on before, check in the AE-5900 menu that the VOX of the radio is off.
19. Also new since V-111126 ADR (V-141126 TRS): the optional T/R switch that grounds an SDR on the same antenna while transmitting, see [TRSWITCH.md](TRSWITCH.md).

The complete history is in the [CHANGELOG](CHANGELOG.md).

### Extras and Test Runs

1. WSJT-CB works quite well with it. The setup (virtual audio cable, audio settings, Hamlib) is described in [DIGIMODES_EXTERN.md](DIGIMODES_EXTERN.md).

![AE5900_Remote_v2](/pictures/wsjt-cb.jpg)

Link to [WSJT-CB](https://github.com/vash909/WSJT-CB)

2. User feedback from April 30, 2026: Linux Mint around version 21.3 and below don't understand the Python Vol- and Vol+.
Just in case someone tests on such a system. A mint upgrade helps solve the problem.

### What Else to Expect:

Nothing more than my experience.
I will not provide personal support.
But I will upload some scripts, images, and ideas to share with others.

I am not a programmer, but I can read, understand, implement, and incorporate texts into my projects.

I take no responsibility for your builds. For my dear beta tester and me, both software and hardware work flawlessly.
The audio received consistently good feedback in QSOs.

### Thanks Bro's

Special thanks going out to all the referring sites I've seen these days:

- [blog.adafruit.com](https://blog.adafruit.com/2026/06/28/a-remote-web-rig-control-system-for-the-albrecht-ae-5900-radio-hamsunday/)
- [korben.info](https://korben.info/il-a-transforme-sa-radio-cb-en-station-pilotable-depuis-un-navigateur-web.html)
- [hackaday.com](https://hackaday.com/2026/06/03/web-based-control-for-a-cb-radio/)
- [daily.dev](https://daily.dev/posts/web-based-control-for-a-cb-radio-hvgarjfyn)
- [radiowalkietalkie.com](https://www.radiowalkietalkie.com/news/cb-radio-web-remote-control-solution-85555228.html)
- [bingo01](https://bingo01.de/)
- [simonthewizard.com](https://simonthewizard.com/)

Where the people talking about:

- [cb-lounge.de](https://forum.cb-lounge.de/)
- [funkbasis.de](https://www.funkbasis.de/)
- [cbfunk.ch](https://cbfunk.ch/)
- [cbfunker.online](https://cbfunker.online/)
- [worldwidedx.com](https://www.worldwidedx.com/threads/web-control-of-cb-radio.271268/#post-872377)

### Support the project

If this project is useful to you, you can buy me a coffee. Completely voluntary, the software stays free.

<a href="https://buymeacoffee.com/thatcrazydcguy"><img src="/pictures/qr-code_bmac.png" width="200" alt="Buy me a coffee"></a>

[buymeacoffee.com/thatcrazydcguy](https://buymeacoffee.com/thatcrazydcguy)

### Contact / Feedback

News, updates and your feedback: [t.me/gz62cb](https://t.me/gz62cb)

