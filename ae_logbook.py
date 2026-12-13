"""Logbook fuer AE-5900 Remote: einfache QSO-Liste auf dem Pi (JSON-Datei), Suche, Bearbeiten, CSV- und ADIF-Export.

Alle Zeiten sind UTC. Die Datei wird bei jeder Aenderung atomar neu geschrieben (Temp-Datei + os.replace), damit ein
Stromausfall das Logbuch nicht zerstoert; vor dem Ueberschreiben bleibt die letzte Fassung als logbook.json.bak liegen.
"""
import csv
import io
import json
import os
import re
import threading
import time
import unicodedata

FIELDS = ["date", "time", "call", "name", "qth", "loc", "ch", "freq", "mode", "rst_s", "rst_r", "note", "qsl_s", "qsl_r"]
LIMITS = {"name": 40, "qth": 60, "loc": 8, "ch": 6, "freq": 12, "mode": 12, "rst_s": 8, "rst_r": 8, "note": 300}
MODES = ["FM", "AM", "USB", "LSB", "CW", "FT8", "JS8", "RTTY", "PSK31", "PSK63", "SSTV", "WSPR", "Other"]
MAX_RECORDS = 50000

# ADIF: (MODE, SUBMODE)
ADIF_MODES = {
    "FM": ("FM", ""), "AM": ("AM", ""), "USB": ("SSB", "USB"), "LSB": ("SSB", "LSB"), "CW": ("CW", ""),
    "FT8": ("FT8", ""), "JS8": ("MFSK", "JS8"), "RTTY": ("RTTY", ""), "PSK31": ("PSK", "BPSK31"),
    "PSK63": ("PSK", "BPSK63"), "SSTV": ("SSTV", ""), "WSPR": ("WSPR", ""),
}


class LogError(ValueError):
    pass


def clean_call(s):
    return re.sub(r"[^A-Z0-9/]", "", str(s or "").upper())[:14]


def _txt(s, n):
    s = re.sub(r"[\x00-\x1f\x7f]", " ", str(s or ""))
    return re.sub(r" +", " ", s).strip()[:n]


def _ascii(s):
    """ADIF zaehlt je nach Programm Zeichen oder Bytes: reines ASCII vermeidet den Streit (Umlaute -> ae/oe/ue/ss)."""
    s = str(s or "").replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue").replace("ß", "ss")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def normalize(d, now=None):
    """Eingabe pruefen und in ein sauberes Datensatz-Dict (ohne id) verwandeln. Wirft LogError."""
    d = d or {}
    call = clean_call(d.get("call"))
    if len(call) < 3:
        raise LogError("Call sign missing or too short.")
    t = now or time.gmtime()
    date = str(d.get("date") or time.strftime("%Y-%m-%d", t)).strip()
    tm = str(d.get("time") or time.strftime("%H:%M", t)).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise LogError("Date must look like 2026-12-13 (UTC).")
    try:
        time.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise LogError("Invalid date.")
    m = re.fullmatch(r"(\d{1,2}):?(\d{2})", tm)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise LogError("Time must look like 14:35 (UTC).")
    tm = "%02d:%s" % (int(m.group(1)), m.group(2))
    r = {"date": date, "time": tm, "call": call}
    for k, n in LIMITS.items():
        r[k] = _txt(d.get(k), n)
    r["loc"] = r["loc"].upper()
    if r["loc"] and not re.fullmatch(r"[A-R]{2}[0-9]{2}([A-X]{2}([0-9]{2})?)?", r["loc"]):
        raise LogError("Locator looks wrong (example: JN47 or JN47ab).")
    if r["loc"][4:6]:
        r["loc"] = r["loc"][:4] + r["loc"][4:6].lower() + r["loc"][6:]
    if r["freq"]:
        try:
            f = float(r["freq"].replace(",", "."))
        except ValueError:
            raise LogError("Frequency must be a number in MHz (example: 27.185).")
        if not 0.1 <= f <= 1000:
            raise LogError("Frequency out of range (MHz).")
        r["freq"] = ("%.6f" % f).rstrip("0").rstrip(".")
    for k in ("qsl_s", "qsl_r"):
        v = d.get(k)
        r[k] = bool(v) and str(v).lower() not in ("0", "false", "no", "off")
    return r


