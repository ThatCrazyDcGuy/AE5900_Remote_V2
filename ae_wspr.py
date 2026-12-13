"""WSPR ohne WSJT-X-Oberflaeche: Empfang mit wsprd, Senden mit eigenem Encoder + Synthese (Audio ueber aplay, PTT ueber die App).

WSPR-Nachrichten (Typ 1, 2, 3) werden hier nach dem Verfahren der WSJT-X-Referenz (lib/wsprd, GPL) gepackt, faltungscodiert
und als 4-FSK-Signal erzeugt. Ein Zeitgeber schaltet alle 120 s (gerade UTC-Minuten) weiter: Empfang = 114 s aufnehmen und
mit wsprd dekodieren, Senden = 1 s nach der Minute beginnen, 110,6 s lang.
Halbduplex: Waehrend der Sendung wird nicht aufgenommen.
"""
import math
import os
import random
import re
import subprocess
import tempfile
import threading
import time
from collections import deque

import numpy as np

SLOT = 120.0
SR = 12000
NSYM = 162
SYM_SAMPLES = 8192                      # 8192/12000 s = 0,6827 s je Symbol
TONE_SPACING = SR / 8192.0              # 1,4648 Hz
TX_SECONDS = NSYM * SYM_SAMPLES / SR    # 110,592 s
REC_SECONDS = 114
POWERS = [0, 3, 7, 10, 13, 17, 20, 23, 27, 30, 33, 37, 40, 43, 47, 50, 53, 57, 60]   # gueltige dBm-Werte

_PR3 = [1, 1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0,
        0, 1, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 0, 1,
        0, 0, 0, 0, 0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1, 0, 0, 0, 1,
        1, 0, 1, 0, 0, 0, 0, 1, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 1,
        0, 0, 1, 0, 1, 1, 0, 0, 0, 1, 1, 0, 1, 0, 1, 0, 0, 0, 1, 0,
        0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 1, 1, 1, 0, 1, 1, 0, 0, 1, 1,
        0, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 0, 0, 1, 0, 1, 0, 0, 1, 1,
        0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 1, 0, 1, 1, 0, 0, 0, 1, 1, 0,
        0, 0]
_NU = [0, -1, 1, 0, -1, 2, 1, 0, -1, 1]
_POLY1, _POLY2 = 0xF2D05351, 0xE4613C47


# ---------------------------------------------------------------- Packen
def _cc(ch):
    """Zeichencode eines Rufzeichens: 0-9, A-Z (10-35), Leerzeichen (36)."""
    if "0" <= ch <= "9":
        return ord(ch) - 48
    if ch == " ":
        return 36
    if "A" <= ch <= "Z":
        return ord(ch) - 55
    raise ValueError("character %r is not allowed in a WSPR call sign" % ch)


def _lc(ch):
    if "0" <= ch <= "9":
        return ord(ch) - 48
    if ch == " ":
        return 36
    if "A" <= ch <= "R":
        return ord(ch) - 65
    raise ValueError("locator character %r is not valid (A-R, 0-9)" % ch)


def pack_call(call):
    """Standard-Rufzeichen -> 28 Bit. Das dritte Zeichen muss eine Ziffer sein (sonst mit fuehrendem Leerzeichen)."""
    if not call or len(call) > 6:
        raise ValueError("call sign %r does not fit WSPR (at most 6 characters)" % call)
    call6 = [" "] * 6
    if len(call) > 2 and call[2].isdigit():
        for i, c in enumerate(call):
            call6[i] = c
    elif len(call) > 1 and call[1].isdigit() and len(call) <= 5:
        for i, c in enumerate(call):
            call6[i + 1] = c
    else:
        raise ValueError("call sign %r is not a standard WSPR call sign (digit as 2nd or 3rd character needed, "
                         "such as DL1ABC or K1ABC)" % call)
    v = [_cc(c) for c in call6]
    if v[0] > 36 or v[1] > 36 or not (v[2] <= 9) or any(not (10 <= x <= 36) for x in v[3:]):
        raise ValueError("call sign %r is not a standard WSPR call sign (format: letter/digit, letter/digit, digit, "
                         "then up to three letters)" % call)
    n = v[0]
    n = n * 36 + v[1]
    n = n * 10 + v[2]
    n = n * 27 + v[3] - 10
    n = n * 27 + v[4] - 10
    n = n * 27 + v[5] - 10
    return n


