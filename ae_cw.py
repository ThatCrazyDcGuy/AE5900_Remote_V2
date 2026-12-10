"""CW fuer AE-5900 Remote: Text -> CW (Ton ueber die Soundkarte, USB/SSB-Betrieb) und CW -> Text (Goertzel-Decoder).

Kein externes Programm noetig ausser arecord/aplay (alsa-utils). Gleiche Struktur wie ae_ft8.py:
Engine mit ring (Zeitleiste), ptt-Callback, blocked-Callback, eigenem Logfile.
"""
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import wave
from collections import deque

import numpy as np

SR_TX = 12000
SR_RX = 8000
MAX_TX_SECONDS = 120.0

MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..",
    "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
    "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..", "/": "-..-.", "=": "-...-",
    "-": "-....-", "(": "-.--.", ")": "-.--.-", "@": ".--.-.", ":": "---...", "+": ".-.-.", "!": "-.-.--",
    "'": ".----.", '"': ".-..-.", "Ä": ".-.-", "Ö": "---.", "Ü": "..--", "ß": "...--..",
}
PROSIGNS = {"AR": ".-.-.", "SK": "...-.-", "BT": "-...-", "KN": "-.--.", "AS": ".-...", "BK": "-...-.-", "CT": "-.-.-"}
REV = {v: k for k, v in MORSE.items() if k not in ("Ä", "Ö", "Ü", "ß")}
REV.update({".-.-": "Ä", "---.": "Ö", "..--": "Ü"})
# Zeichen, die dieselbe Folge haben wie ein Prosign, werden als Prosign gezeigt, wenn sie sonst nicht vorkommen
for _k, _v in PROSIGNS.items():
    REV[_v] = "<%s>" % _k            # AR (.-.-.) ist dasselbe wie "+": als Prosign anzeigen

ALLOWED = re.compile(r"[^A-Z0-9 .,?/=\-()@:+!'\"<>ÄÖÜß]")


def sanitize(text):
    t = (text or "").upper().replace("ä", "Ä").replace("ö", "Ö").replace("ü", "Ü")
    t = ALLOWED.sub("", t)
    return re.sub(r"\s+", " ", t).strip()[:200]


def to_elements(text):
    """Text -> Liste (an?, Einheiten). Punkt 1, Strich 3, Elementluecke 1, Buchstabenluecke 3, Wortluecke 7."""
    out = []
    for wi, word in enumerate(text.split(" ")):
        if not word:
            continue
        if wi and out:
            out.append((False, 7))
        parts = re.split(r"(<[A-Z]{2}>)", word)
        letters = []
        for p in parts:
            if re.fullmatch(r"<[A-Z]{2}>", p or ""):
                if p[1:3] in PROSIGNS:
                    letters.append(PROSIGNS[p[1:3]])
            else:
                for ch in p:
                    if ch in MORSE:
                        letters.append(MORSE[ch])
        for li, code in enumerate(letters):
            if li:
                out.append((False, 3))
            for ei, sym in enumerate(code):
                if ei:
                    out.append((False, 1))
                out.append((True, 1 if sym == "." else 3))
    return out


def duration(text, wpm):
    unit = 1.2 / float(wpm)
    return sum(u for _, u in to_elements(text)) * unit


