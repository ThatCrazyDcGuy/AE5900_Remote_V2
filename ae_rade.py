"""RADE V1 und V2 (FreeDV "Radio Autoencoder") fuer AE-5900 Remote - optional.

Nutzt die Programme aus https://github.com/freedv/rade_c (selbst bauen). Fehlen sie, passiert nichts:
der FreeDV-Tab zeigt dann nur die Modi aus libcodec2.
    Senden:    Sprache 16 kHz -> lpcnet_demo -features -> rade_tx_iq -> IQ 8 kHz (Realteil) -> Funkgeraet
    Empfangen: Audio 8 kHz (als IQ mit Q = 0) -> rade_rx_iq -> lpcnet_demo -fargan-synthesis -> Sprache 16 kHz
Selbsttest ohne Funkgeraet:  python3 ae_rade.py test.wav   (16 kHz, mono, 16 Bit) -> schreibt rade_test_out.wav
Mit V2:                      python3 ae_rade.py test.wav v2
V2 braucht rade_c ab v2.0.0 (Schalter --v2); die beiden Wellenformen verstehen sich nicht.
"""
import os
import queue
import re
import shutil
import subprocess
import threading
import time

import numpy as np

SCALE = 16384.0                                     # RADE_INT16_SCALE aus rade_api.h
NAMES = ("lpcnet_demo", "rade_tx_iq", "rade_rx_iq")


def find(extra=""):
    """Ordner mit den drei Programmen oder None. extra = config.json "rade_path"."""
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (extra, os.path.join(here, "rade_c", "build", "src"), os.path.expanduser("~/rade_c/build/src")):
        if d and all(os.access(os.path.join(d, n), os.X_OK) for n in NAMES):
            return d
    return None


_v2_cache = {}


def has_v2(bindir):
    """Kennen die gebauten Programme RADE V2? Aeltere rade_c-Staende haben den Schalter --v2 nicht."""
    try:
        paths = [os.path.join(bindir, n) for n in ("rade_tx_iq", "rade_rx_iq")]
        key = tuple((p, os.path.getmtime(p)) for p in paths)
        if key not in _v2_cache:
            out = [subprocess.run([p, "--help"], stdin=subprocess.DEVNULL, capture_output=True, timeout=5) for p in paths]
            _v2_cache[key] = all(b"--v2" in r.stdout + r.stderr for r in out)
        return _v2_cache[key]
    except (OSError, TypeError, subprocess.TimeoutExpired):
        return False


