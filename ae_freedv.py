"""FreeDV (Digital Voice) fuer AE-5900 Remote. RADE V1/V2 optional ueber ae_rade.py.

Nutzt die FreeDV-Schnittstelle der Systembibliothek libcodec2 direkt per ctypes (kein Compiler, keine Entwicklungsdateien,
keine Kommandozeilenprogramme noetig). Die Modus-Nummern wurden nicht aus einer Header-Datei uebernommen, sondern an
der installierten Bibliothek geprueft (Abtastraten und Blockgroessen je Nummer).
Alle Modi hier: 8 kHz Sprache (16 Bit, mono) <-> 8 kHz Modem-Signal fuer den SSB-Audiopfad.
"""
import ctypes as C
import ctypes.util
import time

import numpy as np

try:
    import ae_rade                                  # optional: ohne die Datei gibt es nur die codec2-Modi
except ImportError:
    ae_rade = None

# Name -> Nummer in der Bibliothek (siehe Pruefung oben)
MODES = {"1600": 0, "800XA": 5, "700C": 6, "700D": 7, "700E": 13}
VOICE_MODES = ("700D", "700E", "700C", "1600", "800XA")   # im Tab angeboten (alle 8-kHz-Sprachmodi)
# Nicht dabei: 2400A/2400B (FSK fuer UKW-FM, 48-kHz-Modem, braucht mehr Bandbreite als der SSB-Audiopfad) und 2020 (16 kHz Sprache, LPCNet).


class FreedvError(RuntimeError):
    pass


RADE = "RADEV1"
RADE2 = "RADEV2"
RADES = {RADE: 1, RADE2: 2}                        # Modus -> RADE-Version


def rade_dir(path=""):
    return ae_rade.find(path) if ae_rade else None


def modes(path=""):
    """Angebotene Modi; RADE nur mit ae_rade.py und den rade_c-Programmen, V2 nur wenn diese --v2 kennen."""
    d = rade_dir(path)
    if not d:
        return VOICE_MODES
    return VOICE_MODES + (RADE,) + ((RADE2,) if ae_rade.has_v2(d) else ())


_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    names = [ctypes.util.find_library("codec2"), "libcodec2.so.1.2", "libcodec2.so.1.1", "libcodec2.so.1.0", "libcodec2.so"]
    last = None
    for n in names:
        if not n:
            continue
        try:
            L = C.CDLL(n)
            L.freedv_open
            break
        except (OSError, AttributeError) as e:
            last = e
    else:
        raise FreedvError("libcodec2 not found (sudo apt install libcodec2-1.2): %s" % last)
    vp, ip, sp, fp = C.c_void_p, C.c_int, C.POINTER(C.c_short), C.POINTER(C.c_float)
    L.freedv_open.restype = vp
    L.freedv_open.argtypes = [ip]
    L.freedv_close.argtypes = [vp]
    for n in ("get_n_speech_samples", "get_n_nom_modem_samples", "get_n_max_modem_samples", "get_modem_sample_rate",
              "get_speech_sample_rate", "nin", "get_sync", "get_n_max_speech_samples"):
        getattr(L, "freedv_" + n).argtypes = [vp]
    L.freedv_tx.argtypes = [vp, sp, sp]
    L.freedv_rx.argtypes = [vp, sp, sp]
    L.freedv_rx.restype = ip
    L.freedv_get_modem_stats.argtypes = [vp, C.POINTER(C.c_int), fp]
    _lib = L
    return L


