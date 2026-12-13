"""PSK31 fuer AE-5900 Remote: Text -> BPSK31/BPSK63 (ueber die Soundkarte, USB/SSB-Betrieb) und BPSK -> Text (eigener Decoder).

Varicode nach der PSK31-Spezifikation (G3PLX); die Tabelle wurde aus dem Quellcode von fldigi uebernommen und geprueft.
Bit 0 = Phasenumkehr, Bit 1 = keine Phasenaenderung, Zeichen werden durch zwei Nullen getrennt. Die Huellkurve wird mit
einer Kosinusflanke gefuehrt (durch Null bei jeder Phasenumkehr). Nutzt Engine, Zeitleiste, PTT-Halten, Wachhund und Log
von ae_cw.CwEngine, wie RTTY.
"""
import math
import re

import numpy as np

import ae_cw

SR_TX = 12000
SR_RX = 8000
SPS = 16                                   # Abtastwerte je Symbol nach der Dezimierung (Empfaenger)

VARICODE = [
    "1010101011", "1011011011", "1011101101", "1101110111",
    "1011101011", "1101011111", "1011101111", "1011111101",
    "1011111111", "11101111", "11101", "1101101111",
    "1011011101", "11111", "1101110101", "1110101011",
    "1011110111", "1011110101", "1110101101", "1110101111",
    "1101011011", "1101101011", "1101101101", "1101010111",
    "1101111011", "1101111101", "1110110111", "1101010101",
    "1101011101", "1110111011", "1011111011", "1101111111",
    "1", "111111111", "101011111", "111110101",
    "111011011", "1011010101", "1010111011", "101111111",
    "11111011", "11110111", "101101111", "111011111",
    "1110101", "110101", "1010111", "110101111",
    "10110111", "10111101", "11101101", "11111111",
    "101110111", "101011011", "101101011", "110101101",
    "110101011", "110110111", "11110101", "110111101",
    "111101101", "1010101", "111010111", "1010101111",
    "1010111101", "1111101", "11101011", "10101101",
    "10110101", "1110111", "11011011", "11111101",
    "101010101", "1111111", "111111101", "101111101",
    "11010111", "10111011", "11011101", "10101011",
    "11010101", "111011101", "10101111", "1101111",
    "1101101", "101010111", "110110101", "101011101",
    "101110101", "101111011", "1010101101", "111110111",
    "111101111", "111111011", "1010111111", "101101101",
    "1011011111", "1011", "1011111", "101111",
    "101101", "11", "111101", "1011011",
    "101011", "1101", "111101011", "10111111",
    "11011", "111011", "1111", "111",
    "111111", "110111111", "10101", "10111",
    "101", "110111", "1111011", "1101011",
    "11011111", "1011101", "111010101", "1010110111",
    "110111011", "1010110101", "1011010111", "1110110101",
    "1110111101", "1110111111", "1111010101", "1111010111",
    "1111011011", "1111011101", "1111011111", "1111101011",
    "1111101101", "1111101111", "1111110101", "1111110111",
    "1111111011", "1111111101", "1111111111", "10101010101",
    "10101010111", "10101011011", "10101011101", "10101011111",
    "10101101011", "10101101101", "10101101111", "10101110101",
    "10101110111", "10101111011", "10101111101", "10101111111",
    "10110101011", "10110101101", "10110101111", "10110110101",
    "10110110111", "10110111011", "10110111101", "10110111111",
    "10111010101", "10111010111", "10111011011", "10111011101",
    "10111011111", "10111101011", "10111101101", "10111101111",
    "10111110101", "10111110111", "10111111011", "10111111101",
    "10111111111", "11010101011", "11010101101", "11010101111",
    "11010110101", "11010110111", "11010111011", "11010111101",
    "11010111111", "11011010101", "11011010111", "11011011011",
    "11011011101", "11011011111", "11011101011", "11011101101",
    "11011101111", "11011110101", "11011110111", "11011111011",
    "11011111101", "11011111111", "11101010101", "11101010111",
    "11101011011", "11101011101", "11101011111", "11101101011",
    "11101101101", "11101101111", "11101110101", "11101110111",
    "11101111011", "11101111101", "11101111111", "11110101011",
    "11110101101", "11110101111", "11110110101", "11110110111",
    "11110111011", "11110111101", "11110111111", "11111010101",
    "11111010111", "11111011011", "11111011101", "11111011111",
    "11111101011", "11111101101", "11111101111", "11111110101",
    "11111110111", "11111111011", "11111111101", "11111111111",
    "101010101011", "101010101101", "101010101111", "101010110101",
    "101010110111", "101010111011", "101010111101", "101010111111",
    "101011010101", "101011010111", "101011011011", "101011011101",
    "101011011111", "101011101011", "101011101101", "101011101111",
    "101011110101", "101011110111", "101011111011", "101011111101",
    "101011111111", "101101010101", "101101010111", "101101011011",
]
_DEC = {c: i for i, c in enumerate(VARICODE)}
BAUDS = {"31": 31.25, "63": 62.5}