def _pack_grid4_power(grid4, power):
    g = [_lc(c) for c in grid4]
    m = (179 - 10 * g[0] - g[2]) * 180 + 10 * g[1] + g[3]
    return m * 128 + power + 64


def _pack_prefix(callsign):
    """Typ 2: PRAEFIX/CALL oder CALL/SUFFIX -> (n, m, nadd)."""
    i1 = callsign.index("/")
    rest = callsign[i1 + 1:]
    if len(rest) == 1:                                   # CALL/X
        n = pack_call(callsign[:i1])
        nc = ord(rest)
        m = nc - 48 if 48 <= nc <= 57 else (nc - 65 + 10 if 65 <= nc <= 90 else 38)
        return n, 60000 - 32768 + m, 1
    if len(rest) == 2 and rest.isdigit():                # CALL/NN
        return pack_call(callsign[:i1]), 60000 + 26 + 10 * int(rest[0]) + int(rest[1]), 1
    pfx, call = callsign[:i1], callsign[i1 + 1:]         # PRAEFIX/CALL
    if not (1 <= len(pfx) <= 3):
        raise ValueError("prefix %r must have 1 to 3 characters" % pfx)
    n = pack_call(call)
    m = 0
    if len(pfx) == 1:
        m = 36 * 37 + 36
    elif len(pfx) == 2:
        m = 36
    for c in pfx:
        nc = ord(c)
        nc = nc - 48 if 48 <= nc <= 57 else (nc - 65 + 10 if 65 <= nc <= 90 else 36)
        m = 37 * m + nc
    nadd = 0
    if m > 32768:
        m -= 32768
        nadd = 1
    return n, m, nadd


def _rotl(x, k):
    return ((x << k) | (x >> (32 - k))) & 0xFFFFFFFF


def nhash(data, initval=146):
    """Jenkins lookup3 (hashlittle), wie nhash.c der WSJT-X-Quellen."""
    data = bytes(data)
    length = len(data)
    a = b = c = (0xDEADBEEF + length + initval) & 0xFFFFFFFF
    M = 0xFFFFFFFF
    pos = 0
    while length > 12:
        a = (a + int.from_bytes(data[pos:pos + 4], "little")) & M
        b = (b + int.from_bytes(data[pos + 4:pos + 8], "little")) & M
        c = (c + int.from_bytes(data[pos + 8:pos + 12], "little")) & M
        a = (a - c) & M; a ^= _rotl(c, 4); c = (c + b) & M
        b = (b - a) & M; b ^= _rotl(a, 6); a = (a + c) & M
        c = (c - b) & M; c ^= _rotl(b, 8); b = (b + a) & M
        a = (a - c) & M; a ^= _rotl(c, 16); c = (c + b) & M
        b = (b - a) & M; b ^= _rotl(a, 19); a = (a + c) & M
        c = (c - b) & M; c ^= _rotl(b, 4); b = (b + a) & M
        pos += 12
        length -= 12
    tail = data[pos:] + b"\0" * 12
    if length == 0:
        return c
    a = (a + int.from_bytes(tail[0:4], "little")) & M
    b = (b + int.from_bytes(tail[4:8], "little")) & M
    c = (c + int.from_bytes(tail[8:12], "little")) & M
    c ^= b; c = (c - _rotl(b, 14)) & M
    a ^= c; a = (a - _rotl(c, 11)) & M
    b ^= a; b = (b - _rotl(a, 25)) & M
    c ^= b; c = (c - _rotl(b, 16)) & M
    a ^= c; a = (a - _rotl(c, 4)) & M
    b ^= a; b = (b - _rotl(a, 14)) & M
    c ^= b; c = (c - _rotl(b, 24)) & M
    return c


def _valid_power(p):
    p = max(0, min(60, int(p)))
    return p + _NU[p % 10]