class Freedv:
    """Ein Modem: tx(Sprache) -> Modem-Signal, rx(Modem-Signal) -> Sprache. Alles int16 bei 8 kHz."""

    def __init__(self, mode="700D"):
        if mode not in MODES:
            raise FreedvError("Unknown mode %r (use %s)" % (mode, ", ".join(MODES)))
        self.L = _load()
        self.mode = mode
        self.f = self.L.freedv_open(MODES[mode])
        if not self.f:
            raise FreedvError("FreeDV mode %s is not available in this libcodec2" % mode)
        L, f = self.L, self.f
        self.n_speech = L.freedv_get_n_speech_samples(f)
        self.n_modem = L.freedv_get_n_nom_modem_samples(f)
        self.n_max_modem = L.freedv_get_n_max_modem_samples(f)
        self.n_max_speech = L.freedv_get_n_max_speech_samples(f)
        if L.freedv_get_modem_sample_rate(f) != 8000 or L.freedv_get_speech_sample_rate(f) != 8000:
            raise FreedvError("Mode %s does not use 8 kHz audio" % mode)
        self._tx_buf = (C.c_short * self.n_max_modem)()
        self._sp_in = (C.c_short * self.n_speech)()
        self._sp_out = (C.c_short * self.n_max_speech)()
        self._rx_buf = (C.c_short * self.n_max_modem)()
        self._rx_in = np.zeros(0, dtype=np.int16)
        self.sync = False
        self.snr = 0.0
        self.t_tx = self.t_rx = 0.0                     # gesamte Rechenzeit (s)
        self.n_tx = self.n_rx = 0                       # verarbeitete Abtastwerte

    def close(self):
        if self.f:
            self.L.freedv_close(self.f)
            self.f = None

    __del__ = close

    # ---- Senden: beliebig lange Sprache; Rest unter einem Rahmen wird mit Stille aufgefuellt ----
    def tx(self, speech):
        sp = np.asarray(speech, dtype=np.int16)
        out = []
        t0 = time.perf_counter()
        for i in range(0, len(sp), self.n_speech):
            blk = sp[i:i + self.n_speech]
            if len(blk) < self.n_speech:
                blk = np.concatenate([blk, np.zeros(self.n_speech - len(blk), dtype=np.int16)])
            C.memmove(self._sp_in, blk.ctypes.data, self.n_speech * 2)
            self.L.freedv_tx(self.f, self._tx_buf, self._sp_in)
            out.append(np.ctypeslib.as_array(self._tx_buf)[:self.n_modem].copy())
        self.t_tx += time.perf_counter() - t0
        self.n_tx += len(sp)
        return np.concatenate(out) if out else np.zeros(0, dtype=np.int16)

    # ---- Empfangen: beliebig grosse Stuecke; gibt die dekodierte Sprache zurueck (kann leer sein) ----
    def rx(self, modem):
        self._rx_in = np.concatenate([self._rx_in, np.asarray(modem, dtype=np.int16)])
        out = []
        t0 = time.perf_counter()
        while True:
            nin = self.L.freedv_nin(self.f)
            if len(self._rx_in) < nin:
                break
            blk, self._rx_in = self._rx_in[:nin], self._rx_in[nin:]
            C.memmove(self._rx_buf, blk.ctypes.data, nin * 2)
            n = self.L.freedv_rx(self.f, self._sp_out, self._rx_buf)
            if n > 0:
                out.append(np.ctypeslib.as_array(self._sp_out)[:n].copy())
            s, q = C.c_int(), C.c_float()
            self.L.freedv_get_modem_stats(self.f, C.byref(s), C.byref(q))
            self.sync, self.snr = bool(s.value), float(q.value)
        self.t_rx += time.perf_counter() - t0
        self.n_rx += len(modem)
        return np.concatenate(out) if out else np.zeros(0, dtype=np.int16)

    def load(self):
        """Rechenzeit im Verhaeltnis zur Echtzeit (1.0 = ein Kern voll ausgelastet): (senden, empfangen)."""
        return (self.t_tx / (self.n_tx / 8000.0) if self.n_tx else 0.0, self.t_rx / (self.n_rx / 8000.0) if self.n_rx else 0.0)


# =====================================================================================================================
# Engine: FreeDV als Filter im Audiopfad der App (Halbduplex, Push-to-talk)
#   Senden:    Browser-Mikrofon (48 kHz) -> 8 kHz -> FreeDV-Modulator -> 8 kHz Modem-Signal -> 48 kHz -> Funkgeraet
#   Empfangen: Audio der Soundkarte (beliebige Rate) -> 8 kHz -> FreeDV-Demodulator -> Sprache -> zurueck auf die Browser-Rate
# Die App ruft tx_feed()/rx_feed() aus ihren bestehenden Audio-Schleifen auf; die Engine hat keine eigenen Threads und
# keine eigenen Soundkarten-Zugriffe.
# =====================================================================================================================
def _lowpass(fc, fs, taps=97):
    k = np.arange(taps) - (taps - 1) / 2.0
    h = np.sinc(2 * fc / fs * k) * np.hamming(taps)
    return h / h.sum()


