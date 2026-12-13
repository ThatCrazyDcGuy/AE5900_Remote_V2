"""FT8 ohne WSJT-X: Empfang mit jt9, Senden mit ft8code + eigener GFSK-Synthese (alles aus dem apt-Paket wsjtx-improved).

Ablauf: Ein Zeitgeber schaltet alle 15 s (UTC-Raster) weiter. In jedem Slot wird entweder aufgenommen (arecord) und von
jt9 dekodiert, oder - wenn eine Sendung vorgemerkt ist und die Slot-Paritaet passt - gesendet (aplay + PTT).
Halbduplex: Waehrend der Sendung wird nicht aufgenommen.
"""
import math
import os
import re
import subprocess
import tempfile
import threading
import time
from collections import deque

import numpy as np

SLOT = 15.0
SR = 12000


def synth_gfsk(tones, f0=1500.0, sr=SR, symbol_period=0.16, bt=2.0):
    """8-GFSK-Signal aus 79 Toenen (Nachbau der Synthese aus ft8_lib, MIT-Lizenz, K. Goba YL3JG)."""
    n_sym = len(tones)
    n_sp = int(0.5 + sr * symbol_period)
    n_wave = n_sym * n_sp
    k = math.pi * math.sqrt(2.0 / math.log(2.0))
    t = np.arange(3 * n_sp) / n_sp - 1.5
    erfv = np.vectorize(math.erf)
    pulse = (erfv(k * bt * (t + 0.5)) - erfv(k * bt * (t - 0.5))) / 2.0
    dphi_peak = 2 * math.pi / n_sp
    dphi = np.full(n_wave + 2 * n_sp, 2 * math.pi * f0 / sr)
    for i, s in enumerate(tones):
        dphi[i * n_sp:i * n_sp + 3 * n_sp] += dphi_peak * s * pulse
    dphi[:2 * n_sp] += dphi_peak * tones[0] * pulse[n_sp:]
    dphi[n_sym * n_sp:n_sym * n_sp + 2 * n_sp] += dphi_peak * tones[-1] * pulse[:2 * n_sp]
    phi = np.concatenate(([0.0], np.cumsum(dphi[n_sp:n_sp + n_wave - 1])))
    sig = np.sin(np.mod(phi, 2 * math.pi))
    n_ramp = n_sp // 8
    env = (1 - np.cos(2 * math.pi * np.arange(n_ramp) / (2 * n_ramp))) / 2
    sig[:n_ramp] *= env
    sig[n_wave - n_ramp:] *= env[::-1]
    return sig


