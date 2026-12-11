# SSB-Leistung der AE-5900 bei Digimodes (FT8, JS8, RTTY, CW-Ton)

[🇬🇧 English](SSBPOWER.md) · Zurück zur [README](README_DE.md) · Digimodes: [DIGIMODES_INTERN_DE.md](DIGIMODES_INTERN_DE.md)

> **Warnung, auf eigene Gefahr.** Diese Seite beschreibt eine Änderung im Servicemenü des Funkgeräts. Sie ist eine Beobachtung aus Tests, keine Empfehlung und keine Zusage für dein Gerät. Falsche Werte können die Endstufe überhitzen, das Signal verzerren und dazu führen, dass du die zulässige Leistung überschreitest. Werte nur in kleinen Schritten ändern, den Originalwert notieren, nur kurz senden und mit einem **externen Wattmeter** messen: Die Leistungsanzeige des Funkgeräts ist kein Messgerät. Die Einstellung an der Dummy-Load vornehmen.

## Die Beobachtung

Bei Digimodes mit einem gleichbleibenden Ton (FT8, JS8, RTTY, der CW-Ton über USB) zeigt das Funkgerät etwa eine halbe Sekunde lang rund 12 W und regelt dann zurück. Am Testgerät (Werkseinstellung, Anzeigewerte):

| Signal | Werkswert | Nach Erhöhen von SBMOL |
|---|---|---|
| Einzelton, 100 % | 12 W, dann etwa **4 W** | 12 W, dann etwa **8 W** |
| Zweiton, 100 % | 12 W, dann etwa **6 W** | 12 W, dann etwa **11 W** |

Am Audiopegel liegt es nicht: Einzeltöne mit 30, 60 und 90 % verhielten sich gleich, und mehr Audio-Gain brachte nichts. Die Grenze liegt in der SSB-ALC des Funkgeräts.

## Was am Testgerät geändert wurde

Menüpunkt SBMOL (Punkt 29 im Test Mode), Leistungsstufe „Low“: **114 → 138**. SBMOM und SBMOH gehören vermutlich zu den anderen Leistungsstufen und wurden nicht getestet. Was sie bewirken, findest du selbst heraus, vorsichtig und mit Wattmeter.

## In den Test Mode gelangen

1. Funkgerät ausschalten. Drehregler **und** MODE gedrückt halten, das Gerät einschalten und weiter halten, bis „Test Mode“ im Display erscheint.
2. Mit den Kanaltasten zu Punkt **29 (SBMOL)** wechseln.
3. **PTT** drücken und den Wert mit den Kanaltasten erhöhen oder senken. **Das Funkgerät sendet dabei.**
4. Das an einer Dummy-Load tun. Mindestens vorher auf ein Seitenband wechseln, damit kein Träger gesendet wird.
5. Den Test Mode verlassen (Gerät aus- und einschalten) und das Ergebnis mit dem Testton prüfen.

## Das Ergebnis prüfen: der Testton

Unter Setup & Sync → **Tools** gibt es den **Test tone** (Einzelton oder Zweiton, Pegel in %, Dauer bis 15 s, Halt-Knopf). Dieselbe Zeile hilft beim Einstellen der Pegel und beim Abstimmen eines Antennentuners. Achte beim Wattmeter auf die erste Sekunde und noch einmal nach einer Sekunde. Sieh dir dein Signal zusätzlich mit einem zweiten Empfänger an: Eine höhere Grenze ist nur dann besser, wenn das Signal sauber bleibt.