class Resampler:
    """Strom-Umtaster fuer int16/float, beliebige Raten (zustandsbehaftet, Blockgrenzen sind unhoerbar).
    Tiefpass bei 0,45 * kleinere Rate, dazwischen lineare Interpolation (bei Auf- und Abwaertstakten)."""

    def __init__(self, fs_in, fs_out, taps=97):
        self.fi, self.fo = float(fs_in), float(fs_out)
        self.same = abs(self.fi - self.fo) < 1e-9
        self.up = self.fo > self.fi
        fs_f = self.fo if self.up else self.fi                     # Tiefpass auf der hoeheren Rate
        self.h = _lowpass(0.45 * min(self.fi, self.fo), fs_f, taps)
        self.tail = np.zeros(taps - 1)
        self.step = self.fi / self.fo                               # Eingangs-Abstand je Ausgangs-Abtastwert
        self.pos = 0.0                                              # naechste Ausgabestelle, in Eingangs-Indizes relativ zum Blockanfang
        self.last = 0.0

    def _fir(self, x):
        buf = np.concatenate([self.tail, x])
        y = np.convolve(buf, self.h, "valid")
        self.tail = buf[-(len(self.h) - 1):]
        return y

    def process(self, x):
        x = np.asarray(x, dtype=np.float64)
        if self.same or not len(x):
            return x.copy()
        if not self.up:                                             # erst filtern (Rate hoch), dann ausduennen
            x = self._fir(x)
        # Interpolation: Stuetzstellen sind [last, x0, x1, ...] bei Indizes -1, 0, 1, ...
        ext = np.concatenate([[self.last], x])
        n_out = int(np.floor((len(x) - 1 - self.pos) / self.step)) + 1 if self.pos <= len(x) - 1 else 0
        if n_out > 0:
            p = self.pos + np.arange(n_out) * self.step
            i0 = np.floor(p).astype(int)
            fr = p - i0
            y = ext[i0 + 1] * (1 - fr) + ext[np.minimum(i0 + 2, len(ext) - 1)] * fr
            self.pos = p[-1] + self.step - len(x)
        else:
            y = np.zeros(0)
            self.pos -= len(x)
        self.last = x[-1]
        if self.up:                                                 # Spiegelspektren nach dem Aufwaertstakten entfernen
            y = self._fir(y) if len(y) else y
        return y


SQ_HOLD = {"800XA": 1.0, "1600": 0.4}                              # Sekunden Sync am Stueck, bevor die Sprache freigegeben wird