def encode(exe, msg):
    """Nachricht mit ft8code in 79 Toene umsetzen. Rueckgabe (tones, i3n3-Text) oder wirft ValueError mit Grund."""
    try:
        r = subprocess.run([exe, msg], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError("ft8code not usable: %s" % e)
    lines = r.stdout.splitlines()
    info = ""
    for l in lines:
        if re.match(r"^\s*1\.\s", l):
            text = l[4:]
            m_text = l[4:42].strip()
            d_text = l[42:78].strip()
            info = l[78:].strip()
            def norm(x):                 # Klammern und nicht aufloesbare Hash-Platzhalter "<...>" nicht als Aenderung werten
                return [t.strip("<>") for t in x.upper().split()]
            a, b = norm(m_text), norm(d_text)
            same = len(a) == len(b) and all(x == y or y == "..." for x, y in zip(a, b))
            if (not same) or ("*" in l[78:] and "free" not in info.lower()):
                raise ValueError("Message cannot be sent as typed (FT8 would change it to: %s) [ft8code: %s]" % (d_text or "?", info or "?"))
            break
    for i, l in enumerate(lines):
        if "Channel symbols" in l and i + 2 < len(lines):
            digits = "".join(c for c in lines[i + 2] if c.isdigit())
            if len(digits) == 79:
                return [int(c) for c in digits], info
    raise ValueError("ft8code gave no tones for this message")


def is_nonstandard(info):
    return "Nonstandard" in info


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


class Ft8Engine:
    def __init__(self, get, ptt_cb, blocked_cb, logfile=None):
        self.log = _Log(logfile or os.path.join(os.path.dirname(os.path.abspath(__file__)), "ft8.log"))
        self.get = get                  # get(key, default) -> Einstellung
        self.ptt = ptt_cb               # ptt(bool)
        self.blocked = blocked_cb       # () -> Text oder None
        self.ring = deque(maxlen=300)
        self.next_id = 1
        self.calls = {}
        self.running = False
        self.transmitting = False
        self.pending = None             # {"msg","tones","parity"}
        self.note = ""
        self.last_slot = 0.0
        self.last_decode_count = 0
        self._thread = None
        self._proc = None
        self._aplay = None
        self._lock = threading.Lock()
        self._own_nonstd = None
        self._dec_q = []
        self.tick = 0.0
        self._gen = 0
        self.auto = False               # Auto-Antwort, nach jedem Start aus
        self.his = ""                   # Rufzeichen der Gegenstation (fuer jt9 -x, Hash-Aufloesung)
        self.auto_state = None          # {'dx','msg','kind','tries','sent_slot','final'}
        self._auto_last = None

    # ---------- Einstellungen ----------
    def call(self):
        return str(self.get("ft8_call", "") or "").upper()

    def grid(self):
        return str(self.get("ft8_grid", "") or "").upper()

    # ---------- Start/Stop ----------
    def start(self):
        if self.running:
            return
        self.running = True
        self.log("START call=%s grid=%s in=%s out=%s" % (self.call(), self.grid(), self.get("digi_ft8_in", "default"), self.get("digi_ft8_out", "default")))
        self.tick = time.time()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.log("STOP")
        self.running = False
        self.halt()

    def set_auto(self, on):
        self.auto = bool(on)
        self.auto_state = None
        self.log("AUTO %s" % ("ON" if self.auto else "OFF"))

    def halt(self):
        if self.auto:
            self.set_auto(False)                              # Halt schaltet Auto immer aus
        old, self.pending = self.pending, None
        if old and old.get("wav"):
            self._cleanup(os.path.dirname(old["wav"]))
        p = self._aplay
        if self.transmitting and p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    # ---------- Zeitgeber ----------
    def _loop(self):
        self._gen += 1
        gen = self._gen
        slot_start = (int(time.time() // SLOT) + 1) * SLOT
        while self.running and gen == self._gen:
            time.sleep(max(0.0, slot_start - time.time()))
            if not self.running or gen != self._gen:
                break
            self.tick = time.time()
            parity = int(slot_start // SLOT) % 2
            pend = self.pending
            try:
                self._auto_tick(slot_start)
                pend = self.pending
                if pend and pend["parity"] in (None, parity):
                    self.pending = None
                    self._transmit(pend, slot_start)
                else:
                    threading.Thread(target=self._record_safe, args=(slot_start,), daemon=True).start()
            except Exception as ex:                          # Zeitgeber darf nie sterben
                self.note = "Internal error: %s" % ex
                self.log("ERROR slot: %r" % (ex,))
                if self.auto:
                    self.set_auto(False)
                print("[FT8] Fehler im Slot:", repr(ex), flush=True)
                self.transmitting = False
                try:
                    self.ptt(False)
                except Exception:
                    pass
            slot_start += SLOT
            if slot_start < time.time() - 2.0:              # nur nach langer Pause neu ausrichten (arecord endet immer ein paar 100 ms spaet!)
                slot_start = (int(time.time() // SLOT) + 1) * SLOT

    def _record_safe(self, slot_start):
        try:
            self._record(slot_start)
        except Exception as ex:
            self.note = "Internal error: %s" % ex
            self.log("ERROR record: %r" % (ex,))

    def _record(self, slot_start):
        tmp = tempfile.mkdtemp(prefix="ft8slot_")
        wav = os.path.join(tmp, "slot.wav")
        dev = self.get("digi_ft8_in", "default")
        try:
            self._proc = subprocess.Popen(["arecord", "-q", "-D", dev, "-f", "S16_LE", "-r", str(SR), "-c", "1",
                                           "-d", str(int(SLOT)), wav], stderr=subprocess.PIPE, text=True)
            self._proc.wait(timeout=SLOT + 3)
            err = self._proc.stderr.read() if self._proc.returncode else ""
        except (OSError, subprocess.TimeoutExpired) as e:
            err = str(e) or "arecord timeout"
            try:
                self._proc.kill()                           # haengenden arecord beenden, sonst blockiert er den Zeitgeber
                self._proc.wait(timeout=2)
            except Exception:
                pass
        if not os.path.exists(wav) or err:
            self.note = "Recording failed: " + (err.strip()[:120] or "no audio")
            self.log("ARECORD failed dev=%s rc=%s err=%s" % (dev, getattr(self._proc, "returncode", "?"), err.strip()[:300]))
            self._cleanup(tmp)
            return
        threading.Thread(target=self._decode, args=(tmp, wav, slot_start), daemon=True).start()

    def _decode(self, tmp, wav, slot_start):
        try:
            cmd = [self.get("digi_ft8_jt9", "jt9"), "-8", "-d", "3", "-a", tmp, "-t", tmp]
            if self.call():                                 # eigenes Rufzeichen: sonst bleibt der Hash "<...>" von uns unaufgeloest
                cmd += ["-c", self.call()]
            if self.his:                                    # Gegenstation im laufenden QSO: ihr Hash wird ebenfalls aufgeloest
                cmd += ["-x", self.his]
            r = subprocess.run(cmd + [wav], capture_output=True, text=True, cwd=tmp, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            self.note = "Decoder failed: %s" % e
            self.log("JT9 failed: %s" % e)
            self._cleanup(tmp)
            return
        self._cleanup(tmp)
        parity = int(slot_start // SLOT) % 2
        n = 0
        for line in r.stdout.splitlines():
            p = line.split(None, 4)
            if len(p) == 5 and len(p[0]) == 6 and p[0].isdigit():
                try:
                    snr, dt, freq = int(p[1]), float(p[2]), int(p[3])
                except ValueError:
                    continue
                msg = p[4].lstrip("~ ").strip()
                msg = re.sub(r"\s+", " ", msg)
                self._add_decode(slot_start, snr, dt, freq, msg, parity)
                n += 1
        self.last_slot = slot_start
        self.last_decode_count = n
        self.log("SLOT %s parity=%d decodes=%d jt9rc=%s%s" % (time.strftime("%H:%M:%S", time.gmtime(slot_start)), parity, n, r.returncode,
                 (" stderr=" + r.stderr.strip()[:200]) if r.stderr.strip() else ""))
        self.note = ""

    @staticmethod
    def _cleanup(tmp):
        try:
            for f in os.listdir(tmp):
                os.remove(os.path.join(tmp, f))
            os.rmdir(tmp)
        except OSError:
            pass

    # ---------- Empfangene Nachrichten ----------
    @staticmethod
    def _tok(t):
        return t.strip("<>").upper()

    def _add_decode(self, slot_start, snr, dt, freq, msg, parity):
        toks = msg.split()
        me = bool(self.call() and toks and self._tok(toks[0]) == self.call())
        item = {"id": self.next_id, "kind": "activity", "text": msg, "snr": snr, "offset": freq,
                "utc": int(slot_start * 1000), "dt": dt, "me": me}
        self.next_id += 1
        self.ring.append(item)
        self.log("RX id=%d snr=%s dt=%s f=%s %s%s" % (item["id"], snr, dt, freq, msg, "  <ME>" if me else ""))
        s = self._sender(toks)
        if s and s != self.call():
            grid = self._grid_in(toks) or (self.calls.get(s) or {}).get("grid", "")
            self.calls[s] = {"snr": snr, "utc": item["utc"], "parity": parity, "freq": freq, "grid": grid}
            if len(self.calls) > 120:
                self.calls.pop(min(self.calls, key=lambda k: self.calls[k]["utc"]), None)
        if me and self.auto:
            try:
                self._auto_rx(toks, slot_start)
            except Exception as ex:
                self.log("AUTO error: %r" % (ex,))
                self.set_auto(False)

    @staticmethod
    def _grid_in(toks):
        """Locator (4 oder 6 Zeichen) in der Nachricht; RR73 sieht wie ein Locator aus und zaehlt nicht."""
        for t in toks[1:]:
            t = t.upper()
            if t != "RR73" and re.fullmatch(r"[A-R]{2}[0-9]{2}([A-X]{2})?", t):
                return t
        return ""

    def _sender(self, toks):
        if not toks:
            return ""
        if toks[0].upper() == "CQ":
            i = 1
            if len(toks) > 2 and len(toks[1]) <= 4 and toks[1].isalpha():
                i = 2
            return self._tok(toks[i]) if len(toks) > i else ""
        return self._tok(toks[1]) if len(toks) > 1 else ""

    # ---------- Auto-Antwort ----------
    def _auto_rx(self, toks, slot_start):
        if len(toks) < 2:
            return
        dx = self._tok(toks[1])
        if not dx or dx == "..." or dx == self.call():
            return
        st = self.auto_state
        if st and st["dx"] != dx and time.time() - st["t"] < 300:
            self.log("AUTO ignoring %s (QSO with %s is active)" % (dx, st["dx"]))
            return
        key = (slot_start, " ".join(toks))
        if key == self._auto_last:
            return
        self._auto_last = key
        t = toks[2].upper() if len(toks) > 2 else ""
        if t == "73":
            self.log("AUTO QSO with %s finished (73 received)" % dx)
            self.auto_state = None
            return
        if t in ("RR73", "RRR"):
            kind = "73"
        elif re.fullmatch(r"R[+-]\d{2}", t):
            kind = "rr73"
        elif re.fullmatch(r"[+-]\d{2}", t):
            kind = "rreport"
        else:                                                   # Rufzeichen, Gruss oder Locator -> Rapport
            kind = "report"
        text = self.template(dx, kind)
        self.queue(text, dx, auto=True)
        self.auto_state = {"dx": dx, "msg": text, "kind": kind, "tries": 1, "t": time.time(), "sent_slot": None,
                           "final": kind == "73"}
        self.log("AUTO %s -> %r (%s)" % (dx, text, kind))

    def _auto_tick(self, slot_start):
        st = self.auto_state
        if not self.auto or not st or self.pending or self.transmitting:
            return
        sent = st.get("sent_slot")
        if sent is None:
            return
        if st["final"]:
            self.log("AUTO QSO with %s finished (73 sent)" % st["dx"])
            self.auto_state = None
            return
        if slot_start - sent >= 4 * SLOT:                       # 60 s ohne neue Antwort der Gegenstation
            if st["tries"] >= 3:
                self.log("AUTO giving up on %s after %d tries" % (st["dx"], st["tries"]))
                self.note = "Auto: no answer from %s, giving up." % st["dx"]
                self.auto_state = None
                return
            st["tries"] += 1
            st["sent_slot"] = None
            self.queue(st["msg"], st["dx"], auto=True)
            self.log("AUTO retry %d for %s: %r" % (st["tries"], st["dx"], st["msg"]))

    # ---------- Senden ----------
    def own_nonstandard(self):
        if self._own_nonstd is None:
            try:
                _, info = encode(self.get("digi_ft8_code", "ft8code"), "CQ " + self.call())
                self._own_nonstd = is_nonstandard(info)
            except ValueError:
                self._own_nonstd = False
        return self._own_nonstd

    def _dx_nonstandard(self, call):
        try:
            _, info = encode(self.get("digi_ft8_code", "ft8code"), "CQ " + call)
            return is_nonstandard(info)
        except ValueError:
            return True

    def reset_own(self):
        self._own_nonstd = None

    def queue(self, msg, to_call=None, auto=False):
        blk = self.blocked()
        if blk:
            raise ValueError(blk)
        if not self.running:
            raise ValueError("Start monitoring first.")
        if not self.call():
            raise ValueError("Set your call sign first.")
        tones, _ = encode(self.get("digi_ft8_code", "ft8code"), msg)
        wav = self._render(tones)                          # Audio schon jetzt erzeugen, nicht erst im Slot
        parity = None
        if to_call and to_call in self.calls:
            parity = 1 - self.calls[to_call]["parity"]
        if not auto:
            self.auto_state = None                              # eigenes Senden uebernimmt: laufenden Auto-Ablauf beenden
        his = (to_call or "").strip("<>").upper()
        if not his:
            t0 = msg.split()
            his = t0[0].strip("<>").upper() if t0 and t0[0].upper() != "CQ" else ""
        if his and his != self.call() and re.fullmatch(r"[A-Z0-9/]{3,13}", his):
            self.his = his
        old = self.pending
        self.pending = {"msg": msg, "tones": tones, "parity": parity, "wav": wav, "auto": auto}
        if old and old.get("wav"):
            self._cleanup(os.path.dirname(old["wav"]))
        self.log("QUEUE msg=%r to=%s parity=%s" % (msg, to_call, parity))
        return parity

    def _render(self, tones):
        freq = float(self.get("digi_ft8_txfreq", 1500))
        samples = (synth_gfsk(tones, freq) * 20000).astype(np.int16)
        tmp = tempfile.mkdtemp(prefix="ft8tx_")
        wav = os.path.join(tmp, "tx.wav")
        import wave
        w = wave.open(wav, "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(samples.tobytes()); w.close()
        return wav

    def _transmit(self, pend, slot_start):
        freq = float(self.get("digi_ft8_txfreq", 1500))
        wav = pend["wav"]
        tmp = os.path.dirname(wav)
        start_audio = slot_start + 0.5 - float(self.get("digi_ft8_txadv", 0.0))
        lead = 0.3
        self.transmitting = True
        st = self.auto_state
        if pend.get("auto") and st and st["msg"] == pend["msg"]:
            st["sent_slot"] = slot_start
        try:
            self.log("TX msg=%r freq=%d slot=%s" % (pend["msg"], freq, time.strftime("%H:%M:%S", time.gmtime(slot_start))))
            self.ptt(True)
            self.ring.append({"id": self.next_id, "kind": "tx", "text": pend["msg"], "snr": None, "offset": int(freq),
                              "utc": int(slot_start * 1000), "me": False})
            self.next_id += 1
            time.sleep(max(0.0, start_audio - time.time()))
            late_ptt = time.time() - slot_start
            self._aplay = subprocess.Popen(["aplay", "-q", "-D", self.get("digi_ft8_out", "default"), wav],
                                          stderr=subprocess.PIPE, text=True)
            self.log("TX aplay started %.3f s after slot start (PTT on at %.3f s)" % (time.time() - slot_start, late_ptt))
            self._aplay.wait(timeout=20)
        except (OSError, subprocess.TimeoutExpired) as e:
            self.note = "Transmit failed: %s" % e
            self.log("TX failed: %s" % e)
        finally:
            try:
                self.ptt(False)
            finally:
                self.transmitting = False
                self._cleanup(tmp)

    # ---------- Textvorlagen fuer eine gewaehlte Station ----------
    def template(self, call, kind):
        me, grid = self.call(), self.grid()
        c = self.calls.get(call)
        if not me:
            raise ValueError("Set your call sign first.")
        snr = c["snr"] if c else 0
        rep = "%+03d" % max(-30, min(30, snr))
        nonstd = self.own_nonstandard()
        if kind == "cq":
            return "CQ %s %s" % (me, grid[:4]) if (grid and not nonstd) else "CQ " + me
        if not call:
            raise ValueError("Tap a station first.")
        if nonstd and self._dx_nonstandard(call) and kind in ("report", "rreport"):
            # beide Rufzeichen keine Standardrufzeichen: FT8 kennt dann keine Rapporte -> Freitext (max. 13 Zeichen)
            return ("%s %s" % (call, rep) if kind == "report" else "%s R%s" % (call, rep))[:13]
        if nonstd:                                   # eigenes Rufzeichen kein Standardrufzeichen (z. B. CB)
            table = {"call": "<%s> %s" % (call, me), "report": "%s <%s> %s" % (call, me, rep),
                     "rreport": "%s <%s> R%s" % (call, me, rep), "rrr": "<%s> %s RRR" % (call, me),
                     "rr73": "<%s> %s RR73" % (call, me), "73": "<%s> %s 73" % (call, me)}
        else:
            table = {"call": "%s %s %s" % (call, me, grid[:4]), "report": "%s %s %s" % (call, me, rep),
                     "rreport": "%s %s R%s" % (call, me, rep), "rrr": "%s %s RRR" % (call, me),
                     "rr73": "%s %s RR73" % (call, me), "73": "%s %s 73" % (call, me)}
        if kind not in table:
            raise ValueError("Unknown message type.")
        return table[kind].strip()

    # ---------- Abfrage ----------
    def status(self, since=0):
        if self.running and not self.transmitting and (not (self._thread and self._thread.is_alive()) or
                                                       time.time() - self.tick > 4 * SLOT):
            self.log("WATCHDOG engine stalled, restarting loop")
            if self.auto:
                self.set_auto(False)
            self.note = "Engine stalled - restarted."       # Selbstheilung: Zeitgeber haengt oder ist beendet
            self.tick = time.time()
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        calls = sorted(({"call": k, "snr": v["snr"], "utc": v["utc"], "grid": v.get("grid", "")} for k, v in self.calls.items()),
                       key=lambda c: -c["utc"])
        pend = self.pending
        return {"running": self.running, "transmitting": self.transmitting, "call": self.call(), "grid": self.grid(),
                "pending": pend["msg"] if pend else "", "auto": self.auto,
                "auto_dx": (self.auto_state or {}).get("dx", ""), "note": self.note,
                "rx": [i for i in self.ring if i["id"] > since], "calls": calls[:60], "last_id": self.next_id - 1,
                "txfreq": int(self.get("digi_ft8_txfreq", 1500))}