def pack_message(msg):
    """'K1ABC FN42 33' (Typ 1), 'PJ4/K1ABC 33' (Typ 2), '<PJ4/K1ABC> FK52UD 33' (Typ 3) -> (n, m). Wirft ValueError."""
    msg = re.sub(r"\s+", " ", (msg or "").strip().upper())
    if not msg or len(msg) > 22:
        raise ValueError("WSPR message must be 1-22 characters")
    parts = msg.split(" ")
    try:
        if msg.startswith("<"):                                   # Typ 3: Hash + 6-stelliger Locator
            if len(parts) != 3 or not parts[0].endswith(">"):
                raise ValueError("expected: <CALL> LOCATOR6 POWER")
            call, grid, power = parts[0][1:-1], parts[1], int(parts[2])
            if len(grid) != 6:
                raise ValueError("type 3 needs a 6-character locator")
            power = _valid_power(power)
            ihash = nhash(call.encode(), 146) & 32767
            m = 128 * ihash + (-(power + 1)) + 64
            grid6 = grid[1:] + grid[0]
            return pack_call(grid6), m
        if "/" in msg:                                            # Typ 2
            if len(parts) != 2:
                raise ValueError("expected: PREFIX/CALL POWER or CALL/SUFFIX POWER")
            power = _valid_power(int(parts[1]))
            n1, ng, nadd = _pack_prefix(parts[0])
            return n1, 128 * ng + power + 1 + nadd + 64
        if len(parts) != 3 or len(parts[1]) != 4:                 # Typ 1
            raise ValueError("expected: CALL LOCATOR4 POWER, e.g. DL1ABC JN47 10")
        power = int(parts[2])
        if power not in POWERS and not (0 <= power <= 60):
            raise ValueError("power out of range")
        return pack_call(parts[0]), _pack_grid4_power(parts[1], power)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("cannot pack message: %s" % e)


def channel_symbols(msg):
    """Nachricht -> 162 Toene (0..3)."""
    n, m = pack_message(msg)
    data = bytearray(11)
    data[0] = (n >> 20) & 0xFF
    data[1] = (n >> 12) & 0xFF
    data[2] = (n >> 4) & 0xFF
    data[3] = ((n & 0x0F) << 4) + ((m >> 18) & 0x0F)
    data[4] = (m >> 10) & 0xFF
    data[5] = (m >> 2) & 0xFF
    data[6] = (m & 0x03) << 6
    bits = []
    state = 0
    for byte in data:
        for i in range(7, -1, -1):
            state = ((state << 1) | ((byte >> i) & 1)) & 0xFFFFFFFF
            bits.append(bin(state & _POLY1).count("1") & 1)
            bits.append(bin(state & _POLY2).count("1") & 1)
    tmp = [0] * NSYM                                              # Verschachteln (Bitumkehr, nur Indizes < 162)
    p = i = 0
    while p < NSYM:
        j = (((i * 0x80200802) & 0x0884422110) * 0x0101010101 >> 32) & 0xFF
        if j < NSYM:
            tmp[j] = bits[p]
            p += 1
        i += 1
    return [2 * tmp[k] + _PR3[k] for k in range(NSYM)]


def synth(tones, f0=1500.0, sr=SR, level=0.6):
    """4-FSK mit phasenstetigem Sinus. f0 = Mitte des Signals (Hz); die tiefste Frequenz liegt 1,5 Toenabstaende darunter."""
    if sr != SR:
        raise ValueError("synthesis runs at %d Hz" % SR)
    f = f0 + (np.repeat(np.asarray(tones, dtype=np.float64), SYM_SAMPLES) - 1.5) * TONE_SPACING
    phase = np.cumsum(2 * np.pi * f / sr)
    sig = np.sin(phase) * level
    nr = 240                                                      # 20 ms Rampen gegen Tastklicks
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nr))
    sig[:nr] *= ramp
    sig[-nr:] *= ramp[::-1]
    return sig