class _Chain:
    """Zwei Programme hintereinander; Schreiben und Lesen laufen in eigenen Threads und blockieren die App nie."""

    def __init__(self, first, second, on_stderr=None):
        pre = [shutil.which("stdbuf"), "-o0"] if shutil.which("stdbuf") else []   # sonst puffern die Programme sekundenlang
        err = subprocess.PIPE if on_stderr else subprocess.DEVNULL
        self.a = subprocess.Popen(pre + first, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        self.b = subprocess.Popen(pre + second, stdin=self.a.stdout, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.a.stdout.close()
        self.q = queue.Queue(maxsize=200)
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.closed = False
        jobs = [self._writer, self._reader]
        if on_stderr:
            jobs.append(lambda: [on_stderr(line.decode("ascii", "replace")) for line in self.a.stderr])
        self.threads = [threading.Thread(target=j, daemon=True) for j in jobs]
        for t in self.threads:
            t.start()

    def _writer(self):
        try:
            while not self.closed:
                data = self.q.get()
                if data is None:
                    break
                self.a.stdin.write(data)
                self.a.stdin.flush()
        except (OSError, ValueError):
            pass
        finally:
            try:
                self.a.stdin.close()
            except OSError:
                pass

    def _reader(self):
        try:
            while True:
                data = os.read(self.b.stdout.fileno(), 65536)
                if not data:
                    break
                with self.lock:
                    self.buf += data
        except (OSError, ValueError):
            pass

    def write(self, data):
        try:
            self.q.put_nowait(data)
        except queue.Full:                          # Rechner zu langsam: lieber verwerfen als Verzoegerung aufbauen
            pass

    def take(self, dtype):
        size = np.dtype(dtype).itemsize
        with self.lock:
            n = len(self.buf) // size
            data = bytes(self.buf[:n * size])
            del self.buf[:n * size]
        return np.frombuffer(data, dtype=dtype)

    def alive(self):
        return self.a.poll() is None and self.b.poll() is None

    def finish(self, timeout=1.5):
        """Eingabe schliessen und warten, bis die Programme den Rest ausgegeben haben (bei rade_tx_iq: das Ende-Signal)."""
        try:
            self.q.put(None, timeout=timeout)
            self.b.wait(timeout=timeout)
            self.a.wait(timeout=timeout)
            self.threads[1].join(timeout)
        except (queue.Full, subprocess.TimeoutExpired):
            pass
        for p in (self.a, self.b):
            if p.poll() is None:
                p.kill()
                p.wait()

    def close(self):
        self.closed = True
        for p in (self.a, self.b):
            p.kill()
            p.wait()
        try:
            self.q.put_nowait(None)
        except queue.Full:
            pass


class Rade:
    def __init__(self, bindir, resampler, version=1):
        self.version = version
        exe = self.exe = {n: os.path.join(bindir, n) for n in NAMES}
        self._txlock = threading.Lock()             # Mikrofon-Thread und PTT-Loslassen nicht gleichzeitig
        self._mute_until = 0.0
        self.Resampler = resampler
        self.snr = 0.0
        self._sync_t = 0.0
        self.txc = self._new_tx()
        # V2 schweigt ohne "-v 2" ueber Sync und SNR
        rx_cmd = [exe["rade_rx_iq"]] + (["--v2", "-v", "2"] if version == 2 else [])
        self.rxc = _Chain(rx_cmd, [exe["lpcnet_demo"], "-fargan-synthesis", "-", "-"], self._status_line)
        self._rs = {}
        self._tx_hold = np.zeros(0, dtype=np.int16)
        self._tx_last, self._tx_started = 0.0, False
        self._rx_fifo = np.zeros(0, dtype=np.int16)
        self._rx_play = False

    def _new_tx(self):
        return _Chain([self.exe["lpcnet_demo"], "-features", "-", "-"], [self.exe["rade_tx_iq"]] + (["--v2"] if self.version == 2 else []))

    def _status_line(self, line):                   # rade_rx_iq meldet je Modem-Rahmen Zustand und SNR auf stderr
        # V1: "... state:  sync ... SNRdB: 5.0"    V2: "  12   3 sync sig: 1 ... snr:  5.0 dB ..."
        if self.version == 2:
            m = re.match(r"\s*\d+\s+\d+\s+(idle|sync)\s.*?snr:\s*(-?[\d.]+)", line)
        else:
            m = re.search(r"state:\s*(\w+).*?SNRdB:\s*(-?[\d.]+)", line)
        if m and m.group(1) == "sync":
            self.snr, self._sync_t = float(m.group(2)), time.time()

    @property
    def sync(self):
        return time.time() - self._sync_t < 0.6

    def alive(self):
        return self.txc.alive() and self.rxc.alive()

    def _r(self, key, fi, fo):
        r = self._rs.get(key)
        if r is None or r.fi != fi or r.fo != fo:
            r = self._rs[key] = self.Resampler(fi, fo)
        return r

    @staticmethod
    def _i16(x):
        return np.clip(np.round(x), -32768, 32767).astype(np.int16)

    def tx_feed(self, samples, mic_rate, out_rate, level):
        with self._txlock:
            return self._tx_feed(samples, mic_rate, out_rate, level)

    def _modem_audio(self, iq, out_rate, level):
        y = self._r("out", 8000, out_rate).process(iq.real.astype(np.float64) * (level / 100.0) * 30000.0)
        return self._i16(y)

    def end_over(self, out_rate, level):
        """PTT wird losgelassen: Rest der Sprache + Ende-Signal (EOO) zurueckgeben, neue Sende-Kette starten."""
        with self._txlock:
            if time.time() - self._tx_last > 0.5:       # es wurde nichts eingespeist
                return np.zeros(0, dtype=np.int16)
            old, self.txc = self.txc, self._new_tx()
            old.write(np.zeros(640 if self.version == 2 else 1920, dtype=np.int16).tobytes())     # angebrochenen Modem-Rahmen mit Stille fuellen
            old.finish()
            iq = old.take(np.complex64)
            out, self._tx_hold = self._tx_hold, np.zeros(0, dtype=np.int16)
            if len(iq):
                out = np.concatenate([out, self._modem_audio(iq, out_rate, level)])
            self._mute_until = time.time() + len(out) / float(out_rate) + 0.3
            self._tx_last, self._tx_started = 0.0, False
            return out

    def _tx_feed(self, samples, mic_rate, out_rate, level):
        now = time.time()
        if now < self._mute_until:                  # waehrend des Ende-Signals kein neues Mikrofon-Audio
            return np.zeros(0, dtype=np.int16)
        if now - self._tx_last > 0.5:               # neue Durchsage: alte Reste verwerfen, wieder etwas vorpuffern
            self.txc.take(np.complex64)
            self._tx_hold = np.zeros(0, dtype=np.int16)
            self._tx_started = False
        self._tx_last = now
        self.txc.write(self._i16(self._r("mic", mic_rate, 16000).process(samples)).tobytes())
        iq = self.txc.take(np.complex64)
        if len(iq):
            self._tx_hold = np.concatenate([self._tx_hold, self._modem_audio(iq, out_rate, level)])
        if not self._tx_started and len(self._tx_hold) < int(0.12 * out_rate):
            return np.zeros(0, dtype=np.int16)
        self._tx_started = True
        out, self._tx_hold = self._tx_hold, np.zeros(0, dtype=np.int16)
        return out

    def rx_feed(self, data, rate):
        x = self._r("rxin", rate, 8000).process(data)
        iq = np.zeros(len(x), dtype=np.complex64)
        iq.real = x * (2.0 / SCALE)
        self.rxc.write(iq.tobytes())
        self._rx_fifo = np.concatenate([self._rx_fifo, self.rxc.take(np.int16)])[-24000:]   # hoechstens 1,5 s Rueckstau
        # Sprache kommt stossweise an; ausgegeben wird gleichmaessig, so lang wie das Eingangsstueck
        want = int(round(len(data) * 16000.0 / rate))
        if not self._rx_play and len(self._rx_fifo) >= 2400:
            self._rx_play = True
        sp = np.zeros(want, dtype=np.int16)
        if self._rx_play:
            n = min(want, len(self._rx_fifo))
            sp[:n], self._rx_fifo = self._rx_fifo[:n], self._rx_fifo[n:]
            if not len(self._rx_fifo):
                self._rx_play = False
        return self._i16(self._r("rxout", 16000, rate).process(sp))

    def close(self):
        self.txc.close()
        self.rxc.close()


if __name__ == "__main__":                          # Selbsttest: Sprache -> RADE -> zurueck, in Echtzeit, ohne Funkgeraet
    import sys
    import wave
    from ae_freedv import Resampler
    bindir = find()
    if not bindir:
        sys.exit("RADE programs not found (expected ~/rade_c/build/src)")
    with wave.open(sys.argv[1]) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
            sys.exit("input must be 16 kHz, mono, 16 bit")
        sp = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    sp = np.concatenate([sp, np.zeros(32000, dtype=np.int16)])
    version = 2 if "v2" in sys.argv[2:] else 1
    if version == 2 and not has_v2(bindir):
        sys.exit("these rade_c programs do not know --v2: update and rebuild rade_c")
    r = Rade(bindir, Resampler, version)
    out, synced, t0 = [], 0, time.time()
    for k, i in enumerate(range(0, len(sp) - 319, 320)):          # 20-ms-Stuecke
        modem = r.tx_feed(sp[i:i + 320], 16000, 8000, 50)
        r._tx_air = np.concatenate([getattr(r, "_tx_air", modem[:0]), modem])
        air = np.zeros(160, dtype=np.int16)
        if len(r._tx_air) >= 160:
            air, r._tx_air = r._tx_air[:160], r._tx_air[160:]
        out.append(r.rx_feed(air, 8000))
        synced += r.sync
        time.sleep(max(0.0, t0 + (k + 1) * 0.02 - time.time()))
    ok = r.alive()
    r.close()
    y = np.concatenate(out)
    with wave.open("rade_test_out.wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(y.tobytes())
    print("programs running: %s | in sync: %.0f %% of the time | SNR %.1f dB | output peak %d -> rade_test_out.wav"
          % (ok, 100.0 * synced / max(1, len(out)), r.snr, int(np.abs(y).max())))
