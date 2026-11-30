#!/usr/bin/env python3
"""Proxy zwischen Programmiersoftware (Wine) und AE-5900: schneidet alles mit und schreibt die Modellkennung um,
damit die AT-5000/CB5000-Software das Geraet akzeptiert. SCHUTZ: Schreibbloecke (Befehl 0x57 'W') von der Software
werden NICHT an das Geraet weitergegeben (nur Lesen!).

  python3 ae5900_proxy.py --port /dev/ttyUSB0 --model "AT-5000" --echo   # oder "CB5000" (7 Zeichen, ggf. mit Leerzeichen/NUL auffuellen)
Danach (Software laeuft schon):   ln -sf /tmp/vcom ~/.wine/dosdevices/com8
Mitschnitt: proxy.log (Hex, beide Richtungen, mit Zeitstempeln). Beenden mit Strg+C.
"""
import argparse, os, pty, select, sys, time, tty
import serial

def hexs(b): return " ".join(f"{x:02X}" for x in b)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/ttyUSB0"); ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--model", default="AT-5000", help="7 Zeichen, die in der Kennung eingesetzt werden")
    ap.add_argument("--link", default="/tmp/vcom"); ap.add_argument("--log", default="proxy.log")
    ap.add_argument("--no-rewrite", action="store_true")
    ap.add_argument("--hs-reply", default=None, help="Antwort auf PROGRAM, die die Software statt 'QX 06' sehen soll, als Hex, z. B. 06")
    ap.add_argument("--echo", action="store_true", help="jedes von der Software gesendete Byte sofort zurueckspiegeln (wie ein Einleiter-Kabel)")
    ap.add_argument("--allow-write", action="store_true", help="NICHT empfohlen: Schreibbloecke durchlassen")
    a = ap.parse_args()
    model = a.model.encode("ascii")[:7].ljust(7, b"\x00")

    ser = serial.Serial(a.port, a.baud, timeout=0)
    master, slave = pty.openpty(); tty.setraw(master); tty.setraw(slave)
    name = os.ttyname(slave)
    try: os.remove(a.link)
    except FileNotFoundError: pass
    os.symlink(name, a.link)
    log = open(a.log, "a"); t0 = time.time()
    def L(tag, b, extra=""):
        s = f"{time.strftime('%H:%M:%S')}.{int((time.time()%1)*1000):03d} {tag} {len(b):3d}  {hexs(b)} {extra}"
        print(s); log.write(s + "\n"); log.flush()
    print(f"Pseudo-Port: {a.link} -> {name}; Modell wird als {model!r} gemeldet; Schreiben blockiert: {not a.allow_write}")
    last_pc = 0.0; blocked_until_gap = False
    hs = bytes.fromhex(a.hs_reply) if a.hs_reply else None
    held = b""; held_t = 0.0
    try:
        while True:
            r, _, _ = select.select([master, ser.fileno()], [], [], 0.05)
            if master in r:                                  # Software -> Geraet
                d = os.read(master, 4096)
                if d:
                    now = time.time(); new_frame = now - last_pc > 0.05; last_pc = now
                    if new_frame: blocked_until_gap = (d[0] == 0x57) and not a.allow_write
                    if blocked_until_gap:
                        L("PC->  BLOCKIERT", d, "(Schreibbefehl, nicht weitergegeben)")
                    else:
                        L("PC->", d); ser.write(d)
                        if a.echo: os.write(master, d); L("<-ECHO", d)
            if ser.fileno() in r:                            # Geraet -> Software
                d = ser.read(4096)
                if d and hs is not None:
                    d = held + d; held = b""
                    if d in (b"Q", b"QX"):                       # Antwort kam in Stuecken: kurz warten
                        held = d; held_t = time.time(); d = b""
                    elif b"QX\x06" in d:
                        L("<-GER", d); d = d.replace(b"QX\x06", hs); L("<-SW ", d, "(Handshake-Antwort umgeschrieben)")
                        os.write(master, d); d = b""
                if d:
                    out = d
                    if not a.no_rewrite and b"\x49AE5900\x00" in d:
                        out = d.replace(b"\x49AE5900\x00", b"\x49" + model)
                        L("<-GER", d); L("<-SW ", out, "(Kennung umgeschrieben)")
                    else:
                        L("<-GER", d)
                    os.write(master, out)
            if held and time.time() - held_t > 0.05:
                os.write(master, held); held = b""
    except KeyboardInterrupt:
        print("\nBeendet")
    finally:
        ser.close(); log.close()
        try: os.remove(a.link)
        except OSError: pass

if __name__ == "__main__":
    main()
