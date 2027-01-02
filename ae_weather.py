"""Gewitter- und Sturmanzeige unter dem S-Meter. Vorhersagedaten: Open-Meteo.com (CC BY 4.0), ohne API-Key,
kostenlos nur fuer nicht-kommerzielle Nutzung. Das ist eine MODELLVORHERSAGE, keine Blitzortung!"""
import json, re, threading, time, urllib.request

URL = ("https://api.open-meteo.com/v1/forecast?latitude=%.3f&longitude=%.3f"
       "&hourly=weather_code,wind_gusts_10m,cape&forecast_days=2&timeformat=unixtime")
REFRESH, RETRY, STALE = 900, 120, 3600          # Sekunden
GUST_YELLOW, GUST_RED = 50, 75                  # Boeen in km/h
CAPE_YELLOW = 1000                              # J/kg: Luft ist gewitteranfaellig

_lock = threading.Lock()
_cache = {"grid": "", "ok": 0.0, "tried": 0.0, "hourly": None}


def clean_grid(g):
    """Maidenhead-Locator mit 4 oder 6 Stellen, sonst ''."""
    g = str(g or "").strip().upper()
    return g if re.fullmatch(r"[A-R]{2}[0-9]{2}([A-X]{2})?", g) else ""


def grid_to_latlon(g):
    """Mitte des Locator-Feldes."""
    lon = (ord(g[0]) - 65) * 20 - 180 + int(g[2]) * 2
    lat = (ord(g[1]) - 65) * 10 - 90 + int(g[3])
    if len(g) == 6:
        return lat + (ord(g[5]) - 65) / 24 + 1 / 48, lon + (ord(g[4]) - 65) / 12 + 1 / 24
    return lat + 0.5, lon + 1.0


def levels(hourly, now):
    """1 = gruen, 2 = gelb, 3 = rot. Gewitter: rot in den naechsten 2 h, gelb in 3-6 h oder bei hohem CAPE."""
    rows = [(t - now, c or 0, g or 0, e or 0) for t, c, g, e in
            zip(hourly["time"], hourly["weather_code"], hourly["wind_gusts_10m"], hourly["cape"])
            if -3600 < t - now <= 6 * 3600]
    if not rows:
        return None
    thunder = 1
    if any(c >= 95 or e >= CAPE_YELLOW for _, c, _, e in rows):
        thunder = 2
    if any(c >= 95 and dt <= 2 * 3600 for dt, c, _, _ in rows):
        thunder = 3
    gust = max(r[2] for r in rows)
    storm = 3 if gust >= GUST_RED else 2 if gust >= GUST_YELLOW else 1
    return {"thunder": thunder, "storm": storm, "gust": round(gust)}


def _fetch(lat, lon):
    req = urllib.request.Request(URL % (lat, lon), headers={"User-Agent": "AE5900-Remote"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)["hourly"]


def status(grid, now=None):
    """Antwort fuer /api/weather. Ohne brauchbare, frische Daten gibt es KEIN Gruen."""
    grid = clean_grid(grid)
    if not grid:
        return {"configured": False}
    now = now or time.time()
    with _lock:
        if grid != _cache["grid"]:
            _cache.update(grid=grid, ok=0.0, tried=0.0, hourly=None)
        if now - _cache["ok"] >= REFRESH and now - _cache["tried"] >= RETRY:
            _cache["tried"] = now
            try:
                _cache["hourly"] = _fetch(*grid_to_latlon(grid))
                _cache["ok"] = now
            except Exception as e:
                print("Wetter: Abruf fehlgeschlagen:", e)
        res = None
        if _cache["hourly"] and now - _cache["ok"] < STALE:
            try:
                res = levels(_cache["hourly"], now)
            except (KeyError, TypeError) as e:
                print("Wetter: unerwartete Antwort:", e)
        out = {"configured": True, "grid": grid, "valid": bool(res)}
        out.update(res or {})
        return out