def sanitize(text):
    """Druckbare ASCII-Zeichen und Zeilenumbruch bleiben (Gross-/Kleinschreibung bleibt erhalten)."""
    t = "".join(c if (32 <= ord(c) < 127) else (" " if c in "\r\n\t" else "") for c in (text or ""))
    return re.sub(r" +", " ", t).strip()[:300]


def text_bits(text, preamble=32, postamble=16):
    """Text -> Bitliste: Vorlauf (Nullen = Dauer-Phasenumkehr), Zeichen mit '00' dahinter, Nachlauf, kurzer Traeger."""
    bits = [0] * preamble
    for ch in text:
        o = ord(ch)
        if o > 255:
            continue
        bits += [int(b) for b in VARICODE[o]] + [0, 0]
    bits += [0] * postamble + [1] * 8
    return bits


def bit_time(text, baud):
    return len(text_bits(text)) / baud


def synth(text, tone=1000.0, baud=31.25, sr=SR_TX, crlf=False, preamble=32):
    """BPSK-Signal als float32 (-1..1). Jedes Symbol dauert sr/baud Abtastwerte; bei Phasenumkehr laeuft die Huellkurve
    in einer Kosinusflanke durch Null."""
    if crlf:
        text += "\r\n"
    bits = text_bits(text, preamble)
    n = int(round(sr / baud))
    sym = [1.0]                                                  # Startphase (Traeger) vor dem ersten Symbol
    for b in bits:
        sym.append(sym[-1] * (1.0 if b else -1.0))
    sym = np.array(sym)
    t = np.arange(n) / float(n)
    w_prev = 0.5 + 0.5 * np.cos(np.pi * t)
    w_new = 1.0 - w_prev
    amp = (sym[:-1, None] * w_prev[None, :] + sym[1:, None] * w_new[None, :]).reshape(-1)
    ph = 2 * np.pi * float(tone) * np.arange(amp.size) / sr
    out = (amp * np.cos(ph)).astype(np.float32)
    nr = int(0.01 * sr)
    if out.size > 2 * nr:
        e = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nr))).astype(np.float32)
        out[:nr] *= e
        out[-nr:] *= e[::-1]
    return out


