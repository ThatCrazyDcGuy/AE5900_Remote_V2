"""JS8Call-Anbindung ueber die JSON-API (TCP, eine Zeile JSON pro Nachricht).

Das Programm JS8Call laeuft ohne Oberflaeche (QT_QPA_PLATFORM=offscreen); diese Klasse haelt die Verbindung,
sammelt Empfang, Frequenz, Geschwindigkeit und Stationsliste und schickt Sende-Befehle.
"""
import json
import socket
import threading
import time
from collections import deque

SPEEDS = {0: "Normal", 1: "Fast", 2: "Turbo", 4: "Slow", 8: "Ultra"}


class JS8Bridge:
    def __init__(self, host="127.0.0.1", port=2241):
        self.host, self.port = host, port
        self.sock = None
        self.connected = False
        self.lock = threading.Lock()
        self.ring = deque(maxlen=300)       # Empfangszeilen
        self.next_id = 1
        self.directed = deque(maxlen=50)    # direkt an uns/alle adressierte Nachrichten
        self.calls = {}
        self.dial = 0
        self.offset = 0
        self.speed = None
        self.call = ""
        self.grid = ""
        self.queue_depth = 0
        self.ptt = False
        self.version = ""
        self.last_rx = 0.0
        self.error = ""
        self._stop = False
        self._thread = None

    # ---------- Lebenszyklus ----------
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop = True
        self._close()

    def _close(self):
        with self.lock:
            s, self.sock = self.sock, None
            self.connected = False
        if s:
            try:
                s.close()
            except OSError:
                pass

    def _run(self):
        while not self._stop:
            try:
                s = socket.create_connection((self.host, self.port), timeout=3)
                s.settimeout(1.0)
                with self.lock:
                    self.sock = s
                    self.connected = True
                    self.error = ""
                self._hello()
                self._read_loop(s)
            except OSError as e:
                self.error = str(e)
            finally:
                self._close()
            for _ in range(20):             # 2 s Pause vor dem naechsten Versuch
                if self._stop:
                    return
                time.sleep(0.1)

    def _hello(self):
        for t in ("STATION.GET_CALLSIGN", "STATION.GET_GRID", "RIG.GET_FREQ", "MODE.GET_SPEED",
                  "RX.GET_CALL_ACTIVITY", "TX.GET_QUEUE_DEPTH", "STATION.VERSION"):
            self.send(t)

    def _read_loop(self, s):
        buf = b""
        last_poll = time.time()
        while not self._stop:
            try:
                chunk = s.recv(8192)
                if not chunk:
                    return
                buf += chunk
            except socket.timeout:
                pass
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if line:
                    try:
                        self.handle(json.loads(line.decode("utf-8", "replace")))
                    except ValueError:
                        pass
            if time.time() - last_poll > 10:        # Stationsliste und Sendewarteschlange regelmaessig auffrischen
                last_poll = time.time()
                self.send("RX.GET_CALL_ACTIVITY")
                self.send("TX.GET_QUEUE_DEPTH")

    # ---------- Senden ----------
    def send(self, typ, value="", params=None):
        msg = json.dumps({"type": typ, "value": value, "params": params or {}}) + "\n"
        with self.lock:
            s = self.sock
        if not s:
            return False
        try:
            s.sendall(msg.encode("utf-8"))
            return True
        except OSError:
            return False

    # ---------- Empfang ----------
    def handle(self, m):
        typ = m.get("type", "")
        p = m.get("params") or {}
        v = m.get("value", "")
        self.last_rx = time.time()
        if typ == "RX.ACTIVITY":
            self._add("activity", p, str(v))
        elif typ == "RX.DIRECTED":
            d = self._add("directed", p, str(p.get("TEXT", v)))
            d["from"] = p.get("FROM", "")
            d["to"] = p.get("TO", "")
            self.directed.append(d)
        elif typ == "RIG.FREQ":
            self.dial = int(p.get("DIAL", self.dial) or 0)
            self.offset = int(p.get("OFFSET", self.offset) or 0)
        elif typ in ("MODE.SPEED", "MODE.SET_SPEED"):
            if "SPEED" in p:
                self.speed = p["SPEED"]
        elif typ == "STATION.CALLSIGN":
            self.call = str(v)
        elif typ == "STATION.GRID":
            self.grid = str(v)
        elif typ == "STATION.VERSION":
            self.version = str(v)
        elif typ == "RX.CALL_ACTIVITY":
            self.calls = {k: x for k, x in p.items() if not k.startswith("_") and isinstance(x, dict)}
        elif typ == "TX.QUEUE_DEPTH":
            self.queue_depth = int(p.get("DEPTH", 0) or 0)
        elif typ == "RIG.PTT":
            self.ptt = bool(p.get("PTT", str(v).lower() == "on"))

    def _add(self, kind, p, text):
        item = {"id": self.next_id, "kind": kind, "text": text.strip(), "snr": p.get("SNR"),
                "offset": p.get("OFFSET"), "utc": p.get("UTC")}
        self.next_id += 1
        self.ring.append(item)
        return item

    def add_tx(self, text):
        """Eigene Sendung in die Zeitleiste uebernehmen (JS8Call meldet den gesendeten Text nicht zurueck)."""
        self._add("tx", {"UTC": int(time.time() * 1000), "OFFSET": self.offset}, text)

    # ---------- Abfrage fuer die Weboberflaeche ----------
    def status(self, since=0):
        calls = sorted(({"call": k, "snr": x.get("SNR"), "grid": x.get("GRID"), "utc": x.get("UTC")}
                        for k, x in self.calls.items()), key=lambda c: -(c["utc"] or 0))
        return {
            "connected": self.connected, "error": self.error, "version": self.version,
            "call": self.call, "grid": self.grid, "dial": self.dial, "offset": self.offset,
            "speed": self.speed, "speed_name": SPEEDS.get(self.speed, ""),
            "queue": self.queue_depth, "ptt": self.ptt,
            "rx": [i for i in self.ring if i["id"] > since and i["kind"] in ("activity", "tx")],
            "directed": [d for d in self.directed if d["id"] > since],
            "calls": calls[:60], "last_id": self.next_id - 1,
        }