class FreedvEngine:
    LOGNAME = "freedv"

    def __init__(self, get, rx_rate_fn=None):
        self.get = get                                              # get(key, default) -> Konfiguration
        self.tx = self.rx = None
        self.rade = None
        self.running = False
        self.mode = "700D"
        self.rx_sync = False
        self.rx_snr = 0.0
        self.rx_frames = 0
        self.tx_active_t = 0.0
        self.note = ""
        self._rs = {}
        self._tx_in = np.zeros(0, dtype=np.int16)
        self._sync_run = 0.0                                         # Sekunden ununterbrochener Synchronisation (fuer die Stummschaltung)
        self._sync_gap = 99.0                                        # Sekunden seit dem letzten Sync
        self.sq_open = False
        self._peak_ref = {}                                         # je Modus: gemessene Spitze des Modulators (zum Normieren)

    # ---- Einstellungen ----
    def cfg_mode(self):
        m = str(self.get("freedv_mode", "700D"))
        return m if m in modes(str(self.get("rade_path", ""))) else "700D"

    def cfg_level(self):
        try:
            return max(1, min(100, int(float(self.get("freedv_level", 30)))))
        except (TypeError, ValueError):
            return 30

    def cfg_squelch(self):
        return str(self.get("freedv_squelch", True)).lower() not in ("0", "false", "no", "off")

    # ---- Steuerung ----
    def start(self):
        self.stop()
        self.mode = self.cfg_mode()
        if self.mode in RADES:
            try:
                self.rade = ae_rade.Rade(rade_dir(str(self.get("rade_path", ""))), Resampler, RADES[self.mode])
            except OSError as e:
                raise FreedvError("RADE could not be started: %s" % e)
            self.rx_sync, self.rx_snr, self.rx_frames, self.sq_open = False, 0.0, 0, False
            self.running = True
            self.note = "Running (RADE V%d)." % RADES[self.mode]
            return
        self.tx, self.rx = Freedv(self.mode), Freedv(self.mode)
        self._rs = {}
        self._tx_in = np.zeros(0, dtype=np.int16)
        self.rx_sync, self.rx_snr, self.rx_frames = False, 0.0, 0
        self._sync_run, self._sync_gap, self.sq_open = 0.0, 99.0, False
        # Spitze des Modulators einmal messen (leere Sprache + Sprache-aehnliches Signal), damit "Pegel" in % der Vollaussteuerung gilt
        if self.mode not in self._peak_ref:
            t = Freedv(self.mode)
            n = t.n_speech * 40
            tt = np.arange(n) / 8000.0
            sp = (9000 * np.sin(2 * np.pi * 180 * tt) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * tt)) + 3000 * np.sin(2 * np.pi * 1100 * tt)).astype(np.int16)
            m = t.tx(sp)
            self._peak_ref[self.mode] = max(1.0, float(np.percentile(np.abs(m[len(m) // 4:]), 99.9)))
            t.close()
        self.running = True
        self.note = "Running (%s)." % self.mode

    def stop(self):
        self.running = False
        if self.rade:
            self.rade.close()
            self.rade = None
        for f in (self.tx, self.rx):
            if f:
                f.close()
        self.tx = self.rx = None

    def _r(self, key, fi, fo):
        r = self._rs.get(key)
        if r is None or r.fi != fi or r.fo != fo:
            r = self._rs[key] = Resampler(fi, fo)
        return r

    # ---- Senden: Mikrofon-Samples (int16, mic_rate) -> Modem-Samples (int16, out_rate) ----
    def tx_feed(self, samples, mic_rate=48000, out_rate=48000):
        if not self.running:
            return np.zeros(0, dtype=np.int16)
        if self.rade:
            out = self.rade.tx_feed(samples, mic_rate, out_rate, self.cfg_level())
            self.tx_active_t = time.time()
            return out
        s8 = np.round(self._r("mic", mic_rate, 8000).process(samples)).astype(np.int16)
        self._tx_in = np.concatenate([self._tx_in, s8])
        n = self.tx.n_speech
        k = len(self._tx_in) // n * n
        if k == 0:
            return np.zeros(0, dtype=np.int16)
        blk, self._tx_in = self._tx_in[:k], self._tx_in[k:]
        if len(self._tx_in) > 8000:                                  # Rueckstau begrenzen (1 s)
            self._tx_in = self._tx_in[-n:]
        m = self.tx.tx(blk).astype(np.float64)
        g = (self.cfg_level() / 100.0) * 30000.0 / self._peak_ref[self.mode]
        y = self._r("out", 8000, out_rate).process(m * g)
        self.tx_active_t = time.time()
        return np.clip(np.round(y), -32768, 32767).astype(np.int16)

    def end_over(self, out_rate=48000):
        """Nur RADE: Abschluss einer Durchsage (vor dem Loslassen der PTT senden)."""
        if self.running and self.rade:
            return self.rade.end_over(out_rate, self.cfg_level())
        return np.zeros(0, dtype=np.int16)

    # ---- Empfangen: Soundkarten-Audio (int16, rate) -> Sprache (int16, rate) oder None bei Ruhe ----
    def rx_feed(self, data, rate):
        if not self.running:
            return None
        if self.rade:                               # ohne Sync liefert RADE von selbst Stille
            out = self.rade.rx_feed(data, rate)
            self.sq_open, self.rx_snr = self.rade.sync, self.rade.snr
            return out
        m8 = np.round(self._r("rxin", rate, 8000).process(data)).astype(np.int16)
        sp = self.rx.rx(m8)
        self.rx_sync, self.rx_snr = self.rx.sync, self.rx.snr
        # Stummschaltung mit Haltezeit: die FSK-Modi (1600, 800XA) melden im Rauschen kurz "Sync" - erst nach einer
        # Mindestdauer ununterbrochenen Syncs wird geoeffnet, und erst nach einer Luecke wieder geschlossen.
        dt = len(m8) / 8000.0
        if self.rx_sync:
            self._sync_run += dt
            self._sync_gap = 0.0
        else:
            self._sync_gap += dt
            if self._sync_gap > 0.15:
                self._sync_run = 0.0
        need = SQ_HOLD.get(self.mode, 0.0)
        if self._sync_run >= need and self.rx_sync:
            self.sq_open = True
        elif self._sync_gap > 1.0:
            self.sq_open = False
        if not len(sp):
            return np.zeros(0, dtype=np.int16)
        self.rx_frames += len(sp)
        if self.cfg_squelch() and not self.sq_open:
            sp = np.zeros_like(sp)
        return np.clip(np.round(self._r("rxout", 8000, rate).process(sp)), -32768, 32767).astype(np.int16)

    def status(self):
        lt, lr = (self.tx.load()[0], self.rx.load()[1]) if self.running and self.tx else (0.0, 0.0)
        if self.rade and not self.rade.alive():
            self.note = "RADE program stopped unexpectedly."
            self.stop()
        return {"running": self.running, "mode": self.mode if self.running else self.cfg_mode(), "sync": bool(self.sq_open and self.running),
                "snr": round(self.rx_snr, 1), "level": self.cfg_level(), "squelch": self.cfg_squelch(),
                "tx_recent": (time.time() - self.tx_active_t) < 1.0, "cpu_tx": round(100 * lt, 1), "cpu_rx": round(100 * lr, 1), "note": self.note}
