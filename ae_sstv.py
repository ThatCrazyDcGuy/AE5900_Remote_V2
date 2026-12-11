"""SSTV (Slow Scan TV) fuer die AE5900 Remote: Encoder, Decoder, Bildaufbereitung und Engine.

Eigene Umsetzung nach den oeffentlich dokumentierten Modi (Martin M1/M2, Scottie S1/S2, Robot 36, PD90/PD120),
nur numpy und PIL. Aufnahme/Wiedergabe ueber arecord/aplay (alsa-utils), PTT ueber den Rueckruf der App.

Ablauf Senden: Bild wird auf den Server hochgeladen, angepasst (Groesse, Farben), mit Vorschau geprueft, gesendet
und danach sofort geloescht. Empfang: VIS-Erkennung, Zeile fuer Zeile Dekodierung, fertige Bilder werden als PNG gespeichert.
"""
import io
import math
import os
import re
import subprocess
import threading
import time
import uuid
import wave
from collections import deque

import numpy as np
from PIL import Image, ImageEnhance, ImageOps

FS_TX = 48000
FS_RX = 24000
F_BLACK, F_WHITE, F_SYNC = 1500.0, 2300.0, 1200.0
MAX_UPLOAD = 12 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_RX_IMAGES = 300

# kind: martin / scottie / r36 / pd
MODES = {
    "M1":    {"name": "Martin M1",  "vis": 44, "w": 320, "h": 256, "kind": "martin",  "scan": 146.432},
    "M2":    {"name": "Martin M2",  "vis": 40, "w": 320, "h": 256, "kind": "martin",  "scan": 73.216},
    "S1":    {"name": "Scottie S1", "vis": 60, "w": 320, "h": 256, "kind": "scottie", "scan": 138.24},
    "S2":    {"name": "Scottie S2", "vis": 56, "w": 320, "h": 256, "kind": "scottie", "scan": 88.064},
    "R36":   {"name": "Robot 36",   "vis": 8,  "w": 320, "h": 240, "kind": "r36"},
    "PD90":  {"name": "PD90",       "vis": 99, "w": 320, "h": 256, "kind": "pd",      "scan": 170.24},
    "PD120": {"name": "PD120",      "vis": 95, "w": 640, "h": 496, "kind": "pd",      "scan": 121.6},
}
VIS_TO_KEY = {m["vis"]: k for k, m in MODES.items()}
MODE_ORDER = ["M1", "M2", "S1", "S2", "R36", "PD90", "PD120"]


