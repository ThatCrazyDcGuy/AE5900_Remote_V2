#!/usr/bin/env python3
"""Tasten-ID-Scanner: schickt jede ID im Bereich als Taste (kurz oder lang), optional nach einer Vorab-Taste (z. B. FUNC 0x31),
und schreibt alles mit, was das Geraet antwortet. Nur Tasten-Pakete, keine Schreib-/Programmierbefehle.

Vorher das Programm stoppen. Beispiele:
  python3 ae5900_keyscan.py --from 0x00 --to 0x3F --skip 31,25,26,27,1E       # kurz
  python3 ae5900_keyscan.py --prefix 31 --from 0x00 --to 0x3F --pause          # FUNC + Taste, nach jeder Taste Enter
  python3 ae5900_keyscan.py --long 2.0 --from 0x20 --to 0x3F
Alles landet zusaetzlich in keyscan.log. Mit --pause kannst du nach jeder Taste das Display ansehen und eine Notiz eintragen (landet im Log).
Vorsicht: unbekannte Tasten koennen Einstellungen aendern. Notiere dir vorher den Stand (Foto vom Menue).
"""
import argparse, time
import serial

def rx(ser, wait):
    t0 = time.time(); buf = b""
    while time.time() - t0 < wait:
        n = ser.in_waiting
        if n: buf += ser.read(n)
        else: time.sleep(0.01)
    return buf

def tap(ser, kid, hold, wait=0.35):
    ser.write(bytes([0x41, 0x00, 0x01, 0x00, kid, 0x00, 0x00, 0x06])); time.sleep(hold)
    a = rx(ser, 0.05)
    ser.write(bytes([0x41, 0x00, 0x00, 0x00, kid, 0x00, 0x00, 0x06]))
    b = rx(ser, wait)
    return a + b

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyUSB0"); ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--from", dest="lo", type=lambda x: int(x, 0), default=0x00)
    ap.add_argument("--to", dest="hi", type=lambda x: int(x, 0), default=0x3F, help="einschliesslich")
    ap.add_argument("--prefix", default=None, help="Vorab-Taste als Hex, z. B. 31 (FUNC)")
    ap.add_argument("--long", type=float, default=0.15, help="Haltezeit in s (2.0 = lang)")
    ap.add_argument("--skip", default="", help="Hex-IDs, kommagetrennt, werden uebersprungen")
    ap.add_argument("--pause", action="store_true")
    a = ap.parse_args()
    skip = {int(s, 16) for s in a.skip.split(",") if s.strip()}
    ser = serial.Serial(a.port, a.baud, timeout=0.2)
    log = open("keyscan.log", "a"); log.write(f"\n=== {time.strftime('%F %T')} prefix={a.prefix} hold={a.long} ===\n")
    try:
        for kid in range(a.lo, a.hi + 1):
            if kid in skip: continue
            ser.reset_input_buffer()
            out = ""
            if a.prefix:
                tap(ser, int(a.prefix, 16), 0.15, 0.2); out += f"[{a.prefix}] "
            r = tap(ser, kid, a.long)
            interesting = r.replace(b"\xAA", b"")
            line = f"0x{kid:02X}: {'(nur AA / nichts)' if not interesting else r.hex(' ').upper()}"
            print(out + line); log.write(out + line + "\n"); log.flush()
            if a.pause:
                note = input("   Notiz (leer = nichts passiert), Enter = weiter, Strg+C beendet > ").strip()
                if note:
                    log.write(f"   NOTIZ 0x{kid:02X}: {note}\n"); log.flush()
    except KeyboardInterrupt:
        print("\nabgebrochen")
    finally:
        ser.close(); log.close()

if __name__ == "__main__":
    main()
