"""RTTY fuer AE-5900 Remote: Text -> RTTY (AFSK ueber die Soundkarte, USB/SSB-Betrieb) und RTTY -> Text (eigener Decoder).

Baudot (ITA2), 5 Datenbits, 1 Startbit, 1,5 Stopbits. Vorgabe 45,45 Baud, 170 Hz Shift, Mark 2125 Hz / Space 2295 Hz.
Nutzt Engine, Zeitleiste, PTT-Halten, Wachhund und Log von ae_cw.CwEngine.
"""
import math
import re

import numpy as np

import ae_cw

LET = {1: "E", 2: "\n", 3: "A", 4: " ", 5: "S", 6: "I", 7: "U", 8: "\r", 9: "D", 10: "R", 11: "J", 12: "N", 13: "F",
       14: "C", 15: "K", 16: "T", 17: "Z", 18: "L", 19: "W", 20: "H", 21: "Y", 22: "P", 23: "Q", 24: "O", 25: "B",
       26: "G", 28: "M", 29: "X", 30: "V"}
FIG = {1: "3", 2: "\n", 3: "-", 4: " ", 5: "\a", 6: "8", 7: "7", 8: "\r", 9: "$", 10: "4", 11: "'", 12: ",", 13: "!",
       14: ":", 15: "(", 16: "5", 17: '"', 18: ")", 19: "2", 20: "#", 21: "6", 22: "0", 23: "1", 24: "9", 25: "?",
       26: "&", 28: ".", 29: "/", 30: ";"}
FIGS, LTRS = 27, 31
_ENC_LET = {c: k for k, c in LET.items() if c not in ("\n", "\r", " ")}
_ENC_FIG = {c: k for k, c in FIG.items() if c not in ("\n", "\r", " ", "\a")}
ALLOWED = re.compile(r"[^A-Z0-9 \-?:$!&#()',./;\"]")
SR_TX = 12000
SR_RX = 8000


def sanitize(text):
    t = ALLOWED.sub("", (text or "").upper())
    return re.sub(r" +", " ", t).strip()[:300]


def to_codes(text, crlf=True):
    """Text -> Baudot-Codes. Nach jedem Leerzeichen wird die Umschaltung neu gesendet (laeuft mit allen Empfaengern)."""
    codes = [LTRS, LTRS, LTRS]                              # Vorlauf (Diddle)
    shift = LTRS
    need = True
    for ch in text:
        if ch == " ":
            codes.append(4)
            need = True
            continue
        if ch in _ENC_LET:
            want, code = LTRS, _ENC_LET[ch]
        elif ch in _ENC_FIG:
            want, code = FIGS, _ENC_FIG[ch]
        else:
            continue
        if want != shift or need:
            codes.append(want)
            shift = want
            need = False
        codes.append(code)
    if crlf:
        codes += [8, 2, LTRS]
    return codes


def bit_time(codes, baud):
    return len(codes) * 7.5 / baud


def synth(text, mark=2125.0, shift=170.0, baud=45.45, rev=False, sr=SR_TX, crlf=True):
    """Phasenstetiges AFSK. Rueckgabe float32 (-1..1). Mark = Bit 1 (Ruhe), Space = Startbit."""
    f_mark, f_space = (mark, mark + shift) if not rev else (mark + shift, mark)
    codes = to_codes(text, crlf)
    vals, durs = [1], [0.15 * baud]                          # 150 ms Mark vorweg
    for c in codes:
        vals.append(0); durs.append(1.0)
        for b in range(5):
            vals.append((c >> b) & 1); durs.append(1.0)
        vals.append(1); durs.append(1.5)
    vals.append(1); durs.append(0.1 * baud)                  # 100 ms Mark zum Schluss
    bounds = np.round(np.cumsum(durs) / baud * sr).astype(np.int64)
    counts = np.diff(np.concatenate([[0], bounds]))
    freq = np.repeat(np.where(np.array(vals) == 1, f_mark, f_space).astype(np.float64), counts)
    phase = 2 * np.pi * np.cumsum(freq) / sr
    out = np.sin(phase).astype(np.float32)
    nr = int(0.005 * sr)
    if out.size > 2 * nr:
        e = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nr))).astype(np.float32)
        out[:nr] *= e
        out[-nr:] *= e[::-1]
    return out