class PskDecoder:
    """BPSK-Empfaenger: auf Basisband mischen (mit Frequenznachfuehrung), Tiefpass, auf 16 Abtastwerte je Symbol
    dezimieren, Symboltakt aus dem Amplitudeneinbruch bei Phasenumkehr, Bits aus der Phasenaenderung, Varicode."""

    def __init__(self, sr=SR_RX, tone=1000.0, baud=31.25, afc=True, on_char=None, on_word=None):
        self.sr = sr
        self.baud = float(baud)
        self.D = int(round(sr / (self.baud * SPS)))
        if abs(self.D * self.baud * SPS - sr) > 1e-6 * sr:
            raise ValueError("sample rate %d does not fit baud %s" % (sr, baud))
        self.f0 = float(tone)
        self.f = float(tone)
        self.afc = bool(afc)
        self.on_char = on_char or (lambda c: None)
        self.on_word = on_word or (lambda w: None)
        fc = 1.25 * self.baud
        L = 8 * self.D * 3 + 1                                   # Tiefpass: Fenster-Sinc
        k = np.arange(L) - (L - 1) / 2.0
        h = np.sinc(2 * fc / sr * k) * np.hamming(L)
        self.h = (h / h.sum()).astype(np.float64)
        self.L = L
        self.tail = np.zeros(L - 1, dtype=np.complex128)
        self.ph = 0.0
        self.dpos = 0                                            # Phase der Dezimierung im Datenstrom
        self.n = 0                                               # Zaehler dezimierter Abtastwerte
        self.bins = np.zeros(SPS)
        self.dp = 0                                              # Entscheidungsphase 0..15
        self.prev = None
        self.lock = 0.5                                          # Mittel von |cos(Phasenfehler)|: Signal ~1, Rauschen ~0,64
        self.sig = 0.0
        self.nq = 1e-12
        self.state = False
        self.cur = []
        self.word = ""
        self.nl = False
        self.frames = 0
        self.errors = 0
        self.idle = 0
        self.nbits = 0
        self.raw = np.zeros(0)                                   # letzte 2 s Rohsignal fuer die grobe Frequenzsuche
        self.rawn = 0

    def wpm_est(self):                                           # UI-Feld: bei PSK die Baudrate
        return self.baud

    def snr_db(self):
        return 10 * math.log10(max(self.sig, 1e-18) / max(2 * self.nq, 1e-18))

    def set_tone(self, f):
        self.f0 = self.f = float(f)

    def feed(self, samples):
        x = np.asarray(samples, dtype=np.float64)
        B = 128 * (self.D // 8 if self.D >= 8 else 1)            # Teilbloecke von etwa einem Symbol
        for i in range(0, x.size, B):
            self._block(x[i:i + B])

    def _block(self, x):
        n = x.size
        if not n:
            return
        self._acquire(x)
        w = 2 * np.pi * self.f / self.sr
        ph = self.ph + w * np.arange(n)
        z = x * np.exp(-1j * ph)
        self.ph = (self.ph + w * n) % (2 * np.pi)
        buf = np.concatenate([self.tail, z])
        y = np.convolve(buf, self.h, "valid")                    # len = n
        self.tail = buf[-(self.L - 1):]
        ys = y[self.dpos::self.D]
        self.dpos = (self.dpos - n) % self.D
        for v in ys:
            self._sample(v)

    def _acquire(self, x):
        """Grobe Frequenzsuche: solange kein Signal verriegelt ist, jede Sekunde den Schwerpunkt der Energie im Fenster
        +-30 Hz um den eingestellten Ton suchen (der Differenz-Demodulator vertraegt nur wenige Hz Fehler)."""
        self.raw = np.concatenate([self.raw, x])[-2 * self.sr:]
        self.rawn += x.size
        if self.rawn < self.sr:
            return
        self.rawn = 0
        if (self.state and self.lock > 0.95) or self.raw.size < 2 * self.sr:
            return
        a = self.raw * np.hanning(self.raw.size)
        sp = np.abs(np.fft.rfft(a)) ** 2
        fr = np.fft.rfftfreq(a.size, 1.0 / self.sr)
        df = fr[1]
        m = (fr >= self.f0 - 200) & (fr <= self.f0 + 200)
        s, f = sp[m], fr[m]
        k = max(3, int(round(2.0 * self.baud / df)))
        sm = np.convolve(s, np.ones(k) / k, "same")
        i = int(np.argmax(sm))
        if sm[i] < 5.0 * np.median(sm) + 1e-18:
            return
        c0 = f[i]
        w = (f >= c0 - self.baud) & (f <= c0 + self.baud)           # Schwerpunkt (Leerlauf = zwei Linien bei +-Baud/2)
        c = float(np.sum(f[w] * s[w]) / max(np.sum(s[w]), 1e-30))
        if abs(c - self.f0) <= 35.0:
            self.f = c

    def _sample(self, v):
        b = self.n % SPS
        self.n += 1
        a = abs(v)
        self.bins[b] += 0.04 * (a - self.bins[b])
        if b == self.dp:
            self._decide(v)
        if b == 0:                                               # Takt neu bestimmen: Minimum der Amplitude = Symbolmitte
            mid = int(np.argmin(self.bins))
            self.dp = (mid + SPS // 2) % SPS

    def _decide(self, v):
        prev, self.prev = self.prev, v
        if prev is None:
            return
        d = v * np.conj(prev)
        mag = abs(d)
        if mag < 1e-15:
            return
        sgn = 1.0 if d.real >= 0 else -1.0
        bit = 1 if sgn > 0 else 0
        ds = d * sgn
        err = math.atan2(ds.imag, ds.real)                       # Frequenzfehler -> Phasendrehung je Symbol
        c = abs(math.cos(err))
        self.lock += 0.06 * (c - self.lock)
        A = abs(prev)
        self.sig += 0.05 * (abs(v) ** 2 - self.sig)
        if A > 1e-12:
            self.nq += 0.05 * ((ds.imag / A) ** 2 - self.nq)
        if self.state:
            if self.lock < 0.74:
                self.state = False
                self.cur = []
                self._flush_word()
        elif self.lock > 0.88 and self.snr_db() > 3.0:
            self.state = True
            self.cur = []
        if self.afc and self.lock > 0.8:
            df = err / (2 * math.pi) * self.baud                 # Hz
            self.f += 0.08 * df
            self.f = max(self.f0 - 40.0, min(self.f0 + 40.0, self.f))
        if self.state:
            self._bit(bit)

    def _bit(self, bit):
        self.nbits += 1
        cur = self.cur
        cur.append(bit)
        while cur and cur[0] == 0:
            cur.pop(0)
        if len(cur) >= 3 and cur[-1] == 0 and cur[-2] == 0:
            code = "".join(str(b) for b in cur[:-2])
            self.cur = []
            ch = _DEC.get(code)
            if ch is None:
                if len(code) > 1:
                    self.errors += 1
                return
            self.frames += 1
            self._char(ch)
        elif len(cur) > 14:
            self.cur = []
            self.errors += 1

    def _char(self, o):
        if o in (10, 13):
            self.nl = True
            self._flush_word()
            return
        if o == 32:
            self._flush_word()
            return
        if 32 < o < 127:
            self.word += chr(o)
            self.on_char(chr(o))
            if len(self.word) > 40:
                self._flush_word()

    def _flush_word(self):
        if self.word:
            w, self.word = self.word, ""
            self.on_word(w)

    def flush(self):
        self._flush_word()
        self.cur = []


class PskEngine(ae_cw.CwEngine):
    LOGNAME = "psk.log"
    LABEL = "PSK31"
    IN_KEY = "digi_psk_in"
    OUT_KEY = "digi_psk_out"
    RX_SR = SR_RX
    TX_SR = SR_TX

    # ---------- Einstellungen ----------
    def call(self):
        return str(self.get("psk_call", "") or self.get("rtty_call", "") or self.get("cw_call", "") or self.get("ft8_call", "") or "").upper()

    def tone(self):
        try:
            return max(300, min(2800, int(self.get("psk_tone", 1000))))
        except (TypeError, ValueError):
            return 1000

    def rx_tone(self):
        return self.tone()

    def tx_tone(self):
        return self.tone()

    def mode(self):
        return "63" if str(self.get("psk_baud", "31")) in ("63", "62.5") else "31"

    def baud(self):
        return BAUDS[self.mode()]

    def afc(self):
        return str(self.get("psk_afc", "1")) not in ("0", "False", "false")

    # ---------- Haken ----------
    def _new_decoder(self):
        return PskDecoder(SR_RX, self.tone(), self.baud(), self.afc(), on_char=self._on_char, on_word=self._on_word)

    def apply_settings(self):
        self.dec = self._new_decoder()

    def _on_word(self, w):
        nl = self.dec.nl
        self.dec.nl = False
        super()._on_word(w)
        if nl and self.ring:
            self.ring[-1]["br"] = True

    def _clean(self, text):
        return sanitize(text)

    def _dur(self, text):
        return bit_time(text, self.baud()) + 0.25

    def _pcm(self, text):
        return (synth(text, self.tone(), self.baud()) * 20000).astype(np.int16)

    def _describe(self):
        return "tone=%d baud=%.2f afc=%s" % (self.tone(), self.baud(), "on" if self.afc() else "off")

    def _too_long_msg(self):
        return "Text too long (max. %d s of sending in one go)." % ae_cw.MAX_TX_SECONDS

    def _status_extra(self):
        return {"tone": self.tone(), "baud": self.baud(), "mode": self.mode(), "afc": self.afc(),
                "freq": int(round(self.dec.f)), "frames": self.dec.frames, "errors": self.dec.errors}

    def find_tone(self):
        """Traeger suchen: breitester starker Bereich im Spektrum der letzten 3 s (BPSK31 ist rund 60 Hz breit)."""
        x = self._recent
        if x.size < SR_RX:
            raise ValueError("Not enough audio yet - wait a second.")
        x = x[-3 * SR_RX:]
        spec = np.abs(np.fft.rfft(x * np.hanning(x.size))) ** 2
        fr = np.fft.rfftfreq(x.size, 1.0 / SR_RX)
        k = max(3, int(round(40.0 / (fr[1] - fr[0]))))
        sm = np.convolve(spec, np.ones(k) / k, "same")
        band = (fr >= 400) & (fr <= 2800)
        s, f = sm[band], fr[band]
        if not s.size or s.max() < 6 * np.median(s) + 1e-12:
            raise ValueError("No clear signal found.")
        return int(round(f[int(np.argmax(s))]))
