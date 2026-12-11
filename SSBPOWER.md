# SSB power of the AE-5900 with digimodes (FT8, JS8, RTTY, CW tone)

[🇩🇪 Deutsch](SSBPOWER_DE.md) · Back to the [README](README.md) · Digimodes: [DIGIMODES_INTERN.md](DIGIMODES_INTERN.md)

> **Warning, at your own risk.** This page describes a change inside the radio's service menu. It is an observation from tests, not a recommendation, and not a guarantee for your device. Wrong values can overheat the final stage, distort the signal and make you exceed the legal power limit. Change values in small steps, note the original value, transmit only briefly, and measure with an **external wattmeter**: the radio's own power display is not a measuring instrument. Use a dummy load for the settings.

## The observation

With digimodes that send one steady tone (FT8, JS8, RTTY, the CW tone via USB) the radio shows about 12 W for roughly half a second and then regulates down. On the test device (factory reset, display reading):

| Signal | Factory value | After raising SBMOL |
|---|---|---|
| Single tone, 100 % | 12 W, then about **4 W** | 12 W, then about **8 W** |
| Two-tone, 100 % | 12 W, then about **6 W** | 12 W, then about **11 W** |

The level of the audio is not the cause: single tones at 30, 60 and 90 % behaved the same, and more audio gain did not help. The limit sits in the radio's SSB ALC.

## What was changed on the test device

Menu entry SBMOL (item 29 in the test mode), RF power setting "Low": **114 → 138**. SBMOM and SBMOH presumably belong to the other power steps; they were not tested. Find out for yourself what they do, carefully and with a wattmeter.

## Getting into the test mode

1. Switch the radio off. Press and hold the rotary knob **and** MODE, switch the radio on, and keep holding until "Test Mode" appears in the display.
2. Use the channel buttons to go to item **29 (SBMOL)**.
3. Press **PTT** and change the value up or down with the channel buttons. **The radio transmits while you do this.**
4. Do it into a dummy load. At the very least switch to a sideband mode first, so that no carrier is sent.
5. Leave the test mode (switch the radio off and on) and check the result with the test tone.

## Checking the result: the test tone

Setup & Sync → **Tools** has a **Test tone** (single tone or two-tone, level in %, duration up to 15 s, Halt button). The same tool helps with level settings and with tuning an antenna tuner. Watch the wattmeter during the first second and again after one second. Also look at your own signal with a second receiver: a higher limit is only an improvement if the signal stays clean.