# ---------------------------------------------------------------------------------------------
# Zeitplan der Modi (fuer Encoder UND Decoder gemeinsam)
# ---------------------------------------------------------------------------------------------
class _Layout:
    """Eine Einheit (Zeile bzw. Zeilenpaar): Liste von Segmenten (art, start_ms, dauer_ms, daten)."""

    def __init__(self, key):
        m = MODES[key]
        self.key, self.kind = key, m["kind"]
        self.w, self.h = m["w"], m["h"]
        self.segs = []
        self.t = 0.0
        self.sync_off = 0.0
        self.sync_dur = 0.0
        self.pre_ms = 0.0                        # Start-Sync vor der ersten Einheit (Scottie)
        k = self.kind
        if k == "martin":
            g = m["scan"]
            self.sync_dur = 4.862
            self.tone(4.862, F_SYNC); self.tone(0.572, F_BLACK)
            self.scan("G", g, self.w); self.tone(0.572, F_BLACK)
            self.scan("B", g, self.w); self.tone(0.572, F_BLACK)
            self.scan("R", g, self.w); self.tone(0.572, F_BLACK)
            self.units = self.h
        elif k == "scottie":
            g = m["scan"]
            self.sync_dur = 9.0
            self.pre_ms = 9.0
            self.tone(1.5, F_BLACK); self.scan("G", g, self.w)
            self.tone(1.5, F_BLACK); self.scan("B", g, self.w)
            self.sync_off = self.t
            self.tone(9.0, F_SYNC); self.tone(1.5, F_BLACK)
            self.scan("R", g, self.w)
            self.units = self.h
        elif k == "r36":
            self.sync_dur = 9.0
            self.tone(9.0, F_SYNC); self.tone(3.0, F_BLACK); self.scan("Y0", 88.0, self.w)
            self.tone(4.5, F_BLACK); self.tone(1.5, 1900.0); self.scan("RY", 44.0, self.w // 2)
            self.tone(9.0, F_SYNC); self.tone(3.0, F_BLACK); self.scan("Y1", 88.0, self.w)
            self.tone(4.5, F_WHITE); self.tone(1.5, 1900.0); self.scan("BY", 44.0, self.w // 2)
            self.units = self.h // 2
        else:                                    # pd
            s = m["scan"]
            self.sync_dur = 20.0
            self.tone(20.0, F_SYNC); self.tone(2.08, F_BLACK)
            self.scan("Y0", s, self.w); self.scan("RY", s, self.w); self.scan("BY", s, self.w); self.scan("Y1", s, self.w)
            self.units = self.h // 2
        self.unit_ms = self.t

    def tone(self, d, f):
        self.segs.append(("tone", self.t, d, f))
        self.t += d

    def scan(self, ch, d, npx):
        self.segs.append(("scan", self.t, d, (ch, npx)))
        self.t += d

    def total_ms(self):
        return 300 + 10 + 300 + 30 * 10 + self.pre_ms + self.units * self.unit_ms


_LAYOUTS = {}


def layout(key):
    if key not in _LAYOUTS:
        _LAYOUTS[key] = _Layout(key)
    return _LAYOUTS[key]


def duration_s(key):
    return layout(key).total_ms() / 1000.0


# ---------------------------------------------------------------------------------------------
# Farben
# ---------------------------------------------------------------------------------------------
def rgb_to_ycc(a):
    a = a.astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    y = 16.0 + (65.738 * r + 129.057 * g + 25.064 * b) / 256.0
    cr = 128.0 + (112.439 * r - 94.154 * g - 18.285 * b) / 256.0
    cb = 128.0 + (-37.945 * r - 74.494 * g + 112.439 * b) / 256.0
    return y, cr, cb


def ycc_to_rgb(y, cr, cb):
    y = y - 16.0
    cr = cr - 128.0
    cb = cb - 128.0
    r = (298.082 * y + 408.583 * cr) / 256.0
    g = (298.082 * y - 100.291 * cb - 208.120 * cr) / 256.0
    b = (516.412 * cb + 298.082 * y) / 256.0
    return np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------------------------
# Kanalwerte (0..255) <-> Bild
# ---------------------------------------------------------------------------------------------
class _Source:
    """Zerlegt ein RGB-Bild (h, w, 3) in die Kanalwerte jeder Einheit, genau wie sie gesendet werden."""

    def __init__(self, arr, key):
        self.lay = layout(key)
        self.arr = arr
        if self.lay.kind in ("r36", "pd"):
            self.y, self.cr, self.cb = rgb_to_ycc(arr)

    def unit(self, u):
        k = self.lay.kind
        a = self.arr
        if k in ("martin", "scottie"):
            return {"G": a[u, :, 1], "B": a[u, :, 2], "R": a[u, :, 0]}
        if k == "r36":
            ry = self.cr[2 * u].reshape(-1, 2).mean(axis=1)            # waagerecht halbiert
            by = self.cb[2 * u + 1].reshape(-1, 2).mean(axis=1)
            return {"Y0": self.y[2 * u], "RY": ry, "Y1": self.y[2 * u + 1], "BY": by}
        ry = 0.5 * (self.cr[2 * u] + self.cr[2 * u + 1])               # PD: ueber zwei Zeilen gemittelt
        by = 0.5 * (self.cb[2 * u] + self.cb[2 * u + 1])
        return {"Y0": self.y[2 * u], "RY": ry, "BY": by, "Y1": self.y[2 * u + 1]}


class Assembler:
    """Setzt dekodierte Kanalwerte zu einem Bild zusammen (auch fuer die Vorschau 'so wird gesendet')."""

    def __init__(self, key):
        self.lay = layout(key)
        self.w, self.h = self.lay.w, self.lay.h
        self.rgb = np.full((self.h, self.w, 3), 24, dtype=np.uint8)
        self.lines = 0

    def put(self, u, ch):
        k = self.lay.kind

        def v(x):
            return np.clip(np.asarray(x, dtype=np.float32), 0, 255)
        if k in ("martin", "scottie"):
            self.rgb[u, :, 0], self.rgb[u, :, 1], self.rgb[u, :, 2] = v(ch["R"]), v(ch["G"]), v(ch["B"])
            self.lines = u + 1
            return
        ry, by = v(ch["RY"]), v(ch["BY"])
        if k == "r36":
            ry, by = np.repeat(ry, 2), np.repeat(by, 2)
        self.rgb[2 * u] = ycc_to_rgb(v(ch["Y0"]), ry, by)
        self.rgb[2 * u + 1] = ycc_to_rgb(v(ch["Y1"]), ry, by)
        self.lines = 2 * u + 2


def sent_preview(arr, key):
    """Das Bild so, wie es nach Farb-/Aufloesungsreduktion des Modus beim Empfaenger ankommt (ohne Funkstrecke)."""
    src = _Source(arr, key)
    asm = Assembler(key)
    for u in range(src.lay.units):
        asm.put(u, {n: np.round(x) for n, x in src.unit(u).items()})
    return asm.rgb


# ---------------------------------------------------------------------------------------------
# Bildaufbereitung (Upload -> Modusgroesse)
# ---------------------------------------------------------------------------------------------
def load_upload(data):
    """Bytes -> PIL RGB (verkleinert, ohne Metadaten). Wirft ValueError mit Klartext."""
    if len(data) > MAX_UPLOAD:
        raise ValueError("File too large (max. %d MB)." % (MAX_UPLOAD // 1048576))
    try:
        img = Image.open(io.BytesIO(data))
        if img.size[0] * img.size[1] > MAX_PIXELS:
            raise ValueError("Image has too many pixels.")
        img = ImageOps.exif_transpose(img)
        img.draft("RGB", (1600, 1600))
        img = img.convert("RGB")
    except ValueError:
        raise
    except Exception:
        raise ValueError("This file is not a readable image (JPEG, PNG, GIF, WebP, BMP).")
    img.thumbnail((1280, 1280), Image.LANCZOS)
    return img


def prepare(img, key, fit="crop", bright=1.0, contrast=1.0, sat=1.0, gray=False):
    m = MODES[key]
    size = (m["w"], m["h"])
    if fit == "fit":
        out = ImageOps.pad(img, size, method=Image.LANCZOS, color=(0, 0, 0), centering=(0.5, 0.5))
    elif fit == "stretch":
        out = img.resize(size, Image.LANCZOS)
    else:
        out = ImageOps.fit(img, size, method=Image.LANCZOS, centering=(0.5, 0.5))
    out = out.convert("RGB")
    if abs(bright - 1.0) > 1e-3:
        out = ImageEnhance.Brightness(out).enhance(bright)
    if abs(contrast - 1.0) > 1e-3:
        out = ImageEnhance.Contrast(out).enhance(contrast)
    if gray:
        out = out.convert("L").convert("RGB")
    elif abs(sat - 1.0) > 1e-3:
        out = ImageEnhance.Color(out).enhance(sat)
    return out


def png_bytes(arr_or_img):
    img = arr_or_img if isinstance(arr_or_img, Image.Image) else Image.fromarray(np.asarray(arr_or_img, dtype=np.uint8))
    bio = io.BytesIO()
    img.save(bio, "PNG")
    return bio.getvalue()


# ---------------------------------------------------------------------------------------------
# Encoder
# ---------------------------------------------------------------------------------------------
def _vis_segments(code):
    segs = [(300.0, 1900.0), (10.0, F_SYNC), (300.0, 1900.0), (30.0, F_SYNC)]
    bits = [(code >> i) & 1 for i in range(7)]
    bits.append(sum(bits) & 1)                                   # gerade Paritaet
    for b in bits:
        segs.append((30.0, 1100.0 if b else 1300.0))
    segs.append((30.0, F_SYNC))
    return segs


def _value_to_freq(v):
    return F_BLACK + (F_WHITE - F_BLACK) * np.clip(np.asarray(v, dtype=np.float64), 0, 255) / 255.0


def encode(img, key, fs=FS_TX, level=0.8, progress=None, should_stop=None):
    """PIL-Bild (bereits in Modusgroesse) -> int16-Audio. progress(0..1) wird gelegentlich gerufen."""
    lay = layout(key)
    arr = np.asarray(img.convert("RGB"), dtype=np.uint8)
    if arr.shape[0] != lay.h or arr.shape[1] != lay.w:
        raise ValueError("Image size does not match the mode.")
    src = _Source(arr, key)
    segs = _vis_segments(MODES[key]["vis"])
    if lay.pre_ms:
        segs.append((lay.pre_ms, F_SYNC))
    # Zeitgrenzen als kumulierte Millisekunden -> Sample-Grenzen runden (kein Auseinanderlaufen)
    out = []
    phase = 0.0
    cum = 0.0
    done_samples = 0
    k2pi = 2.0 * math.pi / fs
    amp = 32767.0 * float(level)

    def emit(dur_ms, freqs):
        nonlocal phase, cum, done_samples
        end_ms = cum + dur_ms
        n = int(round(end_ms * fs / 1000.0)) - done_samples
        cum = end_ms
        if n <= 0:
            return
        if np.ndim(freqs) == 0:
            f = np.full(n, float(freqs))
        else:
            idx = (np.arange(n) * len(freqs)) // n
            f = np.asarray(freqs, dtype=np.float64)[idx]
        ph = phase + np.cumsum(f * k2pi)
        phase = float(ph[-1] % (2 * math.pi))
        out.append((np.sin(ph) * amp).astype(np.int16))
        done_samples += n

    for d, f in segs:
        emit(d, f)
    for u in range(lay.units):
        if should_stop and should_stop():
            raise InterruptedError()
        ch = src.unit(u)
        for kind, _start, d, data in lay.segs:
            if kind == "tone":
                emit(d, data)
            else:
                emit(d, _value_to_freq(ch[data[0]]))
        if progress and u % 8 == 0:
            progress((u + 1) / lay.units)
    return np.concatenate(out)


def write_wav(path, pcm, fs=FS_TX):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(fs)
        w.writeframes(np.asarray(pcm, dtype=np.int16).tobytes())


# ---------------------------------------------------------------------------------------------
# Decoder
# ---------------------------------------------------------------------------------------------
class FmDemod:
    """Streaming-FM-Demodulator: auf 1900 Hz mischen, tiefpassfiltern, Phasenaenderung -> Frequenz."""
    CENTER = 1900.0

    def __init__(self, fs, bw=1100.0):
        self.fs = fs
        nt = (int(fs / 100) | 1)
        n = np.arange(nt) - (nt - 1) / 2.0
        h = np.sinc(2.0 * bw / fs * n) * np.hamming(nt) * (2.0 * bw / fs)
        self.h = (h / h.sum()).astype(np.float32)
        self.nt = nt
        self.n0 = 0
        self.tail = np.zeros(nt - 1, dtype=np.complex64)
        self.prev = np.complex64(1.0)

    def process(self, x):
        x = np.asarray(x, dtype=np.float32)
        n = np.arange(self.n0, self.n0 + x.size, dtype=np.float64)
        self.n0 += x.size
        mixed = (x * np.exp(-2j * np.pi * self.CENTER / self.fs * n)).astype(np.complex64)
        zin = np.concatenate([self.tail, mixed])
        z = np.convolve(zin, self.h, mode="valid")
        self.tail = zin[-(self.nt - 1):]
        d = z * np.conj(np.concatenate([[self.prev], z[:-1]]))
        self.prev = z[-1]
        f = self.CENTER + np.angle(d) * (self.fs / (2.0 * math.pi))
        return f.astype(np.float32)


class _Trace:
    """Wachsender Frequenzverlauf mit Summenfeld (Mittelwerte ueber beliebige Fenster in O(1))."""

    def __init__(self, cap=1 << 19):
        self.f = np.zeros(cap, dtype=np.float32)
        self.cs = np.zeros(cap + 1, dtype=np.float64)
        self.n = 0

    def append(self, x):
        m = x.size
        if self.n + m > self.f.size:
            cap = max(self.f.size * 2, self.n + m + 1)
            f2 = np.zeros(cap, dtype=np.float32); f2[:self.n] = self.f[:self.n]
            c2 = np.zeros(cap + 1, dtype=np.float64); c2[:self.n + 1] = self.cs[:self.n + 1]
            self.f, self.cs = f2, c2
        self.f[self.n:self.n + m] = x
        self.cs[self.n + 1:self.n + m + 1] = self.cs[self.n] + np.cumsum(x, dtype=np.float64)
        self.n += m

    def trim(self, keep):
        if self.n > keep:
            s = self.n - keep
            self.f[:keep] = self.f[s:self.n].copy()
            base = self.cs[s]
            self.cs[:keep + 1] = self.cs[s:self.n + 1] - base
            self.n = keep

    def reset(self):
        self.n = 0
        self.cs[0] = 0.0

    def mean(self, a, b):
        a = int(a); b = int(b)
        a = max(0, a); b = min(self.n, max(b, a + 1))
        if b <= a:
            return 0.0
        return (self.cs[b] - self.cs[a]) / (b - a)


def find_vis(f, fs):
    """Sucht den VIS-Kopf im Frequenzverlauf. Rueckgabe (code, ende_index, versatz_hz), 'wait' oder None."""
    B = int(fs // 1000)
    nb = len(f) // B
    if nb < 120:
        return None
    fb = np.median(np.asarray(f[:nb * B], dtype=np.float64).reshape(nb, B), axis=1)
    isl = np.abs(fb - 1900.0) < 140.0
    runs, i = [], 0
    while i < nb:
        if isl[i]:
            j = i
            while j < nb and isl[j]:
                j += 1
            if j - i >= 100:
                runs.append((i, j))
            i = j
        else:
            i += 1
    wait = False
    for a in range(len(runs) - 1):
        (s1, e1), (s2, e2) = runs[a], runs[a + 1]
        gap = s2 - e1
        if not (3 <= gap <= 40):
            continue
        off = float(np.median(fb[s1 + 10:e1 - 5])) - 1900.0
        if abs(np.mean(fb[e1 + 1:s2 - 1]) - (F_SYNC + off)) > 130.0:
            continue
        t0 = e2                                       # Beginn des Startbits
        if t0 + 310 > nb:
            wait = True
            continue
        def sym(k):
            c = t0 + 30 * k + 15
            return float(np.mean(fb[c - 9:c + 9])) - off
        if abs(sym(0) - F_SYNC) > 110.0:
            continue
        bits = [1 if sym(1 + k) < F_SYNC else 0 for k in range(8)]
        if sum(bits) % 2:
            continue
        code = sum(b << i for i, b in enumerate(bits[:7]))
        if code not in VIS_TO_KEY:
            continue
        return code, (t0 + 300) * B, off
    return "wait" if wait else None


class SstvDecoder:
    """Streaming-Decoder. feed(audio float32 bei FS_RX). Rueckrufe: on_start(key), on_progress(done, total), on_image(rgb, key, complete)."""

    def __init__(self, fs=FS_RX, on_start=None, on_progress=None, on_image=None):
        self.fs = fs
        self.demod = FmDemod(fs)
        self.tr = _Trace()
        self.on_start = on_start or (lambda k: None)
        self.on_progress = on_progress or (lambda d, t: None)
        self.on_image = on_image or (lambda rgb, key, complete: None)
        self.state = "search"
        self.key = None
        self.asm = None
        self._since_search = 0
        self.reset()

    def reset(self):
        self.state = "search"
        self.key = None
        self.asm = None
        self.tr.reset()
        self._since_search = 0
        self.demod.tail[:] = 0

    @property
    def mode_name(self):
        return MODES[self.key]["name"] if self.key else ""

    @property
    def progress(self):
        if not self.key:
            return (0, 0)
        return (self.u, self.lay.units)

    def abort(self):
        if self.state == "image" and self.asm is not None and self.asm.lines >= 8:
            self.on_image(self.asm.rgb.copy(), self.key, False)
        self.reset()

    def feed(self, samples):
        x = np.asarray(samples, dtype=np.float32)
        if not x.size:
            return
        self.tr.append(self.demod.process(x))
        if self.state == "search":
            self._search()
        if self.state == "image":
            self._image()

    # --- Suche nach dem VIS-Kopf ---
    def _search(self):
        self._since_search += 1
        res = find_vis(self.tr.f[:self.tr.n], self.fs)
        if res is None:
            self.tr.trim(int(self.fs * 2.5))
            return
        if res == "wait":
            return
        code, end, off = res
        self.key = VIS_TO_KEY[code]
        self.lay = layout(self.key)
        self.off = off
        self.asm = Assembler(self.key)
        self.u = 0
        self.misses = 0
        self.rate = 0.0
        spms = self.fs / 1000.0
        self.unit_len = self.lay.unit_ms * spms
        self.pred = end + (self.lay.pre_ms + self.lay.sync_off) * spms       # erwarteter Syncbeginn der Einheit 0
        self.state = "image"
        self.on_start(self.key)
        self.on_progress(0, self.lay.units)

    # --- Zeilen dekodieren ---
    def _find_sync(self, pred):
        spms = self.fs / 1000.0
        L = max(4, int(self.lay.sync_dur * spms))
        W = int(18 * spms)
        a = max(0, int(pred) - W)
        b = min(self.tr.n - L, int(pred) + W)
        if b <= a:
            return None
        seg = self.tr.f[a:b + L]
        ind = (np.abs(seg - (F_SYNC + self.off)) < 130.0).astype(np.float64)
        cs = np.concatenate([[0.0], np.cumsum(ind)])
        s = cs[L:L + (b - a) + 1] - cs[:(b - a) + 1]
        score = s - 1e-4 * np.abs(np.arange(b - a + 1) + a - pred)
        j = int(np.argmax(score))
        if s[j] / L < 0.55:
            return None
        return a + j

    def _image(self):
        lay, spms = self.lay, self.fs / 1000.0
        while self.u < lay.units:
            start_est = self.pred - lay.sync_off * spms
            if self.tr.n < start_est + (lay.unit_ms + 22.0) * spms:
                return                                                   # noch nicht genug Daten
            p = self._find_sync(self.pred)
            if p is None:
                self.misses += 1
                anchor = self.pred
            else:
                self.misses = 0
                anchor = float(p)
                if self.u > 0 and self._last_p is not None:
                    r = (anchor - self._last_p) / (self.unit_len * (1 + self.rate)) - 1.0
                    if abs(r) < 0.01:
                        self.rate += 0.3 * r
                self._last_p = anchor
            if p is None and not hasattr(self, "_last_p"):
                self._last_p = None
            ch = {}
            for kind, s0, d, data in lay.segs:
                if kind != "scan":
                    continue
                name, npx = data
                t0 = anchor + (s0 - lay.sync_off) * spms
                T = d * spms
                edges = t0 + np.arange(npx + 1) * (T / npx)
                lo = np.rint(edges[:-1] + 0.1 * T / npx).astype(np.int64)
                hi = np.maximum(np.rint(edges[1:] - 0.1 * T / npx).astype(np.int64), lo + 1)
                lo = np.clip(lo, 0, self.tr.n - 1)
                hi = np.clip(hi, 1, self.tr.n)
                fm = (self.tr.cs[hi] - self.tr.cs[lo]) / np.maximum(hi - lo, 1)
                ch[name] = (fm - self.off - F_BLACK) / (F_WHITE - F_BLACK) * 255.0
            self.asm.put(self.u, ch)
            self.u += 1
            self.pred = anchor + self.unit_len * (1 + self.rate)
            self.on_progress(self.u, lay.units)
            if self.misses >= 10:
                self.abort()
                return
        self.on_image(self.asm.rgb.copy(), self.key, True)
        self.reset()

    _last_p = None


# ---------------------------------------------------------------------------------------------
# Log (wie bei den anderen Digimodes)
# ---------------------------------------------------------------------------------------------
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


_NAME_RE = re.compile(r"^[0-9]{8}-[0-9]{6}_[A-Za-z0-9]+(_part)?\.png$")
_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")


class SstvEngine:
    """Empfang (arecord -> Decoder -> PNG-Dateien) und Senden (Upload -> Aufbereitung -> aplay + PTT -> Loeschen)."""

    def __init__(self, get, ptt_cb, blocked_cb, basedir=None, logfile=None):
        self.get = get
        self.ptt = ptt_cb
        self.blocked = blocked_cb
        base = basedir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "sstv")
        self.rx_dir = os.path.join(base, "rx")
        self.tx_dir = os.path.join(base, "tx")
        for d in (self.rx_dir, self.tx_dir):
            os.makedirs(d, exist_ok=True)
        self.log = _Log(logfile or os.path.join(os.path.dirname(os.path.abspath(__file__)), "sstv.log"))
        self._wipe_tx()
        self.running = False
        self.rx_alive = False
        self.note = ""
        self.transmitting = False
        self.tx_phase = ""
        self.tx_end = 0.0
        self.tx_mode = ""
        self.tx_progress = 0.0
        self.upload_token = None
        self.upload_size = (0, 0)
        self._rx_proc = None
        self._aplay = None
        self._halt = False
        self._thread = None
        self._tx_thread = None
        self._lock = threading.Lock()
        self.live = None
        self.live_mode = ""
        self.rx_line = (0, 0)
        self.rx_active = False
        self.dec = SstvDecoder(FS_RX, self._on_start, self._on_progress, self._on_image)

    # ---------- Dateien ----------
    def _wipe_tx(self):
        try:
            for fn in os.listdir(self.tx_dir):
                try:
                    os.remove(os.path.join(self.tx_dir, fn))
                except OSError:
                    pass
        except OSError:
            pass

    def list_images(self):
        out = []
        try:
            names = sorted(os.listdir(self.rx_dir), reverse=True)
        except OSError:
            return out
        for fn in names:
            if not _NAME_RE.match(fn):
                continue
            part = fn.endswith("_part.png")
            stem = fn[:-9] if part else fn[:-4]
            ts, _, mk = stem.partition("_")
            try:
                utc = int(time.mktime(time.strptime(ts, "%Y%m%d-%H%M%S")) * 1000)
            except ValueError:
                utc = 0
            out.append({"name": fn, "mode": MODES[mk]["name"] if mk in MODES else mk, "utc": utc, "partial": part})
        return out

    def image_path(self, name):
        if not _NAME_RE.match(name or ""):
            return None
        p = os.path.join(self.rx_dir, name)
        return p if os.path.isfile(p) else None

    def delete_image(self, name):
        p = self.image_path(name)
        if not p:
            return False
        try:
            os.remove(p)
            return True
        except OSError:
            return False

    def delete_all(self):
        n = 0
        for it in self.list_images():
            if self.delete_image(it["name"]):
                n += 1
        return n

    def _prune(self):
        items = self.list_images()
        for it in items[MAX_RX_IMAGES:]:
            self.delete_image(it["name"])

    # ---------- Empfangs-Rueckrufe ----------
    def _on_start(self, key):
        self.rx_active = True
        self.live_mode = MODES[key]["name"]
        self.log("RX start %s" % self.live_mode)

    def _on_progress(self, d, t):
        self.rx_line = (d, t)
        if self.dec.asm is not None:
            self.live = self.dec.asm.rgb                       # Zeiger genuegt, das Bild wird laufend ergaenzt

    def _on_image(self, rgb, key, complete):
        name = "%s_%s%s.png" % (time.strftime("%Y%m%d-%H%M%S"), key, "" if complete else "_part")
        try:
            with open(os.path.join(self.rx_dir, name), "wb") as f:
                f.write(png_bytes(rgb))
            self.log("RX image %s (%s)" % (name, "complete" if complete else "incomplete"))
            self._prune()
        except OSError as e:
            self.note = "Could not save the image: %s" % e
            self.log("SAVE failed: %s" % e)
        self.rx_active = False
        self.rx_line = (0, 0)

    def live_png(self):
        a = self.live
        if a is None:
            return None
        return png_bytes(a.copy())

    # ---------- Start/Stop Empfang ----------
    def start(self):
        if self.running:
            return
        self.running = True
        self._halt = False
        self.dec.reset()
        self.log("START in=%s out=%s" % (self.get("digi_sstv_in", "default"), self.get("digi_sstv_out", "default")))
        self._thread = threading.Thread(target=self._rx_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.log("STOP")
        self.running = False
        p = self._rx_proc
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass
        self.rx_active = False
        self.rx_line = (0, 0)

    def _rx_loop(self):
        while self.running:
            try:
                self._rx_loop_inner()
            except Exception as ex:
                self.note = "Internal error (receive): %s" % ex
                self.log("ERROR rx loop: %r" % (ex,))
                self.rx_alive = False
                time.sleep(2)

    def _rx_loop_inner(self):
        dev = self.get("digi_sstv_in", "default")
        while self.running:
            try:
                self._rx_proc = subprocess.Popen(["arecord", "-q", "-D", dev, "-f", "S16_LE", "-r", str(FS_RX), "-c", "1", "-t", "raw"],
                                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except OSError as e:
                self.note = "Recording failed: %s" % e
                self.log("ARECORD start failed: %s" % e)
                time.sleep(3)
                continue
            self.rx_alive = True
            p = self._rx_proc
            while self.running:
                data = p.stdout.read(FS_RX // 10 * 2)
                if not data:
                    break
                if self.transmitting:
                    if self.dec.state == "image":
                        self.dec.abort()
                    else:
                        self.dec.reset()
                    continue
                x = np.frombuffer(data[:len(data) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0
                try:
                    self.dec.feed(x)
                except Exception as ex:
                    self.log("DECODER error %r" % (ex,))
                    self.dec.reset()
            self.rx_alive = False
            if self.running:
                err = ""
                try:
                    err = (p.stderr.read() or b"").decode("utf-8", "replace").strip()[-200:]
                except Exception:
                    pass
                self.note = "Recording stopped%s. Trying again ..." % (": " + err if err else "")
                self.log("ARECORD ended %s" % err)
                time.sleep(2)

    # ---------- Upload / Vorschau ----------
    def upload(self, data):
        img = load_upload(data)                                   # wirft ValueError
        self.discard()
        token = uuid.uuid4().hex
        img.save(os.path.join(self.tx_dir, token + ".png"), "PNG")
        self.upload_token = token
        self.upload_size = img.size
        self.log("UPLOAD %dx%d" % img.size)
        return token, img.size

    def _open_upload(self, token):
        if not token or token != self.upload_token or not _TOKEN_RE.match(token):
            return None
        p = os.path.join(self.tx_dir, token + ".png")
        if not os.path.isfile(p):
            return None
        return Image.open(p).convert("RGB")

    def discard(self):
        self.upload_token = None
        self.upload_size = (0, 0)
        self._wipe_tx()

    def preview(self, token, key, fit, bright, contrast, sat, gray):
        img = self._open_upload(token)
        if img is None or key not in MODES:
            return None
        out = prepare(img, key, fit, bright, contrast, sat, gray)
        return png_bytes(sent_preview(np.asarray(out, dtype=np.uint8), key))

    # ---------- Senden ----------
    def level(self):
        try:
            return max(0.2, min(1.0, float(self.get("sstv_level", 80)) / 100.0))
        except (TypeError, ValueError):
            return 0.8

    def send(self, token, key, fit, bright, contrast, sat, gray, max_seconds):
        if self.transmitting:
            return False, "Already transmitting."
        b = self.blocked()
        if b:
            return False, b
        img = self._open_upload(token)
        if img is None or key not in MODES:
            return False, "No image uploaded."
        dur = duration_s(key)
        if dur + 6 > max_seconds:
            return False, "Transmission takes %d s, longer than the PTT timeout of %d s (Setup & Sync)." % (int(dur), int(max_seconds))
        out = prepare(img, key, fit, bright, contrast, sat, gray)
        self.transmitting = True
        self._halt = False
        self.tx_phase = "preparing"
        self.tx_mode = MODES[key]["name"]
        self.tx_progress = 0.0
        self.tx_end = time.time() + dur + 8
        self._tx_thread = threading.Thread(target=self._tx_run, args=(out, key, dur), daemon=True)
        self._tx_thread.start()
        return True, "%s: %d s." % (self.tx_mode, int(dur))

    def _tx_run(self, img, key, dur):
        wav = os.path.join(self.tx_dir, "tx_%s.wav" % uuid.uuid4().hex[:8])
        ptt_on = False
        try:
            self.log("TX start %s %.0f s level=%.2f" % (MODES[key]["name"], dur, self.level()))
            pcm = encode(img, key, FS_TX, self.level(), progress=lambda x: setattr(self, "tx_progress", x * 0.2),
                         should_stop=lambda: self._halt)
            if self._halt:
                return
            write_wav(wav, pcm, FS_TX)
            self.tx_phase = "sending"
            self.ptt(True)
            ptt_on = True
            time.sleep(0.5)
            if self._halt:
                return
            t0 = time.time()
            self.tx_end = t0 + len(pcm) / FS_TX + 0.5
            self._aplay = subprocess.Popen(["aplay", "-q", "-D", self.get("digi_sstv_out", "default"), wav],
                                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            while self._aplay.poll() is None:
                self.tx_progress = 0.2 + 0.8 * min(1.0, (time.time() - t0) / max(1.0, len(pcm) / FS_TX))
                if time.time() - t0 > len(pcm) / FS_TX + 15:
                    self._aplay.kill()
                    break
                time.sleep(0.2)
            err = (self._aplay.stderr.read() or "").strip()[-200:] if self._aplay.stderr else ""
            if self._aplay.returncode not in (0, None) and not self._halt:
                self.note = "Playback failed: %s" % err
                self.log("APLAY error %s" % err)
            time.sleep(0.3)
        except InterruptedError:
            pass
        except Exception as ex:
            self.note = "Transmit error: %s" % ex
            self.log("TX ERROR %r" % (ex,))
        finally:
            try:
                if ptt_on:
                    self.ptt(False)
            finally:
                self._aplay = None
                try:
                    if os.path.exists(wav):
                        os.remove(wav)
                except OSError:
                    pass
                self.discard()                                      # Bild vom Server loeschen
                self.log("TX end%s, image removed" % (" (halted)" if self._halt else ""))
                self.tx_phase = ""
                self.tx_progress = 0.0
                self.transmitting = False

    def halt(self):
        self._halt = True
        p = self._aplay
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    # ---------- Status ----------
    def status(self):
        d, t = self.rx_line
        tx = bool(self.transmitting)
        return {
            "running": self.running, "alive": self.rx_alive, "note": self.note,
            "rx": {"active": self.rx_active, "mode": self.live_mode if self.rx_active else "", "line": d, "lines": t,
                   "unit": self.dec.lay.h // t if (t and self.rx_active) else 1},
            "tx": {"active": tx, "phase": self.tx_phase, "mode": self.tx_mode if tx else "",
                   "remaining": max(0.0, self.tx_end - time.time()) if tx else 0.0, "progress": self.tx_progress if tx else 0.0},
            "level": int(round(self.level() * 100)),
            "upload": {"token": self.upload_token, "w": self.upload_size[0], "h": self.upload_size[1]} if self.upload_token else None,
            "images": self.list_images(),
            "modes": [{"key": k, "name": MODES[k]["name"], "w": MODES[k]["w"], "h": MODES[k]["h"], "sec": int(round(duration_s(k)))} for k in MODE_ORDER],
        }