def synth(text, wpm=18, tone=700.0, sr=SR_TX, ramp=0.005):
    """CW-Audio als float32 (-1..1). 5 ms Cosinus-Flanken gegen Tastklicks."""
    unit = 1.2 / float(wpm)
    parts = []
    nr = max(1, int(ramp * sr))
    edge = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nr))
    phase = 0.0
    for on, u in to_elements(text):
        n = int(round(u * unit * sr))
        if not on:
            parts.append(np.zeros(n, dtype=np.float32))
            phase += 2 * np.pi * tone * n / sr
            continue
        t = (np.arange(n) / sr) * 2 * np.pi * tone + phase
        seg = np.sin(t).astype(np.float32)
        env = np.ones(n, dtype=np.float32)
        k = min(nr, n // 2)
        env[:k] = edge[:k]
        env[n - k:] = edge[::-1][:k]
        parts.append(seg * env)
        phase += 2 * np.pi * tone * n / sr
    if not parts:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(parts)


class CwDecoder:
    """Goertzel/Korrelations-Decoder mit adaptiver Schwelle und Punktlaengen-Nachfuehrung."""

    BLOCK_S = 0.006

    def __init__(self, sr=SR_RX, tone=700.0, wpm=18, on_char=None, on_word=None):
        self.sr = sr
        self.N = int(sr * self.BLOCK_S)
        self.on_char = on_char or (lambda c: None)
        self.on_word = on_word or (lambda w: None)
        self.buf = np.zeros(0, dtype=np.float32)
        self.set_tone(tone)
        self.set_wpm(wpm)
        self.noise = 1e-3
        self.peak = 1e-2
        self.state = False
        self.run = 0
        self.marks = []                                   # Laengen (Bloecke) der Toene im laufenden Buchstaben
        self.hist = deque(maxlen=24)
        self.word = ""
        self.letter_done = True
        self.word_done = True
        self.level = 0.0
        self.off_cnt = 0                                   # Bloecke unter der Aus-Schwelle innerhalb eines Tons (Aussetzer)
        self.warm = 0                                      # Einschwingphase: Rauschpegel messen
        self.warm_sum = 0.0

    def set_tone(self, f):
        self.tone = float(f)
        n = np.arange(self.N)
        self.ref = np.exp(-2j * np.pi * self.tone * n / self.sr).astype(np.complex64)

    def set_wpm(self, wpm):
        self.dit0 = 1.2 / float(wpm) / self.BLOCK_S          # Punktlaenge in Bloecken
        self.dit = self.dit0

    def wpm_est(self):
        return 1.2 / (self.dit * self.BLOCK_S)

    def snr_db(self):
        return 20 * math.log10(max(self.peak, 1e-9) / max(self.noise, 1e-9))

    def feed(self, samples):
        x = np.asarray(samples, dtype=np.float32)
        if x.size == 0:
            return
        self.buf = np.concatenate([self.buf, x]) if self.buf.size else x
        nb = self.buf.size // self.N
        if not nb:
            return
        blocks = self.buf[:nb * self.N].reshape(nb, self.N)
        self.buf = self.buf[nb * self.N:]
        mags = np.abs(blocks @ self.ref) / self.N
        for m in mags:
            self._step(float(m))

    # --- Zustandsmaschine pro Block (6 ms) ---
    def _step(self, m):
        if self.warm < 40:                                 # erste ~0,25 s: nur Rauschpegel messen
            self.warm += 1
            self.warm_sum += m
            self.noise = max(1e-6, self.warm_sum / self.warm)
            self.peak = self.noise * 2.0
            self.level = m
            return
        # Pegelnachfuehrung
        if not self.state:
            self.noise += 0.02 * (m - self.noise)
            self.peak = max(self.noise * 2.0, self.peak - (self.peak - self.noise) * 0.0015, m)
        else:
            self.peak += 0.1 * (m - self.peak) if m > self.peak else 0.0
            self.peak = max(self.peak, m)
        self.level = m
        have = self.peak > 4.5 * self.noise
        thr_on = self.noise + 0.45 * (self.peak - self.noise)
        thr_off = self.noise + 0.30 * (self.peak - self.noise)
        new = self.state
        hold = max(2, min(5, int(round(0.25 * self.dit))))  # Aussetzer kuerzer als ~1/4 Punkt (Fading, Stoerung) gehoeren zum Ton
        if have:
            if not self.state and m > thr_on:
                new = True
            elif self.state and m < thr_off:
                self.off_cnt += 1
                if self.off_cnt >= hold:
                    new = False
            elif self.state:
                self.off_cnt = 0
        else:
            new = False
        if new == self.state:
            self.run += 1
            if not self.state:
                self._gap_tick()
            return
        # Wechsel
        if self.state:                                     # Ton zu Ende: Marke auswerten (ohne die Aus-Bloecke am Ende)
            self._mark(max(1, self.run - (self.off_cnt - 1)))
            self.off_cnt = 0
            self.state = new
            self.run = hold
            return
        else:
            self.letter_done = False
            self.word_done = False
        self.state = new
        self.run = 1

    def _mark(self, L):
        if L < max(2.0, 0.3 * self.dit):                   # Stoerimpuls
            return
        self.marks.append(L)
        self.hist.append(L)
        if len(self.marks) > 8:
            self.marks = []
        self._update_dit()

    def _update_dit(self):
        """Punktlaenge aus den letzten Toenen schaetzen: zwei Gruppen (Punkt/Strich, Verhaeltnis ~1:3) suchen."""
        lens = sorted(self.hist)
        n = len(lens)
        est = None
        if n >= 2:
            best, bi = 0.0, 0
            for i in range(1, n):
                r = lens[i] / lens[i - 1]
                if r > best:
                    best, bi = r, i
            if best >= 1.8:
                lo, hi = lens[:bi], lens[bi:]
                m_lo, m_hi = lo[len(lo) // 2], hi[len(hi) // 2]
                est = 0.5 * (m_lo + m_hi / 3.0) if 2.2 <= m_hi / m_lo <= 4.5 else None
        if est is None:
            med = lens[n // 2]
            if med >= 2.6 * self.dit:                      # nur Striche gehoert
                est = med / 3.0
            elif med <= 1.4 * self.dit:                    # nur Punkte gehoert
                est = med
        if est is not None:
            self.dit = min(40.0, max(3.0, 0.5 * self.dit + 0.5 * est))

    def _gap_tick(self):
        d = self.dit
        if not self.letter_done and self.run >= 2.0 * d:
            self._flush_letter()
        if not self.word_done and self.run >= 5.0 * d:
            self._flush_word()

    def _flush_letter(self):
        self.letter_done = True
        if not self.marks:
            return
        code = "".join("." if L < 2.0 * self.dit else "-" for L in self.marks)
        self.marks = []
        ch = REV.get(code, "*")
        self.word += ch
        self.on_char(ch)

    def _flush_word(self):
        self.word_done = True
        if self.word:
            w, self.word = self.word, ""
            self.on_word(w)

    def flush(self):
        self._flush_letter()
        self._flush_word()


class _Log:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def __call__(self, msg):
        line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
        try:
            with self.lock:
                if os.path.exists(self.path) and os.path.getsize(self.path) > 500_000:
                    os.replace(self.path, self.path + ".1")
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


class CwEngine:
    LOGNAME = "cw.log"
    LABEL = "CW"
    IN_KEY = "digi_cw_in"
    OUT_KEY = "digi_cw_out"
    RX_SR = SR_RX
    TX_SR = SR_TX

    def __init__(self, get, ptt_cb, blocked_cb, logfile=None):
        self.get = get
        self.ptt = ptt_cb
        self.blocked = blocked_cb
        self.log = _Log(logfile or os.path.join(os.path.dirname(os.path.abspath(__file__)), self.LOGNAME))
        self.ring = deque(maxlen=400)
        self.next_id = 1
        self.running = False
        self.transmitting = False
        self.note = ""
        self.txq = deque()
        self.wake = threading.Event()
        self._halt = False
        self._rx_proc = None
        self._aplay = None
        self._threads = []
        self._mute_until = 0.0
        self._last_data = 0.0
        self.rx_alive = False
        self.last_rx_gap = 0.0
        self._last_word_t = 0.0
        self._recent = np.zeros(0, dtype=np.float32)       # fuer Tonsuche (letzte 3 s)
        self.partial = ""
        self.dec = self._new_decoder()

    # ---------- Haken fuer abgeleitete Modi (RTTY) ----------
    def _new_decoder(self):
        return CwDecoder(SR_RX, self.rx_tone(), self.wpm(), on_char=self._on_char, on_word=self._on_word)

    def _clean(self, text):
        return sanitize(text)

    def _dur(self, text):
        return duration(text, self.wpm())

    def _pcm(self, text):
        return (synth(text, self.wpm(), self.tx_tone()) * 24000).astype(np.int16)

    def _describe(self):
        return "wpm=%d txtone=%d rxtone=%d" % (self.wpm(), self.tx_tone(), self.rx_tone())

    def _too_long_msg(self):
        return "Text too long at %d WPM (max. %d s of sending in one go)." % (self.wpm(), MAX_TX_SECONDS)

    def _status_extra(self):
        return {"wpm": self.wpm(), "txtone": self.tx_tone(), "rxtone": self.rx_tone()}

    # ---------- Einstellungen ----------
    def call(self):
        return str(self.get("cw_call", "") or self.get("ft8_call", "") or "").upper()

    def wpm(self):
        try:
            return max(5, min(40, int(self.get("cw_wpm", 18))))
        except (TypeError, ValueError):
            return 18

    def tx_tone(self):
        try:
            return max(300, min(1500, int(self.get("cw_txtone", 700))))
        except (TypeError, ValueError):
            return 700

    def rx_tone(self):
        try:
            return max(300, min(1500, int(self.get("cw_rxtone", 700))))
        except (TypeError, ValueError):
            return 700

    def apply_settings(self):
        self.dec.set_tone(self.rx_tone())
        self.dec.set_wpm(self.wpm())

    # ---------- Start/Stop ----------
    def start(self):
        if self.running:
            return
        self.running = True
        self._halt = False
        self.apply_settings()
        self.log("START call=%s %s in=%s out=%s" % (self.call(), self._describe(), self.get(self.IN_KEY, "default"), self.get(self.OUT_KEY, "default")))
        self._threads = [threading.Thread(target=self._rx_loop, daemon=True),
                         threading.Thread(target=self._tx_loop, daemon=True)]
        for t in self._threads:
            t.start()

    def stop(self):
        self.log("STOP")
        self.running = False
        self.halt()
        p = self._rx_proc
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass
        self.wake.set()

    def halt(self):
        self._halt = True
        self.txq.clear()
        p = self._aplay
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass
        self.wake.set()

    # ---------- Empfang ----------
    def _on_char(self, ch):
        self.partial = self.dec.word + ""

    def _on_word(self, w):
        self.partial = ""
        now = time.time()
        brk = (now - self._last_word_t) > 6.0 if self._last_word_t else True
        self._last_word_t = now
        me = bool(self.call() and self.call() in w.replace("<", "").replace(">", ""))
        self.ring.append({"id": self.next_id, "kind": "rx", "text": w, "me": me, "br": brk, "utc": int(now * 1000)})
        self.next_id += 1
        self.log("RX %s%s" % (w, "  <ME>" if me else ""))

    def _rx_loop(self):
        while self.running:
            try:
                self._rx_loop_inner()
            except Exception as ex:                              # Thread darf nie still sterben
                self.note = "Internal error (receive): %s" % ex
                self.log("ERROR rx loop: %r" % (ex,))
                self.rx_alive = False
                time.sleep(2)

    def _rx_loop_inner(self):
        dev = self.get(self.IN_KEY, "default")
        while self.running:
            try:
                self._rx_proc = subprocess.Popen(["arecord", "-q", "-D", dev, "-f", "S16_LE", "-r", str(self.RX_SR), "-c", "1", "-t", "raw"],
                                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except OSError as e:
                self.note = "Recording failed: %s" % e
                self.log("ARECORD start failed: %s" % e)
                time.sleep(3)
                continue
            self.rx_alive = True
            self._last_data = time.time()
            p = self._rx_proc
            while self.running:
                data = p.stdout.read(self.RX_SR // 10 * 2)             # 100 ms
                if not data:
                    break
                self._last_data = time.time()
                x = np.frombuffer(data[:len(data) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0
                self._recent = np.concatenate([self._recent, x])[-3 * self.RX_SR:]
                if time.time() < self._mute_until or self.transmitting:
                    self.dec.flush()
                    continue
                try:
                    self.dec.feed(x)
                    self.partial = self.dec.word
                except Exception as ex:
                    self.log("DECODER error %r" % (ex,))
            self.rx_alive = False
            if self.running:
                err = ""
                try:
                    err = p.stderr.read().decode("utf-8", "replace").strip()[:200]
                except Exception:
                    pass
                self.note = "Recording stopped: " + (err or "arecord ended")
                self.log("ARECORD ended: %s" % err)
                time.sleep(2)

    def find_tone(self):
        x = self._recent
        if x.size < SR_RX:
            raise ValueError("Not enough audio yet - wait a second.")
        x = x[-2 * SR_RX:]
        w = x * np.hanning(x.size)
        spec = np.abs(np.fft.rfft(w))
        fr = np.fft.rfftfreq(x.size, 1.0 / SR_RX)
        band = (fr >= 300) & (fr <= 1500)
        s, f = spec[band], fr[band]
        if not s.size or s.max() < 4 * np.median(s) + 1e-9:
            raise ValueError("No clear tone found.")
        return int(round(f[int(np.argmax(s))]))

    # ---------- Senden ----------
    def send(self, text):
        blk = self.blocked()
        if blk:
            raise ValueError(blk)
        if not self.running:
            raise ValueError("Start %s first." % self.LABEL)
        text = self._clean(text)
        if not text:
            raise ValueError("Empty text.")
        dur = self._dur(text)
        queued = sum(self._dur(t) for t in self.txq)
        if dur + queued > MAX_TX_SECONDS:
            raise ValueError(self._too_long_msg())
        self._halt = False
        self.txq.append(text)
        now = time.time()
        self.ring.append({"id": self.next_id, "kind": "tx", "text": text, "me": False, "br": True, "utc": int(now * 1000)})
        self.next_id += 1
        self.log("QUEUE %r (%.1f s, %s)" % (text, dur, self._describe()))
        self.wake.set()
        return dur

    def _tx_loop(self):
        while self.running:
            try:
                self._tx_loop_inner()
            except Exception as ex:
                self.note = "Internal error (send): %s" % ex
                self.log("ERROR tx loop: %r" % (ex,))
                try:
                    self._unkey()
                except Exception:
                    pass
                time.sleep(1)

    def _tx_loop_inner(self):
        keyed = False
        while self.running:
            if not self.txq:
                if keyed:                                           # Haltezeit, falls gleich mehr kommt
                    t0 = time.time()
                    while time.time() - t0 < 0.35 and not self.txq and self.running and not self._halt:
                        time.sleep(0.03)
                    if self.txq and self.running and not self._halt:
                        continue
                    self._unkey()
                    keyed = False
                    continue
                self.wake.wait(0.3)
                self.wake.clear()
                continue
            text = self.txq.popleft()
            wav_dir = tempfile.mkdtemp(prefix="cwtx_")
            wav = os.path.join(wav_dir, "tx.wav")
            try:
                pcm = self._pcm(text)
                w = wave.open(wav, "wb")
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(self.TX_SR)
                w.writeframes(pcm.tobytes()); w.close()
                if not keyed:
                    self.transmitting = True
                    self.ptt(True)
                    keyed = True
                    self.log("PTT on")
                    time.sleep(0.3)                                 # Sender anlaufen lassen
                if self._halt:
                    raise RuntimeError("halted")
                self._aplay = subprocess.Popen(["aplay", "-q", "-D", self.get(self.OUT_KEY, "default"), wav], stderr=subprocess.PIPE, text=True)
                self._aplay.wait(timeout=MAX_TX_SECONDS + 10)
            except RuntimeError:
                pass
            except (OSError, subprocess.TimeoutExpired) as e:
                self.note = "Transmit failed: %s" % e
                self.log("TX failed: %s" % e)
            except Exception as e:
                self.note = "Internal error: %s" % e
                self.log("TX error %r" % (e,))
            finally:
                try:
                    for f in os.listdir(wav_dir):
                        os.remove(os.path.join(wav_dir, f))
                    os.rmdir(wav_dir)
                except OSError:
                    pass
            if self._halt:
                self._unkey()
                keyed = False
        if keyed:
            self._unkey()

    def _unkey(self):
        try:
            self.ptt(False)
        finally:
            self.transmitting = False
            self._mute_until = time.time() + 0.4
            self.log("PTT off")

    # ---------- Abfrage ----------
    def _watchdog(self):
        if not self.running:
            return
        names = ("rx", "tx")
        loops = (self._rx_loop, self._tx_loop)
        for i, t in enumerate(self._threads):
            if not t.is_alive():
                self.log("WATCHDOG %s thread was dead, restarting" % names[i])
                self.note = "CW %s restarted." % ("receive" if i == 0 else "send")
                nt = threading.Thread(target=loops[i], daemon=True)
                self._threads[i] = nt
                nt.start()
        p = self._rx_proc
        if self.rx_alive and self._last_data and time.time() - self._last_data > 5.0 and p and p.poll() is None:
            self.log("WATCHDOG no audio for 5 s, restarting arecord")
            self.note = "No audio from the sound card - restarting recording."
            self._last_data = time.time()
            try:
                p.kill()
            except OSError:
                pass

    def status(self, since=0):
        self._watchdog()
        st = {"running": self.running, "transmitting": self.transmitting, "rx_alive": self.rx_alive, "call": self.call(),
              "note": self.note, "rx": [i for i in self.ring if i["id"] > since], "last_id": self.next_id - 1,
              "partial": self.partial, "queued": len(self.txq), "wpm_est": round(self.dec.wpm_est(), 1),
              "snr": round(self.dec.snr_db(), 0), "sig": bool(self.dec.state)}
        st.update(self._status_extra())
        return st