def write_wav(path, sig, sr=SR):
    import wave
    pcm = np.clip(sig * 32767.0, -32768, 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def is_valid_call(call):
    """Kann dieses Rufzeichen in einer WSPR-Standardnachricht gesendet werden?"""
    try:
        pack_call(call.upper())
        return True
    except ValueError:
        return False


def parse_decode_line(line):
    """Zeile der wsprd-Ausgabe: 'HHMM snr dt freq drift call grid pwr' (oder Typ 2/3) -> dict oder None."""
    p = line.split()
    if len(p) < 7 or not re.fullmatch(r"\d{4}", p[0]):
        return None
    try:
        snr, dt, freq, drift = int(float(p[1])), float(p[2]), float(p[3]), int(p[4])
    except ValueError:
        return None
    rest = p[5:]
    call, grid, power = "", "", None
    if rest and rest[-1].lstrip("-").isdigit():
        power = int(rest[-1])
        rest = rest[:-1]
    if rest:
        call = rest[0].strip("<>")
        if len(rest) > 1:
            grid = rest[1]
    return {"hhmm": p[0], "snr": snr, "dt": dt, "freq_mhz": freq, "drift": drift, "call": call, "grid": grid,
            "power": power, "text": " ".join(p[5:])}


class _Log:
    """Einfaches rotierendes Logfile (1 MB, 2 Sicherungen), nie ein Fehlerrisiko fuer die Engine."""
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def __call__(self, msg):
        line = time.strftime("%Y-%m-%d %H:%M:%S ") + ("%.3f " % (time.time() % 1000))[-6:] + msg
        try:
            with self.lock:
                if os.path.exists(self.path) and os.path.getsize(self.path) > 1_000_000:
                    for i in (1, 0):
                        src = self.path + ("." + str(i) if i else "")
                        if os.path.exists(src):
                            os.replace(src, self.path + "." + str(i + 1))
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
        except OSError:
            pass

    def tail(self, n=200):
        try:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except OSError:
            return ""


# ---------------------------------------------------------------- Engine
class WsprEngine:
    def __init__(self, get, ptt_cb, blocked_cb, logfile=None, rng=None):
        self.log = _Log(logfile or os.path.join(os.path.dirname(os.path.abspath(__file__)), "wspr.log"))
        self.get = get                  # get(key, default) -> Einstellung
        self.ptt = ptt_cb
        self.blocked = blocked_cb       # () -> Text oder None
        self.rng = rng or random.Random()
        self.ring = deque(maxlen=300)
        self.next_id = 1
        self.running = False
        self.transmitting = False
        self.tx_once = False            # naechsten Slot einmal senden
        self.note = ""
        self.tx_note = ""               # Grund, warum nicht gesendet wird (bleibt stehen, wird nicht vom Empfang geloescht)
        self.last_slot = 0.0
        self.last_decode_count = 0
        self.tick = 0.0
        self.state = "idle"            # idle / rx / decoding / tx
        self.next_tx = None             # Beschreibung der Planung fuer die Anzeige
        self._thread = None
        self._gen = 0
        self._proc = None
        self._aplay = None
        self._dec_threads = []

    # ---------- Einstellungen ----------
    def call(self):
        c = str(self.get("wspr_call", "") or self.get("ft8_call", "") or "").upper()
        return re.sub(r"[^A-Z0-9/]", "", c)

    def grid(self):
        return str(self.get("wspr_grid", "") or self.get("ft8_grid", "") or "").upper()[:6]

    def power(self):
        try:
            p = int(self.get("wspr_power", 10))
        except (TypeError, ValueError):
            p = 10
        return min(POWERS, key=lambda x: abs(x - p))

    def tx_percent(self):
        try:
            return max(0, min(100, int(self.get("wspr_tx_pct", 0))))
        except (TypeError, ValueError):
            return 0

    def message(self):
        """Die zu sendende Nachricht aus Rufzeichen, Locator und Leistung; wirft ValueError mit Grund."""
        c, g = self.call(), self.grid()
        if not c:
            raise ValueError("Set your call sign first.")
        if "/" in c:
            msg = "%s %d" % (c, self.power())
        else:
            if len(g) < 4:
                raise ValueError("Set your locator (4 characters, e.g. JN47) first.")
            msg = "%s %s %d" % (c, g[:4], self.power())
        channel_symbols(msg)                       # prueft, ob die Nachricht gesendet werden kann
        return msg

    # ---------- Start/Stop ----------
    def start(self):
        if self.running:
            return
        self.running = True
        self.log("START call=%s grid=%s pwr=%s tx%%=%s in=%s out=%s" % (self.call(), self.grid(), self.power(), self.tx_percent(),
                 self.get("digi_wspr_in", "default"), self.get("digi_wspr_out", "default")))
        self.tick = time.time()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.log("STOP")
        self.running = False
        self.state = "idle"
        self.halt()
        p = self._proc
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    def halt(self):
        self.tx_once = False
        p = self._aplay
        if self.transmitting and p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    def send_once(self):
        """Im naechsten 2-Minuten-Slot einmal senden."""
        if not self.running:
            raise ValueError("Start monitoring first.")
        blk = self.blocked()
        if blk:
            raise ValueError(blk)
        self.message()
        self._check_ptt_limit()
        self.tx_once = True
        self.log("TX ONCE requested")

    def _check_ptt_limit(self):
        try:
            lim = float(self.get("ptt_timeout", 300))
        except (TypeError, ValueError):
            lim = 300.0
        if TX_SECONDS + 6 > lim:
            raise ValueError("A WSPR transmission lasts 111 s; the PTT timeout (Setup & Sync) is only %d s." % lim)

    # ---------- Zeitgeber ----------
    def _loop(self):
        self._gen += 1
        gen = self._gen
        slot_start = (int(time.time() // SLOT) + 1) * SLOT
        while self.running and gen == self._gen:
            self.next_tx = None
            while self.running and gen == self._gen and time.time() < slot_start:
                time.sleep(min(0.5, max(0.0, slot_start - time.time())))
                self.tick = time.time()
            if not self.running or gen != self._gen:
                break
            self.tick = time.time()
            try:
                if self._tx_wanted():
                    self._transmit(slot_start)
                else:
                    threading.Thread(target=self._record_safe, args=(slot_start,), daemon=True).start()
            except Exception as ex:                       # Zeitgeber darf nie sterben
                self.note = "Internal error: %s" % ex
                self.log("ERROR slot: %r" % (ex,))
                self.transmitting = False
                try:
                    self.ptt(False)
                except Exception:
                    pass
            slot_start += SLOT
            if slot_start < time.time() - 2.0 or self.transmitting:
                slot_start = (int(time.time() // SLOT) + 1) * SLOT

    def _tx_wanted(self):
        if self.blocked():
            self.tx_once = False
            return False
        if self.tx_once:
            self.tx_once = False
            return True
        pct = self.tx_percent()
        if pct <= 0:
            return False
        try:
            self.message()
            self._check_ptt_limit()
        except ValueError as e:
            self.tx_note = "Not transmitting: " + str(e)
            return False
        self.tx_note = ""
        return self.rng.random() * 100.0 < pct

    # ---------- Empfang ----------
    def _record_safe(self, slot_start):
        try:
            self._record(slot_start)
        except Exception as ex:
            self.note = "Internal error: %s" % ex
            self.log("ERROR record: %r" % (ex,))

    def _record(self, slot_start):
        tmp = tempfile.mkdtemp(prefix="wsprslot_")
        t = time.gmtime(slot_start)
        wav = os.path.join(tmp, time.strftime("%y%m%d_%H%M", t) + ".wav")      # wsprd liest Datum/Zeit aus dem Dateinamen
        dev = self.get("digi_wspr_in", "default")
        self.state = "rx"
        err = ""
        try:
            self._proc = subprocess.Popen(["arecord", "-q", "-D", dev, "-f", "S16_LE", "-r", str(SR), "-c", "1",
                                           "-d", str(REC_SECONDS), wav], stderr=subprocess.PIPE, text=True)
            self._proc.wait(timeout=REC_SECONDS + 5)
            if self._proc.returncode not in (0, None):
                err = (self._proc.stderr.read() or "")[:200]
        except (OSError, subprocess.TimeoutExpired) as e:
            err = str(e) or "arecord timeout"
            try:
                self._proc.kill()
                self._proc.wait(timeout=2)
            except Exception:
                pass
        if not self.running and not os.path.exists(wav):
            self._cleanup(tmp)
            return
        if not os.path.exists(wav) or err:
            self.note = "Recording failed: " + (err.strip()[:120] or "no audio")
            self.log("ARECORD failed dev=%s err=%s" % (dev, err.strip()[:300]))
            self._cleanup(tmp)
            self.state = "rx" if self.running else "idle"
            return
        self.state = "decoding"
        self._decode(tmp, wav, slot_start)
        if self.running and self.state == "decoding":
            self.state = "rx"

    def _decode(self, tmp, wav, slot_start):
        cmd = [self.get("digi_wspr_wsprd", "wsprd"), "-a", tmp]
        dial = self._dial()
        cmd += ["-f", "%.6f" % dial]
        if str(self.get("wspr_wide", "0")) in ("1", "true", "True"):
            cmd.append("-w")
        if str(self.get("wspr_deep", "1")) in ("1", "true", "True"):
            cmd.append("-d")
        try:
            r = subprocess.run(cmd + [wav], capture_output=True, text=True, cwd=tmp, timeout=100)
        except (OSError, subprocess.TimeoutExpired) as e:
            self.note = "Decoder failed: %s" % e
            self.log("WSPRD failed: %s" % e)
            self._cleanup(tmp)
            return
        self._cleanup(tmp)
        n = 0
        for line in r.stdout.splitlines():
            d = parse_decode_line(line)
            if d:
                self._add_decode(slot_start, d, dial)
                n += 1
        self.last_slot = slot_start
        self.last_decode_count = n
        self.log("SLOT %s decodes=%d wsprdrc=%s%s" % (time.strftime("%H:%M:%S", time.gmtime(slot_start)), n, r.returncode,
                 (" stderr=" + r.stderr.strip()[:200]) if r.stderr.strip() else ""))
        self.note = ""

    def _dial(self):
        try:
            return float(self.get("wspr_dial_mhz", 0) or 0)
        except (TypeError, ValueError):
            return 0.0

    def _add_decode(self, slot_start, d, dial):
        offset = int(round((d["freq_mhz"] - dial) * 1e6))          # Audiofrequenz in Hz
        text = d["text"]
        item = {"id": self.next_id, "kind": "spot", "text": text, "call": d["call"], "grid": d["grid"], "power": d["power"],
                "snr": d["snr"], "dt": d["dt"], "drift": d["drift"], "offset": offset,
                "freq_mhz": d["freq_mhz"] if dial else None, "utc": int(slot_start * 1000), "me": d["call"] == self.call()}
        self.next_id += 1
        self.ring.append(item)
        self.log("RX id=%d snr=%s dt=%s f=%s drift=%s %s" % (item["id"], d["snr"], d["dt"], offset, d["drift"], text))

    @staticmethod
    def _cleanup(tmp):
        try:
            for f in os.listdir(tmp):
                os.remove(os.path.join(tmp, f))
            os.rmdir(tmp)
        except OSError:
            pass

    # ---------- Senden ----------
    def _transmit(self, slot_start):
        msg = self.message()
        tones = channel_symbols(msg)
        freq = float(self.get("digi_wspr_txfreq", 1500))
        level = max(0.05, min(1.0, float(self.get("digi_wspr_level", 60)) / 100.0))
        tmp = tempfile.mkdtemp(prefix="wsprtx_")
        wav = os.path.join(tmp, "tx.wav")
        write_wav(wav, synth(tones, freq, level=level))
        start_audio = slot_start + 1.0
        lead = 0.5
        self.transmitting = True
        self.state = "tx"
        try:
            self.log("TX msg=%r freq=%d slot=%s" % (msg, freq, time.strftime("%H:%M:%S", time.gmtime(slot_start))))
            self.ptt(True)
            self.ring.append({"id": self.next_id, "kind": "tx", "text": msg, "snr": None, "offset": int(freq),
                              "utc": int(slot_start * 1000), "me": False})
            self.next_id += 1
            time.sleep(max(0.0, slot_start + lead - time.time()))
            time.sleep(max(0.0, start_audio - time.time()))
            self._aplay = subprocess.Popen(["aplay", "-q", "-D", self.get("digi_wspr_out", "default"), wav],
                                          stderr=subprocess.PIPE, text=True)
            self.log("TX aplay started %.3f s after slot start" % (time.time() - slot_start))
            self._aplay.wait(timeout=TX_SECONDS + 15)
        except (OSError, subprocess.TimeoutExpired) as e:
            self.note = "Transmit failed: %s" % e
            self.log("TX failed: %s" % e)
            p = self._aplay
            if p and p.poll() is None:
                try:
                    p.kill()
                except OSError:
                    pass
        finally:
            try:
                self.ptt(False)
            finally:
                self.transmitting = False
                self.state = "rx" if self.running else "idle"
                self._cleanup(tmp)

    # ---------- Abfrage ----------
    def status(self, since=0):
        if self.running and not self.transmitting and (not (self._thread and self._thread.is_alive()) or
                                                       time.time() - self.tick > 4 * SLOT):
            self.log("WATCHDOG engine stalled, restarting loop")
            self.note = "Engine stalled - restarted."
            self.tick = time.time()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        now = time.time()
        nxt = (int(now // SLOT) + 1) * SLOT
        try:
            msg = self.message()
        except ValueError as e:
            msg = ""
            msg_err = str(e)
        else:
            msg_err = ""
        return {"running": self.running, "transmitting": self.transmitting, "state": self.state, "call": self.call(),
                "grid": self.grid(), "power": self.power(), "tx_pct": self.tx_percent(), "tx_once": self.tx_once,
                "message": msg, "message_error": msg_err, "note": self.note or self.tx_note, "next_slot_in": max(0.0, nxt - now),
                "rx": [i for i in self.ring if i["id"] > since], "last_id": self.next_id - 1,
                "txfreq": int(self.get("digi_wspr_txfreq", 1500)), "dial": self._dial(),
                "tx_seconds": TX_SECONDS}