class RttyDecoder:
    """Zwei Korrelatoren (Mark/Space) ueber je ein Bit, UART-Auswertung mit Flankenerkennung."""

    def __init__(self, sr=SR_RX, mark=2125.0, shift=170.0, baud=45.45, rev=False, usos=False, on_char=None, on_word=None):
        self.sr = sr
        self.baud = float(baud)
        self.W = max(8, int(round(sr / self.baud)))
        self.step = max(1, self.W // 8)
        self.B = self.W / float(self.step)                  # Bloecke pro Bit (~8)
        fm, fs = (mark, mark + shift) if not rev else (mark + shift, mark)
        self.fm, self.fs = float(fm), float(fs)
        self.usos = usos
        self.on_char = on_char or (lambda c: None)
        self.on_word = on_word or (lambda w: None)
        self.n = 0
        self.tail_m = np.zeros(0, dtype=np.complex128)
        self.tail_s = np.zeros(0, dtype=np.complex128)
        self.bi = 0
        self.prev_dn = 1.0
        self.tot_s = 0.0
        self.nf = 1e-9
        self.warm = 0
        self.warm_sum = 0.0
        self.sig = False
        self.frame = None
        self.shift_tab = LET
        self.word = ""
        self.nl = False
        self.last_char_bi = 0
        self.errors = 0
        self.frames = 0
        self.state = False
        self.idle_blocks = int(2.0 * sr / self.step)

    def wpm_est(self):                                       # UI-Feld: bei RTTY die Baudrate
        return self.baud

    def snr_db(self):
        return 10 * math.log10(max(self.tot_s, 1e-18) / max(self.nf, 1e-18))

    def feed(self, samples):
        x = np.asarray(samples, dtype=np.float64)
        L = x.size
        if not L:
            return
        idx = np.arange(self.n, self.n + L, dtype=np.float64)
        pm = x * np.exp(-2j * np.pi * self.fm * idx / self.sr)
        ps = x * np.exp(-2j * np.pi * self.fs * idx / self.sr)
        cm = np.concatenate([self.tail_m, pm])
        cs = np.concatenate([self.tail_s, ps])
        t0 = self.tail_m.size
        csm, css = np.cumsum(cm), np.cumsum(cs)
        W = self.W
        # Blockenden: globaler Index g = self.n + (j - t0); Auswertung, wenn (g + 1) % step == 0 und j >= W
        j0 = max(W, t0)
        js = np.arange(j0, t0 + L)
        if js.size:
            g = self.n + (js - t0)
            js = js[(g + 1) % self.step == 0]
        if js.size:
            wm = csm[js] - csm[js - W]
            ws = css[js] - css[js - W]
            em = (wm.real ** 2 + wm.imag ** 2) / (W * W)
            es = (ws.real ** 2 + ws.imag ** 2) / (W * W)
            for a, b in zip(em, es):
                self._block(float(a), float(b))
        self.tail_m = cm[-W:]
        self.tail_s = cs[-W:]
        self.n += L

    # ---------- pro Block (~2,75 ms) ----------
    def _block(self, em, es):
        self.bi += 1
        tot = em + es
        if self.warm < 100:
            self.warm += 1
            self.warm_sum += tot
            self.nf = max(1e-12, self.warm_sum / self.warm)
            self.tot_s = self.nf
            self.prev_dn = 1.0
            return
        self.tot_s = 0.3 * tot + 0.7 * self.tot_s
        if self.tot_s < self.nf:
            self.nf = self.tot_s
        else:
            self.nf += 1e-5 * (self.tot_s - self.nf)
        self.sig = self.tot_s > 8.0 * self.nf
        self.state = self.sig
        dn = (em - es) / (tot + 1e-18)
        if self.frame is None:
            if self.sig and self.prev_dn >= 0.0 > dn:         # Mark -> Space: Startbit-Flanke
                tc = (self.bi - 1) + self.prev_dn / (self.prev_dn - dn)
                times = [tc + 0.5 * self.B] + [tc + (j + 1.5) * self.B for j in range(5)] + [tc + 6.5 * self.B]
                self.frame = {"t": times, "k": 0, "bits": []}
        else:
            fr = self.frame
            if not self.sig:
                self.frame = None
            elif self.bi >= round(fr["t"][fr["k"]]):
                bit = 1 if dn >= 0 else 0
                k = fr["k"]
                if k == 0:
                    if bit != 0:                             # Startbit nicht bestaetigt
                        self.frame = None
                elif k <= 5:
                    fr["bits"].append(bit)
                else:
                    self.frame = None
                    if bit == 1:
                        code = sum(b << i for i, b in enumerate(fr["bits"]))
                        self.frames += 1
                        self._char(code)
                        self.last_char_bi = self.bi
                    else:
                        self.errors += 1
                if self.frame is not None:
                    fr["k"] += 1
        self.prev_dn = dn
        if self.word and self.bi - self.last_char_bi > self.idle_blocks:
            self._flush_word()

    # ---------- Baudot ----------
    def _char(self, code):
        if code == FIGS:
            self.shift_tab = FIG
            return
        if code == LTRS:
            self.shift_tab = LET
            return
        ch = self.shift_tab.get(code)
        if ch is None or ch == "\a":
            return
        if ch == "\r":
            return
        if ch == "\n":
            self._flush_word()
            self.nl = True
            return
        if ch == " ":
            if self.usos:
                self.shift_tab = LET
            self._flush_word()
            return
        self.word += ch
        self.on_char(ch)

    def _flush_word(self):
        if self.word:
            w, self.word = self.word, ""
            self.on_word(w)

    def flush(self):
        self._flush_word()


class RttyEngine(ae_cw.CwEngine):
    LOGNAME = "rtty.log"
    LABEL = "RTTY"
    IN_KEY = "digi_rtty_in"
    OUT_KEY = "digi_rtty_out"
    RX_SR = SR_RX
    TX_SR = SR_TX

    # ---------- Einstellungen ----------
    def call(self):
        return str(self.get("rtty_call", "") or self.get("cw_call", "") or self.get("ft8_call", "") or "").upper()

    def mark(self):
        try:
            return max(300, min(3000, int(self.get("rtty_mark", 2125))))
        except (TypeError, ValueError):
            return 2125

    def shift(self):
        try:
            return max(50, min(1000, int(self.get("rtty_shift", 170))))
        except (TypeError, ValueError):
            return 170

    def baud(self):
        try:
            return max(20.0, min(100.0, float(self.get("rtty_baud", 45.45))))
        except (TypeError, ValueError):
            return 45.45

    def rev(self):
        return bool(self.get("rtty_rev", False))

    # ---------- Haken ----------
    def _new_decoder(self):
        return RttyDecoder(SR_RX, self.mark(), self.shift(), self.baud(), self.rev(), False, on_char=self._on_char, on_word=self._on_word)

    def apply_settings(self):
        self.dec = self._new_decoder()

    def _on_word(self, w):
        nl = self.dec.nl
        self.dec.nl = False
        n0 = self._last_word_t
        super()._on_word(w)
        if nl and self.ring:
            self.ring[-1]["br"] = True

    def _clean(self, text):
        return sanitize(text)

    def _dur(self, text):
        return bit_time(to_codes(text), self.baud()) + 0.25

    def _pcm(self, text):
        return (synth(text, self.mark(), self.shift(), self.baud(), self.rev()) * 24000).astype(np.int16)

    def _describe(self):
        return "mark=%d shift=%d baud=%.2f%s" % (self.mark(), self.shift(), self.baud(), " REV" if self.rev() else "")

    def _too_long_msg(self):
        return "Text too long (max. %d s of sending in one go)." % ae_cw.MAX_TX_SECONDS

    def _status_extra(self):
        return {"mark": self.mark(), "shift": self.shift(), "baud": self.baud(), "rev": self.rev(),
                "frames": self.dec.frames, "errors": self.dec.errors}

    def find_tone(self):
        """Mark-Ton suchen: lautester Ton; ein zweiter Ton im Abstand der Shift bestaetigt es (Mark = der tiefere)."""
        x = self._recent
        if x.size < SR_RX:
            raise ValueError("Not enough audio yet - wait a second.")
        x = x[-3 * SR_RX:]
        spec = np.abs(np.fft.rfft(x * np.hanning(x.size)))
        fr = np.fft.rfftfreq(x.size, 1.0 / SR_RX)
        band = (fr >= 400) & (fr <= 3000)
        s, f = spec[band], fr[band]
        if not s.size or s.max() < 4 * np.median(s) + 1e-9:
            raise ValueError("No clear tone found.")
        i1 = int(np.argmax(s))
        f1 = f[i1]
        sh = self.shift()
        near = (np.abs(np.abs(f - f1) - sh) <= 25)
        if near.any() and s[near].max() > 0.25 * s[i1]:
            f2 = f[near][int(np.argmax(s[near]))]
            return int(round(min(f1, f2)))
        return int(round(f1))                                # nur ein Ton (Ruhe = Mark)