class Logbook:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.rows = []
        self.next_id = 1
        self.error = ""
        self._load()

    def _load(self):
        for p in (self.path, self.path + ".bak"):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                rows = [r for r in data.get("rows", []) if isinstance(r, dict) and "id" in r]
                self.rows = rows
                self.next_id = max([r["id"] for r in rows] + [0]) + 1
                if p != self.path:
                    self.error = "logbook.json was damaged - loaded the backup (logbook.json.bak)."
                return
            except FileNotFoundError:
                continue
            except (ValueError, OSError, AttributeError) as e:
                self.error = "Cannot read %s: %s" % (os.path.basename(p), e)
                continue

    def _save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "rows": self.rows}, f, ensure_ascii=False, indent=0)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(self.path):
            try:
                os.replace(self.path, self.path + ".bak")
            except OSError:
                pass
        os.replace(tmp, self.path)

    def add(self, d):
        r = normalize(d)
        with self.lock:
            if len(self.rows) >= MAX_RECORDS:
                raise LogError("Logbook is full (%d entries)." % MAX_RECORDS)
            r["id"] = self.next_id
            self.next_id += 1
            self.rows.append(r)
            self._save()
        return r

    def update(self, rid, d):
        r = normalize(d)
        with self.lock:
            for i, old in enumerate(self.rows):
                if old["id"] == rid:
                    r["id"] = rid
                    self.rows[i] = r
                    self._save()
                    return r
        raise LogError("Entry not found.")

    def delete(self, rid):
        with self.lock:
            n = len(self.rows)
            self.rows = [r for r in self.rows if r["id"] != rid]
            if len(self.rows) == n:
                raise LogError("Entry not found.")
            self._save()

    def find(self, q="", limit=200, offset=0):
        """Neueste zuerst. q: Suchtext in Call, Name, QTH, Locator, Kanal, Modus, Notiz oder Datum."""
        q = (q or "").strip().lower()
        with self.lock:
            rows = sorted(self.rows, key=lambda r: (r["date"], r["time"], r["id"]), reverse=True)
        if q:
            rows = [r for r in rows if q in " ".join(str(r.get(k, "")) for k in ("date", "call", "name", "qth", "loc", "ch", "mode", "note", "freq")).lower()]
        return len(rows), rows[offset:offset + limit]

    def dupes(self, call, mode=None, hours=24):
        """Gleiches Call (und Modus) in den letzten Stunden schon geloggt? Nur ein Hinweis, kein Verbot."""
        call = clean_call(call)
        lim = time.time() - hours * 3600
        out = []
        with self.lock:
            for r in self.rows:
                if r["call"] != call or (mode and r["mode"] != mode):
                    continue
                try:
                    t = time.mktime(time.strptime(r["date"] + " " + r["time"], "%Y-%m-%d %H:%M")) - time.timezone
                except ValueError:
                    continue
                if t >= lim:
                    out.append(r)
        return out

    # ---------- Export ----------
    def export_csv(self):
        _, rows = self.find("", limit=MAX_RECORDS)
        rows.reverse()
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
        w.writerow(["Date (UTC)", "Time (UTC)", "Call", "Name", "QTH", "Locator", "Channel", "Freq MHz", "Mode", "RST sent", "RST rcvd", "Note", "QSL sent", "QSL rcvd"])
        for r in rows:
            w.writerow([r["date"], r["time"], r["call"], r["name"], r["qth"], r["loc"], r["ch"], r["freq"], r["mode"], r["rst_s"], r["rst_r"], r["note"],
                        "Y" if r["qsl_s"] else "", "Y" if r["qsl_r"] else ""])
        return "﻿" + buf.getvalue()                               # BOM: Excel erkennt UTF-8

    def export_adif(self, station_call="", version=""):
        _, rows = self.find("", limit=MAX_RECORDS)
        rows.reverse()

        def fld(name, val):
            val = _ascii(val)
            return "<%s:%d>%s" % (name, len(val), val) if val else ""
        out = ["AE-5900 Remote logbook export", fld("ADIF_VER", "3.1.4"), fld("PROGRAMID", "AE5900-Remote"), fld("PROGRAMVERSION", version),
               fld("CREATED_TIMESTAMP", time.strftime("%Y%m%d %H%M%S", time.gmtime())), "<EOH>\n"]
        for r in rows:
            mode, sub = ADIF_MODES.get(r["mode"], (r["mode"] if r["mode"] and r["mode"] != "Other" else "", ""))
            parts = [fld("CALL", r["call"]), fld("QSO_DATE", r["date"].replace("-", "")), fld("TIME_ON", r["time"].replace(":", "") + "00"),
                     fld("FREQ", r["freq"]), fld("MODE", mode), fld("SUBMODE", sub), fld("RST_SENT", r["rst_s"]), fld("RST_RCVD", r["rst_r"]),
                     fld("NAME", r["name"]), fld("QTH", r["qth"]), fld("GRIDSQUARE", r["loc"]), fld("COMMENT", r["note"]),
                     fld("STATION_CALLSIGN", clean_call(station_call)),
                     fld("QSL_SENT", "Y" if r["qsl_s"] else ""), fld("QSL_RCVD", "Y" if r["qsl_r"] else "")]
            if r["ch"]:
                parts.append(fld("APP_AE5900_CHANNEL", r["ch"]))
            out.append("".join(p for p in parts if p) + "<EOR>")
        return "\n".join(out) + "\n"
