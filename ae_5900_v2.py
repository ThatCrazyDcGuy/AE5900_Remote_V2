# --- Abhaengigkeits-Pruefung: VOR den eigentlichen Imports, damit der Nutzer statt eines Tracebacks eine klare Anweisung bekommt ---
import sys as _sys
import importlib.util as _ilu
_REQUIRED = [  # (Python-Modul, apt-Paket)
    ("flask", "python3-flask"), ("flask_socketio", "python3-flask-socketio"), ("serial", "python3-serial"),
    ("numpy", "python3-numpy"), ("pyaudio", "python3-pyaudio"),
]
_missing = [(m, p) for m, p in _REQUIRED if _ilu.find_spec(m) is None]
if _missing:
    print("\n[ERROR] Missing Python packages / Fehlende Python-Pakete: " + ", ".join(m for m, _ in _missing))
    print("  -> sudo apt install " + " ".join(p for _, p in _missing))
    print("  Or run the installer again / oder den Installer erneut starten:  bash install.sh\n")
    _sys.exit(1)

try:
    import ae_auth          # Zugriffsschutz (Passwort), liegt neben dieser Datei
except ImportError as _e:
    print("\n[ERROR] ae_auth.py is missing or cannot be loaded / ae_auth.py fehlt oder laesst sich nicht laden: %s" % _e)
    print("  -> Please update ALL files of the project (git pull) / Bitte ALLE Dateien des Projekts aktualisieren (git pull)\n")
    _sys.exit(1)
from flask import Flask, render_template, request, jsonify, send_from_directory, Response
import re
try:
    import ae_weather
except ImportError:
    ae_weather = None
from flask_socketio import SocketIO, emit
import serial
import serial.tools.list_ports
import threading
import struct
import time
import json
import os
import numpy as np
import shutil
import tempfile
import pyaudio
import base64
import queue
import ssl

import subprocess
import socket
import sys

app = Flask(__name__)
app.config['SECRET_KEY'] = 'ae5900_super_secret'

socketio = SocketIO(app,
                    async_mode='threading',
                    ping_timeout=25,
                    ping_interval=5,
                    cors_allowed_origins="*",
                    manage_session=False, 
                    logger=False,
                    engineio_logger=False)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config.json")
PORT = '/dev/ttyUSB0'
MODES = ["PA", "CW", "FM", "AM", "USB", "LSB"]

# --- EU CB-FUNK FREQUENZMATRIZEN FUER DEN HAMLIB SYNC // Rest noch hinzufügen nach BETATEST ---
BASE_EU = {"01":"26.965","02":"26.975","03":"26.985","04":"27.005","05":"27.015","06":"27.025","07":"27.035","08":"27.055","09":"27.065","10":"27.075","11":"27.085","12":"27.105","13":"27.115","14":"27.125","15":"27.135","16":"27.155","17":"27.165","18":"27.175","19":"27.185","20":"27.205","21":"27.215","22":"27.225","23":"27.255","24":"27.235","25":"27.245","26":"27.265","27":"27.275","28":"27.285","29":"27.295","30":"27.305","31":"27.315","32":"27.325","33":"27.335","34":"27.345","35":"27.355","36":"27.365","37":"27.375","38":"27.385","39":"27.395","40":"27.405"}
BASE_DE = dict(BASE_EU)
deFM_korrekt = ["26.565","26.575","26.585","26.595","26.605","26.615","26.625","26.635","26.645","26.655","26.665","26.675","26.685","26.695","26.705","26.715","26.725","26.735","26.745","26.755","26.765","26.775","26.785","26.795","26.805","26.815","26.825","26.835","26.845","26.855","26.865","26.875","26.885","26.895","26.905","26.915","26.925","26.935","26.945","26.955"]
for idx, freq in enumerate(deFM_korrekt):
    BASE_DE[str(41 + idx)] = freq
    
BASE_PL_NULL = {}
for ch, f_str in BASE_EU.items():
    BASE_PL_NULL[ch] = f"{float(f_str) - 0.005:.3f}"


#Kanäle 01-40 für den Modus 'UK'
BASE_UK = {}
for i in range(1, 41):
    uk_freq = 27.60125 + (i - 1) * 0.010
    BASE_UK[str(i).zfill(2)] = f"{uk_freq:.5f}"



bandMatrices = {"EU": BASE_EU, "DE": BASE_DE, "UK": BASE_UK, "PL": BASE_PL_NULL, "IN": BASE_EU, "EC": BASE_EU, "VFO": BASE_EU}


# === NEU: GLOBALER CODES-SCHLÜSSEL FÜR ALLE THREADS UND EMULATIONEN ===
key_codes = {'0':'01', '1':'02', '2':'03', '3':'04', '4':'05', '5':'06', '6':'07', '7':'08', '8':'09', '9':'0A'}



# --- AUDIO CONFIG ---
CLAR_STEP_TIMEOUT = 5.5   # s - Server-seitiger Ablauf des Clarifier-Schritts (der Browser setzt nach 5 s selbst zurueck, hier kleine Reserve)
SW_SCAN_GRACE_SECONDS = 3.0  # NEU: Gnadenfrist fuer S-SCAN/MW nach Signalverlust, bevor weitergesucht wird
STEP_INTERVAL_SECONDS = 4.0  # NEU: fester Takt fuer den "Kanal-Blaetterer" (Longpress S-SCAN/MW) - ignoriert die Rauschsperre komplett, reines Weiterschalten zum Nebenbei-Mithoeren
stream_rx = None
stream_tx = None

# NEU: Abtastrate der RX-Capture-Streams ist jetzt einstellbar (Setup & Sync -> config.json).
# Chunk-Groesse und Anzahl der FFT-Bins werden aus der Rate abgeleitet, damit Chunk-Dauer (~22 ms)
# und der dargestellte Frequenzbereich des Wasserfalls (~0-5,5 kHz) bei jeder Rate gleich bleiben.
VALID_AUDIO_RATES = (16000, 22050, 24000, 32000, 44100, 48000)

def compute_audio_params(rate):
    chunk = 512 if rate <= 32000 else 1024
    bins = int(round(5500.0 * chunk / rate))
    bins = max(32, min(chunk // 2, bins))
    return chunk, bins

def _read_boot_audio_rate():
    # setup_audio() laeuft beim Import, BEVOR das radio-Objekt (und damit die Config) existiert -
    # darum hier die Rate direkt aus der config.json lesen.
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                r = int(json.load(f).get("webaudio_rate", 22050))
            if r in VALID_AUDIO_RATES:
                return r
    except Exception:
        pass
    return 22050

AUDIO_RATE = _read_boot_audio_rate()
CHUNK, FFT_BINS = compute_audio_params(AUDIO_RATE)

audio_stream_lock = threading.Lock()  # schuetzt read() im Worker gegen das Neu-Oeffnen der Streams bei Rate-Wechsel
_pa_rx = None
_pa_tx = None

def _open_capture_streams(rate, chunk):
    global stream_rx, stream_tx, _pa_rx, _pa_tx
    os.environ['PULSE_PROP'] = 'node.description="AE_RX" node.name="AE_RX"'
    if _pa_rx is None: _pa_rx = pyaudio.PyAudio()
    stream_rx = _pa_rx.open(format=pyaudio.paInt16, channels=1, rate=rate, input=True, frames_per_buffer=chunk)

    os.environ['PULSE_PROP'] = 'node.description="AE_TX" node.name="AE_TX"'
    if _pa_tx is None: _pa_tx = pyaudio.PyAudio()
    stream_tx = _pa_tx.open(format=pyaudio.paInt16, channels=1, rate=rate, input=True, frames_per_buffer=chunk)

    os.environ.pop('PULSE_PROP', None)

def setup_audio():
    global AUDIO_RATE, CHUNK, FFT_BINS
    try:
        _open_capture_streams(AUDIO_RATE, CHUNK)
        print(f"--- Audio-Streams AE_RX und AE_TX bereit ({AUDIO_RATE} Hz, CHUNK={CHUNK}, FFT_BINS={FFT_BINS}) ---")
    except Exception as e:
        print(f"Audio-Setup Fehler bei {AUDIO_RATE} Hz: {e}")
        os.environ.pop('PULSE_PROP', None)
        if AUDIO_RATE != 22050:
            # Sicherheitsnetz: eine in der config.json gespeicherte, von der Hardware nicht
            # unterstuetzte Rate darf nicht dazu fuehren, dass die App ganz ohne Audio startet.
            try:
                AUDIO_RATE = 22050
                CHUNK, FFT_BINS = compute_audio_params(AUDIO_RATE)
                _open_capture_streams(AUDIO_RATE, CHUNK)
                print("--- Fallback: Audio-Streams mit 22050 Hz geoeffnet ---")
            except Exception as e2:
                print(f"Audio-Setup Fallback fehlgeschlagen: {e2}")

def reopen_audio_streams(new_rate):
    """Oeffnet die beiden Capture-Streams live mit einer neuen Rate (Wechsel in Setup & Sync).
    Gibt True bei Erfolg zurueck. Bei Fehler wird die alte Rate wiederhergestellt."""
    global stream_rx, stream_tx, AUDIO_RATE, CHUNK, FFT_BINS
    if new_rate == AUDIO_RATE:
        return True
    if not audio_stream_lock.acquire(timeout=3.0):
        print("[AUDIO] Rate-Wechsel abgebrochen: Audio-Worker antwortet nicht (Lock-Timeout).")
        return False
    ok = False
    try:
        for s in (stream_rx, stream_tx):
            try:
                s.stop_stream()
                s.close()
            except Exception:
                pass
        stream_rx = None
        stream_tx = None
        try:
            chunk, bins = compute_audio_params(new_rate)
            _open_capture_streams(new_rate, chunk)
            AUDIO_RATE, CHUNK, FFT_BINS = new_rate, chunk, bins
            print(f"[AUDIO] Capture-Streams mit {new_rate} Hz neu geoeffnet (CHUNK={chunk}, FFT_BINS={bins}).")
            ok = True
        except Exception as e:
            print(f"[AUDIO] Rate-Wechsel auf {new_rate} Hz fehlgeschlagen: {e} - stelle {AUDIO_RATE} Hz wieder her.")
            os.environ.pop('PULSE_PROP', None)
            try:
                _open_capture_streams(AUDIO_RATE, CHUNK)
            except Exception as e2:
                print(f"[AUDIO] Wiederherstellung fehlgeschlagen: {e2}")
    finally:
        audio_stream_lock.release()
    # Der PipeWire-Patcher ist ein Einmal-Lauf und erkennt die Streams an der Rate - nach dem
    # Neu-Oeffnen muss er also erneut laufen, sonst haengen die neuen Streams an den falschen Quellen.
    threading.Thread(target=auto_patch_streams, kwargs={"delay": 1.5}, daemon=True).start()
    return ok

setup_audio()

# =========================================================================
# NEU: DIREKTER MIKROFON-AUSGABE-STREAM (ersetzt den Mumble-Bot-Umweg)
# Statt Browser-Audio ueber Mumble zu leiten (Protokoll-Inkompatibilitaeten
# zwischen der unmaintained pymumble_py3 und einem moderneren Mumble-Server
# fuehrten zu wiederholten, stillen Verbindungsabbruechen), spielt dieser
# Stream das vom Browser kommende PCM direkt ueber PyAudio aus - genau wie im
# eigenen, unfertigen Direct-Audio-Gateway-Prototyp. Kein Mumble mehr im
# Sende-Pfad noetig, kein Protokoll-Gerangel.
# =========================================================================
mic_tx_queue = queue.Queue(maxsize=30)
mic_tx_stream = None
svox_gate_closed = False   # Software-VOX: Mikrofon-Audio zurueckhalten, bis PTT wirklich steht

_mic_tx_leftover = bytearray()

def flush_mic_tx():
    """Aufgestautes Sende-Audio verwerfen (nach jedem Loslassen der PTT, beim Starten und Stoppen von FreeDV).
    Was nach dem Loslassen noch wartet, wuerde ohnehin nicht mehr gesendet, sondern nur Verzoegerung erzeugen."""
    while not mic_tx_queue.empty():
        try: mic_tx_queue.get_nowait()
        except queue.Empty: break
    _mic_tx_leftover.clear()

def _mic_tx_callback(in_data, frame_count, time_info, status):
    # NEU: echter Zwischenpuffer statt Abschneiden. Die Browser-Pakete (8192 Samples, wegen der
    # Paket-Rate-Drosselung gegen "Too many packets") sind 4x groesser als ein einzelner
    # Ausgabe-Aufruf (2048 Frames) braucht - ohne Puffer wurden bisher 75% jedes Pakets
    # stillschweigend verworfen ("zerhackt"). Jetzt wird der Rest fuer die naechsten Aufrufe
    # aufgehoben, bis er komplett abgespielt ist.
    global _mic_tx_leftover
    try:
        needed = frame_count * 2
        if svox_gate_closed:
            return (b'\x00' * needed, pyaudio.paContinue)
        while len(_mic_tx_leftover) < needed:
            try:
                chunk = mic_tx_queue.get_nowait()
            except queue.Empty:
                break
            _mic_tx_leftover.extend(chunk)
        if len(_mic_tx_leftover) >= needed:
            out = bytes(_mic_tx_leftover[:needed])
            del _mic_tx_leftover[:needed]
        else:
            out = bytes(_mic_tx_leftover) + b'\x00' * (needed - len(_mic_tx_leftover))
            _mic_tx_leftover.clear()
        return (out, pyaudio.paContinue)
    except Exception:
        return (b'\x00' * (frame_count * 2), pyaudio.paContinue)

def setup_mic_tx_stream():
    global mic_tx_stream
    if mic_tx_stream is not None:
        return True
    try:
        # NEU: eigener PipeWire-Name (wie bei AE_RX/AE_TX) - vorher lief dieser Stream namenlos auf
        # dem Standard-Ausgabegeraet. Falls das zufaellig dasselbe Geraet ist, dessen Monitor schon
        # fuers Zuhoeren (stream_rx/stream_tx) abgegriffen wird, entsteht eine Software-Rueckkopplung
        # (verzoegertes Selbst-Hoeren, ganz ohne HF). Mit eigenem Namen laesst sich das in pavucontrol
        # gezielt trennen/pruefen.
        os.environ['PULSE_PROP'] = 'node.description="AE_MIC_TX" node.name="AE_MIC_TX"'
        pa_mic_tx = pyaudio.PyAudio()
        mic_tx_stream = pa_mic_tx.open(
            format=pyaudio.paInt16, channels=1, rate=48000, output=True,
            frames_per_buffer=2048, stream_callback=_mic_tx_callback
        )
        os.environ.pop('PULSE_PROP', None)
        print("[MIC] Direkter Mikrofon-Ausgabe-Stream 'AE_MIC_TX' (48kHz) bereit.")
        return True
    except Exception as e:
        os.environ.pop('PULSE_PROP', None)
        print(f"[MIC WARNUNG] Konnte Mikrofon-Ausgabe-Stream nicht oeffnen: {e}")
        mic_tx_stream = None
        return False

# --- AUDIO-ROLLEN: die USB-Soundkarte nach ROLLE finden, nicht nach Hersteller- oder Profilname -------------------
# Frueher suchte der Patcher fest nach "analog-stereo.monitor" und "mono-fallback" - das trifft nur Karten, die sich
# so melden (z.B. C-Media mit Mono-Eingang). Jetzt: ein USB-Geraet, das AUSGABE (sink) und AUFNAHME-Eingang (source)
# derselben Karte hat. Daraus ergeben sich die drei Rollen: Ausgabe (zum Funkgeraet), deren Monitor (RX-Wasserfall beim
# Senden) und Aufnahme-Eingang (Empfangsaudio vom Funkgeraet). Die alten Namen bleiben als Rueckfall fuer Nicht-USB-Karten.
_roles_cache = {"t": 0.0, "v": None, "busy": False}

def _pactl_names(kind):
    """[(index, name), ...] aus 'pactl list short <kind>' (Spalten: Index, Name, Treiber, Spec, Zustand)."""
    try:
        out = subprocess.run(["pactl", "list", "short", kind], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return []
    return [(p[0], p[1]) for p in (l.split() for l in out.splitlines()) if len(p) >= 2]

def find_audio_roles(match=""):
    """Gibt {'card','sink','input','monitor','via'} zurueck oder None, wenn keine passende Karte da ist.
    match: optionaler Namensteil (nur noetig bei mehreren USB-Audiogeraeten, z.B. Headset + Funkkarte)."""
    sinks = _pactl_names("sinks")
    sources = _pactl_names("sources")
    source_names = [n for _, n in sources]
    cards = []
    for sink in (n for _, n in sinks if n.startswith("alsa_output.usb")):
        key = sink[len("alsa_output."):].rsplit(".", 1)[0]          # z.B. 'usb-C-Media_..._USB_Audio_Device-00'
        for inp in (n for n in source_names if n.startswith("alsa_input.usb")):
            if inp[len("alsa_input."):].rsplit(".", 1)[0] == key and (sink + ".monitor") in source_names:
                cards.append({"card": key, "sink": sink, "input": inp, "monitor": sink + ".monitor", "via": "USB-Rollen"})
    if match:
        wanted = [c for c in cards if match.lower() in c["card"].lower()]
        if wanted:
            cards = wanted
    if cards:
        return cards[0]
    # Rueckfall (z.B. I2S-Codec-HATs): die frueher fest eingebauten Namen
    mon = next((n for n in source_names if "analog-stereo.monitor" in n.lower()), None)
    inp = next((n for n in source_names if "mono-fallback" in n.lower() and "monitor" not in n.lower()), None)
    snk = next((n for _, n in sinks if "analog-stereo" in n.lower()), None)
    if mon and inp:
        return {"card": "(ohne USB-Namen)", "sink": snk, "input": inp, "monitor": mon, "via": "alte Standardnamen"}
    return None

def get_audio_roles(fresh=False, max_age=30.0):
    """Zwischengespeicherte Rollen. fresh=True oder allererster Aufruf: sofort neu suchen; sonst nach max_age im
    Hintergrund auffrischen (der Aufrufer wartet nie auf pactl - wichtig z.B. beim Roger-Beep nach dem Senden)."""
    try:
        match = radio.config.get("audio_card_match", "")
    except Exception:
        match = ""
    if fresh or _roles_cache["t"] == 0.0:
        v = find_audio_roles(match)
        _roles_cache.update(t=time.time(), v=v)
        return v
    if time.time() - _roles_cache["t"] > max_age and not _roles_cache["busy"]:
        _roles_cache["busy"] = True
        def _bg():
            try:
                _roles_cache.update(t=time.time(), v=find_audio_roles(match))
            finally:
                _roles_cache["busy"] = False
        threading.Thread(target=_bg, daemon=True).start()
    return _roles_cache["v"]

def audio_sink_name():
    """Ausgabegeraet fuer Roger-Beep, CQ usw. (frueher fest 'mono-fallback'); ohne erkannte Karte wie bisher."""
    r = get_audio_roles()
    return r["sink"] if r and r.get("sink") else "mono-fallback"

def auto_patch_streams(delay=6):
    time.sleep(delay) 
    try:
        print("[AUTOMATISCHER PIPEWIRE-WEICHENSTELLER GESTARTET]")
        roles = get_audio_roles(fresh=True)
        if not roles:
            print("[AUDIO-ROUTING] Keine passende USB-Soundkarte gefunden (gesucht: ein USB-Geraet mit Ausgabe UND Aufnahme-Eingang). "
                  "Zuordnung uebersprungen - 'pactl list short sources' zeigt, was vorhanden ist.")
            return
        print(f"[AUDIO-ROUTING] Karte: {roles['card']} (erkannt ueber {roles['via']}) | RX-Monitor: {roles['monitor']} | Eingang: {roles['input']}")

        # Die beiden Python-Capture-Streams werden an der aktuell konfigurierten Rate erkannt - und nur in der Liste
        # der Capture-Streams (source-outputs), damit z.B. der Mikrofon-Ausgabestream (48 kHz) nicht mitgezaehlt wird.
        python_node_ids = []
        res_so = subprocess.run(["pactl", "list", "short", "source-outputs"], capture_output=True, text=True).stdout
        rate_tag = f"{AUDIO_RATE}hz"
        for line in [l.strip() for l in res_so.split('\n') if l.strip()]:
            parts = line.split()
            if len(parts) >= 2 and rate_tag in line.lower():
                node_id = parts[0]
                if node_id.isdigit() and node_id not in python_node_ids:
                    python_node_ids.append(node_id)

        if len(python_node_ids) < 2:
            print(f"[AUDIO-ROUTING] Nur {len(python_node_ids)} Capture-Stream(s) mit {AUDIO_RATE} Hz gefunden (erwartet: 2) - nichts verschoben.")
            return

        rx_node = str(python_node_ids[0])
        tx_node = str(python_node_ids[1])
        subprocess.run(["pactl", "move-source-output", rx_node, roles["monitor"]], check=False)
        subprocess.run(["pactl", "move-source-output", tx_node, roles["input"]], check=False)

        mumble_source = "Mumble:output_FL"
        res_links = subprocess.run(["pw-link", "-i"], capture_output=True, text=True).stdout
        python_ports = [l.strip() for l in res_links.split('\n') if "python" in l.lower() or "alsa_capture" in l.lower()]
        if len(python_ports) >= 2:
            target = python_ports[1]
            subprocess.run(["pw-link", mumble_source, target], check=False)
        print("[SYSTEM-WEICHE PERFEKT REBOOT-SICHER EINGESTELLT]")
    except Exception as e:
        print(f"Patch-Fehler in auto_patch_streams: {e}")


class RadioInterface:
    def __init__(self):
        self.load_config()
        self.lock = threading.Lock()
        self.is_tx = False
        self.menu_depth = 0         # Menuetiefe: MENU_ENTER zaehlt hoch, MENU_BACK runter, BACK auf Tiefe 0 schliesst das Menue
        self.pkey_busy = False
        self.menu_until = 0.0       # Geraete-Menue per WebUI offen bis (Zeitstempel); 0 = zu
        self.tx_owner = None        # Client-ID des Browsers, der gerade sendet (None = unbekannt/Fremdprogramm)
        self.is_rx = False
        self.is_device_sending = False
        self.svox_active = False
        self.force_rx = False
        self.is_scanning = False
        self.sw_scan_active = False
        self.sw_step_active = False  # NEU: "Kanal-Blaetterer" (Longpress S-SCAN) - stur, ignoriert Rauschsperre
        self.ptt_start_time = 0
        self.key_buffer = ""
        self.scan_dir = 1 
        self.ignore_until = 0 
        self.audio_mute = False
        self.macro_active = False
        # --- NEU: CQ-REC WARTET AUF SPEICHERN/ABBRECHEN, BEVOR DIE ALTE AUFNAHME UEBERSCHRIEBEN WIRD ---
        self.cq_rec_pending = False
        self.current_ch = self.config.get("last_ch", 1)
        self.mode_idx = self.config.get("last_mode", 2)
        self.config["bt_mac_address"] = self.config.get("bt_mac_address", "00:00:00:00:00:00")
        self.key_input_start_time = 0
        self.last_ptt_release_time = 0
        self.squelch_timeout_until = 0.0
        self.asq_timeout_until = 0.0
        self.mute_timeout_until = 0.0
        self.start_digimode_gateway()
        
        # --- NEU: SPEICHER FÜR DEN AKTUELLEN VFO-ZUSTAND ---
        self.vfo_freq = self.config.get("vfo_freq", 27555000)
        self.vfo_step = self.config.get("vfo_step", 1000)
        self.owrx_rssi_live = 0
        self.rssi_s0_voltage_val = 62    # Der rohe Wert vom ESP32, wenn die Albrecht S0 anzeigt (~0.05V)
        self.rssi_max_voltage_val = 4020 # Der rohe Wert vom ESP32, wenn die Albrecht S9+30 anzeigt (~3.00V)
        
        try:
            mac = self.config.get("bt_mac_address", "00:00:00:00:00:00")
            if mac and mac != "00:00:00:00:00:00":
                subprocess.run(["sudo", "rfcomm", "release", "rfcomm0"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.Popen(["sudo", "rfcomm", "bind", "rfcomm0", mac, "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print(f"[BLUETOOTH INIT] Automatische Brücke zu {mac} initiiert.")
            else:
                print("[BLUETOOTH INIT] Keine gültige MAC-Adresse hinterlegt. Überspringe automatischen Bind.")
        except Exception as e:
            print(f"[BLUETOOTH INIT] Fehler beim System-Bind: {e}")
        # =========================================================================

        threading.Thread(target=self.hamlib_emulator_task, daemon=True).start()
        threading.Thread(target=self.sync_radio_to_hamlib_loop, daemon=True).start()

        detected_port = None
        try:
            ports = list(serial.tools.list_ports.comports())
            for p in ports:
                p_desc = str(p.description).upper()
                p_dev = str(p.device).upper()
                if "FT232" in p_desc or "FTDI" in p_desc or "USB" in p_dev:
                    print(f"-> TREFFER: Albrecht-Wandler auf Port {p.device} lokalisiert!")
                    detected_port = p.device
                    break
        except Exception as e:
            print(f"HARDWARE-CHECK FEHLER: {e}")

        if not detected_port:
            detected_port = PORT
            print(f"-> Fallback auf Standard-Port: {detected_port}")

        try:
            self.ser = serial.Serial(detected_port, 115200, timeout=0.01)
            print(f"--- AE5900 Master-Emulator ONLINE auf {detected_port} ---")
            threading.Thread(target=self.heartbeat_task, daemon=True).start()
            threading.Thread(target=self.listen_loop, daemon=True).start()
        except Exception as e:
            self.ser = None
            print(f"--- SIMULATIONS-MODUS AKTIV: Kein Funkgeraet an {detected_port} ---")

    # --- Modus-Index mit Zeitstempel der letzten Aenderung (Grundlage fuer die Echo-Erkennung bei Hamlib 'M') ---
    @property
    def mode_idx(self):
        return self._mode_idx

    @mode_idx.setter
    def mode_idx(self, value):
        if getattr(self, '_mode_idx', None) != value:
            self._mode_changed_at = time.time()
        self._mode_idx = value

    def next_mode_idx(self, idx):
        """Welcher Modus folgt auf einen Druck der Mode-Taste? Gleiche Regeln wie beim 'M'-Befehl der Oberflaeche:
        DE ab Kanal 41 und EC nur FM<->PA, sonst Rotation mit optional uebersprungenem PA bzw. CW."""
        band = self.config.get("current_band", "EU")
        if (band == "DE" and self.current_ch > 40) or band == "EC":
            return MODES.index("PA") if MODES[idx].upper() == "FM" else MODES.index("FM")
        n = (idx + 1) % len(MODES)
        for _ in range(len(MODES)):
            m = MODES[n].upper()
            if (self.config.get("skip_pa", False) and m == "PA") or (self.config.get("skip_cw", False) and m == "CW"):
                n = (n + 1) % len(MODES)
                continue
            break
        return n

    def mode_click_steps(self, old_idx, new_idx):
        """Anzahl Tastendruecke von old_idx nach new_idx unter Beruecksichtigung der Rotationsregeln; None = nicht erreichbar."""
        idx = old_idx
        for steps in range(1, len(MODES) + 1):
            idx = self.next_mode_idx(idx)
            if idx == new_idx:
                return steps
        return None

    def cat_set_mode(self, raw_mode, echo_guard=True):
        """Hamlib 'M <mode>': liefert die Anzahl noetiger Tastendruecke (0 = nichts zu tun) und aktualisiert den Modus.
        - CWR/NFM/PKTFM werden wie CW bzw. FM behandelt (OpenWebRX meldet CW als 'CWR').
        - Echo-Schutz: Meldet Hamlib kurz nach einer Modus-Aenderung 'FM', waehrend das Geraet auf PA steht, ist das nur der
          Rueckwurf der FM-Meldung fuer PA (Hamlib kennt kein PA) - dann KEINE Tastendruecke (sonst springt das Geraet weiter)."""
        target = {"NFM": "FM", "PKTFM": "FM", "CWR": "CW"}.get(raw_mode.upper(), raw_mode.upper())
        if target not in MODES:
            return 0
        new_idx = MODES.index(target)
        old_idx = self.mode_idx
        if new_idx == old_idx:
            return 0
        if echo_guard and target == "FM" and MODES[old_idx] == "PA" and time.time() - getattr(self, '_mode_changed_at', 0) < 5.0:
            print("[CAT-PROXY] Echo 'M FM' bei PA ignoriert (keine Klicks).")
            return 0
        steps = self.mode_click_steps(old_idx, new_idx)
        if steps is None:
            print(f"[CAT-PROXY] Modus {target} ist mit den aktuellen Rotationsregeln nicht erreichbar - ignoriert.")
            return 0
        print(f"[CAT-PROXY] Modus-Wechsel von {MODES[old_idx]} zu {target} erfordert {steps} Klicks.")
        self.mode_idx = new_idx
        self.save_config()
        return steps

    def load_config(self):
        default = {
            "ptt_timeout": 300, "conn_timeout": 30, "last_ch": 1, "last_mode": 2, "skip_pa": False, "skip_cw": False,
            "p1_label": "(/)", "p2_label": "(/)", "p3_label": "(/)", "p4_label": "(/)",
            "scan_speed": 0.5, "scan_ignore": "", "wx_grid": "", "fft_rx_gain": 25000, "fft_tx_gain": 55000, "fft_rx_gate": 40000,
            "vox_enabled": False, "mute_enabled": False, "asq_enabled": False, "asq_memory": False,
            "clar_step": "STEP", "clar_offsets": {str(ch).zfill(2): 0 for ch in range(1, 41)},
            "ptt_hotkey": "F6", "current_beep": "None", "roger_beep_enabled": True, "max_sq_steps": 80, 
            "max_asq_steps": 9, "current_sq_level": 0, "current_asq_level": 1, "full_sync_active": False,
            "bt_mac_address": "00:00:00:00:00:00",
            "smeter_source": "esp32",   # "esp32" (Hardware-Mod, Bluetooth) | "sdr" (RTL-SDR-Dongle) | "owrx" (lokales OpenWebRX) | "off"
            "esp_floor": 60,            # ESP32: Wert (0-100, wie vom ESP gesendet) bei dem die Anzeige 0 % zeigt (Eichung)
            "esp_full": 98,             # ESP32: Wert (0-100) bei dem die Anzeige 100 % zeigt (Eichung)
            "sdr_gain": "30",           # Tuner-Gain in dB oder "auto"
            "sdr_floor_db": -60.0,      # Pegel (dBFS) bei dem die Anzeige 0 % zeigt (Eichung)
            "sdr_full_db": -20.0,       # Pegel (dBFS) bei dem die Anzeige 100 % zeigt (Eichung)
            "sdr_smooth": 0.5,          # Glaettung des S-Meters (0.05 traege ... 1.0 = keine Glaettung)
            "owrx_smooth": 0.3,
            "owrx_addr": "127.0.0.1:8073",  # OpenWebRX fuer das S-Meter (Quelle "owrx"), nur Host:Port
            "svox_sens": 50,            # Software-VOX: Empfindlichkeit 0-100 (hoeher = empfindlicher)
            "svox_hang_ms": 800,        # Software-VOX: Nachlauf nach Sprachende
            "svox_block_rx": True,      # Software-VOX: nicht ausloesen, solange ein Signal empfangen wird
            "svox_ver": 1,
            "tr_enable": False,         # T/R-Umschalter (ESP32-C3 + Relais, erdet beim Senden den SDR-Zweig)
            "tr_lead_ms": 50,           # Vorlauf: so lange wartet das Programm nach der Bestaetigung des ESP, bevor PTT gesetzt wird
            "tr_hold_ms": 50,           # Nachlauf: so lange nach dem Loslassen von PTT bleibt der SDR-Zweig noch geerdet
            "tr_port": "",              # leer = automatisch (Espressif-USB-Geraet), sonst z. B. /dev/ttyACM0
            "wf_owrx_addr": "127.0.0.1:8073",  # OpenWebRX fuer den HF-Wasserfall (darf ein anderes sein), nur Host:Port
            "owrx_floor_db": -85.0,     # OpenWebRX-S-Meter-Pegel (dB) bei 0 %
            "owrx_full_db": -30.0,      # OpenWebRX-S-Meter-Pegel (dB) bei 100 %
            "webaudio_enabled": False,
            # NEU: WebAudio-Feintuning (Setup & Sync) - liegt wie alle anderen Einstellungen in der
            # config.json und gilt damit geraeteuebergreifend fuer alle Browser.
            "webaudio_rate": 22050,          # Abtastrate der RX-Capture-Streams UND der Browser-Wiedergabe (Hz)
            "webaudio_buffer_ms": 200,       # Ziel-Puffer (Jitter-Puffer) im Browser in ms
            "webaudio_buffer_max_ms": 600,   # harte Obergrenze: darueber wird alter Rueckstau verworfen
            "webaudio_drift_permille": 5,    # max. Tempo-Korrektur zum Halten des Ziel-Puffers (5 = 0,5%), 0 = aus
            "scroll_interval_s": 4.0,         # NEU: Takt des Kanal-Blaetterers (Longpress S-SCAN/MW) in Sekunden
            "cam_enabled": False,            # NEU: Kamera (Monitoring) in Setup & Sync - aus = kein ffmpeg, kein Netzwerkverkehr
            "cam_dev": "",                   # "" = erste gefundene USB-Webcam
            "cam_res": "640x480",
            "cam_read": False,               # "Display read allowed": Server darf das Geraetemenue bedienen und per Kamera lesen
            "cam_fps": 10,
            "cam_hflip": False,
            "cam_vflip": False,
            "wf_enabled": False,             # NEU: HF-Wasserfall (nur mit S-Meter-Quelle "sdr") - aus = keine FFT, kein Verkehr
            "wf_span_khz": 60,               # Gesamtbreite des Fensters um den Kanal in kHz (40 / 60 / 100 / 200 / 300 / 400)
            "wf_tx": False,                  # Dongle auch waehrend des Sendens weiterlesen (nur mit eigener Empfangsantenne!)
            "audio_card_match": "",          # NEU: nur bei MEHREREN USB-Audiogeraeten: Teil des Kartennamens (z.B. "C-Media"), die verwendet werden soll
            
            # --- NEU: VFO DEFAULTS FÜR DEN HARDWARE-SYNC ---
            "vfo_freq": 27555000,      # Default Startfrequenz in Hz (27.555 MHz)
            "vfo_step": 1000,          # Default Schrittweite (1 kHz)
            

            "current_band": "EU",
            "last_cb_band": "EU",            # zuletzt benutztes Kanalband (Laendercode) - Ziel beim Rueckwechsel von VFO zu Kanal
            "backup_mode_idx": 2,
            

            "active_p_block": "voice",
            "cust_lbl_1": "CUST 1",
            "cust_lbl_2": "CUST 2",
            "cust_lbl_3": "CUST 3",
            "cust_lbl_4": "CUST 4",
            "cust_cmd_1": "",
            "cust_cmd_2": "",
            "cust_cmd_3": "", 
            "cust_cmd_4": ""
        }
        
        beep_dir = os.path.join(SCRIPT_DIR, "beeps")
        if not os.path.exists(beep_dir):
            try: os.makedirs(beep_dir)
            except: pass

        self.beeps_list = []
        if os.path.exists(beep_dir):
            try: self.beeps_list = [f for f in os.listdir(beep_dir) if f.lower().endswith('.wav')]
            except: pass

        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f: 
                    disk_config = json.load(f)
                    if "clar_offset" in disk_config and "clar_offsets" not in disk_config:
                        old_val = disk_config["clar_offset"]
                        disk_config["clar_offsets"] = {str(ch).zfill(2): 0 for ch in range(1, 41)}
                        disk_config["clar_offsets"][str(disk_config.get("last_ch", 1)).zfill(2)] = int(old_val)
                    if "clar_offsets" not in disk_config: disk_config["clar_offsets"] = default["clar_offsets"]
                    if "svox_ver" not in disk_config:
                        # Aus einer aelteren Version: "vox_enabled" war dort der VOX des Funkgeraets, jetzt die Software-VOX. Sie startet aus.
                        if disk_config.get("vox_enabled"):
                            print("[VOX] Hinweis: Die VOX des Funkgeraets wird nicht mehr benutzt. Falls sie im Menue des AE-5900 noch an ist, dort ausschalten.")
                        disk_config["vox_enabled"] = False
                        disk_config["svox_ver"] = 1
                    self.config = {**default, **disk_config}
            except: self.config = default
        else: self.config = default

    def save_config(self):
        self.config["last_ch"] = self.current_ch
        self.config["last_mode"] = self.mode_idx
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f: 
                json.dump(self.config, f, indent=4)
                f.flush()
                os.fsync(f.fileno())
        except Exception as e: print(f"Schreibfehler: {e}")

    # =========================================================================
    # PROXY & SYNC ENGINE 
    # =========================================================================
    def f_block_reason(self):
        """Grund, warum jetzt keine Frequenz getippt werden darf (None = frei)."""
        if self.is_tx:
            return "Radio transmits"
        if self.config.get("lock_enabled", False):
            return "key lock is active"
        try:
            if self.pkey_busy or menu_is_open():
                return "radio menu is open or busy"
        except NameError:
            pass
        return None

    def hamlib_emulator_task(self):
        try:
            import subprocess
            subprocess.Popen([
                "rigctld", "-m", "1", "-t", "4533", "-T", "127.0.0.1"
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print("[HAMLIB] Offizielles Hintergrund-Rig auf Port 4533 gezündet.")
        except Exception as e: 
            print(f"Hintergrund-Rig Fehler: {e}")

        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind(("0.0.0.0", 4532))
            server.listen(5)
            print("=== SPERRFREIER COMBINED CAT PROXY ON PORT 4532 ===")
        except Exception as e: 
            return

        while True:
            try:
                client_sock, addr = server.accept()
                threading.Thread(target=self.handle_hamlib_client, args=(client_sock,), daemon=True).start()
            except: 
                break

    def forward_to_real_hamlib(self, command):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.connect(("127.0.0.1", 4533))
            s.sendall(command.encode('utf-8'))
            response = s.recv(4096)
            s.close()
            return response
        except: 
            return b"RPRT -1\n"

    def sync_radio_to_hamlib_loop(self):
        """Pusht jede Änderung am Funkgerät/WebUI direkt in den Wasserfall"""
        last_ch = None
        last_mode = None
        while True:
            try:
                # NEU: Wir sichern den Zugriff ab, damit sich API-Schreiben und Hamlib-Sync nicht blockieren
                with self.lock:
                    c_band = self.config.get("current_band", "EU")
                    matrix = bandMatrices.get(c_band, BASE_EU)
                    ch_str = str(self.current_ch).zfill(2)
                    
                    mhz = matrix.get(ch_str, "26.965")
                    hz_val = int(float(mhz) * 1_000_000)
                    
                    c_mode = MODES[self.mode_idx].upper()
                    h_mode = "FM" if c_mode in ["FM", "PA"] else ("AM" if c_mode == "AM" else c_mode)
                    
                    if self.current_ch != last_ch or self.mode_idx != last_mode:
                        self.forward_to_real_hamlib(f"F {hz_val}\n")
                        pb = "2400" if "SB" in h_mode else "0"
                        self.forward_to_real_hamlib(f"M {h_mode} {pb}\n")
                        last_ch = self.current_ch
                        last_mode = self.mode_idx
            except Exception as e:
                print(f"[HAMLIB SYNC ERROR] {e}")
            time.sleep(0.5)

    def handle_hamlib_client(self, client_socket):
        client_socket.settimeout(None)
        buffer = ""
        ptt_here = False            # diese Verbindung hat PTT (T 1) gesetzt
        while True:
            try:
                data = client_socket.recv(1024).decode('utf-8', errors='ignore')
                if not data: 
                    break
                buffer += data
                
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    cmd = line.strip()
                    if not cmd: 
                        continue
                    
                    clean_cmd = cmd.lstrip('+').strip()
                    print(f"[CAT-PROXY RX] Empfange Befehl: '{clean_cmd}'")
                    
                    handled = False
                    
                    # === 1. FREQUENZ ABFRAGEN (f) MULTINORM & VFO ===
                    if clean_cmd == 'f' or clean_cmd.startswith('get_freq'):
                        c_band = self.config.get("current_band", "EU")
                        
                        # --- NEU: WENN IM VFO-MODUS, GEBE DIE EXAKTE FREQUENZ AUS DEM RAM ZURÜCK ---
                        if c_band == "VFO":
                            hz_val = self.vfo_freq
                        else:
                            c_mode = MODES[self.mode_idx].upper()
                            if c_band == "PL" and c_mode in ["USB", "LSB"]:
                                matrix = BASE_EU
                            elif c_band == "UK" and c_mode == "UK":
                                matrix = BASE_UK
                            else:
                                matrix = bandMatrices.get(c_band, BASE_EU)
                                
                            ch_str = str(self.current_ch).zfill(2)
                            mhz = matrix.get(ch_str, "26.965")
                            hz_val = int(round(float(mhz) * 1_000_000))
                        
                        resp = f"\\get_freq\n{hz_val}\n" if '\\' in line else f"{hz_val}\n"
                        client_socket.sendall(resp.encode('utf-8'))
                        handled = True

                    # === 2. MODULATION ABFRAGEN (m) ===
                    elif clean_cmd == 'm' or clean_cmd.startswith('get_mode'):
                        c_mode = MODES[self.mode_idx].upper()
                        h_mode = "FM" if c_mode in ["FM", "PA"] else ("AM" if c_mode == "AM" else c_mode)
                        pb = "2400" if "SB" in h_mode else ("8000" if h_mode == "AM" else "15000")
                        
                        resp = f"\\get_mode\n{h_mode}\n{pb}\n" if '\\' in line else f"{h_mode}\n{pb}\n"
                        client_socket.sendall(resp.encode('utf-8'))
                        handled = True

                    # === 3. MODULATION SETZEN (M) WITH STEP-COMPENSATION ===
                    elif clean_cmd.startswith('M') or clean_cmd.startswith('\\set_mode'):
                        parts = clean_cmd.split()
                        if len(parts) > 1:
                            target_mode = parts[1].upper()
                            
                            if target_mode == "WFM":
                                resp = "\\set_mode\nRPRT 0\n" if '\\' in line else "RPRT 0\n"
                                client_socket.sendall(resp.encode('utf-8'))
                                handled = True
                                continue
                                
                            steps = self.cat_set_mode(target_mode)
                            if steps > 0:
                                # Hintergrund-Rig syncen
                                self.forward_to_real_hamlib(line + "\n")

                                # Physische Klick-Kette an Albrecht senden
                                if self.ser:
                                    with self.lock:
                                        for _ in range(steps):
                                            # Taste druecken
                                            self.ser.write(bytes.fromhex("410001000D000006"))
                                            time.sleep(0.09)
                                            # Taste loslassen
                                            self.ser.write(bytes.fromhex("410000000D000006"))
                                            # Pause fuer den Albrecht-Prozessor zwischen den Klicks
                                            time.sleep(0.12)

                                try:
                                    socketio.emit('status', get_current_status_dict())
                                except:
                                    pass
                        
                        resp = "\\set_mode\nRPRT 0\n" if '\\' in line else "RPRT 0\n"
                        client_socket.sendall(resp.encode('utf-8'))
                        handled = True

                    # === 4. DIGIMODE-PTT SETZEN (T) ===
                    elif clean_cmd.startswith('T') or clean_cmd.startswith('\\set_ptt'):
                        parts = clean_cmd.split()
                        state = parts[1] if len(parts) > 1 else '0'
                        
                        if state == '1' or state == 'ON':
                            if not self.is_tx:
                                print("[CAT-PROXY PTT] ---> TX ON (Digimode)")
                                self.is_tx = True
                                self.digi_tx = True          # Digimode-Frame: kein 30-s-Verbindungs-Timeout (Deckel: ptt_timeout)
                                ptt_here = True
                                self.force_rx = False
                                if self.ser:
                                    with self.lock:
                                        self.ptt_wire(True)
                                self.ptt_start_time = time.time()
                                try:
                                    socketio.emit('status', get_current_status_dict())
                                except:
                                    pass
                        else:
                            if self.is_tx:
                                print("[CAT-PROXY PTT] <--- TX OFF (Digimode)")
                                if self.ser:
                                    with self.lock:
                                        self.ptt_wire(False)
                                self.is_tx = False
                                self.digi_tx = False
                                ptt_here = False
                                self.last_ptt_release_time = time.time()
                                try:
                                    socketio.emit('status', get_current_status_dict())
                                except:
                                    pass
                                if 'play_roger_beep' in locals() or 'play_roger_beep' in globals():
                                    play_roger_beep()
                                    
                        self.forward_to_real_hamlib(line + "\n")
                        resp = "\\set_ptt\nRPRT 0\n" if '\\' in line else "RPRT 0\n"
                        client_socket.sendall(resp.encode('utf-8'))
                        handled = True

                    # === 5. DIGIMODE-PTT ABFRAGEN (t) ===
                    elif clean_cmd == 't' or clean_cmd.startswith('get_ptt'):
                        ptt_val = "1" if self.is_tx else "0"
                        resp = f"\\get_ptt\n{ptt_val}\n" if '\\' in line else f"{ptt_val}\n"
                        client_socket.sendall(resp.encode('utf-8'))
                        handled = True

                    # === 6. WATERFALL STEUERT FUNKGERÄT (F) MULTINORM & VFO ===
                    elif clean_cmd.startswith('F') or clean_cmd.startswith('\\set_freq'):
                        parts = clean_cmd.split()
                        _blk = self.f_block_reason() if len(parts) > 1 else None
                        if _blk:                                    # nichts tippen, Fremdprogramm bekommt einen Fehler
                            print(f"[CAT-PROXY] F abgelehnt: {_blk}")
                            parts = []
                        if len(parts) > 1:
                            raw_freq = parts[1].split('.')[0]
                            freq_digits = ''.join([c for c in raw_freq if c.isdigit()])
                            
                            if freq_digits:
                                target_hz = int(freq_digits)
                                c_band = self.config.get("current_band", "EU")
                                
                                # --- NEU: EXAKTE FREQUENZSTEUERUNG IM VFO-BAND ---
                                if c_band == "VFO":
                                    # Sicherheitsgrenzen der Albrecht einhalten
                                    if 24715000 <= target_hz <= 30105000:
                                        self.vfo_freq = target_hz
                                        self.config["vfo_freq"] = target_hz
                                        
                                        # Trotzdem prüfen, ob wir zufällig einen CB-Kanal treffen (für die UI)
                                        freq_mhz_str = f"{target_hz / 1_000_000:.3f}"
                                        match_found = False
                                        for ch_num, f_str in BASE_EU.items():
                                            if f_str == freq_mhz_str:
                                                self.current_ch = int(ch_num)
                                                match_found = True
                                                break
                                        if not match_found:
                                            self.current_ch = 0
                                            
                                        self.save_config()
                                        self.forward_to_real_hamlib(f"F {target_hz}\n")
                                        
                                        if self.ser:
                                            hardware_vfo_string = str(int(target_hz / 10)).zfill(7)
                                            print(f"[HAMLIB VFO] Wasserfall setzt Frequenz: {target_hz} Hz -> Sende Kette '{hardware_vfo_string}'")
                                            with self.lock:
                                                for char in hardware_vfo_string:
                                                    if char in key_codes:
                                                        self.ser.write(bytes.fromhex(f"41000100{key_codes[char]}000006"))
                                                        time.sleep(0.10) # <-- STELLSCHRAUBE 1: Drück-Dauer (Press)
                                                        self.ser.write(bytes.fromhex(f"41000000{key_codes[char]}000006"))
                                                        time.sleep(0.10) # <-- STELLSCHRAUBE 2: Pause bis zur nächsten Ziffer (Release)
                                        
                                        try: socketio.emit('status', get_current_status_dict())
                                        except: pass
                                
                                else:
                                    target_mhz_str = f"{target_hz / 1_000_000:.3f}"
                                    
                                    if c_band == "UK":
                                        target_hz_rounded = (target_hz // 1000) * 1000
                                        if target_hz_rounded >= 27601000:
                                            matrix = BASE_UK
                                            target_mode = "UK"
                                        else:
                                            matrix = BASE_EU
                                            target_mode = "FM"
                                            
                                        if target_mode in MODES:
                                            new_mode_idx = MODES.index(target_mode)
                                            if self.mode_idx != new_mode_idx:
                                                old_idx = self.mode_idx
                                                steps = (new_mode_idx - old_idx) % len(MODES)
                                                self.mode_idx = new_mode_idx
                                                if self.ser and steps > 0:
                                                    with self.lock:
                                                        for _ in range(steps):
                                                            self.ser.write(bytes.fromhex("410001000D000006"))
                                                            time.sleep(0.09)
                                                            self.ser.write(bytes.fromhex("410000000D000006"))
                                                            time.sleep(0.12)
                                    else:
                                        c_mode = MODES[self.mode_idx].upper()
                                        if c_band == "PL" and c_mode in ["USB", "LSB"]:
                                            matrix = BASE_EU
                                        else:
                                            matrix = bandMatrices.get(c_band, BASE_EU)
                                
                                    # Jetzt prüfen wir die Matrix ohne jegliche Rundungs-Verluste durch direkten Text-Vergleich!
                                    for ch_num, freq_str in matrix.items():
                                        # Vergleiche direkt z.B. "26.655" == "26.655"
                                        if freq_str == target_mhz_str:
                                            target_ch = int(ch_num)
                                            if self.current_ch != target_ch:
                                                self.current_ch = target_ch
                                                self.save_config()
                                                self.forward_to_real_hamlib(f"F {target_hz}\n")
                                                if self.ser:
                                                    ch_repr = str(target_ch).zfill(2)
                                                    with self.lock:
                                                        for digit in ch_repr:
                                                            if digit in key_codes:
                                                                self.ser.write(bytes.fromhex(f"41000100{key_codes[digit]}000006"))
                                                                time.sleep(0.10)
                                                                self.ser.write(bytes.fromhex(f"41000000{key_codes[digit]}000006"))
                                                                time.sleep(0.10)
                                                try: socketio.emit('status', get_current_status_dict())
                                                except: pass
                                            break
                        
                        _rc = "-1" if _blk else "0"
                        resp = f"\\set_freq\nRPRT {_rc}\n" if '\\' in line else f"RPRT {_rc}\n"
                        client_socket.sendall(resp.encode('utf-8'))
                        handled = True
                    
                    # === 7. FALLBACK AN DAS HINTERGRUND-RIG ===
                    if not handled:
                        response = self.forward_to_real_hamlib(line + "\n")
                        client_socket.sendall(response)
            except Exception as e:
                print(f"[CAT-PROXY ERROR] Fehler im Verbindungs-Thread: {e}")
                break
        if ptt_here and self.is_tx and getattr(self, 'digi_tx', False):     # Programm weg, PTT noch gesetzt: sofort loesen
            print("[CAT-PROXY PTT] Verbindung weg waehrend TX: PTT wird geloest")
            with self.lock:
                if self.ser:
                    self.ptt_wire(False)
            self.is_tx = False
            self.digi_tx = False
            self.last_ptt_release_time = time.time()
        client_socket.close()
            
    def heartbeat_task(self):
        while self.ser:
            try:
                if self.ser.in_waiting == 0 and not self.is_tx and not self.force_rx:
                    with self.lock:
                        self.ser.write(bytes.fromhex("41 00 00 00 82 00 00 06"))
                        time.sleep(0.03)
                        # KORREKTUR: Wir senden stur Kanal 1 (1 + 15 = 16), damit NIEMALS die kritische 0x41 (Kanal 50) im Byte-Stream auftaucht!
                        status = bytes([0xAA, 0x53, 0, 0, 0, 0, 0, 0, 0, 0, 16, 0, 0, 1, 0, 0, 0x06])
                        self.ser.write(status)
            except: break
            time.sleep(0.6)

    def listen_loop(self):
        """Erkennt Signal (RX) und VOX-Status (TX)"""
        raw_buffer = b""
        while self.ser:
            if self.ser.in_waiting > 0:
                try:
                    raw_buffer += self.ser.read(self.ser.in_waiting)
                    while b'\x53' in raw_buffer:
                        idx = raw_buffer.find(b'\x53')
                        if len(raw_buffer[idx:]) < 16: break 
                        packet = raw_buffer[idx:idx+16]
                        
                        self.is_rx = (packet[1] > 0 or packet[2] > 0)
                        vox_detected = (packet[6] == 0x01)
                        
                        if (time.time() - getattr(self, 'last_ptt_release_time', 0)) < 5.0:
                            vox_detected = False

                        if vox_detected and not self.is_tx:
                            try:
                                if os.path.exists(CONFIG_FILE):
                                    with open(CONFIG_FILE, 'r') as f:
                                        disk_config = json.load(f)
                                        self.config["vox_enabled"] = disk_config.get("vox_enabled", False)
                            except Exception as e:
                                print(f"Fehler beim Live-Config-Read: {e}")

                            if not getattr(self, 'is_vox_changing', False) and not getattr(self, 'digi_tx', False) and not getattr(self, 'svox_active', False):
                                with self.lock:
                                    self.ser.write(bytes.fromhex("4100000000000006"))
                                print("VOX-VETO: Das Funkgeraet hat von selbst gesendet (VOX im Menue des AE-5900 ausschalten; die Software-VOX schaltet PTT selbst).")
                                vox_detected = False

                        if self.force_rx and not getattr(self, 'is_vox_changing', False):
                            with self.lock:
                                stop_cmd = bytes.fromhex("4100000000000006")
                                for _ in range(3):
                                    self.ser.write(stop_cmd)
                                    time.sleep(0.01) 
                            self.force_rx = False 
                            print("Manueller Abbruch ausgefuehrt.")

                        self.is_device_sending = vox_detected
                        raw_buffer = raw_buffer[idx+16:]
                except Exception as e:
                    print(f"Listen Loop Fehler: {e}")
                    pass
            time.sleep(0.02)
            
    def start_digimode_gateway(self):
        """Lauscht im Hintergrund auf Digimode-Software auf Port 2442 & 2237"""
        def udp_listener():
            import socket, struct
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind(("0.0.0.0", 2442)) 
            
            print("[DIGI] UDP-Gateway aktiv. Warte auf PC-Signale...")
            self.digi_tx = False
            
            while True:
                try:
                    data, addr = sock.recvfrom(2048)
                    if len(data) > 12 and data[0:4] == b'\xad\xbc\xcb\xda':
                        msg_type = struct.unpack(">I", data[8:12])[0]
                        
                        if msg_type == 1: # Statuspaket von JS8/WSJT-X
                            id_len = struct.unpack(">I", data[12:16])[0]
                            idx = 16 + id_len
                            
                            is_software_tx = False
                            if len(data) > idx + 8:
                                is_software_tx = (data[idx] == 1 or data[idx] == 2)
                            if b'Transmitting' in data:
                                is_software_tx = True
                                
                            if is_software_tx:
                                if not self.digi_tx:
                                    print("[DIGI] ---> Software sendet! Halte PTT (VOX-Schutz aktiv)")
                                    self.digi_tx = True
                                    self.is_tx = True
                                    with self.lock:
                                        self.ptt_wire(True)
                            else:
                                if self.digi_tx:
                                    print("[DIGI] <--- Software stoppt! Löse PTT")
                                    with self.lock:
                                        self.ptt_wire(False)
                                    self.digi_tx = False
                                    self.is_tx = False
                                    self.last_ptt_release_time = time.time()
                except Exception:
                    time.sleep(1)

        import threading
        threading.Thread(target=udp_listener, daemon=True).start()

    def ptt_wire(self, on):
        """Zentrale Stelle fuer PTT an der Hardware. Ohne T/R-Umschalter genau das alte Verhalten (nur der
        Seriell-Befehl). Mit T/R-Umschalter: erst ESP auf 'TX' (SDR geerdet) und Bestaetigung abwarten, dann Vorlauf,
        dann PTT. Beim Loslassen: erst PTT weg, der ESP geht nach dem Nachlauf wieder auf 'RX'. Kann der ESP die
        Erdung nicht bestaetigen, wird NICHT gesendet (Schutz des SDR). Gibt True zurueck, wenn PTT gesetzt wurde."""
        self.tx_owner = None          # wer sendet, setzt der Aufrufer (PTT-Taste) erst danach
        if not on:
            # Jede Freigabe merken: das Funkgeraet meldet kurz noch "sendet", das darf nicht als VOX gelten
            self.last_ptt_release_time = time.time()
            self.is_device_sending = False
            flush_mic_tx()            # zentral: gilt fuer jeden Weg, die PTT loszulassen
        if not self.ser:
            return True
        tr = globals().get('TR')
        if on:
            if tr is not None and tr.enabled():
                ok, msg = tr.tx_begin()
                if not ok:
                    print(f"[T/R] TX BLOCKIERT: {msg}")
                    self.is_tx = False
                    self.digi_tx = False
                    self.tr_block_msg = "TX blocked: " + msg
                    self.tr_block_until = time.time() + 6
                    try:
                        socketio.emit('status', get_current_status_dict())
                    except Exception:
                        pass
                    return False
            self.ser.write(bytes.fromhex("4101000000000006"))
        else:
            self.ser.write(bytes.fromhex("4100000000000006"))
            if tr is not None and tr.enabled():
                tr.tx_end()
        return True

    def send_cmd(self, hex_press, hex_release):
        if not self.ser: return
        with self.lock:
            self.ser.write(bytes.fromhex(hex_press))
            time.sleep(0.08)
            self.ser.write(bytes.fromhex(hex_release))

    def scan_ignores_signal(self, ch):
        # Sperrliste: auf diesen Kanaelen haelt S-SCAN nicht an (z.B. Dauertraeger auf 27,120 MHz).
        # Erlaubt ist jede Trennung: "13, 14" / "13 14" / "13;14"
        return ch in {int(c) for c in re.findall(r"[0-9]+", str(self.config.get("scan_ignore", "")))}

    def sw_scan_loop(self):
        print("Software-Scan gestartet.")
        # NEU: statt blockierend "solange Signal da ist" zu warten und beim Verschwinden sofort
        # weiterzuspringen, wird jetzt der Zeitpunkt des letzten Signals gemerkt. Erst wenn seit
        # diesem Zeitpunkt wirklich SW_SCAN_GRACE_SECONDS OHNE Signal vergangen sind, geht's weiter -
        # gibt der Gegenstation Zeit zu antworten, statt nur das Ende eines Durchgangs zu erwischen.
        # Funktioniert identisch, egal ob die Rauschsperre schon beim Start offen war oder erst
        # waehrend des Scans aufgeht - kein Sonderfall mehr noetig.
        last_signal_time = None
        while self.sw_scan_active:
            if self.is_tx:
                self.sw_scan_active = False
                break
            if self.is_rx and not self.scan_ignores_signal(self.current_ch):
                last_signal_time = time.time()
                time.sleep(0.2)
                continue
            if last_signal_time is not None and (time.time() - last_signal_time) < SW_SCAN_GRACE_SECONDS:
                time.sleep(0.2)
                continue
            # kein Signal mehr, Gnadenfrist abgelaufen (oder nie eins gehabt) -> naechster Kanal
            self.current_ch = (self.current_ch % 40) + 1
            self.send_cmd("4100010010000006", "4100000010000006")
            self.shadow_config = self.save_config() # Failsafe Fix
            last_signal_time = None
            time.sleep(self.config.get("scan_speed", 0.5))
        print("Software-Scan beendet.")

    def stop_sw_scan(self):
        self.sw_scan_active = False

    def sw_step_loop(self):
        # NEU: "Kanal-Blaetterer" - kein echter Scan, ignoriert die Rauschsperre komplett. Fuer alle,
        # die nebenbei arbeiten, nicht den Finger am Knopf haben und einfach nur ueber die Kanaele
        # mithoeren wollen, ohne dass irgendwas auf ein Signal wartet.
        print("Kanal-Blaetterer (S-SCAN Longpress) gestartet.")
        while self.sw_step_active:
            if self.is_tx:
                self.sw_step_active = False
                break
            self.current_ch = (self.current_ch % 40) + 1
            self.send_cmd("4100010010000006", "4100000010000006")
            self.shadow_config = self.save_config()
            waited = 0.0
            while waited < self.config.get("scroll_interval_s", STEP_INTERVAL_SECONDS):
                if not self.sw_step_active or self.is_tx:
                    break
                time.sleep(0.2)
                waited += 0.2
        print("Kanal-Blaetterer (S-SCAN) beendet.")

    def super_sync(self):
        self.ignore_until = time.time() + 1.2
        self.send_cmd("4100010001000006", "4100000001000006")
        time.sleep(0.4)
        self.send_cmd("4100010002000006", "4100000002000006")
        time.sleep(0.4)
        if self.ser:
            with self.lock:
                self.ser.write(bytes.fromhex("410001001A000006"))
                time.sleep(2.2)
                self.ser.write(bytes.fromhex("410000001A000006"))
        self.current_ch = 1; self.mode_idx = 2; self.save_config()

def mw_scan_loop(radio):
    print("Multi-Watch (MW) gestartet.")
    while radio.mw_active:
        ch_string = radio.config.get("mw_label", "09, 19")
        try:
            channels = [c.strip().zfill(2) for c in ch_string.split(",") if c.strip()]
        except:
            radio.mw_active = False
            break
        if not channels:
            radio.mw_active = False
            break

        for ch in channels:
            if not radio.mw_active: break

            # --- KANAL PHYSISCH ANSTEUERN ---
            print(f"MW schaltet auf Kanal: {ch}")
            
            # Kanal im globalen Radio-Objekt fuer das Web-UI setzen
            radio.current_ch = int(ch)
            
            # KORREKTUR: Saubere Spaltung in Zehner- und Einerstelle!
            ziffer1 = ch[0]  # Erste Ziffer (z.B. bei "08" -> "0")
            ziffer2 = ch[1]  # Zweite Ziffer (z.B. bei "08" -> "8")
            
            #key_codes = {'0':'01','1':'02','2':'03','3':'04','4':'05','5':'06','6':'07','7':'08','8':'09','9':'0A'}
            
            # Erste Ziffer aus dem Keypad emulieren und senden
            if ziffer1 in key_codes:
                radio.send_cmd(f"41000100{key_codes[ziffer1]}000006", f"41000000{key_codes[ziffer1]}000006")
            time.sleep(0.120) # Sicherheits-Pause fuer den Albrecht-Prozessor
            
            # Zweite Ziffer aus dem Keypad emulieren und senden
            if ziffer2 in key_codes:
                radio.send_cmd(f"41000100{key_codes[ziffer2]}000006", f"41000000{key_codes[ziffer2]}000006")
            
            # NEU: gleiches Prinzip wie bei sw_scan_loop() - Zeitpunkt des letzten Signals merken,
            # erst SW_SCAN_GRACE_SECONDS nach dessen Verschwinden zum naechsten Kanal weiterziehen.
            # Ohne je ein Signal gehabt zu haben, bleibt die normale ~1s "Taktzeit" pro Kanal bestehen.
            last_signal_time = None
            dwell_start = time.time()
            while radio.mw_active:
                if radio.is_rx:
                    last_signal_time = time.time()
                elif last_signal_time is not None:
                    if (time.time() - last_signal_time) >= SW_SCAN_GRACE_SECONDS:
                        break
                elif (time.time() - dwell_start) >= 1.0:
                    break
                time.sleep(0.1)
    print("Multi-Watch (MW) beendet.")

def mw_step_loop(radio):
    # NEU: "Kanal-Blaetterer" fuer die MW-Kanalliste - kein echter Scan, ignoriert die Rauschsperre
    # komplett, schaltet stur im festen Takt durch die konfigurierten Kanaele.
    print("Kanal-Blaetterer (MW Longpress) gestartet.")
    while radio.mw_step_active:
        ch_string = radio.config.get("mw_label", "09, 19")
        try:
            channels = [c.strip().zfill(2) for c in ch_string.split(",") if c.strip()]
        except Exception:
            radio.mw_step_active = False
            break
        if not channels:
            radio.mw_step_active = False
            break

        for ch in channels:
            if not radio.mw_step_active: break

            radio.current_ch = int(ch)
            ziffer1 = ch[0]
            ziffer2 = ch[1]
            if ziffer1 in key_codes:
                radio.send_cmd(f"41000100{key_codes[ziffer1]}000006", f"41000000{key_codes[ziffer1]}000006")
            time.sleep(0.120)
            if ziffer2 in key_codes:
                radio.send_cmd(f"41000100{key_codes[ziffer2]}000006", f"41000000{key_codes[ziffer2]}000006")

            waited = 0.0
            while waited < radio.config.get("scroll_interval_s", STEP_INTERVAL_SECONDS):
                if not radio.mw_step_active:
                    break
                time.sleep(0.2)
                waited += 0.2
    print("Kanal-Blaetterer (MW) beendet.")

radio = RadioInterface()
radio.mw_step_active = False  # NEU: "Kanal-Blaetterer" (Longpress MW)
LAST_BROWSER_HEARTBEAT = time.time()

def roger_beep_allowed():
    """Kein Rogerbeep bei Digimodes: er liefe analog am FreeDV-Encoder vorbei bzw. hinter eine JS8-Aussendung."""
    for running in ("freedv_running", "js8_running"):
        fn = globals().get(running)
        try:
            if fn and fn():
                return False
        except Exception:
            pass
    return radio.config.get("roger_beep_enabled", True)

def play_roger_beep():
    try:
        if not roger_beep_allowed(): return
        chosen_beep = radio.config.get("current_beep", "None")
        if chosen_beep == "None": return
        beep_path = os.path.join(SCRIPT_DIR, "beeps", chosen_beep)
        
        if os.path.exists(beep_path):
            def run_paplay_beep():
                print(f"ROGERBEEP: Spiele {chosen_beep} starr auf dem Mono-TX-Kanal ab...")
                env = os.environ.copy()
                env['PULSE_SINK'] = audio_sink_name() 
                subprocess.run(["paplay", "--latency-msec=1", beep_path], env=env, check=False)
                print("ROGERBEEP: Erfolgreich moduliert und abgeschlossen.")
                
            threading.Thread(target=run_paplay_beep, daemon=True).start()
    except Exception as e:
        print(f"Rogerbeep Fehler: {e}")

# =========================================================================
# ZUGRIFFSSCHUTZ (Passwort) - Logik in ae_auth.py
# Die Seite selbst (/) ist immer abrufbar und zeigt ohne Anmeldung nur die Oberflaeche hinter einem Anmelde-Fenster.
# Alles andere (/api/*, /cam*, WebSocket) verlangt die Anmeldung. Ausnahmen:
#   * Aufrufe vom Geraet selbst (127.0.0.1), z. B. curl aus JS8Call auf dem Pi
#   * PTT-Aufrufe anderer Programme mit dem API-Schluessel (nur /api/rig/ptt/* und /api/cmd/TX)
# Browser-Anfragen von fremden Webseiten (Sec-Fetch-Site: cross-site) werden immer abgewiesen.
# =========================================================================
def _persist_config():
    with radio.lock:
        radio.save_config()

auth = ae_auth.AuthGuard(radio.config, _persist_config)
try:
    os.chmod(CONFIG_FILE, 0o600)        # enthaelt Passwort-Hash und Schluessel
except OSError:
    pass
app.config['SECRET_KEY'] = radio.config['auth_secret']
_AUTH_SECRET_CFG = ('auth_hash', 'auth_secret', 'api_key')
_auth_setup_lock = threading.Lock()


def _cross_site():
    return request.headers.get('Sec-Fetch-Site') == 'cross-site'


def _request_authed():
    if ae_auth.is_loopback(request.remote_addr):
        return True
    return auth.token_ok(request.cookies.get(ae_auth.COOKIE_NAME))


def _auth_state(authed):
    if not auth.configured:
        return 'setup'
    return 'ok' if authed else 'login'


def _is_key_route(path):
    return path.startswith('/api/rig/ptt/') or path == '/api/cmd/TX'


def _request_has_key():
    return auth.key_ok(request.headers.get('X-API-Key') or request.args.get('key'))


@app.before_request
def _auth_gate():
    p = request.path
    if p == '/' or p.startswith('/static/') or p.startswith('/api/auth/') or p.startswith('/socket.io'):
        return None
    if _is_key_route(p) and _request_has_key():
        return None
    if _cross_site():
        return jsonify({"status": "error", "message": "cross-site request blocked"}), 403
    if _request_authed():                # Loopback immer, sonst gueltiges Anmelde-Cookie (setzt ein Passwort voraus)
        return None
    if p == '/cam':                      # Kamera-Seite direkt geoeffnet: kurzer Hinweis statt rohem JSON
        return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<body style="background:#111;color:#ccc;font-family:sans-serif;text-align:center;padding:40px">'
                'Login required. <a style="color:#0cf" href="/">Open the main page</a>, log in, then open the camera again.</body>'), 401
    return jsonify({"status": "error", "message": "login required", "auth": _auth_state(False)}), 401


# --- Client-ID: jeder Browser schickt seine ID (Header X-Client-Id) mit. Der Server merkt sich, wann er
# jeden Client zuletzt gehoert hat; der PTT-Waechter prueft beim Senden NUR den Besitzer des Sendens. ---
CLIENT_SEEN = {}
_CID_RE = re.compile(r'^[A-Za-z0-9_-]{8,64}$')
TX_OWNER_TIMEOUT = 30.0          # Vorgabe; wirksam ist config 'conn_timeout' (5-45 s, siehe conn_timeout())

def conn_timeout():
    try:
        return float(min(45, max(5, int(radio.config.get('conn_timeout', 30)))))
    except Exception:
        return TX_OWNER_TIMEOUT



def _req_cid():
    try:
        c = request.headers.get('X-Client-Id') or request.args.get('cid')
    except RuntimeError:
        return None
    return c if (c and _CID_RE.match(c)) else None


@app.before_request
def _client_track():
    if not request.path.startswith('/api/'):
        return None
    c = _req_cid()
    if not c:
        return None
    now = time.time()
    if c not in CLIENT_SEEN and len(CLIENT_SEEN) >= 200:
        for k in [k for k, t in list(CLIENT_SEEN.items()) if now - t > 3600]:
            CLIENT_SEEN.pop(k, None)
        if len(CLIENT_SEEN) >= 200:
            return None
    CLIENT_SEEN[c] = now
    return None


def _login_cookie(resp):
    resp.set_cookie(ae_auth.COOKIE_NAME, auth.make_token(), max_age=ae_auth.COOKIE_MAX_AGE,
                    httponly=True, samesite='Strict', secure=request.is_secure)
    return resp


def _auth_error(msg, code, **extra):
    d = {"status": "error", "message": msg}
    d.update(extra)
    return jsonify(d), code


@app.route('/api/auth/setup', methods=['POST'])
def api_auth_setup():
    """Ersteinrichtung: nur solange noch kein Passwort gesetzt ist und nur aus privaten Netzen (LAN, Tailscale, lokal)."""
    if _cross_site():
        return _auth_error("cross-site request blocked", 403)
    addr = request.remote_addr
    d = request.get_json(silent=True) or {}
    with _auth_setup_lock:
        if auth.configured:
            return _auth_error("A password is already set.", 403, auth='login')
        if not ae_auth.is_private_addr(addr):
            print("[AUTH] Ersteinrichtung aus oeffentlichem Netz abgelehnt: %s" % addr)
            return _auth_error("The first password can only be set from your own network (LAN or Tailscale).", 403)
        pw = d.get('password')
        if pw != d.get('password2', pw):
            return _auth_error("The two entries differ.", 400)
        err = auth.set_password(pw)
        if err:
            return _auth_error(err, 400)
    print("[AUTH] Passwort wurde eingerichtet (von %s)." % addr)
    return _login_cookie(jsonify({"status": "success"}))


@app.route('/api/auth/login', methods=['POST'])
def api_auth_login():
    if _cross_site():
        return _auth_error("cross-site request blocked", 403)
    if not auth.configured:
        return _auth_error("No password set yet.", 409, auth='setup')
    addr = request.remote_addr
    wait = auth.wait_time(addr)
    if wait:
        return _auth_error("Too many attempts. Try again in %d s." % wait, 429, retry_after=wait)
    d = request.get_json(silent=True) or {}
    if auth.verify(d.get('password')):
        auth.register_success(addr)
        return _login_cookie(jsonify({"status": "success"}))
    n = auth.register_failure(addr)
    print("[AUTH] Falsches Passwort von %s (Versuch %d)." % (addr, n))
    wait = auth.wait_time(addr)
    msg = "Wrong password." if not wait else "Wrong password. Try again in %d s." % wait
    return _auth_error(msg, 401, auth='login', retry_after=wait)


@app.route('/api/auth/logout', methods=['POST'])
def api_auth_logout():
    resp = jsonify({"status": "success"})
    resp.delete_cookie(ae_auth.COOKIE_NAME, samesite='Strict')
    return resp


@app.route('/api/auth/password', methods=['POST'])
def api_auth_password():
    if _cross_site():
        return _auth_error("cross-site request blocked", 403)
    if not auth.configured:
        return _auth_error("No password set yet.", 409, auth='setup')
    if not _request_authed():
        return _auth_error("login required", 401, auth='login')
    addr = request.remote_addr
    wait = auth.wait_time(addr)
    if wait:
        return _auth_error("Too many attempts. Try again in %d s." % wait, 429, retry_after=wait)
    d = request.get_json(silent=True) or {}
    if not auth.verify(d.get('old')):
        auth.register_failure(addr)
        return _auth_error("The current password is wrong.", 403)
    auth.register_success(addr)
    err = auth.set_password(d.get('new'))
    if err:
        return _auth_error(err, 400)
    print("[AUTH] Passwort geaendert (von %s). Alte Anmeldungen sind damit ungueltig." % addr)
    return _login_cookie(jsonify({"status": "success"}))


@app.route('/api/auth/key', methods=['GET', 'POST'])
def api_auth_key():
    """API-Schluessel fuer PTT-Aufrufe anderer Programme anzeigen (GET) bzw. neu erzeugen (POST)."""
    if _cross_site():
        return _auth_error("cross-site request blocked", 403)
    if not (auth.configured and _request_authed()):
        return _auth_error("login required", 401, auth=_auth_state(False))
    key = auth.new_api_key() if request.method == 'POST' else radio.config.get('api_key', '')
    if request.method == 'POST':
        print("[AUTH] Neuer API-Schluessel erzeugt.")
    return jsonify({"status": "success", "key": key})


@app.route('/')
def index():
    browser_languages = request.accept_languages.values()
    erkannte_sprache = 'en'
    
    for lang_code in browser_languages:
        lang_lower = lang_code.lower()
        if lang_lower.startswith('de'):
            erkannte_sprache = 'de'
            break
        elif lang_lower.startswith('en'):
            erkannte_sprache = 'en'
            break
        elif lang_lower.startswith('fr'):
            erkannte_sprache = 'fr'
            break
        elif lang_lower.startswith('pl'):
            erkannte_sprache = 'pl'
            break
    print(f"SPRACHE: Browser-Erkennung ergab: '{erkannte_sprache}'")
    
    state = _auth_state(_request_authed())
    view = {k: v for k, v in radio.config.items() if k not in _AUTH_SECRET_CFG}
    if state != 'ok':                    # Terminal-Befehle der Custom-Tasten nicht an Unangemeldete ausliefern
        for i in range(1, 5):
            view['cust_cmd_%d' % i] = ''
    return render_template('index.html', 
                           config=view, 
                           auth_state=state,
                           beeps_list=radio.beeps_list, 
                           lang=erkannte_sprache,
                           bg_url=background_url())

# FFT_BINS wird jetzt oben aus der konfigurierten Abtastrate abgeleitet (compute_audio_params) - bei 22050 Hz weiterhin 128.

# =========================================================================
# NEU: LIVE-WEBAUDIO DIREKT IM HAUPTSKRIPT (IMA ADPCM, ~4:1 komprimiert)
# Ersetzt die separate Mumble-Browser-Bruecke fuers Zuhoeren. Mumble selbst
# bleibt bestehen (wird weiterhin fuers VOX-Mute gebraucht), liefert aber
# nicht mehr den Audio-Pfad zum Browser - der laeuft jetzt roh & kontinuierlich
# aus genau demselben PyAudio-Stream, aus dem auch die FFT-Werte kommen.
# Ein einzelner Hintergrund-Thread liest kontinuierlich (kein Stau/Aussetzer
# durch Sprachaktivitaetserkennung wie bei Mumble), aktualisiert einen
# FFT-Cache fuers Display UND verschickt bei Bedarf ADPCM-komprimiertes PCM.
# =========================================================================
_IMA_INDEX_TABLE = [-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8]
_IMA_STEP_TABLE = [
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
    50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307,
    337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066,
    2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899,
    15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767
]

# NEU: Encoder ohne Funktionsaufruf pro Sample, mit lokalen Variablen statt Dict-Zugriffen - liefert
# bitgenau dieselben Bytes wie die bisherige Version (per Test gegen die alte Implementierung geprueft),
# ist aber ~3x schneller. Das verschafft dem Audio-Worker auf einem ausgelasteten Pi Reserve: bekommt er
# seine ~22 ms pro Chunk nicht hin, laeuft der Eingangspuffer ueber und es entsteht Knistern.
# JEDES Paket startet frisch bei predictor=0/index=0 (siehe Erklaerung weiter oben im Projekt: kein
# Zustand ueber Pakete hinweg, Encoder und Decoder koennen strukturell nicht auseinanderlaufen).
def encode_adpcm(samples):
    steps = _IMA_STEP_TABLE
    idx_tab = _IMA_INDEX_TABLE
    predictor = 0
    index = 0
    out = bytearray()
    pending = -1
    values = samples.tolist() if hasattr(samples, "tolist") else samples
    for s in values:
        step = steps[index]
        diff = s - predictor
        code = 0
        if diff < 0:
            code = 8
            diff = -diff
        diffq = step >> 3
        if diff >= step:
            code |= 4
            diff -= step
            diffq += step
        half = step >> 1
        if diff >= half:
            code |= 2
            diff -= half
            diffq += half
        quarter = step >> 2
        if diff >= quarter:
            code |= 1
            diffq += quarter
        if code & 8:
            predictor -= diffq
        else:
            predictor += diffq
        if predictor > 32767:
            predictor = 32767
        elif predictor < -32768:
            predictor = -32768
        index += idx_tab[code]
        if index < 0:
            index = 0
        elif index > 88:
            index = 88
        if pending < 0:
            pending = code
        else:
            out.append((code << 4) | pending)
            pending = -1
    if pending >= 0:
        out.append(pending)
    return bytes(out)

def _adpcm_decode_nibble(code, state):
    step = _IMA_STEP_TABLE[state["index"]]
    diffq = step >> 3
    if code & 4: diffq += step
    if code & 2: diffq += step >> 1
    if code & 1: diffq += step >> 2
    if code & 8:
        state["predictor"] -= diffq
    else:
        state["predictor"] += diffq
    state["predictor"] = max(-32768, min(32767, state["predictor"]))
    state["index"] += _IMA_INDEX_TABLE[code]
    state["index"] = max(0, min(88, state["index"]))
    return state["predictor"]

def decode_adpcm(data_bytes):
    """Kehrt encode_adpcm() um - fuers eingehende Mikrofon-Audio vom Browser. Startet
    genau wie der Encoder bei JEDEM Paket frisch bei predictor=0/index=0."""
    state = {"predictor": 0, "index": 0}
    out = []
    for b in data_bytes:
        out.append(_adpcm_decode_nibble(b & 0x0F, state))
        out.append(_adpcm_decode_nibble((b >> 4) & 0x0F, state))
    return out

audio_cache = {"fft": [0.0] * FFT_BINS}
audio_cache_lock = threading.Lock()

# =========================================================================
# NEU: MIKROFON-SENDEN UEBERS WEB-UI (Browser-Mikro -> Mumble -> PipeWire -> Funkgeraet)
# Direkte Steuerung zum Funkgeraet-Mikrofoneingang gibt's hier nicht - das laeuft
# weiterhin ueber Mumble, wie bei der alten Bridge. Unterschied: eigener Bot direkt
# in diesem Skript, getrennt von der Desktop-Mumble-App (die weiter fuers VOX-Mute laeuft).
# =========================================================================
# NEU: Mumble nimmt auf dem Pi mit 48 kHz auf. Bei 48000 Hz zaehlt der PipeWire-Patcher diesen Stream als
# einen der beiden Python-Streams mit - dann haengt unser AE_RX am falschen Eingang und der TX-Wasserfall
# bleibt leer. Pragmatische Loesung: 48000 im WebUI sperren/warnen, solange Mumble mit 48 kHz aufnimmt.
_mumble_cache = {"t": 0.0, "v": False, "busy": False}

def _compute_mumble_48k():
    try:
        so = subprocess.run(["pactl", "list", "short", "source-outputs"], capture_output=True, text=True, timeout=2).stdout
        cl = subprocess.run(["pactl", "list", "short", "clients"], capture_output=True, text=True, timeout=2).stdout
    except Exception:
        return False
    mumble_ids = set()
    for line in cl.splitlines():
        parts = line.split()
        if len(parts) >= 3 and "mumble" in line.lower():
            mumble_ids.add(parts[0])
    for line in so.splitlines():
        parts = line.split()
        # Spalten: ID, Quelle, Client-ID, Treiber, Sample-Spec (z.B. "s16le 1ch 48000Hz")
        if len(parts) >= 5 and parts[2] in mumble_ids and "48000hz" in line.lower():
            return True
    return False

def mumble_uses_48k(fresh=False):
    """fresh=True: sofort neu pruefen (bei einem Rate-Wunsch). Sonst Zwischenspeicher (~8 s), im
    Hintergrund aufgefrischt - der Status-Abruf wartet nie auf pactl."""
    if fresh:
        v = _compute_mumble_48k()
        _mumble_cache.update(t=time.time(), v=v)
        return v
    if time.time() - _mumble_cache["t"] > 8.0 and not _mumble_cache["busy"]:
        _mumble_cache["busy"] = True
        def _bg():
            try:
                _mumble_cache.update(t=time.time(), v=_compute_mumble_48k())
            finally:
                _mumble_cache["busy"] = False
        threading.Thread(target=_bg, daemon=True).start()
    return _mumble_cache["v"]

# NEU: Messwerte des Audio-Workers (fuer die Live-Anzeige in Setup & Sync). Zeigt, ob der Pi mit der
# Verarbeitung pro Chunk (FFT + ADPCM + Versand) hinterherkommt: Ueberschreitet sie die Chunk-Dauer, laeuft
# der Eingangspuffer ueber, Samples gehen verloren und es knistert - unabhaengig von jeder Abtastrate.
audio_worker_stats = {"load": 0.0, "peak": 0.0, "behind": 0}

def effective_clar_step():
    """Der WIRKSAME Clarifier-Schritt ('STEP', '1 Hz', '10 Hz', '100 Hz'). Ein Hz-Schritt gilt nur, solange er frisch ist
    (letzte Clarifier-Aktivitaet < CLAR_STEP_TIMEOUT) und im Clarifier-Modus (USB/LSB/CW) ausserhalb des VFO-Bandes - sonst
    wird er auf 'STEP' zurueckgesetzt. So kann ein verlorener Browser-Timer (Seite im Hintergrund/geschlossen) oder ein
    veralteter, in der config.json gespeicherter Wert UP/DOWN nicht dauerhaft sperren."""
    step = radio.config.get("clar_step", "STEP")
    if step != "STEP":
        mode = MODES[radio.mode_idx].upper()
        fresh = (time.time() - getattr(radio, "clar_step_since", 0.0)) < CLAR_STEP_TIMEOUT
        if not fresh or mode not in ("USB", "LSB", "CW") or radio.config.get("current_band", "EU") == "VFO":
            radio.config["clar_step"] = "STEP"
            return "STEP"
    return step

def clar_lock_blocks_start(cmd):
    """True, wenn der Befehl einen Suchlauf/MW/Scroll STARTEN wuerde, waehrend ein Clarifier-Schritt (1/10/100 Hz) aktiv ist.
    S-SCAN beginnt technisch mit einem UP-Tastendruck, MW tippt Ziffern - beides wuerde der Clarifier anders deuten. Das STOPPEN
    eines laufenden Modus ist immer erlaubt."""
    if effective_clar_step() == "STEP":
        return False
    if cmd == 'SSCAN':             return not radio.sw_scan_active
    if cmd == 'MW_TOGGLE':         return not getattr(radio, 'mw_active', False)
    if cmd == 'SSCAN_STEP_TOGGLE': return not radio.sw_step_active
    if cmd == 'MW_STEP_TOGGLE':    return not getattr(radio, 'mw_step_active', False)
    return False

def webaudio_status_fields():
    return {
        "SCROLL_INTERVAL_S": radio.config.get("scroll_interval_s", STEP_INTERVAL_SECONDS),  # Takt des Kanal-Blaetterers
        "WEBAUDIO_RATE": AUDIO_RATE,  # die TATSAECHLICH laufende Rate (nicht nur der Config-Wert)
        "WEBAUDIO_MUMBLE48": mumble_uses_48k(),  # True = Mumble nimmt mit 48 kHz auf (48000 im WebUI sperren/warnen)
        "WEBAUDIO_BUF_MS": radio.config.get("webaudio_buffer_ms", 200),
        "WEBAUDIO_BUF_MAX_MS": radio.config.get("webaudio_buffer_max_ms", 600),
        "WEBAUDIO_DRIFT": radio.config.get("webaudio_drift_permille", 5),
        "WEBAUDIO_SRV_LOAD": round(audio_worker_stats["load"], 1),
        "WEBAUDIO_SRV_PEAK": round(audio_worker_stats["peak"], 1),
        "WEBAUDIO_SRV_BEHIND": audio_worker_stats["behind"],
    }

def audio_stream_worker():
    """Einziger, kontinuierlicher Leser der PyAudio-Streams. Liest im natuerlichen
    Tempo der Hardware (blockierend), damit keine Luecken/Aussetzer entstehen -
    unabhaengig davon, wie oft die Visualisierung ans Frontend gepusht wird."""
    while True:
        try:
            if getattr(radio, 'audio_mute', False):
                time.sleep(0.05)
                continue
            tx_state = radio.is_tx or radio.is_device_sending

            # Lesen unter Lock: ein Rate-Wechsel (reopen_audio_streams) darf die Streams nicht mitten
            # in einem read() schliessen. CHUNK/FFT_BINS/AUDIO_RATE werden dabei konsistent mitgelesen.
            with audio_stream_lock:
                s = stream_rx if tx_state else stream_tx
                if s is None:
                    time.sleep(0.05)
                    continue
                chunk = CHUNK
                bins = FFT_BINS
                rate = AUDIO_RATE
                raw_data = s.read(chunk, exception_on_overflow=False)
            t0 = time.perf_counter()

            data = np.frombuffer(raw_data, dtype=np.int16)
            # NEU: FFT-Werte auf 3 Nachkommastellen gerundet - die Frames gehen ~24x pro Sekunde an JEDEN Client und
            # waren mit voller Float-Genauigkeit der groesste Datenposten (mehr als das Audio). 3 Stellen sparen je nach
            # Lage ~20-55 % und sind unsichtbar; bewusst NICHT weniger: der Wasserfall dehnt den Wertebereich jedes Frames
            # auf die volle Farbskala, bei schwachen Signalen (Bereich ~0,05) wuerden 2 Stellen nur 6 statt 51 Stufen lassen.
            # Skalierung auf die urspruengliche 512er-Chunk-Laenge, damit Wasserfall-/Balkenpegel und die
            # FFT-Gain-Einstellungen bei jeder Rate vergleichbar bleiben (FFT-Betraege wachsen mit der Laenge).
            fft_scale = 512.0 / chunk
            if tx_state:
                gain = radio.config.get("fft_tx_gain", 55000)
                fft_vals = np.round(np.abs(np.fft.rfft(data))[:bins] * fft_scale / gain, 3).tolist()
            else:
                gain = radio.config.get("fft_rx_gain", 25000)
                fft = np.abs(np.fft.rfft(data))[:bins] * fft_scale
                # Rauschschwelle (Gate): alles darunter wird auf 0 gesetzt, der Rest um die Schwelle abgesenkt.
                # Steuert, wie breit das RX-Spektrum/der Wasserfall wirkt. 40000 = bisheriges Verhalten, 0 = kein Gate.
                gate = radio.config.get("fft_rx_gate", 40000)
                fft_clean = np.where(fft < gate, 0, fft - gate)
                fft_vals = np.round(fft_clean / gain, 3).tolist()

            with audio_cache_lock:
                audio_cache["fft"] = fft_vals

            # NEU: waehrend des Sendens (is_tx) liest dieser Worker bewusst den Eigen-Monitor
            # (fuers Wasserfall-Pegel beim Senden) - das ist eure eigene Stimme, kein RX-Signal.
            # Das nur fuers Wasserfall verwenden, aber NICHT ans "Listen"-Feature weiterschicken,
            # sonst hoert man sich beim gleichzeitigen PTT+Mikro-Sprechen selbst zurueck.
            if freedv_running() and not tx_state:      # FreeDV: statt des Funkgeraete-Audios geht die dekodierte Sprache zum Browser
                data_out = FREEDV["engine"].rx_feed(data, rate)
            else:
                data_out = data
            if radio.config.get("webaudio_enabled", False) and not tx_state and data_out is not None and len(data_out):
                # encode_adpcm() setzt sich pro Paket selbst zurueck (siehe dort).
                encoded = encode_adpcm(data_out)
                # Als Base64-Text statt roher Bytes verschickt - die auf dem Pi installierte
                # python3-engineio-Version hat einen Bug beim Kodieren binaerer Pakete ueber die
                # HTTP-Polling-Transportart (bevor auf WebSocket hochgestuft wurde). Text laeuft
                # ueber den laengst bewaehrten Pfad, keine Bytes/String-Verwechslung mehr moeglich.
                socketio.emit('audio_pcm', base64.b64encode(encoded).decode('ascii'))

            # --- Lastmessung: Anteil der Chunk-Dauer, den die Verarbeitung gebraucht hat ---
            chunk_seconds = chunk / float(rate)
            load = (time.perf_counter() - t0) / chunk_seconds * 100.0
            audio_worker_stats["load"] += (load - audio_worker_stats["load"]) * 0.05
            audio_worker_stats["peak"] = max(load, audio_worker_stats["peak"] * 0.995)
            try:
                # liegt schon wieder mehr als ein ganzer Chunk bereit, hinken wir hinterher
                if s.get_read_available() >= 2 * chunk:
                    audio_worker_stats["behind"] += 1
            except Exception:
                pass
        except Exception:
            time.sleep(0.1)

threading.Thread(target=audio_stream_worker, daemon=True).start()

@app.route('/api/audio')
def get_audio():
    # Liest nur noch den Cache - das eigentliche Stream-Lesen macht ausschliesslich
    # audio_stream_worker(), damit sich Visualisierung und Live-Audio nicht gegenseitig
    # die Samples wegschnappen.
    with audio_cache_lock:
        return jsonify(audio_cache["fft"])


@app.route('/api/rig/ptt/<int:state>')
def rig_ptt_control(state):
    try:
        if state == 1 and not radio.is_tx:
            radio.is_tx = True
            radio.ptt_start_time = time.time()
            if radio.ser:
                with radio.lock: radio.ptt_wire(True)
        elif state == 0 and radio.is_tx:
            rade_tail()
            radio.is_tx = False
            if radio.ser:
                with radio.lock: radio.ptt_wire(False)
            play_roger_beep()
            
        # CORS-FIX: Rohe HTTP-Response mit Wildcard-Origin-Header bauen
        from flask import make_response
        response = make_response(f"PTT_STATE: {radio.is_tx}\n")
        response.headers['Access-Control-Allow-Origin'] = '*'
        return response
        
    except Exception as e: 
        from flask import make_response
        response = make_response(f"ERROR: {str(e)}\n", 500)
        response.headers['Access-Control-Allow-Origin'] = '*'
        return response

# Tasten, die ein Geraet mit offener Ziffern-Eingabe nur als "Eingabe verlassen" auswertet (Befehl -> Tastencode)
# --- GERAETE-MENUE per WebUI (Fernbedienung der AE-5900-Menuetasten) ---
# MENU = 0x31 zwei Sekunden halten oeffnet das Menue. Danach sind BACK/UP/DOWN/ENTER nutzbar, bis 10 s nach dem letzten
# Tastendruck vergangen sind (das Geraet schliesst sein Menue dann selbst). Waehrend das Menue offen ist, sperrt der Server
# die Haupttasten (Kanal, Modus, Ziffern, CLAR, A/SQ ...): auf dem Geraet wuerden sie sonst im Menue wirken, das WebUI
# haette sie aber als Kanal-/Modus-Aenderung mitgezaehlt (derselbe Auseinanderlauf wie bei der offenen Ziffern-Eingabe).
MENU_DEPTH_MAX = 2   # tiefste Ebene (Wert aendern); BACK-Anzahl zum Schliessen = Ebene + 1
WHEEL_MAX_CLICKS = 5     # bis zu so vielen Schritten schickt das VFO-Rad einzelne UP/DOWN-Tipps, darueber die fertige Frequenz
WHEEL_MAX_STEPS = 2000
MENU_WINDOW = 10.0
MENU_OPEN_HOLD = 2.0
MENU_KEYS = {'MENU_BACK': '25', 'MENU_UP': '26', 'MENU_DOWN': '27', 'MENU_ENTER': '1E'}
# --- P-Taste per Geraete-Menue belegen (Mic-Typ TYPE2 noetig; das Geraet meldet nichts zurueck) ---
# Firmware-Pfade: Menue oeffnen (FUNC 2 s), 'down' x Menuepunkt, ENTER, 'down' x Taste (P4=1, P3=2, P2=3, P1=4), ENTER,
# Auswahlring per links/rechts, ENTER, BACK, BACK. Ring: Reihenfolge am Geraet (VFO = Index 8).
PKEY_RING = ['OFF', 'MUTE', 'MODE', 'VOX', 'EMG', 'ASQ', 'DW', 'CT-DC', 'VFO', 'SCAN/SKIP', 'CLARIF']
PKEY_PATHS = {
    'fw1': {'item_downs': 3, 'key_downs': {'P4': 1, 'P3': 2, 'P2': 3, 'P1': 4}},
}
PKEY_PRESS = 0.15
PKEY_GAP = 0.30


def pkey_ring_for(model):
    """Neue Firmware: 11 Eintraege (mit CLARIF am Ende); alte Firmware: 10 Eintraege (ohne CLARIF)."""
    return PKEY_RING if model == 'new' else PKEY_RING[:-1]


def pkey_sequence(key, cur, target, fw='fw1', model='new'):
    """Tastenfolge (Hexcodes, Haltezeit) fuer: P-Taste `key` von Ring-Index `cur` auf `target` stellen."""
    path = PKEY_PATHS[fw]
    n = len(pkey_ring_for(model))
    fwd = (target - cur) % n
    back = (cur - target) % n
    if cur == 0:
        ring = ['26'] * fwd          # von OFF immer nur nach rechts: gleich fuer alte und neue Firmware (CLARIF steht hinter VFO)
    else:
        ring = ['26'] * fwd if fwd <= back else ['27'] * back
    seq = [('31', MENU_OPEN_HOLD)]
    seq += [('27', PKEY_PRESS)] * path['item_downs'] + [('1E', PKEY_PRESS)]
    seq += [('27', PKEY_PRESS)] * path['key_downs'][key] + [('1E', PKEY_PRESS)]
    seq += [(k, PKEY_PRESS) for k in ring] + [('1E', PKEY_PRESS), ('25', PKEY_PRESS), ('25', PKEY_PRESS)]
    return seq


def menu_send_keys(seq):
    """Tastenfolge [(hex, Haltezeit)] ans Geraet (Menue-Fenster wird mitgefuehrt). Gibt Abbruchtext oder None zurueck."""
    for hx, hold in seq:
        if radio.is_tx:
            return "Aborted: transmitting."
        with radio.lock:
            radio.ser.write(bytes.fromhex(f"41000100{hx}000006"))
            time.sleep(hold)
            radio.ser.write(bytes.fromhex(f"41000000{hx}000006"))
            radio.menu_until = time.time() + MENU_WINDOW
        time.sleep(PKEY_GAP)
    return None


# --- Band-Umschaltung VFO <-> Kanal auch am Geraet tasten: P-Taste (mit VFO belegt) druecken, danach Festwert eintippen ---
P_KEYS_ENABLED = False           # P1-P4 per WebUI: aus (Code bleibt fuer spaeter erhalten)
BANDKEY_FIXED_VFO = '2755500'     # 27.555 MHz (Ziffern x10 Hz)
BANDKEY_FIXED_CH = '01'           # Kanal 01
BANDKEY_WAIT = 0.8                # Pause nach dem P-Tastendruck, bevor getippt wird
P_CODES = {'P1': '1A', 'P2': '1B', 'P3': '1C', 'P4': '1D'}


def vfo_pkey_hex():
    """Hexcode einer P-Taste, die laut config.json auf VFO belegt ist (sonst None)."""
    ring = radio.config.get("pkey_ring", {}) or {}
    for k in ('P1', 'P2', 'P3', 'P4'):
        if ring.get(k) == PKEY_RING.index('VFO'):
            return P_CODES[k]
    return None


def band_switch_keys(to_vfo):
    """Tastenfolge fuer den Wechsel Kanal->VFO (to_vfo) bzw. VFO->Kanal."""
    digits = BANDKEY_FIXED_VFO if to_vfo else BANDKEY_FIXED_CH
    return digits


def band_switch_macro(to_vfo, pkey_hex):
    """Laeuft im Hintergrund: P-Taste druecken, Festwert tippen. Blockiert solange die Menue-Tasten (pkey_busy)."""
    try:
        err = menu_send_keys([(pkey_hex, PKEY_PRESS)])
        if not err:
            time.sleep(BANDKEY_WAIT)
            err = menu_send_keys([(key_codes[d], 0.10) for d in band_switch_keys(to_vfo)])
        print(f"[BANDKEY] {'VFO' if to_vfo else 'Kanal'}: " + (err or "gesendet"))
    finally:
        radio.menu_until = 0.0
        radio.pkey_busy = False


# --- Firmware-Erkennung per Kamera: Menue -> "6 Device Infor" -> "6.1 LCD Soft Ver" (zeigt AE5900 V1.1 = alt, V1.12 = neu) ---
FW_ITEM_DOWNS = 5
FW_GRABS = 10
FW_GRAB_GAP = 0.5
FW_WARMUP = 1.5          # Kamera nach dem ersten Bild noch kurz einregeln lassen (Belichtung/Fokus)
FW_OCR_BUDGET = 45.0     # maximale Lesezeit in Sekunden (Raspberry Pi 3 ist langsam)


def fw_classify(txt):
    """OCR-Text -> 'old' / 'new' / None. Nur die Zeichen hinter 'AE5900 V' zaehlen. V1.12 (neu) endet auf 2 und wird oft als
    'e'/'z' gelesen; V1.1 (alt) enthaelt nie eine 2. Eindeutig alt nur bei '1', '11' oder '111' ohne 2."""
    m = re.search(r'AE\s*[5S]\s*9\s*[0O]\s*[0O]\s*[VvY]([^\n]{0,8})', txt)
    if not m:
        return None
    tail = m.group(1)
    tok = re.match(r'\s*(\S+)', tail)
    if tok and len(tok.group(1)) >= 3:                 # 'ile' = 1,1,2: letzte Stelle e/z als 2 lesen
        t0 = tok.group(1)
        tail = t0[:-1] + t0[-1].translate(str.maketrans('eEzZ', '2222'))
    d = re.sub(r'\D', '', tail.translate(str.maketrans('OoIil|', '001111')))
    if not d.startswith('1'):
        return None
    if d.endswith('2'):
        return 'new'
    if d in ('1', '11', '111'):
        return 'old'
    return None


def _fw_display_box(path, rot180, W=128, H=72, thr=170):
    """Helle Display-Flaeche im Bild finden (Anteile 0..1) - ohne numpy/PIL, nur ffmpeg + Python."""
    vf = ("transpose=2,transpose=2," if rot180 else "") + f"scale={W}:{H}:flags=area,format=gray"
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vf', vf, '-frames:v', '1', '-f', 'rawvideo', '-'],
                         capture_output=True).stdout
    if len(raw) < W * H:
        return None
    cols = [0] * W
    rows = [0] * H
    for y in range(H):
        for x in range(W):
            if raw[y * W + x] > thr:
                cols[x] += 1
                rows[y] += 1
    xs = [x for x in range(W) if cols[x] >= 4]
    ys = [y for y in range(H) if rows[y] >= 4]
    if not xs or not ys:
        return None
    return xs[0] / W, xs[-1] / W, ys[0] / H, ys[-1] / H


# Lesestrategien (Zuschnitt auf die helle Display-Flaeche, Rand, Skalierung, tesseract-psm). Je nach Kameraabstand und Licht
# klappt mal die eine, mal die andere (Nahaufnahme: ganzes Bild; Abstand/dunkel: Ausschnitt) - die erfolgreiche wird gemerkt.
FW_STRATEGIES = (
    ('box', 0.02, 1000, ('6', '4')),
    ('full', None, 1600, ('6',)),
    ('box', 0.08, 1600, ('6',)),
)


def _fw_try(jpg, rot, strat, classify=None):
    classify = classify or fw_classify
    kind, mg, sc, psms = strat
    png = jpg + ('.r.png' if rot else '.n.png')
    pre = "transpose=2,transpose=2," if rot else ""
    if kind == 'box':
        box = _fw_display_box(jpg, rot)
        if box:
            x0, x1, y0, y1 = box
            x0 = max(0.0, x0 - mg); y0 = max(0.0, y0 - mg)
            w = min(1.0, x1 + mg) - x0; h = min(1.0, y1 + mg) - y0
            pre += f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x0:.4f}:ih*{y0:.4f},"
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', jpg, '-vf', pre + f"scale={sc}:-1:flags=lanczos,format=gray", png],
                       capture_output=True)
    if r.returncode != 0:
        return None, ''
    raws = []
    try:
        for psm in psms:
            t = subprocess.run(['tesseract', png, '-', '--psm', psm], capture_output=True, text=True).stdout
            raws.append(t)
            c = classify(t)
            if c is not None:
                return c, t
    finally:
        try: os.remove(png)
        except OSError: pass
    return None, '\n'.join(raws)






def cam_current_jpeg():
    with cam_stream._cond:
        return cam_stream._frame


FW_JOB = {}


def fw_phase(name):
    FW_JOB["phase"] = name
    FW_JOB["phase_since"] = time.time()


def fw_job_info():
    """Fortschritt fuer die Oberflaeche: aktuelle Phase mit Sekunden, Gesamtzeit, am Ende das Ergebnis."""
    if not FW_JOB:
        return {"FW_RUNNING": False, "FW_DONE": False}
    now = time.time()
    d = {"FW_RUNNING": not FW_JOB.get("done"), "FW_DONE": bool(FW_JOB.get("done")),
         "FW_PHASE": FW_JOB.get("phase", ""), "FW_PHASE_S": round(now - FW_JOB.get("phase_since", now), 1),
         "FW_TOTAL_S": round((FW_JOB.get("finished") or now) - FW_JOB.get("started", now), 1)}
    if FW_JOB.get("done") and FW_JOB.get("result"):
        d.update(FW_JOB["result"])
    return d




# --- Status check = 1. Firmware lesen, 2. P4-Anzeige als kleines Schwarzweiss-Bild (der Mensch liest besser als OCR) ---
P4_PATH = [('31', MENU_OPEN_HOLD)] + [('27', PKEY_PRESS)] * 3 + [('1E', PKEY_PRESS), ('27', PKEY_PRESS), ('1E', PKEY_PRESS)]
P4_EXIT = [('1E', PKEY_PRESS), ('25', PKEY_PRESS), ('25', PKEY_PRESS)]
P4_GRABS = 4
P4_IMG_W = 320


def p4_make_image(jpgs):
    """Beste Aufnahme -> Display-Ausschnitt, richtig herum (per OCR-Treffer 'Microphone/Key/Back'), Graustufen, klein.
    Gibt eine data:-URL (jpeg) oder None zurueck."""
    import base64
    jpg = jpgs[len(jpgs) // 2] if jpgs else None
    if not jpg:
        return None
    ok = lambda t: 'ok' if re.search(r'Micro|Key\s*P|Back|Soft|Step|Freq|Infor', t, re.I) else None
    rot = False
    for r in (False, True):
        c, _t = _fw_try(jpg, r, FW_STRATEGIES[0], ok)
        if c:
            rot = r
            break
    pre = "transpose=2,transpose=2," if rot else ""
    box = _fw_display_box(jpg, rot, thr=90)           # niedrige Schwelle: auch die dunkelblauen Display-Bereiche zaehlen mit
    if box:
        x0, x1, y0, y1 = box
        mg = 0.04
        x0 = max(0.0, x0 - mg); y0 = max(0.0, y0 - mg)
        w = min(1.0, x1 + mg) - x0; h = min(1.0, y1 + mg) - y0
        pre += f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x0:.4f}:ih*{y0:.4f},"
    out = jpg + '.p4.jpg'
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', jpg, '-vf', pre + f"scale={P4_IMG_W}:-1:flags=lanczos,format=gray",
                        '-q:v', '4', out], capture_output=True)
    if r.returncode != 0 or not os.path.exists(out):
        return None
    with open(out, 'rb') as fh:
        data = fh.read()
    try: os.remove(out)
    except OSError: pass
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def menu_photo(path, exit_keys, grabs=P4_GRABS):
    """Menue-Tasten `path` senden, Bilder aufnehmen, Menue per `exit_keys` verlassen, Display als kleines Foto liefern.
    Gibt (Fehlertext|None, data-URL|None). Setzt voraus: radio.pkey_busy ist gesetzt (der Aufrufer raeumt es auf)."""
    tmpd = None
    try:
        if not cam_stream.acquire():
            return "Camera: too many viewers.", None
        try:
            t_end = time.time() + 12
            while cam_current_jpeg() is None and time.time() < t_end:
                time.sleep(0.2)
            if cam_current_jpeg() is None:
                return "Camera gives no picture (" + str(cam_stream.info().get("state")) + ").", None
            time.sleep(FW_WARMUP)
            note, jpgs, tmpd = _menu_capture(path, exit_keys, grabs)
        finally:
            cam_stream.release()
        if note:
            return note + " The radio menu may still be open: check the display.", None
        fw_phase("Preparing picture")
        return None, p4_make_image(jpgs)
    finally:
        radio.menu_until = 0.0
        radio.menu_depth = 0
        if tmpd:
            shutil.rmtree(tmpd, ignore_errors=True)




FW_PATH = [('31', MENU_OPEN_HOLD)] + [('27', PKEY_PRESS)] * FW_ITEM_DOWNS + [('1E', PKEY_PRESS)]
FW_EXIT = [('25', PKEY_PRESS), ('25', PKEY_PRESS)]


def status_job_run():
    """Hintergrund-Job fuer den Status-Check-Button: Foto der Firmware-Anzeige, danach Foto der P4-Anzeige.
    Der Mensch liest die Bilder und stellt die Auswahlfelder selbst ein (kein OCR)."""
    res = {"MENU_NOTE": "", "FW_IMG": None, "P4_IMG": None, "FW_SUGGEST": None}
    try:
        fw_phase("Firmware screen")
        err, res["FW_IMG"] = menu_photo(FW_PATH, FW_EXIT, P4_GRABS)
        if err:
            res["MENU_NOTE"] = "Firmware: " + err
        else:
            fw_phase("P4 key screen")
            err, res["P4_IMG"] = menu_photo(P4_PATH, P4_EXIT, P4_GRABS)
            if err:
                res["MENU_NOTE"] = "P4: " + err
            elif res["FW_IMG"] and res["P4_IMG"]:
                res["MENU_NOTE"] = "Done. Read the version (V 1.1 or V 1.12) and the P4 function from the pictures and set the selections."
            else:
                res["MENU_NOTE"] = "A picture could not be made (ffmpeg?)."
    except Exception as e:
        res["MENU_NOTE"] = f"Status check failed: {e}"
    finally:
        radio.pkey_busy = False
        print(f"[STATUS] {res.get('MENU_NOTE')}")
        FW_JOB["result"] = res
        FW_JOB["finished"] = time.time()
        FW_JOB["done"] = True


# --- VFO-Step per Geraetemenue (zweistufig: erst lesen, nach der Analyse setzen) ---
# Weg (beide Firmwares): FUNC 2 s, ENTER, 8x runter, ENTER (Werteliste). Ende: ENTER, BACK, BACK.
# Werteliste laeuft um; 27 = voriger Wert, 26 = naechster Wert.
VFO_STEPS = ['10Hz', '100Hz', '1kHz', '5kHz', '10kHz', '100kHz', '1MHz']
VFO_STEP_PATH = [('31', MENU_OPEN_HOLD), ('1E', PKEY_PRESS)] + [('27', PKEY_PRESS)] * 8 + [('1E', PKEY_PRESS)]
VFO_STEP_EXIT = [('1E', PKEY_PRESS), ('25', PKEY_PRESS), ('25', PKEY_PRESS)]
VFO_STEP_HZ = [10, 100, 1000, 5000, 10000, 100000, 1000000]     # gleiche Reihenfolge wie VFO_STEPS
VS_GRABS = 10
VS_OCR_BUDGET = 60.0




def vfo_step_clicks(cur, target):
    """Kuerzester Weg im umlaufenden Ring: Liste der Tasten ('26' = naechster, '27' = voriger Wert)."""
    n = len(VFO_STEPS)
    fwd = (target - cur) % n
    back = (cur - target) % n
    return ['26'] * fwd if fwd <= back else ['27'] * back














def _menu_capture(path, exit_keys, grabs):
    """Kamera laeuft schon. Menue bis zur Lese-Anzeige fahren, Bilder aufnehmen, Menue verlassen.
    Gibt (fehlertext|None, [jpg-Pfade], tmpdir) zurueck."""
    fw_phase("Scrolling menu")
    note = menu_send_keys(path)
    if note:
        return note, [], None
    time.sleep(0.6)
    fw_phase("Capturing")
    tmpd = tempfile.mkdtemp(prefix='ae_vs_')
    jpgs = []
    for i in range(grabs):
        fr = cam_current_jpeg()
        if fr:
            fn = os.path.join(tmpd, f'f{i}.jpg')
            with open(fn, 'wb') as fh:
                fh.write(fr)
            jpgs.append(fn)
        time.sleep(FW_GRAB_GAP)
    radio.menu_until = time.time() + MENU_WINDOW
    fw_phase("Leaving menu")
    return menu_send_keys(exit_keys), jpgs, tmpd


# --- Display-Pruefung: zeigt das Geraet den VFO-Modus, einen Kanal oder ein Menue? (nur Lesen, es werden keine Tasten gesendet) ---
DC_GRABS = 6
DC_OCR_BUDGET = 40.0


def dc_classify(txt):
    """OCR-Text des Display-Bildes -> 'menu' / 'vfo' / 'channel' / None.
    Menue-Woerter zuerst (auch dort steht 'VFO Freq Step'); 'VFO' gross nur im VFO-Betrieb; Hauptbildschirm erkennt man an USB/LSB/RFG/SIG."""
    t = txt.replace('\n', ' ')
    if re.search(r'\b(Back|Exit|Functions|Para|Step|Freq|Range|Shift|Beep|Reset)\b', t, re.I):
        return 'menu'
    main = re.search(r'(USB|LSB|\bAM\b|\bFM\b|RFG|REG|SIG|dB)', t)
    if re.search(r'V\s?[FEPT]\s?[O0Q]', t):
        return 'vfo' if main or True else None
    if main:
        return 'channel'
    return None


def dc_read_frame(jpg, hint=None):
    """Ein Bild lesen. Gibt (zustand|None, hint) zurueck. Probiert zuerst aufrecht, dann um 180 Grad gedreht."""
    combos = [(r, sc, psm) for r in (False, True) for sc in (1600, 1280) for psm in ('11', '6')]
    if hint in combos:
        combos.remove(hint)
        combos.insert(0, hint)
    for rot, sc, psm in combos:
        png = jpg + '.d.png'
        pre = "transpose=2,transpose=2," if rot else ""
        try:
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', jpg, '-vf', pre + f'scale={sc}:-1:flags=lanczos,format=gray', png],
                           capture_output=True)
            t = subprocess.run(['tesseract', png, '-', '--psm', psm], capture_output=True, text=True).stdout
        finally:
            try: os.remove(png)
            except OSError: pass
        c = dc_classify(t)
        if c:
            return c, (rot, sc, psm)
    return None, hint


def dc_vote(jpgs):
    counts = {}
    hint = None
    t0 = time.time()
    for j in jpgs:
        c, hint = dc_read_frame(j, hint)
        if c:
            counts[c] = counts.get(c, 0) + 1
        if counts and max(counts.values()) >= 2 and len(counts) == 1:
            break
        if time.time() - t0 > DC_OCR_BUDGET:
            break
    if counts:
        best = max(counts, key=counts.get)
        if counts[best] >= 2 and all(counts[best] > v for k, v in counts.items() if k != best):
            return best, counts
    return None, counts


def dc_job_run():
    res = {"MENU_NOTE": "", "DC_STATE": None}
    tmpd = None
    try:
        try:
            if not cam_stream.acquire():
                res["MENU_NOTE"] = "Camera: too many viewers."
                return
            try:
                t_end = time.time() + 12
                while cam_current_jpeg() is None and time.time() < t_end:
                    time.sleep(0.2)
                if cam_current_jpeg() is None:
                    res["MENU_NOTE"] = "Camera gives no picture (" + str(cam_stream.info().get("state")) + ")."
                    return
                time.sleep(FW_WARMUP)
                fw_phase("Capturing")
                tmpd = tempfile.mkdtemp(prefix='ae_dc_')
                jpgs = []
                for i in range(DC_GRABS):
                    fr = cam_current_jpeg()
                    if fr:
                        fn = os.path.join(tmpd, f'f{i}.jpg')
                        with open(fn, 'wb') as fh:
                            fh.write(fr)
                        jpgs.append(fn)
                    time.sleep(FW_GRAB_GAP)
            finally:
                cam_stream.release()
        finally:
            radio.pkey_busy = False
        fw_phase("Reading display")
        state, counts = dc_vote(jpgs)
        res["DC_STATE"] = state
        webui_vfo = (radio.config.get("current_band") == "VFO")
        if state == 'vfo':
            res["MENU_NOTE"] = "Display shows VFO mode." + ("" if webui_vfo else " WebUI is on a channel band: not in sync.")
        elif state == 'channel':
            res["MENU_NOTE"] = "Display shows channel mode." + (" WebUI is on VFO: not in sync." if webui_vfo else "")
        elif state == 'menu':
            res["MENU_NOTE"] = "A radio menu is open on the display."
        else:
            try:
                dd = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fw_debug')
                shutil.rmtree(dd, ignore_errors=True)
                os.makedirs(dd, exist_ok=True)
                for k, jf in enumerate(jpgs[:6]):
                    shutil.copy(jf, os.path.join(dd, f'main{k}.jpg'))
            except Exception as _e:
                print(f"[DC] Debug-Bilder nicht gespeichert: {_e}")
            res["MENU_NOTE"] = "Could not read the display reliably. Debug pictures saved in fw_debug/."
        res["DC_COUNTS"] = counts
    except Exception as e:
        res["MENU_NOTE"] = f"Display check failed: {e}"
    finally:
        radio.pkey_busy = False
        if tmpd:
            shutil.rmtree(tmpd, ignore_errors=True)
        print(f"[DC] {res['MENU_NOTE']} counts={res.get('DC_COUNTS')}")
        FW_JOB["result"] = res
        FW_JOB["finished"] = time.time()
        FW_JOB["done"] = True


def vs_sync_webui(idx):
    """Schrittweite des WebUI-VFO an den (gelesenen oder gesetzten) Wert des Geraets angleichen."""
    hz = VFO_STEP_HZ[idx]
    radio.vfo_step = hz
    radio.config["vfo_step"] = hz
    radio.config["vfo_step_idx"] = idx
    radio.save_config()
    res_hz = hz
    return res_hz


def vfostep_job_run(target, cur):
    """Lesen (target None): Menue bis zur Werteliste, Foto, Menue verlassen. Setzen: von `cur` nach `target` klicken, wenn die
    Kamera erlaubt ist mit Foto der neuen Anzeige zur Kontrolle. Der Mensch gibt den aktuellen Wert selbst an."""
    res = {"MENU_NOTE": "", "VS_IMG": None, "VS_HZ": None}
    try:
        use_cam = bool(ae_cam is not None and cam_stream is not None and radio.config.get("cam_enabled")
                       and radio.config.get("cam_read") and shutil.which('ffmpeg'))
        if target is None:
            seq = list(VFO_STEP_PATH)
        else:
            if cur == target:
                res["VS_HZ"] = vs_sync_webui(target)
                res["MENU_NOTE"] = f"VFO step is already {VFO_STEPS[target]}: nothing to do. WebUI step adjusted."
                return
            seq = VFO_STEP_PATH + [(k, PKEY_PRESS) for k in vfo_step_clicks(cur, target)]
        fw_phase("Operating menu")
        if use_cam:
            err, res["VS_IMG"] = menu_photo(seq, VFO_STEP_EXIT, 3)
        else:
            err = menu_send_keys(seq + VFO_STEP_EXIT)
            radio.menu_until = 0.0
            radio.menu_depth = 0
            if err:
                err += " The radio menu may still be open: check the display."
        if err:
            res["MENU_NOTE"] = err
            return
        if target is None:
            res["MENU_NOTE"] = "Read the VFO step from the picture and set 'Current' accordingly."
        else:
            res["VS_HZ"] = vs_sync_webui(target)
            res["MENU_NOTE"] = f"VFO step set: {VFO_STEPS[cur]} -> {VFO_STEPS[target]}. WebUI step adjusted." + (" Check the picture." if use_cam else " The radio gives no feedback: check the display.")
    except Exception as e:
        res["MENU_NOTE"] = f"VFO step failed: {e}"
    finally:
        radio.menu_until = 0.0
        radio.menu_depth = 0
        radio.pkey_busy = False
        print(f"[VS] {res['MENU_NOTE']}")
        FW_JOB["result"] = res
        FW_JOB["finished"] = time.time()
        FW_JOB["done"] = True


MODE_CMDS = {'MODE_FM': 'FM', 'MODE_AM': 'AM', 'MODE_USB': 'USB', 'MODE_LSB': 'LSB'}


def vfo_apply_digits(buf, locked=False):
    """VFO-Frequenz aus 3-7 Ziffern (Einheit 10 Hz): fehlende Stellen hinten werden mit Nullen aufgefuellt.
    Setzt den RAM-Stand und schickt die Ziffernkette ans Funkgeraet. Gibt (ok, 7-stellige Ziffern) zurueck."""
    digits = str(buf).ljust(7, '0')[:7]
    target_hz = int(digits) * 10
    if not (24715000 <= target_hz <= 30105000):
        return False, digits
    radio.vfo_freq = target_hz
    radio.config["vfo_freq"] = target_hz
    freq_mhz_str = f"{target_hz / 1_000_000:.3f}"
    radio.current_ch = 0
    for ch_num, f_str in BASE_EU.items():
        if f_str == freq_mhz_str:
            radio.current_ch = int(ch_num)
            break
    radio.save_config()
    if radio.ser:
        import contextlib
        with (contextlib.nullcontext() if locked else radio.lock):      # locked=True: Aufrufer haelt radio.lock schon
            for char in digits:
                if char in key_codes:
                    radio.ser.write(bytes.fromhex(f"41000100{key_codes[char]}000006"))
                    time.sleep(0.10)
                    radio.ser.write(bytes.fromhex(f"41000000{key_codes[char]}000006"))
                    time.sleep(0.10)
    return True, digits


def menu_is_open():
    return time.time() < getattr(radio, 'menu_until', 0.0)


def menu_status_fields():
    left = max(0.0, getattr(radio, 'menu_until', 0.0) - time.time())
    cur = radio.mode_idx
    reach = []
    for name in ('FM', 'AM', 'USB', 'LSB'):
        if name in MODES:
            idx = MODES.index(name)
            if idx == cur or radio.mode_click_steps(cur, idx) is not None:
                reach.append(name)
    return {"MENU_OPEN": left > 0, "MENU_LEFT": round(left, 1), "MENU_DEPTH": getattr(radio, 'menu_depth', 0) if left > 0 else 0, "MODE_REACH": reach}


def menu_blocks(cmd):
    """Haupttasten, die bei offenem Geraete-Menue gesperrt sind. PTT LOSLASSEN, Einstellungen, STATUS, Software-VOX und
    Programme (JS8Call/Hamlib) bleiben frei."""
    if cmd in MENU_KEYS or cmd == 'MENU_OPEN':
        return False
    if cmd in INPUT_ABORT_KEYS or cmd in ('SSCAN', 'MW_TOGGLE', 'FULL_ASQ_SQ_SYNC', 'SQUELCHMAXUP', 'SQUELCHMAXDOWN', 'VFO_WHEEL'):
        return True
    if re.fullmatch(r'K\d', cmd):
        return True
    if cmd in ('CLARUP', 'CLARDN', 'CLARHZ', 'FUNC_KEY', 'ACTION', 'EMG_TOGGLE', 'DEVBUTTONUP', 'DEVBUTTONDOWN',
               'DEVROTATEUP', 'DEVROTATEDOWN', 'DEVXUP', 'DEVXDOWN'):
        return True
    if cmd in INPUT_ABORT_PTT and not radio.is_tx:
        return True
    return False


# Bei Makros (A/SQ +/-, ASQ, LOCK, MUTE) genuegt der EINE Tipp der ersten Taste - der Rest des Makros wuerde sonst schon wirken.
INPUT_ABORT_KEYS = {'U': '10', 'D': '11', 'M': '0D',
                    'SQUELCHUP': '24', 'SQUELCHDOWN': '24', 'ASQ_ON_OFF': '24',
                    'LOCKDEV': '1E', 'MUTECOMBBTN': '34',
                    'P1': '1A', 'P2': '1B', 'P3': '1C', 'P4': '1D',
                    'MODE_FM': '0D', 'MODE_AM': '0D', 'MODE_USB': '0D', 'MODE_LSB': '0D'}
# PTT zum SENDEN beendet die offene Eingabe ebenfalls (siehe api_cmd). Loslassen wird nie abgefangen.
INPUT_ABORT_PTT = ('P', 'PTT_ON')


@app.route('/api/cmd/<cmd>')
def api_cmd(cmd):
    global MODES, LAST_BROWSER_HEARTBEAT
    LAST_BROWSER_HEARTBEAT = time.time()
    
    # Sicherstellen, dass 'val' sicher ausgelesen wird, BEVOR der Thread-Lock greift
    val = request.args.get('val')

    # --- P-TASTE BELEGEN (Menue-Automatik) ---
    if cmd == 'PKEY_ASSIGN':
        def _note(t, ok=False):
            _st = get_current_status_dict()
            _st["MENU_NOTE"] = t
            print(f"[PKEY] {t}")
            _st["PKEY_OK"] = ok
            return jsonify(_st)
        _key = (request.args.get('key') or '').upper()
        try:
            _cur = int(request.args.get('from', '0'))
            _tgt = int(request.args.get('to', str(PKEY_RING.index('VFO'))))
        except ValueError:
            return _note("Invalid values.")
        _model = 'old' if request.args.get('model') == 'old' else 'new'
        n = len(pkey_ring_for(_model))
        if _key not in PKEY_PATHS['fw1']['key_downs'] or not (0 <= _cur < n) or not (0 <= _tgt < n):
            return _note("Invalid key or assignment.")
        if not radio.ser:
            return _note("No serial connection.")
        if radio.is_tx:
            return _note("Not while transmitting.")
        if radio.config.get("lock_enabled", False):
            return _note("Key lock is active: unlock the radio first.")
        if radio.pkey_busy or menu_is_open():
            return _note("Radio menu is already open or busy.")
        if _cur == _tgt:
            radio.config["pkey_fw"] = _model
            radio.config.setdefault("pkey_ring", {})[_key] = _tgt
            if PKEY_RING[_tgt] == 'VFO':
                radio.config[f"{_key.lower()}_label"] = 'VFO'
            radio.save_config()
            return _note(f"{_key} is already set to {PKEY_RING[_tgt]}: nothing to do (noted in config.json).", True)
        radio.pkey_busy = True
        aborted = None
        try:
            aborted = menu_send_keys(pkey_sequence(_key, _cur, _tgt, model=_model))
        finally:
            radio.menu_until = 0.0
            radio.menu_depth = 0
            radio.pkey_busy = False
        if aborted:
            return _note(aborted + " The radio menu may still be open: check the display.")
        radio.config["pkey_fw"] = _model
        radio.config.setdefault("pkey_ring", {})[_key] = _tgt
        if PKEY_RING[_tgt] == 'VFO':
            radio.config[f"{_key.lower()}_label"] = 'VFO'      # Taste im WebUI entsprechend beschriften
        radio.save_config()
        return _note(f"{_key} set to {PKEY_RING[_tgt]} (saved in config.json). The radio gives no feedback: check the display. Radio must be in HF mode, mic type TYPE2.", True)

    # --- WEBUI-ZUSTAND KORRIGIEREN (nur Anzeige im WebUI, es werden KEINE Tasten ans Geraet gesendet) ---
    if cmd == 'SET_WEBUI_STATE':
        webui_state_set(request.args.get('val'))
        _st = get_current_status_dict()
        _st["MENU_NOTE"] = "WebUI set. No keys were sent to the radio."
        return jsonify(_st)
    if cmd == 'SET_CONN_TIMEOUT':
        try:
            radio.config["conn_timeout"] = min(45, max(5, int(request.args.get('val', 30))))
        except ValueError:
            pass
        radio.save_config()
        return jsonify({"conn_timeout": radio.config["conn_timeout"]})
    # --- VFO <-> KANAL UMSCHALTEN: Vorpruefung (nur wenn ein Geraet angeschlossen ist; sonst schaltet nur das WebUI) ---
    if cmd == 'SET_VFO_TOGGLE' and radio.ser:
        _vref = None
        if radio.is_tx:
            _vref = "Not while transmitting."
        elif radio.config.get("lock_enabled", False):
            _vref = "Key lock is active: unlock the radio first."
        elif radio.pkey_busy or menu_is_open():
            _vref = "Radio menu is open or busy."
        elif (radio.config.get("pkey_ring", {}) or {}).get('P4') != PKEY_RING.index('VFO'):
            _vref = "Radio key P4 is not set to VFO. Use 'Assign radio key P4 to VFO' first (otherwise P4 could trigger something else, e.g. VOX)."
        if _vref:
            _st = get_current_status_dict()
            _st["MENU_NOTE"] = _vref
            _st["VFO_TOGGLE_OK"] = False
            print(f"[VFO-TASTE] {_vref}")
            return jsonify(_st)

    # --- FIRMWARE PER KAMERA ERKENNEN (Vorschlag, wird nicht automatisch uebernommen; laeuft im Hintergrund, Status per FW_STATUS) ---
    if cmd == 'FW_STATUS':
        return jsonify(fw_job_info())
    if cmd == 'FW_DETECT':
        def _fnote(t):
            _st = get_current_status_dict()
            _st["MENU_NOTE"] = t
            _st["FW_DONE"] = True
            _st["FW_SUGGEST"] = None
            print(f"[FW] {t}")
            return jsonify(_st)
        if not radio.ser:
            return _fnote("No serial connection.")
        if radio.is_tx:
            return _fnote("Not while transmitting.")
        if radio.config.get("lock_enabled", False):
            return _fnote("Key lock is active: unlock the radio first.")
        if radio.pkey_busy or menu_is_open():
            return _fnote("Radio menu is already open or busy.")
        if ae_cam is None or cam_stream is None or not radio.config.get("cam_enabled"):
            return _fnote("Camera is switched off (Setup > Camera).")
        if not radio.config.get("cam_read"):
            return _fnote("Display read is not allowed (Setup > Camera > Display read allowed).")
        if not shutil.which('ffmpeg'):
            return _fnote("ffmpeg is missing: sudo apt install ffmpeg")
        radio.pkey_busy = True
        FW_JOB.clear()
        FW_JOB.update({"started": time.time(), "phase": "Starting camera", "phase_since": time.time(), "done": False, "result": None})
        threading.Thread(target=status_job_run, daemon=True, name="fw-detect").start()
        return jsonify(fw_job_info())

    # --- DISPLAY PRUEFEN (nur Lesen per Kamera: VFO / Kanal / Menue) ---
    if cmd == 'DISPLAY_CHECK':
        def _dnote(t):
            _st = get_current_status_dict()
            _st["MENU_NOTE"] = t
            _st["FW_DONE"] = True
            print(f"[DC] {t}")
            return jsonify(_st)
        if radio.pkey_busy:
            return _dnote("Radio menu is busy.")
        if ae_cam is None or cam_stream is None or not radio.config.get("cam_enabled"):
            return _dnote("Camera is switched off (Setup > Camera).")
        if not radio.config.get("cam_read"):
            return _dnote("Display read is not allowed (Setup > Camera > Display read allowed).")
        if not shutil.which('tesseract'):
            return _dnote("tesseract is missing: sudo apt install tesseract-ocr")
        if not shutil.which('ffmpeg'):
            return _dnote("ffmpeg is missing: sudo apt install ffmpeg")
        radio.pkey_busy = True
        FW_JOB.clear()
        FW_JOB.update({"started": time.time(), "phase": "Starting camera", "phase_since": time.time(), "done": False, "result": None})
        threading.Thread(target=dc_job_run, daemon=True, name="dispcheck").start()
        return jsonify(fw_job_info())

    # --- VFO-STEP (Menue-Automatik, zweistufig; Hintergrundjob, Status ueber FW_STATUS) ---
    if cmd == 'VFOSTEP_SYNC':                      # Nutzer hat den gelesenen Wert gewaehlt: WebUI-Schrittweite angleichen
        try:
            _i = int(request.args.get('idx', '-1'))
        except ValueError:
            _i = -1
        _st = get_current_status_dict()
        if 0 <= _i < len(VFO_STEPS):
            _st["VS_HZ"] = vs_sync_webui(_i)
            _st = get_current_status_dict()
            _st["VS_HZ"] = VFO_STEP_HZ[_i]
        return jsonify(_st)
    if cmd == 'VFOSTEP':
        def _vnote(t):
            _st = get_current_status_dict()
            _st["MENU_NOTE"] = t
            _st["FW_DONE"] = True
            print(f"[VS] {t}")
            return jsonify(_st)
        _to = request.args.get('to', '')
        _from = request.args.get('from', '')
        try:
            _tgt = int(_to) if _to != '' else None
            _cur = int(_from) if _from != '' else None
        except ValueError:
            return _vnote("Invalid values.")
        n = len(VFO_STEPS)
        if (_tgt is not None and not 0 <= _tgt < n) or (_cur is not None and not 0 <= _cur < n):
            return _vnote("Invalid VFO step.")
        if _tgt is not None and _cur is None:
            return _vnote("Set 'Current' first (read it from the picture).")
        if not radio.ser:
            return _vnote("No serial connection.")
        if radio.is_tx:
            return _vnote("Not while transmitting.")
        if radio.config.get("lock_enabled", False):
            return _vnote("Key lock is active: unlock the radio first.")
        if radio.pkey_busy or menu_is_open():
            return _vnote("Radio menu is already open or busy.")
        if _tgt is None:
            if ae_cam is None or cam_stream is None or not radio.config.get("cam_enabled"):
                return _vnote("Camera is switched off (Setup > Camera).")
            if not radio.config.get("cam_read"):
                return _vnote("Display read is not allowed (Setup > Camera > Display read allowed).")
            if not shutil.which('ffmpeg'):
                return _vnote("ffmpeg is missing: sudo apt install ffmpeg")
        radio.pkey_busy = True
        FW_JOB.clear()
        FW_JOB.update({"started": time.time(), "phase": "Starting", "phase_since": time.time(), "done": False, "result": None})
        threading.Thread(target=vfostep_job_run, args=(_tgt, _cur), daemon=True, name="vfostep").start()
        return jsonify(fw_job_info())

    if radio.pkey_busy and (cmd in MENU_KEYS or cmd == 'MENU_OPEN'):
        _st = get_current_status_dict()
        _st["MENU_NOTE"] = "P-key assignment running."
        return jsonify(_st)

    if cmd in ('CLARUP', 'CLARDN', 'CLARHZ') or cmd.startswith('SET_CLAR'):
        radio.clar_step_since = time.time()   # Server-Ablauf des Hz-Schritts neu starten

    if clar_lock_blocks_start(cmd):
        with radio.lock:
            print(f"[{cmd} gesperrt] Clarifier-Schritt aktiv - nicht gestartet.")
            return jsonify(get_current_status_dict())

    # NEU: die vier Such-/Blaetter-Modi (S-SCAN, MW, und die beiden neuen Longpress-"Blaetterer")
    # schliessen sich gegenseitig aus - jeder Modus-Start/jeder andere Tastendruck raeumt zuerst
    # alle anderen drei auf, damit nie zwei gleichzeitig um den Kanal konkurrieren.
    SCAN_MODE_CMDS = ('STATUS', 'MW_TOGGLE', 'SSCAN', 'SSCAN_STEP_TOGGLE', 'MW_STEP_TOGGLE')
    if cmd not in SCAN_MODE_CMDS and not cmd.startswith('SETSPEED_') and not cmd.startswith('SETSCROLL_') and not cmd.startswith('SETWA_'):
        radio.stop_sw_scan()
        if hasattr(radio, 'mw_active') and radio.mw_active: 
            radio.mw_active = False 
        radio.sw_step_active = False
        if hasattr(radio, 'mw_step_active') and radio.mw_step_active:
            radio.mw_step_active = False
    if cmd in ('SSCAN', 'MW_TOGGLE'):
        if hasattr(radio, 'mw_active') and radio.mw_active and cmd == 'SSCAN':
            radio.mw_active = False
        radio.sw_step_active = False
        if hasattr(radio, 'mw_step_active') and radio.mw_step_active:
            radio.mw_step_active = False
    if cmd in ('SSCAN_STEP_TOGGLE', 'MW_STEP_TOGGLE'):
        radio.stop_sw_scan()
        if hasattr(radio, 'mw_active') and radio.mw_active:
            radio.mw_active = False

    p_codes = {'P1':'1A', 'P2':'1B', 'P3':'1C', 'P4':'1D'}
    
    superkey_codes = {
        'FUNC_KEY':'0x31', 'ACTION':'0x1E', 'LOCKDEV':'0x1E:2', 'CLARUP':'0x26', 'CLARHZ':'0x1E', 'CLARDN':'0x27',
        'VOX_TOGGLE':'28', 'VOX_SETTING':'0x28:2', 'EMG_TOGGLE':'0x25', 'DEVBUTTONUP':'0x10', 'DEVBUTTONDOWN':'0x11',
        'DEVROTATEUP':'0x12', 'DEVROTATEDOWN':'0x13', 'DEVXUP':'0x26', 'DEVXDOWN':'0x27',
        'SQUELCHUP':'0x24, 0x26, 0x24', 'SQUELCHMAXUP':'0x24, 0x26:17, 0x24', 'SQUELCHDOWN':'0x24, 0x27, 0x24', 'SQUELCHMAXDOWN':'0x24, 0x27:17, 0x24',
        'MODE':'0x0D', 'MODELONG':'0x0D:2', 'MODEALT':'0x23', 'MUTECOMBBTN':'0x31, 0x1E', 'MUTESINGLEBTN':'0x34', 'DEVDW':'0x31, 0x27', 'DEVSCAN':'0x31, 0x26', 'ASQ_ON_OFF':'24:2'
    }

    with radio.lock:
        # --- GERAETE-MENUE OFFEN: Haupttasten sperren ---
        if menu_is_open() and menu_blocks(cmd):
            _st = get_current_status_dict()
            _st["MENU_NOTE"] = f"Radio menu is open ({int(menu_status_fields()['MENU_LEFT'])} s left): main keys are locked."
            return jsonify(_st)

        # --- ZIFFERN-EINGABE (0-, 1- ...) ABBRECHEN ---
        # Wartet das Funkgeraet auf die zweite Ziffer, nimmt es die naechste Kanal-/Modus-Taste NUR als "Eingabe
        # verlassen" und fuehrt sie nicht aus. Das WebUI hat sie bisher trotzdem ausgefuehrt (Kanal/Modus weitergezaehlt)
        # und die Eingabe erst nach der Wartezeit beendet -> WebUI und Geraet liefen auseinander. Jetzt: die Taste geht
        # unveraendert ans Geraet (das damit die Eingabe verlaesst), das WebUI beendet die Eingabe sofort und aendert
        # nichts. Erst der naechste Klick wirkt wirklich - auf beiden Seiten.
        # (Nur klassische CB-Baender; im VFO-Modus bekommt das Geraet die Ziffern erst am Ende.)
        # Bestaetigt: Kanal hoch/runter und Modus. Weitere Tasten hier eintragen, wenn sie sich genauso verhalten.
        _abort_ptt = (cmd in INPUT_ABORT_PTT and not radio.is_tx)       # Senden starten; Loslassen ist nie betroffen
        _abort_vox_label = (cmd in ('P1', 'P2', 'P3', 'P4') and "VOX" in radio.config.get(f"{cmd.lower()}_label", "").upper())
        if ((cmd in INPUT_ABORT_KEYS or _abort_ptt) and not _abort_vox_label and len(radio.key_buffer) > 0
                and radio.config.get("current_band", "EU") != "VFO"):
            _mode_now = MODES[radio.mode_idx].upper()
            _ignored = (cmd in ('U', 'D') and _mode_now in ("USB", "LSB", "CW") and effective_clar_step() != "STEP")
            if _mode_now == "PA" and cmd in ('U', 'D'):
                _ignored = True          # PA-Modus: UP/DOWN sind Lautstaerke, bleiben wie bisher
            if not _ignored:
                print(f"[KEYPAD ABBRUCH] Eingabe '{radio.key_buffer}' offen: '{cmd}' beendet nur die Eingabe (Geraet und WebUI).")
                if _abort_ptt:
                    # PTT-Tipp ueber den zentralen Weg (T/R-Umschalter!), aber OHNE is_tx zu setzen: das Geraet beendet damit
                    # nur die Eingabe. Kurz (80 ms), dann sofort wieder los.
                    if radio.ser and radio.ptt_wire(True) is not False:
                        time.sleep(0.08)
                        radio.ptt_wire(False)
                elif radio.ser:
                    _hx = INPUT_ABORT_KEYS[cmd]
                    radio.ser.write(bytes.fromhex(f"41000100{_hx}000006"))
                    time.sleep(0.08)
                    radio.ser.write(bytes.fromhex(f"41000000{_hx}000006"))
                radio.key_buffer = ""
                _st = get_current_status_dict()
                _st["KEY_BUF"] = ""
                return jsonify(_st)

        if cmd in ['VOLUP', 'VOLDOWN']:
            control_name = "Master"
            step = "5%+" if cmd == 'VOLUP' else "5%-"
            os.system(f"amixer set '{control_name}' {step}")
            current_vol = radio.config.get("vol", 85)
            if cmd == 'VOLUP': 
                radio.config["vol"] = min(100, current_vol + 5)
            else: 
                radio.config["vol"] = max(0, current_vol - 5)
            radio.save_config()

        elif cmd == 'VOX_TOGGLE':
            # Software-VOX (kein Befehl mehr an das Funkgeraet)
            radio.config["vox_enabled"] = not radio.config.get("vox_enabled", False)
            radio.save_config()
            print("[VOX] Software-VOX " + ("AN" if radio.config["vox_enabled"] else "AUS"))

        elif cmd == 'VFO_WHEEL':
            # VFO-Rad im Browser: steps = Anzahl Rastpunkte (+ hoch, - runter), jeder Punkt = eingestellte VFO-Schrittweite.
            # Wenige Schritte: einzelne UP/DOWN-Tipps ans Geraet. Viele auf einmal (schnelles Wischen): die fertige Frequenz
            # als Ziffernkette schicken, das dauert immer gleich lang (und gleicht die Anzeige mit dem Geraet ab).
            try:
                _n = int(request.args.get('steps', '0'))
            except ValueError:
                _n = 0
            _n = max(-WHEEL_MAX_STEPS, min(WHEEL_MAX_STEPS, _n))
            if (radio.config.get("current_band", "EU") != "VFO" or radio.is_tx or radio.config.get("lock_enabled", False)
                    or MODES[radio.mode_idx].upper() == "PA" or _n == 0):
                return jsonify(get_current_status_dict())
            radio.key_buffer = ""
            _step = max(1, int(radio.config.get("vfo_step", 1000)))
            _target = min(30105000, max(24715000, radio.vfo_freq + _n * _step))
            _eff = int(round((_target - radio.vfo_freq) / _step))
            if _eff != 0 and abs(_eff) <= WHEEL_MAX_CLICKS:
                _hx = "10" if _eff > 0 else "11"
                for _ in range(abs(_eff)):
                    if radio.ser:
                        radio.ser.write(bytes.fromhex(f"41000100{_hx}000006"))
                        time.sleep(0.08)
                        radio.ser.write(bytes.fromhex(f"41000000{_hx}000006"))
                        time.sleep(0.08)
                radio.vfo_freq = _target
                radio.config["vfo_freq"] = _target
                _mhz = f"{_target / 1_000_000:.3f}"
                radio.current_ch = 0
                for _c, _f in BASE_EU.items():
                    if _f == _mhz:
                        radio.current_ch = int(_c)
                        break
                radio.save_config()
                print(f"[VFO RAD] {abs(_eff)}x {'UP' if _eff > 0 else 'DOWN'} -> {_target} Hz")
            elif _eff != 0:
                _ok, _dg = vfo_apply_digits(str(int(round(_target / 10.0))).zfill(7), locked=True)
                print(f"[VFO RAD] {_eff:+d} Schritte als Frequenz gesendet: {_dg} ({'ok' if _ok else 'ausserhalb'})")
            return jsonify(get_current_status_dict())

        elif cmd in ['U', 'D']:
            band = radio.config.get("current_band", "EU")
            current_hardware_mode = MODES[radio.mode_idx].upper()

            # --- 1. SONDERFALL: PA-MODUS ---
            if current_hardware_mode == "PA":
                print(f"[PA-MODUS] Sende physische Lautstaerke-CAT-Befehle an die Hardware...")
                if radio.ser:
                    hex_cmd = "26" if cmd == 'U' else "27"
                    radio.ser.write(bytes.fromhex(f"41000100{hex_cmd}000006"))
                    time.sleep(0.08)
                    radio.ser.write(bytes.fromhex(f"41000000{hex_cmd}000006"))
                return jsonify(get_current_status_dict())

            # --- 2. SONDERFALL: REINER VFO MODUS ---
            if band == "VFO":
                step_size = radio.config.get("vfo_step", 1000)
                
                # Frequenz mathematisch hoch- oder runterzählen
                if cmd == 'U':
                    radio.vfo_freq = min(30105000, radio.vfo_freq + step_size)
                else:
                    radio.vfo_freq = max(24715000, radio.vfo_freq - step_size)
                
                radio.config["vfo_freq"] = radio.vfo_freq

                # Prüfen, ob die neue Frequenz zufällig exakt auf einem CB-Kanal liegt
                freq_mhz_str = f"{radio.vfo_freq / 1_000_000:.3f}"
                match_found = False
                for ch_num, f_str in BASE_EU.items():
                    if f_str == freq_mhz_str:
                        radio.current_ch = int(ch_num)
                        match_found = True
                        break
                if not match_found:
                    radio.current_ch = 0

                # === SENDELOGIK FÜR DIE UP/DN EMULATION AN DAS GERÄT  ===
                if radio.ser:
                    # Emuliert das physische Klicken am Mikrofon/Tastenfeld für das Funkgerät
                    hex_cmd = "10" if cmd == 'U' else "11"
                    radio.ser.write(bytes.fromhex(f"41000100{hex_cmd}000006"))
                    time.sleep(0.08)
                    radio.ser.write(bytes.fromhex(f"41000000{hex_cmd}000006"))

                radio.save_config()
                print(f"[VFO NAVIGATION] Frequenz per {cmd}-Taste auf {radio.vfo_freq} Hz geändert.")
                return jsonify(get_current_status_dict())

            # --- 3. NORMALE CB-KANAL-UMSCHALTUNG (WENN NICHT IM VFO-MODUS) ---
            clar_step = effective_clar_step()

            # === SPERRE: Solange ein Clarifier-Schritt (1/10/100 Hz) aktiv ist, tun UP/DOWN NICHTS ===
            # Frueher wurden UP/DOWN hier auf den Clarifier umgebogen (Offset +/-, Befehle 26/27). Das lief nicht sauber, weil
            # das Frontend die Tasten zwar sperren wollte, die Sperre aber sofort wieder aufgehoben wurde. Jetzt sind sie
            # eindeutig gesperrt - fuer den Clarifier gibt es CLAR+ / CLAR-. Gilt auch fuer jeden anderen Client und die Box.
            if current_hardware_mode in ["USB", "LSB", "CW"] and clar_step != "STEP":
                print(f"[UP/DOWN gesperrt] Clarifier-Schritt '{clar_step}' aktiv - {cmd} ignoriert.")
                return jsonify(get_current_status_dict())

            # --- AB HIER LÄUFT EUER ORIGINALER KANAL- UND FREQUENZ-CODE ABSOLUT UNBERÜHRT WEITER ---
            max_ch = 40
            if band == "DE": max_ch = 80
            elif band == "IN": max_ch = 27

            alter_kanal = radio.current_ch
            
            if cmd == 'U':
                radio.current_ch = (radio.current_ch % max_ch) + 1
            else:
                radio.current_ch = max_ch if radio.current_ch == 1 else radio.current_ch - 1

            # Deutschland Logik (Kanal 41-80) - Korrigierter Grenzwächter
            if band == "DE":
                alter_modus = MODES[radio.mode_idx].upper()
                if alter_kanal <= 40 and radio.current_ch > 40:
                    radio.config["backup_mode_idx"] = radio.mode_idx
                    radio.save_config()
                    if alter_modus != "FM":
                        radio.mode_idx = MODES.index("FM")
                        print(f"[TUNER DE] Grenzübergang > 40: Erzwinge FM.")
                elif alter_kanal > 40 and radio.current_ch <= 40:
                    radio.mode_idx = radio.config.get("backup_mode_idx", 2)
                    print(f"[TUNER DE] Grenzübergang <= 40: Modus wiederhergestellt.")

            if radio.ser:
                hex_cmd = "10" if cmd == 'U' else "11"
                radio.ser.write(bytes.fromhex(f"41000100{hex_cmd}000006"))
                time.sleep(0.08)
                radio.ser.write(bytes.fromhex(f"41000000{hex_cmd}000006"))

            # Synchronisiere CB-Frequenz in den VFO-Speicher
            matrix = bandMatrices.get(band, BASE_EU)
            ch_str = str(radio.current_ch).zfill(2)
            if ch_str in matrix:
                radio.vfo_freq = int(float(matrix[ch_str]) * 1_000_000)
                radio.config["vfo_freq"] = radio.vfo_freq

            radio.save_config()



        elif cmd in MODE_CMDS:
            # Direktwahl der Modulation: derselbe Weg wie "M <mode>" ueber Hamlib/OpenWebRX (Rotationsregeln, Mode-Skip
            # FW v1.12, DE ab Kanal 41 / EC nur FM<->PA), die noetigen Mode-Tastendruecke werden gesendet.
            _target = MODE_CMDS[cmd]
            if radio.is_tx:
                _st = get_current_status_dict()
                _st["MENU_NOTE"] = "No mode change while transmitting."
                return jsonify(_st)
            _prev = MODES[radio.mode_idx].upper()
            if _prev in ["AM", "FM", "UK"]:
                radio.config["asq_memory"] = radio.config.get("asq_enabled", False)
            _steps = radio.cat_set_mode(_target, echo_guard=False)
            _new = MODES[radio.mode_idx].upper()
            if _new in ["AM", "FM", "UK"]:
                radio.config["asq_enabled"] = radio.config.get("asq_memory", False)
            else:
                radio.config["asq_enabled"] = False
            radio.save_config()
            if _steps > 0 and radio.ser:
                for _ in range(_steps):
                    radio.ser.write(bytes.fromhex("410001000D000006"))
                    time.sleep(0.09)
                    radio.ser.write(bytes.fromhex("410000000D000006"))
                    time.sleep(0.12)
            elif _steps == 0 and _new != _target:
                _st = get_current_status_dict()
                _st["MENU_NOTE"] = f"{_target} is not reachable in this band/with these mode-skip settings."
                return jsonify(_st)

        elif cmd == 'MENU_OPEN' or cmd in MENU_KEYS:
            if radio.is_tx:
                _st = get_current_status_dict()
                _st["MENU_NOTE"] = "No radio menu while transmitting."
                return jsonify(_st)
            if cmd != 'MENU_OPEN' and not menu_is_open():
                _st = get_current_status_dict()
                _st["MENU_NOTE"] = "Radio menu is closed: press MENU first (held for 2 s)."
                return jsonify(_st)
            _hx = '31' if cmd == 'MENU_OPEN' else MENU_KEYS[cmd]
            _hold = MENU_OPEN_HOLD if cmd == 'MENU_OPEN' else 0.15
            if radio.ser:
                radio.ser.write(bytes.fromhex(f"41000100{_hx}000006"))
                time.sleep(_hold)
                radio.ser.write(bytes.fromhex(f"41000000{_hx}000006"))
            # Tiefe mitzaehlen: ENTER geht eine Ebene tiefer, BACK eine hoch, BACK auf der obersten Ebene schliesst das Menue
            # (dann sind die Tasten sofort wieder gesperrt und die Haupttasten frei). Das 10-s-Fenster bleibt als Rueckfall.
            if cmd == 'MENU_OPEN':
                radio.menu_depth = 0
            elif cmd == 'MENU_ENTER':
                # Ebenen am Geraet: 0 = Menueliste, 1 = Untermenue (blau markiert), 2 = Wert aendern (weiss markiert).
                # ENTER in Ebene 2 uebernimmt den Wert und springt zurueck in Ebene 1 (mehr als 3 Ebenen gibt es nicht).
                if radio.menu_depth >= MENU_DEPTH_MAX:
                    radio.menu_depth = MENU_DEPTH_MAX - 1
                else:
                    radio.menu_depth += 1
            if cmd == 'MENU_BACK' and radio.menu_depth <= 0:
                radio.menu_until = 0.0
                radio.menu_depth = 0
                print("[MENU] BACK auf der obersten Ebene: Menue geschlossen")
            else:
                if cmd == 'MENU_BACK':
                    radio.menu_depth -= 1
                radio.menu_until = time.time() + MENU_WINDOW    # 10 s ab dem letzten Tastendruck
                print(f"[MENU] {cmd} gesendet, Ebene {radio.menu_depth}, Menue offen bis +{MENU_WINDOW:.0f} s")

        elif cmd == 'M':
            band = radio.config.get("current_band", "EU")
            vorheriger_mode = MODES[radio.mode_idx].upper()
            
            if vorheriger_mode in ["AM", "FM", "UK"]:
                radio.config["asq_memory"] = radio.config.get("asq_enabled", False)
                radio.save_config()

            # --- DYNAMISCHE ROTATION JE NACH BAND ---
            if band == "DE" and radio.current_ch > 40:
                # Auf deutschen Kanälen 41-80 wechselt die Mode-Taste stur zwischen FM und PA
                if vorheriger_mode == "FM":
                    radio.mode_idx = MODES.index("PA")
                else:
                    radio.mode_idx = MODES.index("FM")
                print(f"[BAND DE] Kanal {radio.current_ch} > 40: Mode-Wechsel nur zwischen FM und PA erlaubt.")
            
            elif band == "EC":
                # EC erlaubt nur FM und PA
                if vorheriger_mode == "FM":
                    radio.mode_idx = MODES.index("PA")
                else:
                    radio.mode_idx = MODES.index("FM")
            
            else:
                # Standard-Rotation für alle Bänder (Nutzt das dynamische MODES-Array!)
                radio.mode_idx = (radio.mode_idx + 1) % len(MODES)
                while True:
                    current_mode = MODES[radio.mode_idx].upper()
                    
                    if radio.config.get("skip_pa", False) and current_mode == "PA": 
                        radio.mode_idx = (radio.mode_idx + 1) % len(MODES)
                        continue  
                    if radio.config.get("skip_cw", False) and current_mode == "CW": 
                        radio.mode_idx = (radio.mode_idx + 1) % len(MODES)
                        continue  
                    break  
            
            neuer_mode = MODES[radio.mode_idx].upper()
            
            if neuer_mode in ["AM", "FM", "UK"]:
                radio.config["asq_enabled"] = radio.config.get("asq_memory", False)
            else:
                radio.config["asq_enabled"] = False
                
            radio.save_config()

            if radio.ser:
                radio.ser.write(bytes.fromhex("410001000D000006"))
                time.sleep(0.08)
                radio.ser.write(bytes.fromhex("410000000D000006"))

        elif cmd in ('P', 'PTT_ON', 'PTT_OFF'):
            # NEU: PTT_ON / PTT_OFF sind eindeutige Varianten des Umschalters 'P' (fuer die Hardware-Tasten-Box):
            # gleiche Wirkung, aber nur wenn der Zustand wirklich wechselt. Das verhindert, dass eine Box, deren
            # eigener PTT-Zustand nach Timeout/Notabschaltung/Touch-Bedienung vom Geraet abweicht, den Sender
            # versehentlich EIN statt aus schaltet - ein Befehl, der schon erfuellt ist, tut einfach nichts.
            if (cmd == 'PTT_ON' and radio.is_tx) or (cmd == 'PTT_OFF' and not radio.is_tx):
                pass
            else:
                was_transmitting = radio.is_tx
                radio.is_tx = not radio.is_tx
                radio.force_rx = False 
                if was_transmitting:
                    # Ab jetzt gilt "Loslassen": das Funkgeraet meldet waehrend des Rogerbeeps noch "sendet" (zaehlt nicht als VOX)
                    radio.last_ptt_release_time = time.time()
                    radio.is_device_sending = False
                    rade_tail()
                    print("PTT-RELEASE: Sende Rogerbeep aktiv ueber den Aether...")
                    chosen_beep = radio.config.get("current_beep", "None")
                    if chosen_beep != "None" and roger_beep_allowed():
                        beep_path = os.path.join(SCRIPT_DIR, "beeps", chosen_beep)
                        if os.path.exists(beep_path):
                            env = os.environ.copy()
                            env['PULSE_SINK'] = audio_sink_name()
                            subprocess.run(["paplay", beep_path], env=env, check=False)
                            print("PTT-RELEASE: Beep-Modulation abgeschlossen.")
                    time.sleep(0.050)             
                code = "4101000000000006" if radio.is_tx else "4100000000000006"
                if radio.ser: 
                    radio.ptt_wire(radio.is_tx)
                else:
                    radio.tx_owner = None
                if radio.is_tx:
                    radio.tx_owner = _req_cid()          # TX gehoert diesem Browser (None, wenn die Anfrage keine ID hat)
                    if radio.tx_owner:
                        print(f"[TX-OWNER] Senden gehoert Client {radio.tx_owner[:8]}")
                radio.ptt_start_time = time.time()
                radio.save_config()
        # === UNIVERSAL DIGIMODE TRIGGER FOR JS8CALL ===
        # Use: curl -s http://127.0.0.1:5000/api/cmd/TX?state=%1
        elif cmd == 'TX':
            # den API-Schluessel (key=...) vorher entfernen: er koennte zufaellig "on" oder "1" enthalten
            raw_query = "&".join(q for q in request.query_string.decode('utf-8', errors='ignore').split("&")
                                 if not q.lower().startswith("key="))
            
            is_on = "on" in raw_query or "ON" in raw_query or "1" in raw_query
            
            if is_on:
                if not getattr(radio, 'digi_tx', False):
                    print("[DIGI API] ---> PTT FESTGEHALTEN (JS8Call sendet, VOX geschützt)")
                    radio.digi_tx = True
                    radio.is_tx = True
                    radio.force_rx = False
                    if radio.ser:
                        radio.ptt_wire(True)
                    radio.ptt_start_time = time.time()
                return "TX ON OK"
            else:
                if getattr(radio, 'digi_tx', False):
                    print("[DIGI API] <--- PTT LOSGELASSEN (JS8Call fertig)")
                    if radio.ser:
                        radio.ptt_wire(False)
                    radio.digi_tx = False
                    radio.is_tx = False
                    radio.last_ptt_release_time = time.time()
                return "TX OFF OK"
        elif cmd == 'TOGGLE_RB':
            radio.config["roger_beep_enabled"] = not radio.config.get("roger_beep_enabled", True)
            print(f"ROGERBEEP-SCHALTER: Neuer Status ist {radio.config['roger_beep_enabled']}")
            radio.save_config()
        elif cmd == 'SSCAN':
            radio.sw_scan_active = not radio.sw_scan_active
            if radio.sw_scan_active:
                # OPTIMIERUNG: Bevor der Suchlauf startet, schalten wir starr einen Kanal HOCH,
                # um lokalen Matsch/Störungen oder ein offenes Squelch-Signal sofort zu durchbrechen!
                print("[S-SCAN INITIATION] Schalte einen Kanal vorab hoch, um Rauschsperren-Blockade zu umgehen...")
                max_ch = 80 if radio.config.get("current_band", "EU") == "DE" else (27 if radio.config.get("current_band", "EU") == "IN" else 40)
                
                # Kanal im RAM hochzählen
                radio.current_ch = (radio.current_ch % max_ch) + 1
                
                # Physischen Umschaltbefehl (Kanal UP) ans Albrecht jagen
                if radio.ser:
                    radio.ser.write(bytes.fromhex("4100010010000006"))
                    time.sleep(0.08)
                    radio.ser.write(bytes.fromhex("4100000010000006"))
                    
                # Dem Albrecht-Prozessor 150 Millisekunden Zeit geben, den Kanal stabil einzurasten,
                # bevor der eigentliche Scan-Loop mit voller Geschwindigkeit losknallt!
                time.sleep(0.150)
                
                # Jetzt erst das Suchlauf-Triebwerk im Hintergrund-Thread zünden
                threading.Thread(target=radio.sw_scan_loop, daemon=True).start()

        elif cmd == 'SSCAN_STEP_TOGGLE':
            # NEU: "Kanal-Blaetterer" per Longpress auf S-SCAN - kein echter Scan, ignoriert die
            # Rauschsperre, schaltet stur im festen Takt (STEP_INTERVAL_SECONDS) weiter.
            radio.sw_step_active = not radio.sw_step_active
            if radio.sw_step_active:
                threading.Thread(target=radio.sw_step_loop, daemon=True).start()

        elif cmd == 'MW_STEP_TOGGLE':
            # NEU: "Kanal-Blaetterer" per Longpress auf MW - dasselbe Prinzip, nur ueber die
            # konfigurierte MW-Kanalliste statt fortlaufend von 1-40.
            radio.mw_step_active = not getattr(radio, 'mw_step_active', False)
            if radio.mw_step_active:
                threading.Thread(target=mw_step_loop, args=(radio,), daemon=True).start()

        elif cmd.startswith('SETSCROLL_'):
            # NEU: Takt des Kanal-Blaetterers in ms (wie SETSPEED_). Untergrenze 500 ms: pro Schritt gehen
            # ein bis zwei Tastendruecke per Seriell an das Funkgeraet, das braucht Zeit zum Einrasten.
            try:
                radio.config["scroll_interval_s"] = max(0.5, min(30.0, float(cmd.split('_')[1]) / 1000.0))
                radio.save_config()
            except (ValueError, IndexError):
                pass
        elif cmd.startswith('SETSPEED_'):
            radio.config["scan_speed"] = float(cmd.split('_')[1]) / 1000.0
            radio.save_config()
        elif cmd == 'S':
            radio.ignore_until = time.time() + 1.2
            if radio.ser:
                radio.ser.write(bytes.fromhex("4100010001000006"))
                time.sleep(0.08)
                radio.ser.write(bytes.fromhex("4100000001000006"))
                time.sleep(0.4)
                radio.ser.write(bytes.fromhex("4100010002000006"))
                time.sleep(0.08)
                radio.ser.write(bytes.fromhex("4100000002000006"))
                time.sleep(0.4)
                radio.ser.write(bytes.fromhex("410001001A000006"))
                time.sleep(2.2)
                radio.ser.write(bytes.fromhex("410000001A000006"))
            radio.current_ch = 1
            radio.mode_idx = 2
            radio.save_config()
        elif cmd.startswith('K'):
            digit = cmd[1:]
            if digit in key_codes:
                # --- NEU: DER 9er-TÜRSTEHER ---
                # Wenn der Puffer leer ist und eine '9' gedrückt wird, brechen wir sofort ab!
                if len(radio.key_buffer) == 0 and digit == '9':
                    print("[KEYPAD VETO] Erste Ziffer '9' ist unlogisch (kein Kanal/Frequenz startet mit 9). Ignoriert.")
                    return jsonify(get_current_status_dict())

                band = radio.config.get("current_band", "EU")
                
                # --- A: KLASSISCHER CB-FUNK-MODUS (ALLES AUSSER VFO) ---
                if band != "VFO":
                    # Wenn der User hektisch tippt und der Puffer noch voll war, leeren
                    if len(radio.key_buffer) >= 2:
                        radio.key_buffer = ""

                    # MANDATORISCHER PASS-THROUGH: 
                    # Sende JEDE Ziffer (auch die 9!) SOFORT an das echte Funkgerät!
                    if radio.ser:
                        print(f"[HARDWARE PASS-THROUGH] Sende Ziffer '{digit}' direkt an Albrecht...")
                        radio.ser.write(bytes.fromhex(f"41000100{key_codes[digit]}000006"))
                        time.sleep(0.10)
                        radio.ser.write(bytes.fromhex(f"41000000{key_codes[digit]}000006"))
                    else: 
                        print(f"SIMULATION: Keypad {digit} emuliert.")
                    
                    if len(radio.key_buffer) == 0: 
                        radio.key_input_start_time = time.time()
                    
                    radio.key_buffer += digit
                    radio.key_input_start_time = time.time()

                    # Erst wenn 2 Ziffern im RAM sind, entscheidet das WebUI über SEINEN eigenen Zustand
                    if len(radio.key_buffer) == 2:
                        val = int(radio.key_buffer)
                        max_allowed_ch = 80 if band == "DE" else (27 if band == "IN" else 40)
                        
                        if 1 <= val <= max_allowed_ch: 
                            alter_kanal = radio.current_ch
                            radio.current_ch = val
                            
                            if band == "DE":
                                alter_modus = MODES[radio.mode_idx].upper()
                                if alter_kanal <= 40 and radio.current_ch > 40:
                                    radio.config["backup_mode_idx"] = radio.mode_idx
                                    radio.save_config()
                                    if alter_modus != "FM":
                                        radio.mode_idx = MODES.index("FM")
                                elif alter_kanal > 40 and radio.current_ch <= 40:
                                    radio.mode_idx = radio.config.get("backup_mode_idx", 2)
                            
                            matrix = bandMatrices.get(band, BASE_EU)
                            ch_str = str(radio.current_ch).zfill(2)
                            if ch_str in matrix:
                                radio.vfo_freq = int(float(matrix[ch_str]) * 1_000_000)
                                radio.config["vfo_freq"] = radio.vfo_freq

                            radio.save_config()
                            print(f"[CB-MODE] Kanal {val} erfolgreich geschaltet.")
                        else:
                            # HIER WIRD DIE 90 ODER 99 ABGEFANGEN!
                            # Das WebUI schaltet nicht um, aber die Albrecht hat beide Ziffern bekommen,
                            # bricht ebenfalls ab und beide Systeme bleiben synchron auf dem alten Kanal!
                            print(f"[CB-MODE SYNCHRON-FORK] {val} für Band {band} blockiert. Beide Systeme verwerfen.")
                        
                        radio.key_buffer = "" # Puffer leeren

                # --- B: REINER VFO-MODUS (FREQUENZEINGABE) ---
                else:
                    print(f"[VFO KEYPAD BUFFER] Ziffer '{digit}' stumm im RAM gepuffert.")
                    if len(radio.key_buffer) == 0: 
                        radio.key_input_start_time = time.time()
                    
                    if len(radio.key_buffer) >= 7:
                        radio.key_buffer = ""
                        
                    radio.key_buffer += digit
                    radio.key_input_start_time = time.time()

                    if len(radio.key_buffer) == 7:
                        try:
                            target_vfo_hz = int(radio.key_buffer) * 10
                            if 24715000 <= target_vfo_hz <= 30105000:
                                radio.vfo_freq = target_vfo_hz
                                radio.config["vfo_freq"] = target_vfo_hz
                                
                                freq_mhz_str = f"{target_vfo_hz / 1_000_000:.3f}"
                                match_found = False
                                for ch_num, f_str in BASE_EU.items():
                                    if f_str == freq_mhz_str:
                                        radio.current_ch = int(ch_num)
                                        match_found = True
                                        break
                                if not match_found:
                                    radio.current_ch = 0
                                
                                radio.save_config()
                                print(f"[VFO COMPLETION] Frequenz im RAM gesetzt: {target_vfo_hz} Hz")
                                
                                if radio.ser:
                                    print("[VFO HARDWARE] Feuere 7-Ziffern-Kette an das Funkgerät...")
                                    for char in radio.key_buffer:
                                        if char in key_codes:
                                            radio.ser.write(bytes.fromhex(f"41000100{key_codes[char]}000006"))
                                            time.sleep(0.10)
                                            radio.ser.write(bytes.fromhex(f"41000000{key_codes[char]}000006"))
                                            time.sleep(0.10)
                                            
                            else:
                                print("[KEYPAD VFO ERROR] Frequenz außerhalb der Hardwaregrenzen!")
                        except ValueError:
                            print("[KEYPAD VFO ERROR] Ungültiges Format.")
                        
                        radio.key_buffer = ""
        elif cmd in p_codes and not P_KEYS_ENABLED:
            # P1-P4 sind im WebUI ausgeklammert: ueber die Geraete-P-Tasten liesse sich z.B. VOX aktivieren (TR-Switch!).
            # Die einzige erlaubte P-Taste ist P4 = VFO, und die geht nur ueber SET_VFO_TOGGLE.
            print(f"[P-TASTE GESPERRT] {cmd} ueber das WebUI ist abgeschaltet.")
            return jsonify(get_current_status_dict())
        elif cmd in p_codes:
            label_key = f"{cmd.lower()}_label"
            current_label = radio.config.get(label_key, "").upper()
            if "VOX" in current_label:
                radio.config["vox_enabled"] = not radio.config.get("vox_enabled", False)
                radio.save_config()
                print("[VOX] Software-VOX " + ("AN" if radio.config["vox_enabled"] else "AUS"))
            else:
                if radio.ser:
                    radio.ser.write(bytes.fromhex(f"41000100{p_codes[cmd]}000006"))
                    time.sleep(0.08)
                    radio.ser.write(bytes.fromhex(f"41000000{p_codes[cmd]}000006"))
            
       
            

                    
        # =========================================================================
        # 1. HARDWARE-PEGEL-TRACKER (DREIFACH-MAKRO)
        # =========================================================================
        elif cmd == "SQUELCHUP":
            if not radio.config.get("full_sync_active", False):
                if radio.config.get("asq_enabled", False):
                    radio.config["current_asq_level"] = min(radio.config.get("max_asq_steps", 9), radio.config.get("current_asq_level", 1) + 1)
                else:
                    radio.config["current_sq_level"] = min(radio.config.get("max_sq_steps", 80), radio.config.get("current_sq_level", 0) + 1)
                radio.save_config()
            
            # Dreier-Makro für SQUELCHUP ('0x24, 0x26, 0x24')
            if radio.ser:
                # 1. SQL-Menü öffnen (0x24)
                radio.ser.write(bytes.fromhex("4100010024000006"))
                time.sleep(0.080)
                radio.ser.write(bytes.fromhex("4100000024000006"))
                time.sleep(0.080)
                # 2. Eine Stufe nach oben schalten (0x26)
                radio.ser.write(bytes.fromhex("4100010026000006"))
                time.sleep(0.080)
                radio.ser.write(bytes.fromhex("4100000026000006"))
                time.sleep(0.080)
                # 3. SQL-Menü schliessen und sichern (0x24)
                radio.ser.write(bytes.fromhex("4100010024000006"))
                time.sleep(0.080)
                radio.ser.write(bytes.fromhex("4100000024000006"))

        elif cmd == "SQUELCHDOWN":
            if not radio.config.get("full_sync_active", False):
                if radio.config.get("asq_enabled", False):
                    radio.config["current_asq_level"] = max(1, radio.config.get("current_asq_level", 1) - 1)
                else:
                    radio.config["current_sq_level"] = max(0, radio.config.get("current_sq_level", 0) - 1)
                radio.save_config()
                
            # Dreier-Makro für SQUELCHDOWN ('0x24, 0x27, 0x24')
            if radio.ser:
                # 1. SQL-Menü öffnen (0x24)
                radio.ser.write(bytes.fromhex("4100010024000006"))
                time.sleep(0.080)
                radio.ser.write(bytes.fromhex("4100000024000006"))
                time.sleep(0.080)
                # 2. Eine Stufe nach unten schalten (0x27)
                radio.ser.write(bytes.fromhex("4100010027000006"))
                time.sleep(0.080)
                radio.ser.write(bytes.fromhex("4100000027000006"))
                time.sleep(0.080)
                # 3. SQL-Menü schliessen und sichern (0x24)
                radio.ser.write(bytes.fromhex("4100010024000006"))
                time.sleep(0.080)
                radio.ser.write(bytes.fromhex("4100000024000006"))

        # =========================================================================
        # 2. SUPER-SYNC THREAD 
        # =========================================================================
        elif cmd == 'FULL_ASQ_SQ_SYNC':
            radio.squelch_timeout_until = time.time() + 25.0
            radio.config["full_sync_active"] = True
            radio.save_config()
            
            gemerkter_kanal = radio.current_ch
            gemerkter_mode_idx = radio.mode_idx
            old_vol = radio.config.get("vol", 85)
            
            print("SUPER-SYNC: Starte exakte Eichung nach Master-Rezept...")
            os.system("amixer set Master 0%") # 1. MUTE SOFORT AKTIVIEREN

            def run_super_sync_process():
                # 2. WECHSEL STUR AUF FM
                while MODES[radio.mode_idx].upper() != "FM":
                    radio.mode_idx = (radio.mode_idx + 1) % len(MODES)
                    current_mode = MODES[radio.mode_idx].upper()
                    if radio.config.get("skip_pa", False) and current_mode == "PA": continue
                    if radio.config.get("skip_cw", False) and current_mode == "CW": continue
                    if radio.ser:
                        radio.ser.write(bytes.fromhex("410001000D000006"))
                        time.sleep(0.08)
                        radio.ser.write(bytes.fromhex("410000000D000006"))
                        time.sleep(0.3)

                # 3. ASQ-CHECK: WENN ASQ AKTIV IST, SCHALTEN WIR IHN JETZT AUS
                if radio.config.get("asq_enabled", False) and radio.ser:
                    print("SUPER-SYNC: ASQ ist aktiv. Schalte ASQ temporaer aus...")
                    radio.ser.write(bytes.fromhex("4100010024000006")) # 2s halten fuer Toggle
                    time.sleep(2.0)
                    radio.ser.write(bytes.fromhex("4100000024000006"))
                    time.sleep(0.5)

                # 4. MANUELLEN SQUELCH AUF NULL JAGEN (80 Express-Klicks/25 Sekunden)
                print("SUPER-SYNC: Jage manuellen Squelch im Express-Takt auf 0...")
                if radio.ser:
                    radio.ser.write(bytes.fromhex("4100010024000006")) # Menü auf
                    time.sleep(0.15)
                    radio.ser.write(bytes.fromhex("4100000024000006"))
                    time.sleep(0.15)
                
                for _ in range(80):
                    if radio.ser:
                        radio.ser.write(bytes.fromhex("4100010027000006")) # DOWN Taste
                        time.sleep(0.060)
                        radio.ser.write(bytes.fromhex("4100000027000006"))
                        time.sleep(0.140)
                
                if radio.ser:
                    radio.ser.write(bytes.fromhex("4100010024000006")) # Menü zu
                    time.sleep(0.15)
                    radio.ser.write(bytes.fromhex("4100000024000006"))
                    time.sleep(0.5)

                # 5. ASQ RE-AKTIVIEREN & AUF STUFE 1 ZWINGEN
                print("SUPER-SYNC: Schalte ASQ wieder ein und fahre auf Level 1...")
                if radio.ser:
                    radio.ser.write(bytes.fromhex("4100010024000006")) # ASQ wieder ein (2s halten)
                    time.sleep(2.0)
                    radio.ser.write(bytes.fromhex("4100000024000006"))
                    time.sleep(0.5)
                    radio.ser.write(bytes.fromhex("4100010024000006")) # ASQ-Menü oeffnen
                    time.sleep(0.15)
                    radio.ser.write(bytes.fromhex("4100000024000006"))
                    time.sleep(0.15)
                    
                    for _ in range(15): # 15 Klicks nach unten fuer Level 1
                        radio.ser.write(bytes.fromhex("4100010027000006"))
                        time.sleep(0.060)
                        radio.ser.write(bytes.fromhex("4100000027000006"))
                        time.sleep(0.140)
                        
                    radio.ser.write(bytes.fromhex("4100010024000006")) # ASQ-Menü schliessen
                    time.sleep(0.15)
                    radio.ser.write(bytes.fromhex("4100000024000006"))
                    time.sleep(0.5)
                # 6. REFERENZ-WERTE IM RAM ABSPEICHERN
                with radio.lock:
                    radio.config["current_sq_level"] = 0
                    radio.config["current_asq_level"] = 1
                    
                    ziel_mode = MODES[gemerkter_mode_idx].upper()
                    if ziel_mode in ["AM", "FM"]:
                        radio.config["asq_enabled"] = True
                        radio.config["asq_memory"] = True  
                    else:
                        radio.config["asq_enabled"] = False
                        radio.config["asq_memory"] = True  
                    
                    radio.config["full_sync_active"] = False
                    radio.save_config()
                    
                    # 7. ZURÜCKBEAMEN AUF URSPRUNGSMODULATION
                    print("SUPER-SYNC: Restauriere Modulation...")
                    while radio.mode_idx != gemerkter_mode_idx:
                        radio.mode_idx = (radio.mode_idx + 1) % len(MODES)
                        if radio.ser:
                            radio.ser.write(bytes.fromhex("410001000D000006"))
                            time.sleep(0.08)
                            radio.ser.write(bytes.fromhex("410000000D000006"))
                            time.sleep(0.3)
                    
                    # 8. KANAL ÜBER KEYPAD RE-SYNCHRONISIEREN
                    print(f"SUPER-SYNC: Re-Synchronisiere Kanal {gemerkter_kanal}...")
                    ch_str = str(gemerkter_kanal).zfill(2)
                    for digit in ch_str:
                        if digit in key_codes and radio.ser:
                            radio.ser.write(bytes.fromhex(f"41000100{key_codes[digit]}000006"))
                            time.sleep(0.08)
                            radio.ser.write(bytes.fromhex(f"41000000{key_codes[digit]}000006"))
                            time.sleep(0.15)
                    
                    radio.current_ch = gemerkter_kanal
                    radio.config["full_sync_active"] = False
                    radio.save_config()
                
                # Audio reaktivieren
                os.system(f"amixer set Master {old_vol}%")
                print("SUPER-SYNC: Eichungs-Prozess erfolgreich abgeschlossen!")

            threading.Thread(target=run_super_sync_process, daemon=True).start()

        # =========================================================================
        # PARAGEI-MODUL: VOICE KEYER & SIGNAL REPORT 
        # =========================================================================
        elif cmd == 'VOICE_REC':
            if getattr(radio, 'is_recording_live', False):
                print("PAPAGEI: Partner-Aufnahme vorzeitig gestoppt.")
                radio.is_recording_live = False
                subprocess.run(["pkill", "-x", "arecord"], check=False)
            else:
                print("PAPAGEI: Nehme QSO-Partner vom Albrecht-Empfang auf...")
                radio.is_recording_live = True
                rec_path = os.path.join(SCRIPT_DIR, "ARC", "qso_rx.wav")
                
                env = os.environ.copy()
                env['PULSE_SOURCE'] = '@DEFAULT_AUDIO_SINK@.monitor'
                subprocess.Popen(["arecord", "-d", "10", "-f", "cd", rec_path, "-V", "none"], env=env)

        elif cmd == 'VOICE_PLAY':
            def run_voice_play():
                play_path = os.path.join(SCRIPT_DIR, "ARC", "qso_rx.wav")
                if os.path.exists(play_path):
                    print("PAPAGEI: Taste PTT und spiele Signal-Report mit intelligentem Mumble-Holzhammer ab...")
                    
                    mumble_client_id = None
                    mumble_sink_input_ids = []
                    
                    try:
                        # --- SCHRITT 1: DIE CLIENT-ID VON MUMBLE DYNAMISCH ERMITTELN ---
                        res_clients = subprocess.run(["pactl", "list", "short", "clients"], capture_output=True, text=True).stdout
                        for line in res_clients.split('\n'):
                            if "mumble" in line.lower():
                                parts = line.split()
                                if parts and parts[0].isdigit():
                                    mumble_client_id = parts[0] # Extrahiert die reine ID (z.B. "106")
                                    print(f"[HOLZHAMMER-RPLAY] Mumble-Client-ID lokalisiert: {mumble_client_id}")
                                    break
                        
                        # --- SCHRITT 2: DEN DAZUGEHÖRIGEN SINK-INPUT ISOLIEREN ---
                        if mumble_client_id:
                            res_sinks = subprocess.run(["pactl", "list", "short", "sink-inputs"], capture_output=True, text=True).stdout
                            for line in res_sinks.split('\n'):
                                parts = line.split()
                                if len(parts) >= 3:
                                    # Spalte 3 (Index 2) hält die Client-ID. Wir vergleichen sie!
                                    if parts[2] == mumble_client_id:
                                        mumble_sink_input_ids.append(parts[0]) # Speichert die Sink-Input-ID (z.B. "107")
                            
                        # --- SCHRITT 3: RADIKALER MUTE VOR DEM SENDEN ---
                        for stream_id in mumble_sink_input_ids:
                            subprocess.run(["pactl", "set-sink-input-mute", stream_id, "1"], check=False)
                        print(f"[HOLZHAMMER-RPLAY] {len(mumble_sink_input_ids)} Mumble-Sink-Inputs (IDs: {mumble_sink_input_ids}) stummgeschaltet.")
                    except Exception as e:
                        print(f"Holzhammer-RPLAY Mute fehlgeschlagen: {e}")
                    
                    # --- SENDER SCHARF SCHALTEN (PTT via CAT) ---
                    with radio.lock:
                        radio.is_tx = True
                        radio.ptt_start_time = time.time()
                        if radio.ser: radio.ptt_wire(True)
                    
                    # --- SIGNAL-REPORT VOM PAPAGEI ABSPIELEN ---
                    env = os.environ.copy()
                    env['PULSE_SINK'] = audio_sink_name()
                    subprocess.run(["paplay", "--latency-msec=1", play_path], env=env, check=False)
                    
                    # --- ROGERBEEP ANKOPPELN ---
                    chosen_beep = radio.config.get("current_beep", "None")
                    if chosen_beep != "None" and roger_beep_allowed():
                        beep_path = os.path.join(SCRIPT_DIR, "beeps", chosen_beep)
                        if os.path.exists(beep_path):
                            subprocess.run(["paplay", "--latency-msec=1", beep_path], env=env, check=False)
                    
                    # --- SENDER ZURÜCK AUF EMPFANG (RX via CAT) ---
                    with radio.lock:
                        radio.is_tx = False
                        if radio.ser: radio.ptt_wire(False)
                    
                    # --- SCHRITT 4: UNMUTE ---
                    try:
                        for stream_id in mumble_sink_input_ids:
                            subprocess.run(["pactl", "set-sink-input-mute", stream_id, "0"], check=False)
                        print("[HOLZHAMMER-RPLAY] Mumble-Sink-Inputs wieder geoeffnet.")
                    except Exception as e:
                        print(f"Holzhammer-RPLAY Unmute fehlgeschlagen: {e}")
                        
                    print("PAPAGEI: Wiedergabe beendet.")
            threading.Thread(target=run_voice_play, daemon=True).start()


        elif cmd == 'CQ_REC':
            cq_path = os.path.join(SCRIPT_DIR, "ARC", "cq_loop.wav")
            cq_tmp_path = os.path.join(SCRIPT_DIR, "ARC", "cq_loop_pending.wav")

            if getattr(radio, 'is_recording_live', False):
                # --- AUFNAHME STOPPEN: NICHT MEHR SOFORT UEBERNEHMEN, SONDERN AUF SPEICHERN/ABBRECHEN WARTEN ---
                print("PAPAGEI: CQ-Aufnahme gestoppt. Warte auf Speichern/Abbrechen.")
                radio.is_recording_live = False
                subprocess.run(["pkill", "-x", "pw-record"], check=False)
                subprocess.run(["pkill", "-x", "arecord"], check=False)
                radio.cq_rec_pending = True
            elif getattr(radio, 'cq_rec_pending', False):
                # --- ES LIEGT BEREITS EINE UNBESTAETIGTE AUFNAHME VOR: ERST ENTSCHEIDEN LASSEN ---
                print("PAPAGEI: Es liegt bereits eine unbestätigte CQ-Aufnahme vor. Bitte zuerst Speichern oder Abbrechen.")
            else:
                print("PAPAGEI: Starte ungelinkten PipeWire-Recorder...")
                radio.is_recording_live = True

                proc = subprocess.Popen([
                    "pw-record",
                    "--target", "0",
                    "--format", "s16",
                    "--rate", "22050",
                    "--channels", "1",
                    str(cq_tmp_path)
                ])
                
                # Die Aufnahme haengt "ungelinkt" im Graph; der Mikrofon-Ausgang (PyAudio-Stream "AE_MIC_TX" mit der Stimme vom
                # Browser-Mikrofon, frueher Mumble) wird von Hand verbunden. Der Port existiert erst, wenn das Browser-Mikrofon laeuft - darum wiederholt versuchen,
                # solange die Aufnahme laeuft (vorher: ein einziger Versuch nach 60 ms, bei Misserfolg blieb die Datei leer).
                def cq_link_loop():
                    linked_once = False
                    t_end = time.time() + 12.5
                    while time.time() < t_end and proc.poll() is None and getattr(radio, 'is_recording_live', False):
                        try:
                            outs = subprocess.run(["pw-link", "-o"], capture_output=True, text=True, timeout=3).stdout.splitlines()
                            ins = subprocess.run(["pw-link", "-i"], capture_output=True, text=True, timeout=3).stdout.splitlines()
                            def _mic_ports(names):
                                return [l.strip() for l in outs if any(n in l.lower() for n in names) and l.strip().lower().endswith(("fl", "left", "mono"))]
                            # Der Stream heisst je nach PipeWire/ALSA-Weg "AE_MIC_TX" oder "alsa_playback.python3.xx" (so bei dir)
                            src = _mic_ports(("ae_mic_tx", "mumble")) or _mic_ports(("alsa_playback.python",))
                            dst = [l.strip() for l in ins if "record" in l.lower()]
                            for o in src:
                                for i in dst:
                                    r = subprocess.run(["pw-link", o, i], capture_output=True, text=True, timeout=3)
                                    if r.returncode == 0 and not linked_once:
                                        linked_once = True
                                        print("[PAPAGEI-WEICHE GEKOPPELT] %s -> %s" % (o, i))
                        except Exception as e:
                            print(f"Fehler beim dynamischen PipeWire-Link: {e}")
                        time.sleep(0.25)
                    if not linked_once:
                        print("[PAPAGEI-WEICHE] Kein Mikrofon-Port (AE_MIC_TX) gefunden/verbunden - die Aufnahme bleibt leer. "
                              "Das Browser-Mikrofon muss dafuer laufen. Pruefen: 'pw-link -o | grep -i ae_mic' und 'pw-link -i | grep -i record' waehrend der Aufnahme.")
                threading.Thread(target=cq_link_loop, daemon=True).start()

                def auto_stop_cq_rec():
                    if proc.poll() is None:
                        print("PAPAGEI: 12s Limit erreicht. CQ-Aufnahme wartet auf Speichern/Abbrechen.")
                        radio.is_recording_live = False
                        subprocess.run(["pkill", "-x", "pw-record"], check=False)
                        radio.cq_rec_pending = True
                threading.Timer(12.0, auto_stop_cq_rec).start()

        elif cmd == 'CQ_REC_SAVE':
            # --- NEU AUFGENOMMENE CQ-KONSERVE BESTAETIGEN: TMP-DATEI WIRD ZUR AKTIVEN cq_loop.wav ---
            cq_path = os.path.join(SCRIPT_DIR, "ARC", "cq_loop.wav")
            cq_tmp_path = os.path.join(SCRIPT_DIR, "ARC", "cq_loop_pending.wav")
            if getattr(radio, 'cq_rec_pending', False) and os.path.exists(cq_tmp_path):
                try:
                    os.replace(cq_tmp_path, cq_path)
                    print("PAPAGEI: Neue CQ-Aufnahme gespeichert.")
                except Exception as e:
                    print(f"Fehler beim Speichern der CQ-Aufnahme: {e}")
            radio.cq_rec_pending = False

        elif cmd == 'CQ_REC_DISCARD':
            # --- NEU AUFGENOMMENE CQ-KONSERVE VERWERFEN: ALTE cq_loop.wav BLEIBT UNANGETASTET ---
            cq_tmp_path = os.path.join(SCRIPT_DIR, "ARC", "cq_loop_pending.wav")
            if os.path.exists(cq_tmp_path):
                try:
                    os.remove(cq_tmp_path)
                except Exception as e:
                    print(f"Fehler beim Verwerfen der CQ-Aufnahme: {e}")
            radio.cq_rec_pending = False
            print("PAPAGEI: Neue CQ-Aufnahme verworfen, alte Aufnahme bleibt erhalten.")

        elif cmd == 'CQ_CALL':
            def run_cq_call():
                play_path = os.path.join(SCRIPT_DIR, "ARC", "cq_loop.wav")
                if os.path.exists(play_path):
                    print("PAPAGEI: Starte CQ-Ruf mit intelligentem Mumble-Holzhammer...")
                    
                    mumble_client_id = None
                    mumble_sink_input_ids = []
                    
                    try:
                        # --- SCHRITT 1: DIE CLIENT-ID VON MUMBLE FINDEN ---
                        res_clients = subprocess.run(["pactl", "list", "short", "clients"], capture_output=True, text=True).stdout
                        for line in res_clients.split('\n'):
                            if "mumble" in line.lower():
                                parts = line.split()
                                if parts and parts[0].isdigit():
                                    mumble_client_id = parts[0] # Findet z.B. "106"
                                    print(f"[HOLZHAMMER] Mumble-Client-ID lokalisiert: {mumble_client_id}")
                                    break
                        
                        # --- SCHRITT 2: DEN DAZUGEHÖRIGEN SINK-INPUT FINDEN ---
                        if mumble_client_id:
                            res_sinks = subprocess.run(["pactl", "list", "short", "sink-inputs"], capture_output=True, text=True).stdout
                            for line in res_sinks.split('\n'):
                                parts = line.split()
                                # Ein regulärer PipeWire Sink-Input hat mindestens 5 Spalten (ID, Sink, Client, ...)
                                if len(parts) >= 5:
                                    # Spalte 3 (Index 2) ist die Client-ID im Sink-Input
                                    if parts[2] == mumble_client_id:
                                        mumble_sink_input_ids.append(parts[0]) # Speichert die "107"
                            
                        # --- SCHRITT 3: RADIKALER MUTE ---
                        for stream_id in mumble_sink_input_ids:
                            subprocess.run(["pactl", "set-sink-input-mute", stream_id, "1"], check=False)
                        print(f"[HOLZHAMMER] {len(mumble_sink_input_ids)} Mumble-Sink-Inputs (IDs: {mumble_sink_input_ids}) stummgeschaltet.")
                    except Exception as e:
                        print(f"Holzhammer-Mute fehlgeschlagen: {e}")
                    
                    # --- SENDER SCHARF SCHALTEN (PTT via CAT) ---
                    with radio.lock:
                        radio.is_tx = True
                        radio.ptt_start_time = time.time()
                        if radio.ser: radio.ptt_wire(True)
                    
                    # --- CQ-KONSERVE ABSPIELEN ---
                    env = os.environ.copy()
                    env['PULSE_SINK'] = audio_sink_name() 
                    subprocess.run(["paplay", "--latency-msec=1", play_path], env=env, check=False)
                    
                    # --- ROGERBEEP ANKOPPELN ---
                    chosen_beep = radio.config.get("current_beep", "None")
                    if chosen_beep != "None" and roger_beep_allowed():
                        beep_path = os.path.join(SCRIPT_DIR, "beeps", chosen_beep)
                        if os.path.exists(beep_path):
                            subprocess.run(["paplay", "--latency-msec=1", beep_path], env=env, check=False)
                    
                    # --- SENDER ZURÜCK AUF EMPFANG (RX via CAT) ---
                    with radio.lock:
                        radio.is_tx = False
                        if radio.ser: radio.ptt_wire(False)
                    
                    # --- SCHRITT 4: UNMUTE ---
                    try:
                        for stream_id in mumble_sink_input_ids:
                            subprocess.run(["pactl", "set-sink-input-mute", stream_id, "0"], check=False)
                        print("[HOLZHAMMER] Mumble-Sink-Inputs wieder geoeffnet.")
                    except Exception as e:
                        print(f"Holzhammer-Unmute fehlgeschlagen: {e}")
                        
                    print("PAPAGEI: CQ-Ruf abgeschlossen.")
            threading.Thread(target=run_cq_call, daemon=True).start()


        # =========================================================================
        # CUSTOM MODUL: TERMINAL BEFEHLE FÜR ANTENNENSWITCH, REBOOTS ETC.
        # =========================================================================
        elif cmd.startswith('CUST_') and not cmd.endswith('LBL'):
            try:
                taste_nr = cmd.split('_')[1]
                cmd_key = f"cust_cmd_{taste_nr}"
                terminal_befehl = radio.config.get(cmd_key, "").strip()
                if terminal_befehl:
                    print(f"CUSTOM-CMD: Taste {taste_nr} -> '{terminal_befehl}'")
                    os.system(f"{terminal_befehl} &")
            except Exception as e:
                print(f"Fehler bei Custom-Terminal-Befehl: {e}")
        # --- SONDERFALL 1: MUTE COMBINATION BUTTON (AUTARK VOR DER SCHLEIFE) ---
        elif cmd == "MUTECOMBBTN":
            current_mode = MODES[radio.mode_idx].upper()
            if current_mode in ["AM", "FM", "USB", "LSB", "CW"]:
                radio.mute_timeout_until = time.time() + 2.0
                print("TIMEOUT: MUTE-Toggle aktiv. UI für 2s blockiert.")
                radio.config["mute_enabled"] = not radio.config.get("mute_enabled", False)
                radio.save_config()
                
                def run_mute_macro_fixed():
                    radio.macro_active = True
                    for h_cl in ["31", "1E"]:
                        if radio.ser:
                            radio.ser.write(bytes.fromhex(f"41000100{h_cl}000006"))
                            time.sleep(0.150)
                            radio.ser.write(bytes.fromhex(f"41000000{h_cl}000006"))
                        time.sleep(0.050)
                    radio.macro_active = False

                threading.Thread(target=run_mute_macro_fixed, daemon=True).start()

        # --- NUN DER REST DER SUPERKEY-MAKROS (Komplett ohne Dopplungen) ---
        elif cmd in superkey_codes:
            label_key = f"{cmd.lower()}_label"
            current_label = radio.config.get(label_key, "").upper()
            macro_string = superkey_codes[cmd]
            commands = [c.strip() for c in macro_string.split(",")]
            
            for single_cmd in commands:
                if not single_cmd: 
                    continue
                if ":" in single_cmd: 
                    hex_part, duration_part = single_cmd.split(":")
                    duration = float(duration_part)
                else: 
                    hex_part = single_cmd
                    duration = 0.150
                hex_clean = hex_part.replace("0x", "").zfill(2)

                # --- SCHLEIFEN-SONDERFALL 1: VOX TOGGLE ---
                if "VOX_TOGGLE" in current_label or cmd == "VOX_TOGGLE":
                    if radio.config.get("vox_enabled", False):
                        old_vol = radio.config.get("vol", 85)
                        os.system("amixer set Master 0%") 
                        radio.audio_mute = True
                        radio.config["vox_enabled"] = False
                        radio.save_config()
                        def delayed_vox_superkey_off_backup(dur, vol_back):
                            time.sleep(2.5)
                            print("VOX-FAILSAFE: Sende physischen HEX-Befehl...")
                            if radio.ser:
                                with radio.lock:
                                    radio.ser.write(bytes.fromhex("4100010028000006"))
                                    time.sleep(dur)
                                    radio.ser.write(bytes.fromhex("4100000028000006"))
                                    radio.force_rx = True
                            os.system(f"amixer set Master {vol_back}%")
                            radio.audio_mute = False
                        threading.Thread(target=delayed_vox_superkey_off_backup, args=(duration, old_vol), daemon=True).start()
                    else:
                        if radio.ser:
                            radio.ser.write(bytes.fromhex(f"41000100{hex_clean}000006"))
                            time.sleep(duration)
                            radio.ser.write(bytes.fromhex("41000000" + hex_clean + "000006"))
                        radio.config["vox_enabled"] = True
                        radio.save_config()

                # --- SCHLEIFEN-SONDERFALL 2: ASQ TOGGLE (STILLE 2-SEKUNDEN SPERRE) ---
                elif cmd == "ASQ_ON_OFF":
                    current_mode = MODES[radio.mode_idx].upper()
                    if current_mode in ["AM", "FM"]:
                        radio.asq_timeout_until = time.time() + 2.0
                        print("TIMEOUT: ASQ-Toggle aktiv. UI für 2s blockiert.")
                        
                        if radio.config.get("asq_enabled", False):
                            def delayed_asq_off(h_clean, dur_val):
                                radio.send_cmd(f"41000100{h_clean}000006", "00")
                                time.sleep(dur_val)
                                radio.send_cmd(f"41000000{h_clean}000006", "00")
                                time.sleep(0.5)
                                
                                with radio.lock:
                                    radio.config["asq_enabled"] = False
                                    radio.config["asq_memory"] = False  
                                    radio.save_config()
                            threading.Thread(target=delayed_asq_off, args=(hex_clean, duration), daemon=True).start()
                        else:
                            if radio.ser:
                                radio.ser.write(bytes.fromhex(f"41000100{hex_clean}000006"))
                                time.sleep(duration)
                                radio.ser.write(bytes.fromhex("41000000" + hex_clean + "000006"))
                            radio.config["asq_enabled"] = True
                            radio.config["asq_memory"] = True   
                            radio.save_config()

                # --- SCHLEIFEN-SONDERFALL 3: HARDWARE LOCK / UNLOCK ---

                elif cmd == "LOCKDEV":
                    is_locked = radio.config.get("lock_enabled", False)
                    radio.config["lock_enabled"] = not is_locked
                    radio.save_config()
                    if radio.ser:
                        radio.ser.write(bytes.fromhex(f"41000100{hex_clean}000006"))
                        time.sleep(duration)
                        radio.ser.write(bytes.fromhex(f"41000000{hex_clean}000006"))
                    else: 
                        print("SIMULATION: Lock emuliert.")

                # --- STANDARD EMULATION FÜR ALLE ANDEREN NORMALEN MACRO-TASTEN ---
                else:
                    if radio.ser:
                        radio.ser.write(bytes.fromhex(f"41000100{hex_clean}000006"))
                        time.sleep(duration)
                        radio.ser.write(bytes.fromhex("41000000" + hex_clean + "000006"))
                    time.sleep(0.050)

        # --- CONFIG- & INTERNE ROUTEN ---
        elif cmd.startswith('SET_'):
            # --- 1. SCHRITTWEITE FÜR VFO SPEICHERN ---
            if cmd == "SET_VFO_STEP":
                radio.vfo_step = int(val)
                radio.config["vfo_step"] = int(val)
                print(f"[VFO SETTER] Schrittweite auf {radio.vfo_step} Hz geändert.")
            
            # --- 2. BAND-UMSCHALTUNG (EU, DE, VFO, etc.) ---
            elif cmd in ("SET_CURRENT_BAND", "SET_VFO_TOGGLE"):
                _prev = radio.config.get("current_band", "EU")
                _toggle = (cmd == "SET_VFO_TOGGLE")
                if _toggle:
                    # Ausgangszustand: vom Display-Check (base=vfo/ch) oder sonst der WebUI-Zustand
                    _base = request.args.get('base') or ('vfo' if _prev == "VFO" else 'ch')
                    _to_vfo = (_base != 'vfo')
                    val = "VFO" if _to_vfo else (_prev if _prev != "VFO" else radio.config.get("last_cb_band", "EU"))
                    if val not in bandMatrices or (val == "VFO" and not _to_vfo):
                        val = "EU"
                elif val == "VFO" or _prev == "VFO":
                    print("[BAND] VFO <-> Kanal nur ueber die VFO-Taste; Bandwahl ignoriert.")
                    val = _prev
                if val == "BACK":                                   # Rueckwechsel von VFO: zuletzt benutztes Kanalband
                    val = radio.config.get("last_cb_band", "EU")
                    if val not in bandMatrices or val == "VFO":
                        val = "EU"
                if val == "VFO" and _prev != "VFO":
                    radio.config["last_cb_band"] = _prev            # Laendercode merken
                elif val != "VFO":
                    radio.config["last_cb_band"] = val
                radio.config["current_band"] = val
                if _toggle:                                         # auch am Geraet tasten: P4 (= VFO) + Festwert
                    if _to_vfo:
                        radio.vfo_freq = int(BANDKEY_FIXED_VFO) * 10
                        radio.config["vfo_freq"] = radio.vfo_freq
                        _fs = f"{radio.vfo_freq / 1_000_000:.3f}"       # Kanalfeld wie bei der Frequenzeingabe: passender Kanal, sonst 0 ("--")
                        radio.current_ch = next((int(c) for c, f in BASE_EU.items() if f == _fs), 0)
                    else:
                        radio.current_ch = int(BANDKEY_FIXED_CH)
                    _pk = P_CODES['P4'] if (radio.config.get("pkey_ring", {}) or {}).get('P4') == PKEY_RING.index('VFO') else None
                    if (_pk and radio.ser and not radio.is_tx and not radio.pkey_busy and not menu_is_open()
                            and not radio.config.get("lock_enabled", False)):
                        radio.pkey_busy = True
                        threading.Thread(target=band_switch_macro, args=(_to_vfo, _pk), daemon=True).start()
                        print(f"[BANDKEY] P4 + Festwert {band_switch_keys(_to_vfo)} wird gesendet.")
                    else:
                        print("[BANDKEY] Geraet nicht getastet (keine Seriell-Verbindung oder P4 nicht auf VFO) - nur WebUI umgeschaltet.")
                radio.save_config()
                
                if val == "UK":
                    MODES = ["PA", "CW", "FM", "UK", "AM", "USB", "LSB"]
                    print("[HARDWARE] Modus-Reihenfolge auf UK-Norm umgestellt.")
                else:
                    MODES = ["PA", "CW", "FM", "AM", "USB", "LSB"]
                    print("[HARDWARE] Modus-Reihenfolge auf EU-Standard zurückgesetzt.")

                # Failsafe-Kanalgrenzen beim Bandwechsel einhalten
                if val == "IN" and radio.current_ch > 27:
                    radio.current_ch = 1
                elif val != "DE" and radio.current_ch > 40:
                    radio.current_ch = 1
                
                if radio.mode_idx >= len(MODES):
                    radio.mode_idx = 2 # Fallback auf FM
                    
                print(f"BAND-UMSCHALTUNG: Aktiviertes Band: {val}, Modus-Index: {radio.mode_idx}")

            # --- 3. ACTIVE P BLOCK SETZEN ---
            elif cmd == "SET_ACTIVE_P_BLOCK":
                radio.config["active_p_block"] = ("voice" if val == "standard" else val)   # 'standard' (P1-P4) ist ausgeklammert
                print(f"API-SETTER: active_p_block erfolgreich auf '{val}' umgestellt.")
            
            # --- 4. STANDARD-RESTE AUS DEINER ALTEN LOGIK ---
            elif "VOX" in cmd: radio.config["vox_enabled"] = (val.lower() == 'true')
            elif "MUTE" in cmd: radio.config["mute_enabled"] = (val.lower() == 'true')
            elif "ASQ" in cmd: radio.config["asq_enabled"] = (val.lower() == 'true')
            elif "LOCK" in cmd: radio.config["lock_enabled"] = (val.lower() == 'true')
            elif "BEEP" in cmd:
                if val == "None" or val in list_beeps(): radio.config["current_beep"] = val
            elif "PTTHOTKEY" in cmd: radio.config["ptt_hotkey"] = val
            elif "MW_LABEL" in cmd: radio.config["mw_label"] = val
            elif cmd == "SET_SCANIGNORE": radio.config["scan_ignore"] = val[:120]
            elif "SKIP" in cmd: 
                key_name = "skip_pa" if "PA" in cmd else "skip_cw"
                radio.config[key_name] = (val.lower() == 'true')
            elif "CLAR" in cmd:
                if "OFFSET" in cmd: radio.config["clar_offsets"][str(radio.current_ch).zfill(2)] = int(val)
                else: radio.config["clar_step"] = val
            else: 
                parts = cmd.split('_')
                if len(parts) >= 2:
                    if "CUST" in cmd:
                        label_name = cmd.lower().replace("set_", "").replace("_label", "")
                        radio.config[label_name] = val
                        print(f"API-SICKERUNG: Custom-Variable '{label_name}' auf '{val}' gesetzt.")
                    else:
                        radio.config[f"{parts[1].lower()}_label"] = val
            
            # Am Ende JEDES Set-Befehls wird die Konfiguration einheitlich weggeschrieben!
            radio.save_config()

        elif cmd.startswith('T'): 
            radio.config["ptt_timeout"] = int(cmd[1:])
            radio.save_config()

        elif cmd.startswith('SETGAIN_'):
            parts = cmd.split('_')
            if len(parts) == 3: 
                radio.config[f"fft_{parts[1].lower()}_gain"] = int(parts[2])
                radio.save_config() 

        elif cmd == 'WEBAUDIO_TOGGLE':
            radio.config["webaudio_enabled"] = not radio.config.get("webaudio_enabled", False)
            radio.save_config()
            print(f"[WEBAUDIO] {'aktiviert' if radio.config['webaudio_enabled'] else 'deaktiviert'}")

        elif cmd.startswith('SETWA_'):
            # NEU: WebAudio-Feintuning aus Setup & Sync (SETWA_RATE_22050, SETWA_BUF_200, SETWA_BUFMAX_800,
            # SETWA_DRIFT_5). Alles landet in der config.json und gilt damit fuer alle Geraete.
            parts = cmd.split('_')
            if len(parts) == 3:
                wa_key = parts[1]
                try:
                    wa_val = int(float(parts[2]))
                except ValueError:
                    wa_val = None
                if wa_val is not None:
                    if wa_key == 'RATE':
                        if wa_val == 48000 and wa_val != AUDIO_RATE and mumble_uses_48k(fresh=True):
                            print("[AUDIO] 48000 Hz abgelehnt: Mumble nimmt ebenfalls mit 48 kHz auf (PipeWire-Zuordnung wuerde kollidieren).")
                        elif wa_val in VALID_AUDIO_RATES and wa_val != AUDIO_RATE:
                            # Streams neu oeffnen dauert bis ~1s - nicht unter radio.lock, sonst haengen
                            # solange alle anderen Befehle (PTT!). Gespeichert wird erst nach Erfolg.
                            def _apply_rate(new_rate=wa_val):
                                if reopen_audio_streams(new_rate):
                                    with radio.lock:
                                        radio.config["webaudio_rate"] = new_rate
                                        radio.save_config()
                            threading.Thread(target=_apply_rate, daemon=True).start()
                    elif wa_key == 'BUF':
                        wa_val = max(50, min(2000, wa_val))
                        radio.config["webaudio_buffer_ms"] = wa_val
                        if radio.config.get("webaudio_buffer_max_ms", 600) < wa_val + 100:
                            radio.config["webaudio_buffer_max_ms"] = min(3000, wa_val + 100)
                        radio.save_config()
                    elif wa_key == 'BUFMAX':
                        wa_val = max(radio.config.get("webaudio_buffer_ms", 200) + 100, min(3000, wa_val))
                        radio.config["webaudio_buffer_max_ms"] = min(3000, wa_val)
                        radio.save_config()
                    elif wa_key == 'DRIFT':
                        radio.config["webaudio_drift_permille"] = max(0, min(20, wa_val))
                        radio.save_config()

        elif cmd == 'MW_TOGGLE':
            radio.mw_active = not getattr(radio, 'mw_active', False)
            if radio.mw_active: 
                radio.stop_sw_scan()
                threading.Thread(target=mw_scan_loop, args=(radio,), daemon=True).start()

        if radio.is_tx and (time.time() - radio.ptt_start_time >= radio.config["ptt_timeout"]):
            radio.is_tx = False
            radio.digi_tx = False
            radio.save_config()
            if radio.ser: 
                radio.ptt_wire(False)
            if 'play_roger_beep' in locals() or 'play_roger_beep' in globals():
                play_roger_beep()
                

    ## --- STATUS RÜCKGABE ---
    #if len(radio.key_buffer) == 1 and (time.time() - getattr(radio, 'key_input_start_time', 0) >= 10.0):
    #    radio.key_buffer = ""
    #    print("KEYPAD-TIMEOUT: Puffer geloescht.")
        
    # --- INTELLIGENTER WEICHEN-WÄCHTER NACH 2 SEKUNDEN INAKTIVITÄT ---
    # --- DUALER WEICHEN- & AUFRÄUM-WÄCHTER (CB VS. VFO TIMEOUTS) ---
    if len(radio.key_buffer) > 0:
        band = radio.config.get("current_band", "EU")
        zeit_seit_letzter_taste = time.time() - getattr(radio, 'key_input_start_time', 0)
        
        # --- SONDERFALL: VFO MODUS (2 SEKUNDEN TIMEOUT) ---
        if band == "VFO":
            if zeit_seit_letzter_taste >= 2.0:
                # FALL 1: 1-2 Ziffern im VFO -> In Frequenz wandeln und als Kette an Albrecht senden!
                if len(radio.key_buffer) in [1, 2]:
                    val = int(radio.key_buffer)
                    max_allowed_ch = 80 if band == "DE" else (27 if band == "IN" else 40)
                    
                    if 1 <= val <= max_allowed_ch:
                        radio.current_ch = val
                        matrix = bandMatrices.get(band, BASE_EU)
                        ch_str = str(radio.current_ch).zfill(2)
                        
                        if ch_str in matrix:
                            freq_float = float(matrix[ch_str])
                            radio.vfo_freq = int(freq_float * 1_000_000)
                            radio.config["vfo_freq"] = radio.vfo_freq
                            radio.save_config()
                            
                            hardware_vfo_string = str(int(freq_float * 100000)).zfill(7)
                            
                            if radio.ser:
                                print(f"[WÄCHTER VFO-SYNC] Übersetze CB-Kanal {ch_str} zu '{hardware_vfo_string}'...")
                                # NEU: mit radio.lock abgesichert - dieser Block lief bisher OHNE Lock, anders
                                # als alle vergleichbaren Sende-Ketten im Code. Da diese Funktion auch vom
                                # 850ms-Status-Polling angestossen wird, konnte waehrend der ca. 1.4s langen
                                # Ziffernkette ein weiterer Tastendruck/Poll dazwischenfunken und die seriellen
                                # Schreibvorgaenge verschachteln - vermutlich die Ursache der "falschen Eingaben".
                                with radio.lock:
                                    for char in hardware_vfo_string:
                                        if char in key_codes:
                                            radio.ser.write(bytes.fromhex(f"41000100{key_codes[char]}000006"))
                                            time.sleep(0.10) # Synchronisiert mit dem optimierten 0.10s Timing
                                            radio.ser.write(bytes.fromhex(f"41000000{key_codes[char]}000006"))
                                            time.sleep(0.10)
                        print(f"[WÄCHTER] VFO-Kanal {val} erfolgreich synchronisiert.")
                    else:
                        print(f"[WÄCHTER ERROR] VFO-Kanal {val} ungültig.")
                
                # FALL 2: 3-6 Ziffern im VFO -> fehlende Stellen hinten mit Nullen auffuellen (27555 -> 27,55500 MHz)
                else:
                    _ok, _full = vfo_apply_digits(radio.key_buffer)
                    if _ok:
                        print(f"[WÄCHTER] VFO-Eingabe '{radio.key_buffer}' mit Nullen ergänzt: {_full} -> {int(_full) * 10} Hz.")
                    else:
                        print(f"[WÄCHTER] VFO-Eingabe '{radio.key_buffer}' (ergänzt {_full}) liegt außerhalb des Bereichs, verworfen.")
                
                radio.key_buffer = "" # Puffer in jedem Fall löschen

        # --- SONDERFALL: KLASSISCHER CB-MODUS (10 SEKUNDEN TIMEOUT) ---
        else:
            if zeit_seit_letzter_taste >= 10.0:
                print(f"[CB TIMEOUT] Unvollständige Kanaleingabe '{radio.key_buffer}' nach 10s Inaktivität verworfen.")
                radio.key_buffer = ""
                

    current_ch_str = str(radio.current_ch).zfill(2)
    current_channel_offset = radio.config["clar_offsets"].get(current_ch_str, 0)
    rem = int(radio.config["ptt_timeout"] - (time.time() - radio.ptt_start_time)) if radio.is_tx else radio.config["ptt_timeout"]
    
    now = time.time()
    sq_remains = max(0, int(radio.squelch_timeout_until - now))
    asq_remains = max(0, int(radio.asq_timeout_until - now))
    mute_remains = max(0, int(radio.mute_timeout_until - now))
    
    # --- HARDWARE BLUETOOTH-PEGEL REINREICHEN ---
    test_rssi = radio.owrx_rssi_live if not radio.is_tx else 0

    return jsonify({
        "CH": current_ch_str, 
        "MODE": MODES[radio.mode_idx], 
        "PTT": "ON" if radio.is_tx else "OFF", 
        "VOX_TX": bool(radio.svox_active and radio.is_tx),
        "VOX_ENABLED": radio.config.get("vox_enabled", False), 
        "MUTE_ENABLED": radio.config.get("mute_enabled", False), 
        "ASQ_ENABLED": radio.config.get("asq_enabled", False),
        "REMAINING": max(0, rem), 
        "BUSY": radio.is_rx,
        "RSSI_PEGEL": radio.owrx_rssi_live if not radio.is_tx else 0,
        "SW_SCAN": radio.sw_scan_active, 
        "VOL": radio.config.get("vol", 50),
        "SKIP_PA": radio.config.get("skip_pa", False), 
        "SKIP_CW": radio.config.get("skip_cw", False), 
        "CLAR_STEP": effective_clar_step(), 
        "CLAR_OFFSET": current_channel_offset,
        "LOCK_ENABLED": radio.config.get("lock_enabled", False), 
        "MW_SCAN": getattr(radio, 'mw_active', False), 
        "SW_STEP": getattr(radio, 'sw_step_active', False), 
        "MW_STEP": getattr(radio, 'mw_step_active', False), 
        **webaudio_status_fields(), 
        "KEY_BUF": radio.key_buffer,
        "PTT_HOTKEY": radio.config.get("ptt_hotkey", "F6"), 
        "CURRENT_BEEP": radio.config.get("current_beep", "None"),
        "SIMULATION": True if radio.ser is None else False,
        "ROGER_BEEP_ENABLED": radio.config.get("roger_beep_enabled", True),
        "SQ_TIMEOUT": sq_remains,
        "ASQ_TIMEOUT": asq_remains,
        "MUTE_TIMEOUT": mute_remains,
        "SQ_LEVEL": radio.config.get("current_sq_level", 0),
        "AS_LEVEL": radio.config.get("current_asq_level", 1),
        "MAX_SQ": radio.config.get("max_sq_steps", 80),
        "MAX_ASQ": radio.config.get("max_asq_steps", 9),
        "ACTIVE_P_BLOCK": radio.config.get("active_p_block", "standard"),
        **menu_status_fields(),
        "AUDIO_RECORDING": getattr(radio, 'is_recording_live', False),
        "CQ_REC_PENDING": getattr(radio, 'cq_rec_pending', False),
        "WEBAUDIO_ENABLED": radio.config.get("webaudio_enabled", False),
        "CURRENT_BAND": radio.config.get("current_band", "EU"),
        "VFO_FREQ": radio.vfo_freq, "VFO_STEP": int(radio.config.get("vfo_step", 1000)),
        "FULL_SYNC_ACTIVE": radio.config.get("full_sync_active", False)
    })

# ---------- DIGIMODES: Check und Freischaltung (nur gefundene Programme werden angeboten) ----------
DIGI_TOOLS = {
    "js8":  {"label": "JS8",  "needs_any": ["js8call", "JS8Call"], "apt": "js8call (or JS8Call-improved from GitHub)"},
    "ft8":  {"label": "FT8",  "needs_all": ["jt9", "ft8code", "arecord", "aplay"], "apt": "wsjtx-improved alsa-utils"},
    "cw":   {"label": "CW",   "needs_all": ["arecord", "aplay"], "apt": "alsa-utils"},
    "rtty": {"label": "RTTY", "needs_all": ["arecord", "aplay"], "apt": "alsa-utils"},
    "psk": {"label": "PSK31", "needs_all": ["arecord", "aplay"], "apt": "alsa-utils"},
    "wspr": {"label": "WSPR", "needs_all": ["wsprd", "arecord", "aplay"], "apt": "wsjtx-improved alsa-utils"},
    "sstv": {"label": "SSTV", "needs_all": ["arecord", "aplay"], "apt": "alsa-utils python3-pil"},
}

def which_ci(name):
    """Wie shutil.which, aber Gross-/Kleinschreibung egal (JS8Call / js8call / Js8Call)."""
    pth = shutil.which(name)
    if pth:
        return pth
    low = name.lower()
    for d in os.environ.get("PATH", "").split(os.pathsep):
        try:
            for fn in sorted(os.listdir(d)):
                fp = os.path.join(d, fn)
                if fn.lower() == low and os.path.isfile(fp) and os.access(fp, os.X_OK):
                    return fp
        except OSError:
            continue
    return None

# FreeDV: nur anbieten, wenn das Modul ae_freedv.py im Programmordner liegt (Versuchsstand, nicht Teil der Veroeffentlichung)
try:
    import ae_freedv
except ImportError:
    ae_freedv = None
if ae_freedv is not None:
    DIGI_TOOLS["freedv"] = {"label": "FreeDV", "needs_all": [], "apt": "sudo apt install libcodec2-1.2"}

def digi_check():
    out = {}
    for key, d in DIGI_TOOLS.items():
        found = {}
        if "needs_all" in d:                  # alle Programme muessen da sein (FT8: jt9, ft8code, arecord, aplay)
            paths = {exe: shutil.which(exe) for exe in d["needs_all"]}
            if all(paths.values()):
                found = paths
        else:
            for exe in d["needs_any"]:
                pth = which_ci(exe)
                if pth and pth not in found.values():
                    found[exe] = pth
        if key == "js8":                      # eigener Pfad (z. B. AppImage), optional in config.json: "digi_js8_path"
            cp = radio.config.get("digi_js8_path", "")
            if cp and os.path.isfile(cp) and os.access(cp, os.X_OK):
                found["digi_js8_path"] = cp
        missing = [e for e in d.get("needs_all", []) if not shutil.which(e)]
        if key == "wspr" and not radio.config.get("digi_wspr_enable", False):
            found = {}                            # WSPR ist nur fuer Funkamateure gedacht: standardmaessig ausgeblendet
            missing = []
        if key == "freedv":                   # keine Programme, sondern die Bibliothek libcodec2 (per ctypes)
            try:
                ae_freedv._load()
                found = {"libcodec2": "ok"}
                missing = []
            except Exception:
                found = {}
                missing = ["libcodec2-1.2"]
        if key == "sstv" and ae_sstv is None:      # Bild-Bibliothek (PIL) fehlt: Tab nicht anbieten
            found = {}
            missing = missing + ["python3-pil"]
        out[key] = {"label": d["label"], "found": found, "ok": bool(found), "apt": d["apt"], "missing": missing}
    return out

@app.route('/api/digi/check')
def api_digi_check():
    return jsonify(digi_check())


@app.route('/api/weather')
def api_weather():
    """Gewitter/Sturm fuer den Locator (eigenes Feld, sonst der FT8-Locator)."""
    if ae_weather is None:
        return jsonify({"configured": False})
    return jsonify(ae_weather.status(radio.config.get("wx_grid") or radio.config.get("ft8_grid", "")))

@app.route('/api/weather/setgrid')
def api_weather_setgrid():
    raw = request.args.get("grid", "").strip()
    grid = ae_weather.clean_grid(raw) if ae_weather else ""
    if raw and not grid:
        return jsonify({"ok": False, "note": "Not a locator, e.g. JN47PL."})
    radio.config["wx_grid"] = grid
    radio.save_config()
    return jsonify({"ok": True, "note": "Saved."})

@app.route('/api/digi/active')
def api_digi_active():
    """Welche Digimodes laufen gerade? (fuer die Markierung der Tabs und der DIGIMODES-Taste, auch bei geschlossenem Panel)"""
    checks = {
        "js8": lambda: js8_running(), "ft8": lambda: bool(FT8["engine"] and FT8["engine"].running),
        "cw": lambda: cw_running(), "rtty": lambda: rtty_running(), "psk": lambda: psk_running(),
        "freedv": lambda: freedv_running(), "sstv": lambda: sstv_running(), "wspr": lambda: wspr_running(),
    }
    run = []
    for k, fn in checks.items():
        try:
            if fn():
                run.append(k)
        except Exception:
            pass
    return jsonify({"active": run})


# ---------- JS8Call: Programm starten/stoppen und ueber die JSON-API bedienen ----------
try:
    import ae_js8
except ImportError as _e:
    ae_js8 = None
    print("[DIGI] ae_js8.py fehlt (%s): JS8-Tab nicht verfuegbar. Bitte ALLE Dateien aktualisieren." % _e)

JS8 = {"bridge": None, "proc": None}

def js8_port():
    try:
        return int(radio.config.get("digi_js8_port", 2241))
    except (TypeError, ValueError):
        return 2241

def js8_bridge():
    if ae_js8 is None:
        return None
    b = JS8["bridge"]
    if b is None or b.port != js8_port():
        if b:
            b.stop()
        b = ae_js8.JS8Bridge("127.0.0.1", js8_port())
        JS8["bridge"] = b
    b.start()
    return b

def js8_other_running():
    """Anderes Digimode-Programm laeuft schon (nur eines gleichzeitig: Audio, PTT, Frequenz)."""
    for name in ("wsjtx", "jt9", "WSJT-CB", "wsjtx-cb"):
        try:
            if subprocess.run(["pgrep", "-xi", name], capture_output=True).returncode == 0:
                return name
        except OSError:
            pass
    return None

def js8_binary():
    found = digi_check()["js8"]["found"]
    return found.get("digi_js8_path") or next(iter(found.values()), None)

def js8_send_blocked():
    if radio.config.get("lock_enabled", False):
        return "Key lock is active."
    if radio.pkey_busy or menu_is_open():
        return "Radio menu is open or busy."
    return None

@app.route('/api/digi/js8/status')
def api_js8_status():
    b = js8_bridge()
    if b is None:
        return jsonify({"available": False, "running": False})
    proc = JS8["proc"]
    st = b.status(int(request.args.get("since", 0) or 0))
    st["available"] = True
    st["started_by_us"] = bool(proc and proc.poll() is None)
    st["running"] = st["started_by_us"] or st["connected"]
    st["binary"] = js8_binary()
    st["port"] = js8_port()
    return jsonify(st)

@app.route('/api/digi/js8/start')
def api_js8_start():
    if ae_js8 is None:
        return jsonify({"ok": False, "note": "ae_js8.py is missing."})
    b = js8_bridge()
    if b.connected or (JS8["proc"] and JS8["proc"].poll() is None):
        return jsonify({"ok": True, "note": "JS8Call is already running."})
    other = js8_other_running() or ("FT8 monitoring" if (FT8["engine"] and FT8["engine"].running) else None) or ("CW" if cw_running() else None) or ("RTTY" if rtty_running() else None) or ("PSK31" if psk_running() or freedv_running() else None) or ("SSTV" if sstv_running() else None) or ("WSPR" if wspr_running() else None) or ("test tone / burst" if tt_active() else None)
    if other:
        return jsonify({"ok": False, "note": f"{other} is running. Only one digimode program at a time: stop it first."})
    exe = js8_binary()
    if not exe:
        return jsonify({"ok": False, "note": "JS8Call not found."})
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    try:
        logf = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "js8call.log"), "ab")
        JS8["proc"] = subprocess.Popen([exe], env=env, stdout=logf, stderr=logf, stdin=subprocess.DEVNULL)
    except OSError as e:
        return jsonify({"ok": False, "note": f"Start failed: {e}"})
    return jsonify({"ok": True, "note": "JS8Call is starting (takes a few seconds)."})

@app.route('/api/digi/js8/stop')
def api_js8_stop():
    proc = JS8["proc"]
    if not (proc and proc.poll() is None):
        return jsonify({"ok": False, "note": "JS8Call was not started from here; close it where it runs."})
    if radio.is_tx and getattr(radio, 'digi_tx', False):
        b = js8_bridge(); b.send("RIG.TX_HALT")
    proc.terminate()
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        proc.kill()
    JS8["proc"] = None
    return jsonify({"ok": True, "note": "JS8Call stopped."})

@app.route('/api/digi/js8/send')
def api_js8_send():
    text = re.sub(r"[\x00-\x1f]", " ", request.args.get("text", "")).strip()[:200]
    if not text:
        return jsonify({"ok": False, "note": "Empty text."})
    blk = js8_send_blocked()
    if blk:
        return jsonify({"ok": False, "note": blk})
    b = js8_bridge()
    if not b or not b.connected:
        return jsonify({"ok": False, "note": "JS8Call is not connected."})
    b.send("TX.SEND_MESSAGE", text)
    b.add_tx((b.call + ": " if b.call else "") + text)
    print(f"[JS8] Sende-Auftrag: {text}")
    return jsonify({"ok": True, "note": "Queued. Transmits in the next time slot."})

@app.route('/api/digi/js8/halt')
def api_js8_halt():
    b = js8_bridge()
    ok = bool(b and b.send("RIG.TX_HALT"))
    return jsonify({"ok": ok, "note": "Halt sent." if ok else "JS8Call is not connected."})

@app.route('/api/digi/js8/tune')
def api_js8_tune():
    blk = js8_send_blocked()
    if blk:
        return jsonify({"ok": False, "note": blk})
    b = js8_bridge()
    on = request.args.get("on", "0") == "1"
    ok = bool(b and b.send("RIG.SET_TUNE", "true" if on else "false"))
    return jsonify({"ok": ok, "note": ""})

@app.route('/api/digi/js8/speed')
def api_js8_speed():
    try:
        v = int(request.args.get("val", ""))
    except ValueError:
        return jsonify({"ok": False, "note": "Bad value."})
    if v not in (0, 1, 2, 4, 8):
        return jsonify({"ok": False, "note": "Bad value."})
    b = js8_bridge()
    ok = bool(b and b.send("MODE.SET_SPEED", "", {"SPEED": v}))
    return jsonify({"ok": ok, "note": "" if ok else "JS8Call is not connected."})


# ---------- FT8 ohne WSJT-X: jt9 (Empfang), ft8code + eigene Synthese (Senden) ----------
try:
    import ae_ft8
except ImportError as _e:
    ae_ft8 = None
    print("[DIGI] ae_ft8.py fehlt (%s): FT8-Tab nicht verfuegbar. Bitte ALLE Dateien aktualisieren." % _e)

FT8 = {"engine": None}

def digi_ptt_set(on):
    """PTT fuer eigene Digimode-Sendungen (gleicher Weg wie /api/cmd/TX): kein 30-s-Verbindungs-Timeout, VOX geschuetzt."""
    if on:
        radio.digi_tx = True
        radio.is_tx = True
        radio.force_rx = False
        if radio.ser:
            radio.ptt_wire(True)
        radio.ptt_start_time = time.time()
    else:
        if radio.ser:
            radio.ptt_wire(False)
        radio.digi_tx = False
        radio.is_tx = False
        radio.last_ptt_release_time = time.time()
    try:
        socketio.emit('status', get_current_status_dict())
    except Exception:
        pass

# ---------- Tools: Testton (Einzelton / Zweiton) und Burst-Modus (getakteter Ton fuer Reichweitentests) ----------
TT = {"proc": None, "thread": None, "gen": 0, "end": 0.0, "mode": "", "stop": False,
      "burst": {"active": False, "count": 0, "next": 0.0, "ends": 0.0, "id": False, "note": ""}}
TT_MAX_SEC = 15
TT_SR = 48000

def tt_active():
    t = TT["thread"]
    return bool(t and t.is_alive())

def tt_call():
    return re.sub(r"[^A-Z0-9/]", "", str(radio.config.get("cw_call", "") or radio.config.get("ft8_call", "") or "").upper())[:12]

def tt_make_wav(mode, freq, level, sec, id_text=None):
    """Einzelton (Frequenz freq) oder Zweiton (700 + 1900 Hz, je halbe Amplitude, Summe = level); optional CW-Kennung dahinter."""
    import wave, tempfile
    n = int(TT_SR * sec)
    t = np.arange(n) / TT_SR
    if mode == "two":
        f1, f2 = 700.0, 1900.0
        x = 0.5 * (np.sin(2 * np.pi * f1 * t) + np.sin(2 * np.pi * f2 * t))
    else:
        x = np.sin(2 * np.pi * freq * t)
    nr = int(0.01 * TT_SR)
    env = np.ones(n)
    env[:nr] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nr))
    env[-nr:] = env[:nr][::-1]
    pcm = x * env * level
    if id_text and ae_cw is not None:
        idtone = freq if mode != "two" else 1000.0
        cw = ae_cw.synth(id_text, 20, idtone, sr=TT_SR).astype(np.float64) * level
        pcm = np.concatenate([pcm, np.zeros(int(0.5 * TT_SR)), cw])
    pcm = (pcm * 32767).astype(np.int16)
    fd, path = tempfile.mkstemp(prefix="ae_tt_", suffix=".wav")
    os.close(fd)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(TT_SR)
        w.writeframes(pcm.tobytes())
    return path, len(pcm) / TT_SR

def tt_play(path, secs):
    """Eine Sendung: PTT an, abspielen, PTT aus, Datei loeschen. Bricht bei TT['stop'] ab."""
    dev = radio.config.get("digi_tt_out", "default") or "default"
    try:
        digi_ptt_set(True)
        time.sleep(0.3)
        if TT["stop"]:
            return
        TT["proc"] = subprocess.Popen(["aplay", "-q", "-D", dev, path], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            TT["proc"].wait(timeout=secs + 5)
        except subprocess.TimeoutExpired:
            TT["proc"].kill()
        time.sleep(0.1)
    except Exception as e:
        print("[TOOLS] Fehler: %s" % e)
    finally:
        try:
            digi_ptt_set(False)
        finally:
            TT["proc"] = None
            try:
                os.remove(path)
            except OSError:
                pass

def tt_single(path, secs):
    try:
        tt_play(path, secs)
    finally:
        TT["end"] = 0.0

def tt_burst(mode, freq, level, tone_s, every_s, max_s, use_id):
    b = TT["burst"]
    call = tt_call()
    id_text = ("DE " + call) if (use_id and call) else None
    b.update(active=True, count=0, ends=time.time() + max_s, id=bool(id_text), note="")
    try:
        nxt = time.time()
        while not TT["stop"] and time.time() < b["ends"]:
            b["next"] = nxt
            while not TT["stop"] and time.time() < nxt and time.time() < b["ends"]:
                time.sleep(0.25)
            if TT["stop"] or time.time() >= b["ends"]:
                break
            reason = js8_send_blocked()
            if reason:
                b["note"] = "Burst stopped: " + reason
                break
            if js8_running() or cw_running() or rtty_running() or psk_running() or freedv_running() or sstv_running() or wspr_running() or (FT8["engine"] and FT8["engine"].running):
                b["note"] = "Burst stopped: a digimode was started."
                break
            nxt += every_s
            if radio.is_tx:                       # jemand sendet gerade: diesen Takt auslassen
                continue
            path, secs = tt_make_wav(mode, freq, level, tone_s, id_text)
            TT["end"] = time.time() + secs + 0.6
            tt_play(path, secs)
            b["count"] += 1
            if nxt < time.time() + 1:             # nicht hinterherlaufen
                nxt = time.time() + 1
    except Exception as e:
        b["note"] = "Burst stopped: %s" % e
        print("[TOOLS] Burst-Fehler: %s" % e)
    finally:
        b["active"] = False
        TT["end"] = 0.0

@app.route('/api/digi/tt/status')
def api_tt_status():
    act = tt_active()
    b = TT["burst"]
    now = time.time()
    return jsonify({"available": bool(shutil.which("aplay")), "active": act, "mode": TT["mode"] if act else "",
                    "remaining": max(0.0, TT["end"] - now) if act else 0.0, "call": tt_call(),
                    "burst": {"active": bool(b["active"]), "count": b["count"], "id": b["id"], "note": b["note"],
                              "next_in": max(0.0, b["next"] - now) if b["active"] else 0.0,
                              "ends_in": max(0.0, b["ends"] - now) if b["active"] else 0.0,
                              "sending": bool(b["active"] and TT["end"] > now)}})

def _tt_check_start():
    if not shutil.which("aplay"):
        return "aplay not found (sudo apt install alsa-utils)."
    if tt_active():
        return "A test tone or burst is already running."
    if js8_running() or cw_running() or rtty_running() or psk_running() or freedv_running() or sstv_running() or wspr_running() or tt_active() or (FT8["engine"] and FT8["engine"].running):
        return "A digimode is running. Stop it first, only one at a time."
    blocked = js8_send_blocked()
    if blocked:
        return blocked
    if radio.is_tx:
        return "The radio is transmitting."
    return None

def _tt_args(sec_max, sec_default):
    mode = "two" if request.args.get("mode") == "two" else "single"
    freq = min(2800.0, max(300.0, float(request.args.get("freq", 1500))))
    level = min(1.0, max(0.05, float(request.args.get("level", 90)) / 100.0))
    sec = min(float(sec_max), max(1.0, float(request.args.get("sec", sec_default))))
    return mode, freq, level, sec

@app.route('/api/digi/tt/start')
def api_tt_start():
    err = _tt_check_start()
    if err:
        return jsonify({"ok": False, "note": err})
    try:
        mode, freq, level, sec = _tt_args(TT_MAX_SEC, 5)
        path, secs = tt_make_wav(mode, freq, level, sec)
    except ValueError:
        return jsonify({"ok": False, "note": "Invalid values."})
    except Exception as e:
        return jsonify({"ok": False, "note": "Could not create the tone: %s" % e})
    TT["gen"] += 1
    TT["stop"] = False
    TT["mode"] = mode
    TT["end"] = time.time() + secs + 0.6
    th = threading.Thread(target=tt_single, args=(path, secs), daemon=True)
    TT["thread"] = th
    th.start()
    return jsonify({"ok": True, "note": "Test tone (%s) for %d s." % ("two-tone" if mode == "two" else "single tone", int(sec))})

@app.route('/api/digi/tt/burst')
def api_tt_burst():
    err = _tt_check_start()
    if err:
        return jsonify({"ok": False, "note": err})
    try:
        mode, freq, level, tone_s = _tt_args(10, 2)
        every_s = min(600.0, max(5.0, float(request.args.get("every", 20))))
        max_min = min(720.0, max(1.0, float(request.args.get("max", 30))))
    except ValueError:
        return jsonify({"ok": False, "note": "Invalid values."})
    use_id = request.args.get("id", "0") in ("1", "true")
    if use_id and not tt_call():
        return jsonify({"ok": False, "note": "Enter your call sign first (CW or FT8 tab)."})
    if every_s < tone_s + (6 if use_id else 2) + 1:
        return jsonify({"ok": False, "note": "The interval must be longer than the tone%s." % (" plus the call sign" if use_id else "")})
    try:
        ptt_max = float(radio.config.get("ptt_timeout", 300))
    except (TypeError, ValueError):
        ptt_max = 300.0
    if tone_s + (8 if use_id else 0) + 2 > ptt_max:
        return jsonify({"ok": False, "note": "The tone is longer than the PTT timeout (Setup & Sync)."})
    TT["gen"] += 1
    TT["stop"] = False
    TT["mode"] = mode
    th = threading.Thread(target=tt_burst, args=(mode, freq, level, tone_s, every_s, max_min * 60.0, use_id), daemon=True)
    TT["thread"] = th
    th.start()
    return jsonify({"ok": True, "note": "Burst started: %d s tone every %d s, at most %d min. Halt stops it." % (int(tone_s), int(every_s), int(max_min))})

@app.route('/api/digi/tt/halt')
def api_tt_halt():
    TT["stop"] = True
    p = TT["proc"]
    if p and p.poll() is None:
        try:
            p.kill()
        except OSError:
            pass
    return jsonify({"ok": True, "note": "Stopped."})

# ---------- SSTV (eingebaut): Empfang mit Bildverlauf, Senden mit Upload, Vorschau und Loeschen nach dem Senden ----------
try:
    import ae_sstv
except ImportError as _e:
    ae_sstv = None
    print("[DIGI] ae_sstv.py oder PIL fehlt (%s): SSTV-Tab nicht verfuegbar." % _e)

SSTV = {"engine": None}

def sstv_engine():
    if ae_sstv is None:
        return None
    if SSTV["engine"] is None:
        SSTV["engine"] = ae_sstv.SstvEngine(lambda k, d=None: radio.config.get(k, d), digi_ptt_set, js8_send_blocked)
    return SSTV["engine"]

def sstv_running():
    e = SSTV["engine"]
    return bool(e and (e.running or e.transmitting))

def _sstv_other_running():
    return js8_running() or cw_running() or rtty_running() or psk_running() or freedv_running() or wspr_running() or tt_active() or bool(FT8["engine"] and FT8["engine"].running)

def _sstv_opts():
    def num(name, lo, hi, default):
        try:
            return max(lo, min(hi, float(request.args.get(name, default))))
        except (TypeError, ValueError):
            return default
    key = request.args.get("mode", "M1")
    fit = request.args.get("fit", "crop")
    if fit not in ("crop", "fit", "stretch"):
        fit = "crop"
    return (key, fit, num("bright", 0.4, 1.8, 1.0), num("contrast", 0.4, 1.8, 1.0), num("sat", 0.0, 2.0, 1.0),
            request.args.get("gray", "0") in ("1", "true"))

@app.route('/api/digi/sstv/status')
def api_sstv_status():
    e = sstv_engine()
    if e is None:
        return jsonify({"available": False})
    st = e.status()
    st["available"] = True
    return jsonify(st)

@app.route('/api/digi/sstv/start')
def api_sstv_start():
    e = sstv_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_sstv.py or python3-pil is missing (sudo apt install python3-pil)."})
    if _sstv_other_running():
        return jsonify({"ok": False, "note": "Another digimode is running. Only one at a time: stop it first."})
    if not digi_check()["sstv"]["ok"]:
        return jsonify({"ok": False, "note": "arecord / aplay not found (sudo apt install alsa-utils)."})
    e.start()
    return jsonify({"ok": True, "note": "SSTV receive started."})

@app.route('/api/digi/sstv/stop')
def api_sstv_stop():
    e = sstv_engine()
    if e:
        e.stop()
    return jsonify({"ok": True, "note": "Stopped."})

@app.route('/api/digi/sstv/upload', methods=['POST'])
def api_sstv_upload():
    e = sstv_engine()
    if e is None:
        return jsonify({"ok": False, "note": "SSTV is not available."}), 503
    if (request.content_length or 0) > ae_sstv.MAX_UPLOAD + 4096:
        return jsonify({"ok": False, "note": "File too large (max. %d MB)." % (ae_sstv.MAX_UPLOAD // 1048576)}), 413
    f = request.files.get("file")
    if f is None:
        return jsonify({"ok": False, "note": "No file received."}), 400
    data = f.read(ae_sstv.MAX_UPLOAD + 1)
    try:
        token, size = e.upload(data)
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)}), 400
    return jsonify({"ok": True, "token": token, "w": size[0], "h": size[1], "note": "Image uploaded (kept only until it is sent or removed)."})

@app.route('/api/digi/sstv/discard')
def api_sstv_discard():
    e = sstv_engine()
    if e:
        e.discard()
    return jsonify({"ok": True, "note": "Uploaded image removed."})

@app.route('/api/digi/sstv/preview.png')
def api_sstv_preview():
    e = sstv_engine()
    if e is None:
        return ("", 404)
    key, fit, bright, contrast, sat, gray = _sstv_opts()
    data = e.preview(request.args.get("token", ""), key, fit, bright, contrast, sat, gray)
    if data is None:
        return ("", 404)
    r = app.response_class(data, mimetype="image/png")
    r.headers["Cache-Control"] = "no-store"
    return r

@app.route('/api/digi/sstv/send')
def api_sstv_send():
    e = sstv_engine()
    if e is None:
        return jsonify({"ok": False, "note": "SSTV is not available."})
    if _sstv_other_running():
        return jsonify({"ok": False, "note": "Another digimode is running. Only one at a time: stop it first."})
    if not digi_check()["sstv"]["ok"]:
        return jsonify({"ok": False, "note": "arecord / aplay not found (sudo apt install alsa-utils)."})
    if radio.is_tx:
        return jsonify({"ok": False, "note": "The radio is transmitting."})
    key, fit, bright, contrast, sat, gray = _sstv_opts()
    try:
        maxs = float(radio.config.get("ptt_timeout", 300))
    except (TypeError, ValueError):
        maxs = 300.0
    ok, note = e.send(request.args.get("token", ""), key, fit, bright, contrast, sat, gray, maxs)
    return jsonify({"ok": ok, "note": note})

@app.route('/api/digi/sstv/halt')
def api_sstv_halt():
    e = sstv_engine()
    if e:
        e.halt()
    return jsonify({"ok": True, "note": "Halt sent."})

@app.route('/api/digi/sstv/live.png')
def api_sstv_live():
    e = sstv_engine()
    data = e.live_png() if e else None
    if data is None:
        return ("", 404)
    r = app.response_class(data, mimetype="image/png")
    r.headers["Cache-Control"] = "no-store"
    return r

@app.route('/api/digi/sstv/img/<name>')
def api_sstv_img(name):
    e = sstv_engine()
    p = e.image_path(name) if e else None
    if not p:
        return ("", 404)
    return send_from_directory(os.path.dirname(p), os.path.basename(p), mimetype="image/png",
                               as_attachment=request.args.get("dl") == "1", download_name=name)

@app.route('/api/digi/sstv/delete')
def api_sstv_delete():
    e = sstv_engine()
    if e is None:
        return jsonify({"ok": False, "note": "SSTV is not available."})
    name = request.args.get("name", "")
    if name == "*":
        n = e.delete_all()
        return jsonify({"ok": True, "note": "%d image(s) deleted." % n})
    return jsonify({"ok": e.delete_image(name), "note": "Image deleted." if e.image_path(name) is None else "Could not delete."})

@app.route('/api/digi/sstv/setcfg')
def api_sstv_setcfg():
    try:
        lv = max(20, min(100, int(float(request.args.get("level", 80)))))
    except (TypeError, ValueError):
        lv = 80
    radio.config["sstv_level"] = lv
    radio.save_config()
    return jsonify({"ok": True, "note": "Saved.", "level": lv})

@app.route('/api/digi/sstv/log')
def api_sstv_log():
    e = sstv_engine()
    return jsonify({"log": e.log.tail(200) if e else ""})

# ---------- WSPR (eingebaut): Empfang mit wsprd, Senden mit eigenem Encoder ----------
try:
    import ae_wspr
except ImportError as _e:
    ae_wspr = None
    print("[DIGI] ae_wspr.py fehlt (%s): WSPR-Tab nicht verfuegbar." % _e)

WSPR = {"engine": None}

def wspr_engine():
    if ae_wspr is None:
        return None
    if WSPR["engine"] is None:
        WSPR["engine"] = ae_wspr.WsprEngine(lambda k, d=None: radio.config.get(k, d), digi_ptt_set, js8_send_blocked)
    return WSPR["engine"]

def wspr_running():
    e = WSPR["engine"]
    return bool(e and (e.running or e.transmitting))

def _wspr_other_running():
    return js8_running() or cw_running() or rtty_running() or psk_running() or freedv_running() or sstv_running() or tt_active() or bool(FT8["engine"] and FT8["engine"].running)

@app.route('/api/digi/wspr/status')
def api_wspr_status():
    e = wspr_engine()
    if e is None:
        return jsonify({"available": False})
    st = e.status(int(request.args.get("since", 0) or 0))
    st["available"] = True
    return jsonify(st)

@app.route('/api/digi/wspr/log')
def api_wspr_log():
    e = wspr_engine()
    n = max(10, min(1000, int(request.args.get("n", 150) or 150)))
    return jsonify({"ok": True, "log": e.log.tail(n) if e else "", "file": e.log.path if e else ""})

@app.route('/api/digi/wspr/start')
def api_wspr_start():
    e = wspr_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_wspr.py is missing."})
    if _wspr_other_running():
        return jsonify({"ok": False, "note": "Another digimode or a test tone is running. Only one at a time: stop it first."})
    if not digi_check()["wspr"]["ok"]:
        return jsonify({"ok": False, "note": "wsprd / arecord / aplay not found (sudo apt install wsjtx-improved alsa-utils)."})
    e.start()
    ck = clock_status()
    e.log("CLOCK %s" % ck["text"])
    return jsonify({"ok": True, "note": "Monitoring. Decodes appear about 2 minutes after the start of each even minute." + ("" if ck["level"] in ("ok", "unknown") else " WARNING: " + ck["text"])})

@app.route('/api/digi/wspr/stop')
def api_wspr_stop():
    e = wspr_engine()
    if e:
        e.stop()
    return jsonify({"ok": True, "note": "Stopped."})

@app.route('/api/digi/wspr/setcfg')
def api_wspr_setcfg():
    """Rufzeichen, Locator, Leistung (dBm), Sendeanteil (%), Wahl der Hoerfrequenz (MHz, nur zur Anzeige)."""
    e = wspr_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_wspr.py is missing."})
    a = request.args
    try:
        if "call" in a:
            c = re.sub(r"[^A-Z0-9/]", "", a.get("call", "").upper())[:13]
            radio.config["wspr_call"] = c
        if "grid" in a:
            g = re.sub(r"[^A-Z0-9]", "", a.get("grid", "").upper())[:6]
            if g and not re.fullmatch(r"[A-R]{2}[0-9]{2}([A-X]{2})?", g):
                return jsonify({"ok": False, "note": "Locator must look like JN47 or JN47XN."})
            radio.config["wspr_grid"] = g
        if "power" in a:
            radio.config["wspr_power"] = min(ae_wspr.POWERS, key=lambda x: abs(x - int(a.get("power"))))
        if "pct" in a:
            radio.config["wspr_tx_pct"] = max(0, min(100, int(a.get("pct"))))
        if "dial" in a:
            d = float(a.get("dial") or 0)
            if not (0 <= d <= 500):
                return jsonify({"ok": False, "note": "Dial frequency in MHz (0 = do not show)."})
            radio.config["wspr_dial_mhz"] = d
        if "level" in a:
            radio.config["digi_wspr_level"] = max(5, min(100, int(a.get("level"))))
    except ValueError:
        return jsonify({"ok": False, "note": "Invalid value."})
    try:
        radio.save_config()
    except Exception:
        pass
    note = "Saved."
    try:
        e.message()
    except ValueError as ex:
        note = "Saved. Note: " + str(ex)
    return jsonify({"ok": True, "note": note})

@app.route('/api/digi/wspr/send')
def api_wspr_send():
    """Naechsten 2-Minuten-Slot einmal senden."""
    e = wspr_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_wspr.py is missing."})
    try:
        e.send_once()
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    return jsonify({"ok": True, "note": "Will transmit once in the next 2-minute slot (about 111 s)."})

@app.route('/api/digi/wspr/halt')
def api_wspr_halt():
    e = wspr_engine()
    if e:
        e.halt()
    if radio.config.get("wspr_tx_pct", 0):          # wie "Halt Tx" in WSJT-X: danach nicht von selbst weitersenden
        radio.config["wspr_tx_pct"] = 0
        radio.save_config()
    return jsonify({"ok": True, "note": "Halted. Automatic transmitting is off (set TX % again if you want it)."})

def ft8_engine():
    if ae_ft8 is None:
        return None
    if FT8["engine"] is None:
        FT8["engine"] = ae_ft8.Ft8Engine(lambda k, d=None: radio.config.get(k, d), digi_ptt_set, js8_send_blocked)
    return FT8["engine"]

def js8_running():
    p = JS8["proc"]
    return bool(p and p.poll() is None) or bool(JS8["bridge"] and JS8["bridge"].connected)


# ---------- Uhr-Pruefung fuer zeitgenaue Digimodes (FT8/FT4/WSPR) ----------
_TIME_CACHE = {"t": 0.0, "v": None}

def clock_status():
    """Ist die Systemuhr per NTP synchron? Rueckgabe {synced: True/False/None, offset_ms, source, level, text}."""
    now = time.time()
    if _TIME_CACHE["v"] and now - _TIME_CACHE["t"] < 20:
        return _TIME_CACHE["v"]
    synced, off, src = None, None, ""
    def run(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=4).stdout
        except (OSError, subprocess.TimeoutExpired):
            return ""
    out = run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"]).strip().lower()
    if out in ("yes", "no"):
        synced = out == "yes"
    ch = run(["chronyc", "tracking"]) if shutil.which("chronyc") else ""
    m = re.search(r"System time\s*:\s*([0-9.eE+-]+) seconds (fast|slow)", ch)
    if m:
        off = float(m.group(1)) * 1000.0 * (1 if m.group(2) == "fast" else -1)
        src = "chrony"
        if "Leap status     : Not synchronised" in ch:
            synced = False
    if off is None:
        ts = run(["timedatectl", "timesync-status"])
        m = re.search(r"Offset:\s*([+-]?[0-9.]+)\s*(us|ms|s)\b", ts)
        if m:
            v = float(m.group(1)); off = v / 1000.0 if m.group(2) == "us" else (v * 1000.0 if m.group(2) == "s" else v)
            src = "timesyncd"
    if synced is None and off is not None:
        synced = abs(off) < 1000
    if synced is None:
        level, text = "unknown", "Clock state unknown (timedatectl not available). FT8 needs the clock within about 1 s."
    elif not synced:
        level, text = "bad", "Clock NOT synchronised. FT8 needs the clock within about 1 s: check the internet connection / NTP."
    elif off is not None and abs(off) > 500:
        level, text = "bad", "Clock offset %+.0f ms - too large for FT8." % off
    elif off is not None and abs(off) > 200:
        level, text = "warn", "Clock offset %+.0f ms - FT8 works, but decodes may lose DT." % off
    else:
        level, text = "ok", "Clock synchronised" + (" (%+d ms, %s)" % (int(round(off)), src) if off is not None else "")
    v = {"synced": synced, "offset_ms": off, "source": src, "level": level, "text": text}
    _TIME_CACHE["t"], _TIME_CACHE["v"] = now, v
    return v

@app.route('/api/digi/time')
def api_digi_time():
    return jsonify(clock_status())

@app.route('/api/digi/ft8/status')
def api_ft8_status():
    e = ft8_engine()
    if e is None:
        return jsonify({"available": False})
    st = e.status(int(request.args.get("since", 0) or 0))
    st["available"] = True
    return jsonify(st)

@app.route('/api/digi/ft8/auto')
def api_ft8_auto():
    e = ft8_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_ft8.py is missing."})
    on = request.args.get("on", "0") == "1"
    if on and not e.running:
        return jsonify({"ok": False, "note": "Start monitoring first."})
    if on and not e.call():
        return jsonify({"ok": False, "note": "Set your call sign first."})
    e.set_auto(on)
    return jsonify({"ok": True, "auto": e.auto, "note": "Auto reply ON. Replies to stations that call you." if on else "Auto reply off."})

@app.route('/api/digi/ft8/log')
def api_ft8_log():
    e = ft8_engine()
    n = max(10, min(1000, int(request.args.get("n", 150) or 150)))
    return jsonify({"ok": True, "log": e.log.tail(n) if e else "", "file": e.log.path if e else ""})

@app.route('/api/digi/ft8/start')
def api_ft8_start():
    e = ft8_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_ft8.py is missing."})
    if js8_running():
        return jsonify({"ok": False, "note": "JS8Call is running. Only one digimode program at a time: stop it first."})
    if cw_running() or rtty_running() or psk_running() or freedv_running() or sstv_running() or wspr_running() or tt_active():
        return jsonify({"ok": False, "note": "CW, RTTY, SSTV, WSPR or a test tone is running. Only one digimode at a time: stop it first."})
    if not digi_check()["ft8"]["ok"]:
        return jsonify({"ok": False, "note": "jt9 / ft8code / arecord / aplay not found (sudo apt install wsjtx-improved alsa-utils)."})
    if not e.call():
        return jsonify({"ok": False, "note": "Enter your call sign first."})
    e.start()
    ck = clock_status()
    e.log("CLOCK %s" % ck["text"])
    return jsonify({"ok": True, "note": "Monitoring. Decodes appear after each 15 s slot." + ("" if ck["level"] in ("ok", "unknown") else " WARNING: " + ck["text"])})

@app.route('/api/digi/ft8/stop')
def api_ft8_stop():
    e = ft8_engine()
    if e:
        e.stop()
    return jsonify({"ok": True, "note": "Stopped."})

@app.route('/api/digi/ft8/setcall')
def api_ft8_setcall():
    e = ft8_engine()
    call = re.sub(r"[^A-Za-z0-9/]", "", request.args.get("call", ""))[:12].upper()
    grid = re.sub(r"[^A-Za-z0-9]", "", request.args.get("grid", ""))[:6].upper()
    radio.config["ft8_call"] = call
    radio.config["ft8_grid"] = grid
    radio.save_config()
    if e:
        e.reset_own()
    return jsonify({"ok": True, "note": "Saved."})

@app.route('/api/digi/ft8/template')
def api_ft8_template():
    e = ft8_engine()
    if e is None:
        return jsonify({"ok": False, "note": "FT8 module missing."})
    try:
        return jsonify({"ok": True, "text": e.template(request.args.get("call", "").upper(), request.args.get("kind", ""))})
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})

@app.route('/api/digi/ft8/send')
def api_ft8_send():
    e = ft8_engine()
    if e is None:
        return jsonify({"ok": False, "note": "FT8 module missing."})
    text = re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 /<>+\-.?]", "", request.args.get("text", ""))).strip().upper()[:40]
    if not text:
        return jsonify({"ok": False, "note": "Empty text."})
    to = request.args.get("to", "").upper() or None
    try:
        par = e.queue(text, to)
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    print(f"[FT8] Sende-Auftrag: {text}")
    when = "in the next time slot" if par is None else ("in the next %s slot" % ("odd (:15/:45)" if par else "even (:00/:30)"))
    return jsonify({"ok": True, "note": "Queued. Transmits " + when + "."})

@app.route('/api/digi/ft8/halt')
def api_ft8_halt():
    e = ft8_engine()
    if e:
        e.halt()
    return jsonify({"ok": True, "note": "Halt."})

# ---------- CW: Text -> CW und CW -> Text (eigener Ablauf, nur arecord/aplay) ----------
try:
    import ae_cw
except ImportError as _e:
    ae_cw = None
    print("[DIGI] ae_cw.py fehlt (%s): CW-Tab nicht verfuegbar. Bitte ALLE Dateien aktualisieren." % _e)

CW = {"engine": None}

def cw_engine():
    if ae_cw is None:
        return None
    if CW["engine"] is None:
        CW["engine"] = ae_cw.CwEngine(lambda k, d=None: radio.config.get(k, d), digi_ptt_set, js8_send_blocked)
    return CW["engine"]

def cw_running():
    e = CW["engine"]
    return bool(e and e.running)

@app.route('/api/digi/cw/status')
def api_cw_status():
    e = cw_engine()
    if e is None:
        return jsonify({"available": False})
    st = e.status(int(request.args.get("since", 0) or 0))
    st["available"] = True
    return jsonify(st)

@app.route('/api/digi/cw/start')
def api_cw_start():
    e = cw_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_cw.py is missing."})
    if js8_running() or rtty_running() or psk_running() or freedv_running() or sstv_running() or wspr_running() or tt_active() or (FT8["engine"] and FT8["engine"].running):
        return jsonify({"ok": False, "note": "Another digimode is running. Only one at a time: stop it first."})
    if not digi_check()["cw"]["ok"]:
        return jsonify({"ok": False, "note": "arecord / aplay not found (sudo apt install alsa-utils)."})
    e.start()
    return jsonify({"ok": True, "note": "CW started."})

@app.route('/api/digi/cw/stop')
def api_cw_stop():
    e = cw_engine()
    if e:
        e.stop()
    return jsonify({"ok": True, "note": "Stopped."})

@app.route('/api/digi/cw/setcfg')
def api_cw_setcfg():
    e = cw_engine()
    def num(name, lo, hi, default):
        try:
            return max(lo, min(hi, int(float(request.args.get(name, default)))))
        except (TypeError, ValueError):
            return default
    radio.config["cw_call"] = re.sub(r"[^A-Za-z0-9/]", "", request.args.get("call", ""))[:12].upper()
    radio.config["cw_wpm"] = num("wpm", 5, 40, 18)
    radio.config["cw_txtone"] = num("txtone", 300, 1500, 700)
    radio.config["cw_rxtone"] = num("rxtone", 300, 1500, 700)
    radio.save_config()
    if e:
        e.apply_settings()
    return jsonify({"ok": True, "note": "Saved."})

@app.route('/api/digi/cw/findtone')
def api_cw_findtone():
    e = cw_engine()
    if e is None or not e.running:
        return jsonify({"ok": False, "note": "Start CW first."})
    try:
        f = e.find_tone()
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    radio.config["cw_rxtone"] = f
    radio.save_config()
    e.apply_settings()
    return jsonify({"ok": True, "rxtone": f, "note": "RX tone set to %d Hz." % f})

@app.route('/api/digi/cw/send')
def api_cw_send():
    e = cw_engine()
    if e is None:
        return jsonify({"ok": False, "note": "CW module missing."})
    try:
        dur = e.send(request.args.get("text", ""))
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    print(f"[CW] Sende-Auftrag: {request.args.get('text', '')[:80]}")
    return jsonify({"ok": True, "note": "Sending (%.0f s)." % dur})

@app.route('/api/digi/cw/halt')
def api_cw_halt():
    e = cw_engine()
    if e:
        e.halt()
    return jsonify({"ok": True, "note": "Halt."})

@app.route('/api/digi/cw/log')
def api_cw_log():
    e = cw_engine()
    n = max(10, min(1000, int(request.args.get("n", 150) or 150)))
    return jsonify({"ok": True, "log": e.log.tail(n) if e else "", "file": e.log.path if e else ""})


# ---------- RTTY: Text -> RTTY und RTTY -> Text (gleicher Aufbau wie CW) ----------
try:
    import ae_rtty
except ImportError as _e:
    ae_rtty = None
    print("[DIGI] ae_rtty.py fehlt (%s): RTTY-Tab nicht verfuegbar. Bitte ALLE Dateien aktualisieren." % _e)

RTTY = {"engine": None}

def rtty_engine():
    if ae_rtty is None:
        return None
    if RTTY["engine"] is None:
        RTTY["engine"] = ae_rtty.RttyEngine(lambda k, d=None: radio.config.get(k, d), digi_ptt_set, js8_send_blocked)
    return RTTY["engine"]

def rtty_running():
    e = RTTY["engine"]
    return bool(e and e.running)

@app.route('/api/digi/rtty/status')
def api_rtty_status():
    e = rtty_engine()
    if e is None:
        return jsonify({"available": False})
    st = e.status(int(request.args.get("since", 0) or 0))
    st["available"] = True
    return jsonify(st)

@app.route('/api/digi/rtty/start')
def api_rtty_start():
    e = rtty_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_rtty.py is missing."})
    if js8_running() or cw_running() or psk_running() or freedv_running() or sstv_running() or wspr_running() or tt_active() or (FT8["engine"] and FT8["engine"].running):
        return jsonify({"ok": False, "note": "Another digimode is running. Only one at a time: stop it first."})
    if not digi_check()["rtty"]["ok"]:
        return jsonify({"ok": False, "note": "arecord / aplay not found (sudo apt install alsa-utils)."})
    e.start()
    return jsonify({"ok": True, "note": "RTTY started."})

@app.route('/api/digi/rtty/stop')
def api_rtty_stop():
    e = rtty_engine()
    if e:
        e.stop()
    return jsonify({"ok": True, "note": "Stopped."})

@app.route('/api/digi/rtty/setcfg')
def api_rtty_setcfg():
    e = rtty_engine()
    def num(name, lo, hi, default, cast=int):
        try:
            return max(lo, min(hi, cast(float(request.args.get(name, default)))))
        except (TypeError, ValueError):
            return default
    radio.config["rtty_call"] = re.sub(r"[^A-Za-z0-9/]", "", request.args.get("call", ""))[:12].upper()
    radio.config["rtty_mark"] = num("mark", 300, 3000, 2125)
    radio.config["rtty_shift"] = num("shift", 50, 1000, 170)
    radio.config["rtty_baud"] = num("baud", 20.0, 100.0, 45.45, float)
    radio.config["rtty_rev"] = request.args.get("rev", "0") == "1"
    radio.save_config()
    if e:
        e.apply_settings()
    return jsonify({"ok": True, "note": "Saved."})

@app.route('/api/digi/rtty/findtone')
def api_rtty_findtone():
    e = rtty_engine()
    if e is None or not e.running:
        return jsonify({"ok": False, "note": "Start RTTY first."})
    try:
        f = e.find_tone()
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    radio.config["rtty_mark"] = f
    radio.save_config()
    e.apply_settings()
    return jsonify({"ok": True, "mark": f, "note": "Low tone set to %d Hz." % f})

@app.route('/api/digi/rtty/send')
def api_rtty_send():
    e = rtty_engine()
    if e is None:
        return jsonify({"ok": False, "note": "RTTY module missing."})
    try:
        dur = e.send(request.args.get("text", ""))
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    print(f"[RTTY] Sende-Auftrag: {request.args.get('text', '')[:80]}")
    return jsonify({"ok": True, "note": "Sending (%.0f s)." % dur})

@app.route('/api/digi/rtty/halt')
def api_rtty_halt():
    e = rtty_engine()
    if e:
        e.halt()
    return jsonify({"ok": True, "note": "Halt."})

@app.route('/api/digi/rtty/log')
def api_rtty_log():
    e = rtty_engine()
    n = max(10, min(1000, int(request.args.get("n", 150) or 150)))
    return jsonify({"ok": True, "log": e.log.tail(n) if e else "", "file": e.log.path if e else ""})


# ---------- PSK31: Text -> BPSK31/63 und BPSK -> Text (gleicher Aufbau wie RTTY) ----------
try:
    import ae_psk
except ImportError as _e:
    ae_psk = None
    print("[DIGI] ae_psk.py fehlt (%s): PSK31-Tab nicht verfuegbar. Bitte ALLE Dateien aktualisieren." % _e)

PSK = {"engine": None}

def psk_engine():
    if ae_psk is None:
        return None
    if PSK["engine"] is None:
        PSK["engine"] = ae_psk.PskEngine(lambda k, d=None: radio.config.get(k, d), digi_ptt_set, js8_send_blocked)
    return PSK["engine"]

def psk_running():
    e = PSK["engine"]
    return bool(e and e.running)

@app.route('/api/digi/psk/status')
def api_psk_status():
    e = psk_engine()
    if e is None:
        return jsonify({"available": False})
    st = e.status(int(request.args.get("since", 0) or 0))
    st["available"] = True
    return jsonify(st)

@app.route('/api/digi/psk/start')
def api_psk_start():
    e = psk_engine()
    if e is None:
        return jsonify({"ok": False, "note": "ae_psk.py is missing."})
    if js8_running() or cw_running() or rtty_running() or freedv_running() or sstv_running() or wspr_running() or tt_active() or (FT8["engine"] and FT8["engine"].running):
        return jsonify({"ok": False, "note": "Another digimode is running. Only one at a time: stop it first."})
    if not digi_check()["psk"]["ok"]:
        return jsonify({"ok": False, "note": "arecord / aplay not found (sudo apt install alsa-utils)."})
    e.start()
    return jsonify({"ok": True, "note": "PSK31 started."})

@app.route('/api/digi/psk/stop')
def api_psk_stop():
    e = psk_engine()
    if e:
        e.stop()
    return jsonify({"ok": True, "note": "Stopped."})

@app.route('/api/digi/psk/setcfg')
def api_psk_setcfg():
    e = psk_engine()
    try:
        tone = max(300, min(2800, int(float(request.args.get("tone", 1000)))))
    except (TypeError, ValueError):
        tone = 1000
    radio.config["psk_call"] = re.sub(r"[^A-Za-z0-9/]", "", request.args.get("call", ""))[:12].upper()
    radio.config["psk_tone"] = tone
    radio.config["psk_baud"] = "63" if request.args.get("baud", "31") in ("63", "62.5") else "31"
    radio.config["psk_afc"] = request.args.get("afc", "1") != "0"
    radio.save_config()
    if e:
        e.apply_settings()
    return jsonify({"ok": True, "note": "Saved."})

@app.route('/api/digi/psk/findtone')
def api_psk_findtone():
    e = psk_engine()
    if e is None or not e.running:
        return jsonify({"ok": False, "note": "Start PSK31 first."})
    try:
        f = e.find_tone()
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    radio.config["psk_tone"] = f
    radio.save_config()
    e.apply_settings()
    return jsonify({"ok": True, "tone": f, "note": "Tone set to %d Hz." % f})

@app.route('/api/digi/psk/send')
def api_psk_send():
    e = psk_engine()
    if e is None:
        return jsonify({"ok": False, "note": "PSK31 module missing."})
    try:
        dur = e.send(request.args.get("text", ""))
    except ValueError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    print(f"[PSK31] Sende-Auftrag: {request.args.get('text', '')[:80]}")
    return jsonify({"ok": True, "note": "Sending (%.0f s)." % dur})

@app.route('/api/digi/psk/halt')
def api_psk_halt():
    e = psk_engine()
    if e:
        e.halt()
    return jsonify({"ok": True, "note": "Halt."})

@app.route('/api/digi/psk/log')
def api_psk_log():
    e = psk_engine()
    n = max(10, min(1000, int(request.args.get("n", 150) or 150)))
    return jsonify({"ok": True, "log": e.log.tail(n) if e else "", "file": e.log.path if e else ""})


# ---------- FreeDV (nur wenn ae_freedv.py vorhanden ist) ----------
FREEDV = {"engine": None}

def freedv_running():
    e = FREEDV["engine"]
    return bool(e and e.running)

def freedv_engine():
    if ae_freedv is None:
        return None
    if FREEDV["engine"] is None:
        FREEDV["engine"] = ae_freedv.FreedvEngine(lambda k, d=None: radio.config.get(k, d))
    return FREEDV["engine"]

_rade_tail_lock = threading.Lock()

def rade_tail():
    """Vor dem Loslassen der PTT: RADE-Ende-Signal senden und warten, bis es abgespielt ist (hoechstens 1,5 s).
    Nur bei normalem Loslassen; Timeout und Not-Abschaltung schalten weiterhin sofort ab."""
    e = FREEDV["engine"]
    if not (e and e.running and e.rade and mic_tx_stream is not None):
        return
    with _rade_tail_lock:
        try:
            tail = e.end_over(48000)
            if not len(tail):
                return
            if mic_tx_queue.full():
                mic_tx_queue.get_nowait()
            mic_tx_queue.put_nowait(tail.tobytes())
            queued = sum(len(c) for c in list(mic_tx_queue.queue)) + len(_mic_tx_leftover)
            time.sleep(min(1.5, queued / 96000.0 + 0.3))
        except Exception as ex:
            print(f"[RADE] Ende-Signal fehlgeschlagen: {ex}")

@app.route('/api/digi/freedv/status')
def api_freedv_status():
    e = freedv_engine()
    if e is None:
        return jsonify({"available": False})
    st = e.status()
    st["available"] = True
    st["rade_modes"] = [m for m in ae_freedv.modes(radio.config.get("rade_path", "")) if m.startswith("RADE")]
    st["mic_ready"] = mic_tx_stream is not None
    st["webaudio"] = bool(radio.config.get("webaudio_enabled", False))
    st["ptt"] = bool(radio.is_tx)
    return jsonify(st)

@app.route('/api/digi/freedv/start')
def api_freedv_start():
    e = freedv_engine()
    if e is None:
        return jsonify({"ok": False, "note": "FreeDV module missing."})
    if js8_running() or cw_running() or rtty_running() or psk_running() or sstv_running() or wspr_running() or tt_active() or (FT8["engine"] and FT8["engine"].running):
        return jsonify({"ok": False, "note": "Another digimode is running. Only one at a time: stop it first."})
    try:
        e.start()
        flush_mic_tx()
    except ae_freedv.FreedvError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    print("[FREEDV] gestartet, Modus %s, Pegel %d %%" % (e.mode, e.cfg_level()))
    return jsonify({"ok": True, "note": "FreeDV started (%s). Use the microphone and PTT as usual; listen with the Listen button." % e.mode})

@app.route('/api/digi/freedv/stop')
def api_freedv_stop():
    e = freedv_engine()
    if e:
        e.stop()
        flush_mic_tx()
        print("[FREEDV] gestoppt")
    return jsonify({"ok": True, "note": "Stopped."})

@app.route('/api/digi/freedv/setcfg')
def api_freedv_setcfg():
    e = freedv_engine()
    if e is None:
        return jsonify({"ok": False, "note": "FreeDV module missing."})
    mode = request.args.get("mode", "700D")
    radio.config["freedv_mode"] = mode if mode in ae_freedv.modes(radio.config.get("rade_path", "")) else "700D"
    try:
        radio.config["freedv_level"] = max(1, min(100, int(float(request.args.get("level", 30)))))
    except ValueError:
        radio.config["freedv_level"] = 30
    radio.config["freedv_squelch"] = request.args.get("squelch", "1") != "0"
    radio.save_config()
    note = "Saved."
    if e.running and e.mode != radio.config["freedv_mode"]:
        note = "Saved. The mode changes at the next Start."
    return jsonify({"ok": True, "note": note})


# ---------- Logbook (QSO-Liste auf dem Pi, CSV/ADIF-Export) ----------
try:
    import ae_logbook
except ImportError as _e:
    ae_logbook = None
    print("[LOG] ae_logbook.py fehlt (%s): Logbuch nicht verfuegbar. Bitte ALLE Dateien aktualisieren." % _e)

LOGBOOK = {"book": None}
APP_VERSION_LABEL = "V-020127 WXS"

def logbook():
    if ae_logbook is None:
        return None
    if LOGBOOK["book"] is None:
        LOGBOOK["book"] = ae_logbook.Logbook(os.path.join(os.path.dirname(os.path.abspath(__file__)), "logbook.json"))
    return LOGBOOK["book"]

def log_my_call():
    for k in ("log_call", "ft8_call", "js8_call", "cw_call", "rtty_call", "psk_call", "wspr_call"):
        v = str(radio.config.get(k, "") or "").strip()
        if v:
            return ae_logbook.clean_call(v) if ae_logbook else v.upper()
    return ""

@app.route('/api/log/prefill')
def api_log_prefill():
    """Vorschlag fuer ein neues QSO: UTC-Zeit, aktueller Kanal/Frequenz und Modulation des Funkgeraets."""
    t = time.gmtime()
    mode = MODES[radio.mode_idx] if 0 <= radio.mode_idx < len(MODES) else ""
    if mode == "PA":
        mode = ""
    try:
        f = current_channel_freq_hz() / 1e6
    except Exception:
        f = 0.0
    band = radio.config.get("current_band", "EU")
    ch = "" if band == "VFO" else str(radio.current_ch).zfill(2)
    rst = "59" if mode in ("FM", "AM", "USB", "LSB") else ""
    return jsonify({"ok": True, "date": time.strftime("%Y-%m-%d", t), "time": time.strftime("%H:%M", t), "ch": ch,
                    "freq": ("%.6f" % f).rstrip("0").rstrip(".") if f else "", "mode": mode, "rst_s": rst, "rst_r": rst,
                    "my_call": log_my_call(), "modes": ae_logbook.MODES if ae_logbook else []})

@app.route('/api/log/list')
def api_log_list():
    b = logbook()
    if b is None:
        return jsonify({"ok": False, "note": "ae_logbook.py is missing."})
    try:
        limit = max(1, min(500, int(request.args.get("limit", 100))))
        offset = max(0, int(request.args.get("offset", 0)))
    except ValueError:
        limit, offset = 100, 0
    total, rows = b.find(request.args.get("q", ""), limit, offset)
    return jsonify({"ok": True, "total": total, "all": len(b.rows), "rows": rows, "error": b.error})

@app.route('/api/log/add', methods=['POST'])
def api_log_add():
    b = logbook()
    if b is None:
        return jsonify({"ok": False, "note": "ae_logbook.py is missing."})
    d = request.get_json(silent=True) or {}
    try:
        dup = b.dupes(d.get("call"), d.get("mode") or None) if d.get("call") else []
        r = b.add(d)
    except ae_logbook.LogError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    except OSError as ex:
        return jsonify({"ok": False, "note": "Cannot write the logbook: %s" % ex})
    note = "Saved: %s." % r["call"]
    if dup:
        note += " Note: %s was already logged in the last 24 h." % r["call"]
    return jsonify({"ok": True, "note": note, "row": r})

@app.route('/api/log/update/<int:rid>', methods=['POST'])
def api_log_update(rid):
    b = logbook()
    if b is None:
        return jsonify({"ok": False, "note": "ae_logbook.py is missing."})
    try:
        r = b.update(rid, request.get_json(silent=True) or {})
    except ae_logbook.LogError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    except OSError as ex:
        return jsonify({"ok": False, "note": "Cannot write the logbook: %s" % ex})
    return jsonify({"ok": True, "note": "Changed: %s." % r["call"], "row": r})

@app.route('/api/log/delete/<int:rid>', methods=['POST'])
def api_log_delete(rid):
    b = logbook()
    if b is None:
        return jsonify({"ok": False, "note": "ae_logbook.py is missing."})
    try:
        b.delete(rid)
    except ae_logbook.LogError as ex:
        return jsonify({"ok": False, "note": str(ex)})
    except OSError as ex:
        return jsonify({"ok": False, "note": "Cannot write the logbook: %s" % ex})
    return jsonify({"ok": True, "note": "Deleted."})

@app.route('/api/log/export.<fmt>')
def api_log_export(fmt):
    b = logbook()
    if b is None or fmt not in ("csv", "adi"):
        return jsonify({"ok": False, "note": "Unknown format."}), 404
    day = time.strftime("%Y%m%d", time.gmtime())
    if fmt == "csv":
        body, mime = b.export_csv(), "text/csv; charset=utf-8"
    else:
        body, mime = b.export_adif(log_my_call(), APP_VERSION_LABEL), "text/plain; charset=us-ascii"
    resp = Response(body, mimetype=mime)
    resp.headers["Content-Disposition"] = 'attachment; filename="ae5900_log_%s.%s"' % (day, fmt)
    return resp


def webui_state_set(v):
    """Nur das WebUI auf VFO bzw. Kanalmodus stellen; es werden KEINE Tasten ans Geraet gesendet."""
    v = (v or '').lower()
    _prev = radio.config.get("current_band", "EU")
    if v == 'vfo' and _prev != "VFO":
        radio.config["last_cb_band"] = _prev
        radio.config["current_band"] = "VFO"
        _fs = f"{radio.vfo_freq / 1_000_000:.3f}"
        radio.current_ch = next((int(c) for c, f in BASE_EU.items() if f == _fs), 0)
    elif v in ('ch', 'channel') and _prev == "VFO":
        _b = radio.config.get("last_cb_band", "EU")
        radio.config["current_band"] = _b if (_b in bandMatrices and _b != "VFO") else "EU"
        if radio.current_ch < 1:
            radio.current_ch = int(BANDKEY_FIXED_CH)
    else:
        return
    radio.save_config()
    print(f"[WEBUI-STATE] WebUI auf '{v}' gesetzt (ohne Tastenbefehle).")

@app.route('/api/config/override', methods=['POST'])
def api_config_override():
    try:
        data = request.get_json()
        if not data: 
            return jsonify({"status": "error", "message": "No data"}), 400
        mapping = {"toggle_mute": "mute_enabled", "toggle_asq": "asq_enabled", "toggle_lock": "lock_enabled"}
        with radio.lock:
            for json_key, config_key in mapping.items():
                if data.get(json_key) is True: 
                    radio.config[config_key] = not radio.config.get(config_key, False)
            
            # --- NEU: ERZWUNGENE MODULATIONS-EICHUNG IM RAM ---
            force_mode = data.get("force_mode", "KEEP")
            if force_mode in MODES:
                radio.mode_idx = MODES.index(force_mode)
                print(f"[OVERRIDE ENGINE] Modulation manuell auf '{force_mode}' (Index: {radio.mode_idx}) synchronisiert.")

            if data.get("force_vfo") in ("vfo", "ch"):
                webui_state_set(data.get("force_vfo"))

            radio.save_config()
            current_ch_str = str(radio.current_ch).zfill(2)
            rem = int(radio.config["ptt_timeout"] - (time.time() - radio.ptt_start_time)) if radio.is_tx else radio.config["ptt_timeout"]
            
            now = time.time()
            sq_remains = max(0, int(radio.squelch_timeout_until - now))
            asq_remains = max(0, int(radio.asq_timeout_until - now))
            mute_remains = max(0, int(radio.mute_timeout_until - now))
            
            # --- HARDWARE BLUETOOTH-PEGEL REINREICHEN ---
            test_rssi = radio.owrx_rssi_live if not radio.is_tx else 0
            
            return jsonify({
                "CH": current_ch_str, 
                "MODE": MODES[radio.mode_idx], 
                "PTT": "ON" if radio.is_tx else "OFF", 
                "VOX_TX": bool(radio.svox_active and radio.is_tx), 
                "VOX_ENABLED": radio.config.get("vox_enabled", False), 
                "ASQ_ENABLED": radio.config.get("asq_enabled", False), 
                "MUTE_ENABLED": radio.config.get("mute_enabled", False), 
                "REMAINING": max(0, rem), 
                "BUSY": radio.is_rx,
                "RSSI_PEGEL": radio.owrx_rssi_live if not radio.is_tx else 0,
                "SW_SCAN": radio.sw_scan_active, 
                "VOL": radio.config.get("vol", 50), 
                "SKIP_PA": radio.config.get("skip_pa", False), 
                "SKIP_CW": radio.config.get("skip_cw", False), 
                "CLAR_STEP": effective_clar_step(), 
                "CLAR_OFFSET": radio.config["clar_offsets"].get(current_ch_str, 0), 
                "LOCK_ENABLED": radio.config.get("lock_enabled", False), 
                "MW_SCAN": getattr(radio, 'mw_active', False), 
        "SW_STEP": getattr(radio, 'sw_step_active', False), 
        "MW_STEP": getattr(radio, 'mw_step_active', False), 
        **webaudio_status_fields(), 
                "KEY_BUF": radio.key_buffer, 
                "PTT_HOTKEY": radio.config.get("ptt_hotkey", "F6"), 
                "CURRENT_BEEP": radio.config.get("current_beep", "None"),
                "ROGER_BEEP_ENABLED": radio.config.get("roger_beep_enabled", True),
                "SQ_TIMEOUT": sq_remains,
                "ASQ_TIMEOUT": asq_remains,
                "MUTE_TIMEOUT": mute_remains,
                "SQ_LEVEL": radio.config.get("current_sq_level", 0),
                "AS_LEVEL": radio.config.get("current_asq_level", 1),
                "MAX_SQ": radio.config.get("max_sq_steps", 80),
                "MAX_ASQ": radio.config.get("max_asq_steps", 9),
                "ACTIVE_P_BLOCK": radio.config.get("active_p_block", "standard"),
                **menu_status_fields(),
                "AUDIO_RECORDING": getattr(radio, 'is_recording_live', False),
                "CQ_REC_PENDING": getattr(radio, 'cq_rec_pending', False),
        "WEBAUDIO_ENABLED": radio.config.get("webaudio_enabled", False),
                "CURRENT_BAND": radio.config.get("current_band", "EU"),
                "VFO_FREQ": radio.vfo_freq, "VFO_STEP": int(radio.config.get("vfo_step", 1000)),
                "FULL_SYNC_ACTIVE": radio.config.get("full_sync_active", False)
            })
    except Exception as e: 
        return jsonify({"status": "error", "message": str(e)}), 500

class TRSwitch:
    """T/R-Umschalter: ESP32-C3 am USB. Relais AUS = SDR-Zweig geerdet ('TX', sichere Stellung), Relais EIN = SDR
    verbunden ('RX'). Protokoll (Textzeilen): PING -> PONG AE5900-TR <v> <st>, HB -> HB <st>, RX/TX -> OK RX/TX.
    Faellt der Heartbeat (1 s) 3 s lang aus, geht der ESP von allein in die sichere Stellung."""
    def __init__(self, radio):
        self.radio = radio
        self.ser = None
        self.wlock = threading.Lock()
        self.cv = threading.Condition()
        self.connected = False
        self.port = ""
        self.fw = ""
        self.relay = "?"            # 'rx' | 'tx' | '?'  (zuletzt vom ESP gemeldet)
        self.ack_t = 0.0
        self.err = "starting"
        self.wd_events = 0
        self.rx_after = 0.0         # ab dann darf der ESP wieder auf RX
        self.in_tx = False
        self.last_hb = 0.0
        threading.Thread(target=self._run, daemon=True).start()

    def enabled(self):
        return bool(self.radio.config.get("tr_enable", False))

    def _candidates(self):
        import glob
        p = (self.radio.config.get("tr_port") or "").strip()
        if p:
            return [p]
        return sorted(glob.glob("/dev/serial/by-id/*Espressif*"))

    def _send(self, text):
        with self.wlock:
            self.ser.write((text + "\n").encode())

    def _close(self, why):
        try:
            if self.ser:
                self.ser.close()
        except Exception:
            pass
        self.ser = None
        if self.connected:
            print(f"[T/R] ESP getrennt: {why}")
        self.connected = False
        self.relay = "?"
        self.err = why

    def _open(self):
        cands = self._candidates()
        if not cands:
            self.err = "no ESP32 found (USB)"
            return False
        for port in cands:
            try:
                # DTR/RTS vor dem Oeffnen aus: sonst kann der ESP32-C3 beim Oeffnen des Ports zuruecksetzen
                ser = serial.Serial()
                ser.port = port
                ser.baudrate = 115200
                ser.timeout = 0.1
                ser.write_timeout = 1.0
                ser.dtr = False
                ser.rts = False
                ser.open()
            except Exception as e:
                self.err = f"cannot open {port}: {e}"
                continue
            try:
                ser.reset_input_buffer()
                ser.write(b"PING\n")
                t0 = time.time()
                buf = b""
                while time.time() - t0 < 2.0:
                    buf += ser.read(64)
                    for ln in buf.split(b"\n"):
                        w = ln.strip().decode(errors="ignore").split()
                        if len(w) >= 3 and w[0] == "PONG" and w[1] == "AE5900-TR":
                            self.ser = ser
                            self.port = port
                            self.fw = w[2]
                            self.relay = (w[3].lower() if len(w) > 3 else "?")
                            self.connected = True
                            self.err = ""
                            self.last_hb = time.time()
                            print(f"[T/R] ESP gefunden: {port} (Firmware {self.fw}, Relais {self.relay})")
                            return True
                self.err = f"{port}: no answer (wrong firmware?)"
            except Exception as e:
                self.err = f"{port}: {e}"
            try:
                ser.close()
            except Exception:
                pass
        return False

    def _handle(self, line):
        w = line.strip().split()
        if not w:
            return
        with self.cv:
            if w[0] == "OK" and len(w) > 1 and w[1] in ("RX", "TX"):
                self.relay = w[1].lower()
                self.ack_t = time.time()
            elif w[0] in ("HB", "ST") and len(w) > 1:
                self.relay = w[1].lower()
                self.last_hb = time.time()
            elif w[0] == "EV" and len(w) > 1 and w[1] == "WD":
                self.wd_events += 1
                self.relay = "tx"
                print("[T/R] ESP-Watchdog ausgeloest (kein Heartbeat), SDR geerdet")
            self.cv.notify_all()

    def _run(self):
        hb_next = 0.0
        buf = b""
        while True:
            try:
                if not self.connected:
                    if not self._open():
                        time.sleep(2.0)
                    continue
                data = self.ser.read(128)
                if data:
                    buf += data
                    while b"\n" in buf:
                        ln, buf = buf.split(b"\n", 1)
                        self._handle(ln.decode(errors="ignore"))
                now = time.time()
                if now >= hb_next:
                    self._send("HB")
                    hb_next = now + 1.0
                if not self.radio.is_tx and self.enabled():
                    # zurueck auf RX nach dem Nachlauf; stellt auch nach Watchdog/Wiederverbinden wieder her
                    if now >= self.rx_after and self.relay != "rx":
                        self._send("RX")
                if self.last_hb and now - self.last_hb > 4.0:
                    self._close("no heartbeat answer")
                    buf = b""
            except Exception as e:
                self._close(f"connection lost ({e})")
                buf = b""
                time.sleep(1.0)

    def _wait_ack(self, want, t0, timeout):
        end = time.time() + timeout
        with self.cv:
            while time.time() < end:
                if self.relay == want and self.ack_t >= t0:
                    return True
                self.cv.wait(0.05)
        return False

    def tx_begin(self):
        """Blockiert bis der ESP die Erdung bestaetigt hat plus Vorlauf. (True, '') oder (False, Grund)."""
        self.rx_after = float("inf")
        if not self.connected:
            return False, "ESP32 not connected (" + (self.err or "?") + ")"
        t0 = time.time()
        try:
            self._send("TX")
        except Exception as e:
            self._close(f"connection lost ({e})")
            return False, "ESP32 not connected"
        if not self._wait_ack("tx", t0, 0.6):
            self.rx_after = 0.0
            return False, "ESP32 did not confirm"
        self.in_tx = True
        time.sleep(max(0, int(self.radio.config.get("tr_lead_ms", 50))) / 1000.0)
        return True, ""

    def tx_end(self):
        self.in_tx = False
        self.rx_after = time.time() + max(0, int(self.radio.config.get("tr_hold_ms", 50))) / 1000.0

    def test(self):
        """Relais einmal klacken lassen (nur wenn nicht gesendet wird). Liefert Liste von Schritten mit Zeiten."""
        if self.radio.is_tx:
            return {"ok": False, "message": "transmitting"}
        if not self.connected:
            return {"ok": False, "message": "ESP32 not connected"}
        steps = []
        ok = True
        keep_rx = self.enabled()
        self.rx_after = float("inf")
        try:
            for st in ("rx", "tx", "rx" if keep_rx else "tx"):
                t0 = time.time()
                self._send(st.upper())
                good = self._wait_ack(st, t0, 0.8)
                steps.append({"state": st, "ok": good, "ms": int((time.time() - t0) * 1000)})
                ok = ok and good
                time.sleep(0.35)
        finally:
            self.rx_after = 0.0
        return {"ok": ok, "steps": steps}

    def info(self):
        c = self.radio.config
        return {"enabled": self.enabled(), "connected": self.connected, "port": self.port, "fw": self.fw,
                "relay": self.relay, "error": self.err if not self.connected else "", "wd": self.wd_events,
                "lead_ms": int(c.get("tr_lead_ms", 50)), "hold_ms": int(c.get("tr_hold_ms", 50)),
                "port_cfg": c.get("tr_port", ""), "tx": bool(self.radio.is_tx)}


TR = TRSwitch(radio)


@app.route('/api/tr')
def api_tr_info():
    return jsonify(TR.info())


@app.route('/api/tr/set')
def api_tr_set():
    a = request.args
    new = {}
    try:
        if 'lead' in a:
            new["tr_lead_ms"] = max(0, min(1000, int(float(a.get('lead')))))
        if 'hold' in a:
            new["tr_hold_ms"] = max(0, min(5000, int(float(a.get('hold')))))
    except ValueError:
        return jsonify({"status": "error", "message": "invalid number"}), 400
    if 'port' in a:
        port = a.get('port', '').strip()
        if port and (not port.startswith('/dev/') or len(port) > 120 or any(c in port for c in " ;|&$`\\?#")):
            return jsonify({"status": "error", "message": "Port must look like /dev/ttyACM0 (or empty for automatic)"}), 400
        new["tr_port"] = port
    if 'enabled' in a:
        want = a.get('enabled') in ('1', 'true')
        if want and not TR.enabled():
            if radio.is_tx:
                return jsonify({"status": "error", "message": "Not while transmitting"}), 409
            if not TR.connected:
                return jsonify({"status": "error", "message": "ESP32 not found: " + (TR.err or "check the USB cable")}), 409
        if not want and TR.enabled() and radio.is_tx:
            return jsonify({"status": "error", "message": "Not while transmitting"}), 409
        new["tr_enable"] = want
    if new:
        old_port = radio.config.get("tr_port", "")
        with radio.lock:
            radio.config.update(new)
            radio.save_config()
        if "tr_port" in new and new["tr_port"] != old_port:
            TR._close("port changed")
        if new.get("tr_enable") is False:
            TR.rx_after = 0.0
    return jsonify({"status": "success"})


@app.route('/api/tr/test')
def api_tr_test():
    return jsonify(TR.test())


def ptt_heartbeat_watchdog(radio):
    global LAST_BROWSER_HEARTBEAT
    print("PTT Heartbeat-Waechter aktiv (Timeout einstellbar 5-45 s, Vorgabe 30 s).")
    while True:
        try:
            if not radio.is_tx and radio.tx_owner:
                if radio.lock.acquire(blocking=False):
                    try:
                        if not radio.is_tx:
                            radio.tx_owner = None
                    finally:
                        radio.lock.release()
            if radio.is_tx and getattr(radio, 'digi_tx', False):
                pass        # Digimode-Programm haelt PTT (Frames bis 110 s): nur der PTT-Timeout (ptt_timeout) begrenzt
            elif radio.is_tx:
                owner = radio.tx_owner
                if owner:
                    # Es sendet ein bekannter Browser: nur DESSEN Lebenszeichen zaehlt. Ein anderer Browser, der
                    # weiter pollt (z. B. der vergessene Rechner zu Hause), haelt den Sender nicht mehr fest.
                    heartbeat = CLIENT_SEEN.get(owner, 0.0)
                else:
                    heartbeat = LAST_BROWSER_HEARTBEAT if LAST_BROWSER_HEARTBEAT is not None else time.time()
                silent_duration = time.time() - heartbeat
                
                if silent_duration >= conn_timeout():
                    print("PTT VERBINDUNGSABBRUCH! Trenne TX." + (f" (Besitzer {owner[:8]} still seit {silent_duration:.0f} s)" if owner else ""))
                    with radio.lock:
                        radio.is_tx = False
                        radio.save_config()
                        if radio.ser: 
                            radio.ptt_wire(False)
                    if 'play_roger_beep' in locals() or 'play_roger_beep' in globals():
                        play_roger_beep()
            time.sleep(0.5)
        except Exception as e:
            print(f"Fehler im Heartbeat-Waechter: {e}")
            time.sleep(2.0)


threading.Thread(target=ptt_heartbeat_watchdog, args=(radio,), daemon=True).start()

# =========================================================================
# DIE BLUETOOTH-STEUERUNGS ROUTE (GANZ LINKS AM RAND STARTEN!)
# =========================================================================
@app.route('/api/bluetooth/connect')
def api_bluetooth_connect():
    raw_mac = request.args.get('mac', '').strip().upper().replace(':', '')
    if len(raw_mac) == 12:
        target_mac = ":".join(raw_mac[i:i+2] for i in range(0, 12, 2))
    else:
        target_mac = request.args.get('mac', '').strip().upper()

    if not target_mac or target_mac == "00:00:00:00:00:00" or len(target_mac) != 17:
        return jsonify({"status": "error", "message": "Please enter a valid MAC address!"}), 400
        
    try:
        with radio.lock:
            radio.config["bt_mac_address"] = target_mac
            radio.save_config()
        
        print(f"[BLUETOOTH CONTROL] Address {target_mac} successfully saved to config.json.")
        
        subprocess.run(["sudo", "rfcomm", "release", "rfcomm0"], check=False)
        time.sleep(0.5)
        subprocess.Popen(["sudo", "rfcomm", "bind", "rfcomm0", target_mac, "1"])
        
        return jsonify({"status": "success", "message": f"Address saved, bridge to {target_mac} initiated!"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500
# =========================================================================

esp_state = {"raw": None, "t": 0.0}

def bluetooth_rssi_receiver_worker():
    import serial
    bt_port = '/dev/rfcomm0'
    print(f"[BLUETOOTH-RSSI] Klinke mich auf {bt_port} ein...")
    while True:
        try:
            with serial.Serial(bt_port, 9600, timeout=1) as bt_ser:
                print("[BLUETOOTH-RSSI] Kabellose Verbindung zum ESP32 steht!")
                while True:
                    line = bt_ser.readline().decode('utf-8', errors='ignore').strip()
                    if line.isdigit():
                        raw_adc = int(line)          # Der ESP32 sendet 0-100 (siehe Albrecht_SMeter_BT.ino)
                        esp_state["raw"] = raw_adc
                        esp_state["t"] = time.time()
                        try:
                            lo = float(radio.config.get("esp_floor", 60))
                            hi = float(radio.config.get("esp_full", 98))
                        except (TypeError, ValueError):
                            lo, hi = 60.0, 98.0
                        if hi < lo + 3.0:
                            hi = lo + 3.0
                        percent = max(0.0, min(1.0, (raw_adc - lo) / (hi - lo)))
                        # Nur uebernehmen, wenn der ESP32 als S-Meter-Quelle gewaehlt ist (sonst SDR bzw. aus).
                        if radio.config.get("smeter_source", "esp32") == "esp32":
                            radio.owrx_rssi_live = int(percent * 100)
        except Exception:
            time.sleep(2.0)

threading.Thread(target=bluetooth_rssi_receiver_worker, daemon=True).start()

# =========================================================================
# S-METER-QUELLE "SDR-DONGLE" (fuer CB-Funker ohne Hardware-Mod am Geraet)
# Ein RTL-SDR deckt das ganze CB-Band auf einmal ab (1,024 MS/s um 27,18 MHz). Aus jedem Datenblock wird die
# Leistung im Fenster des aktuell eingestellten Kanals berechnet - beim Kanalwechsel wird NICHT neu abgestimmt.
# Die Anzeige ist relativ und unkalibriert (zweite Antenne!) - Eichung ueber sdr_floor_db / sdr_full_db.
# Waehrend des Sendens wird nicht gelesen (Uebersteuerung durch die eigene Sendeleistung).
# =========================================================================
smeter_info = {"state": "off", "db": None}
wf_info = {"state": "-"}      # Status der Wasserfall-Quelle, wenn sie NICHT zugleich die S-Meter-Quelle ist

def wf_source():
    """Quelle des HF-Wasserfalls: 'owrx' oder 'sdr'. Unabhaengig von der S-Meter-Quelle (z. B. ESP32-S-Meter + OpenWebRX-Wasserfall).
    Ohne eigene Einstellung (aeltere Installationen) gilt die S-Meter-Quelle, sonst OpenWebRX."""
    c = radio.config
    v = c.get("wf_source")
    if v in ("owrx", "sdr"):
        return v
    sm = c.get("smeter_source", "esp32")
    return sm if sm in ("owrx", "sdr") else "owrx"

def wf_wanted():
    return bool(radio.config.get("wf_enabled")) and bool(wf_clients)

def _addr(key):
    return str(radio.config.get(key, "127.0.0.1:8073")).strip() or "127.0.0.1:8073"

def owrx_shared():
    """True, wenn die OpenWebRX-Verbindung des S-Meters auch den Wasserfall mitbedient (gleiche Adresse bei beiden)."""
    return (radio.config.get("smeter_source", "esp32") == "owrx" and wf_source() == "owrx" and wf_wanted()
            and _addr("owrx_addr") == _addr("wf_owrx_addr"))

def wf_state():
    c = radio.config
    if wf_source() == "owrx" and owrx_shared():
        return smeter_info["state"]
    if wf_source() == "sdr" and c.get("smeter_source", "esp32") == "sdr":
        return smeter_info["state"]
    return wf_info["state"]

def current_channel_freq_hz():
    """Frequenz des aktuell eingestellten Kanals (gleiche Zuordnung wie beim Hamlib-Sync)."""
    try:
        c_band = radio.config.get("current_band", "EU")
        if c_band == "VFO":
            return float(radio.vfo_freq)
        c_mode = MODES[radio.mode_idx].upper()
        if c_band == "PL" and c_mode in ("USB", "LSB"):
            matrix = BASE_EU
        else:
            matrix = bandMatrices.get(c_band, BASE_EU)
        return float(matrix.get(str(radio.current_ch).zfill(2), "27.185")) * 1e6
    except Exception:
        return 27185000.0

def sdr_band_power_db(iq, center_hz, freq_hz, sample_rate, nfft=8192, half_bw_hz=4000.0):
    """Leistung (dBFS) im Fenster freq_hz +- half_bw_hz aus einem Block komplexer Samples (Mittel ueber mehrere FFTs)."""
    n_blocks = len(iq) // nfft
    if n_blocks < 1:
        return None
    win = np.hanning(nfft)
    wpow = float(np.sum(win ** 2))
    x = np.asarray(iq[:n_blocks * nfft]).reshape(n_blocks, nfft) * win
    spec = np.abs(np.fft.fft(x, axis=1)) ** 2
    k0 = int(round((freq_hz - center_hz) / sample_rate * nfft))
    span = max(1, int(half_bw_hz / sample_rate * nfft))
    idx = (k0 + np.arange(-span, span + 1)) % nfft
    p = float(np.mean(np.sum(spec[:, idx], axis=1))) / (nfft * wpow)
    return 10.0 * np.log10(max(p, 1e-12))

# =========================================================================
# HF-WASSERFALL (optional, nur mit S-Meter-Quelle "sdr"): dieselben IQ-Daten wie das S-Meter, Spektrum um den Kanal.
# Es wird nur gerechnet und gesendet, solange mindestens ein Browser zuschaut (wf_clients).
# =========================================================================
WF_SPANS = (40, 60, 100, 200, 300, 400)    # kHz (400 kHz = etwa 40 CB-Kanaele)
WF_COLS = 480                    # maximale Spaltenzahl pro Zeile
WF_ROW_S = 0.1                   # etwa 10 Zeilen pro Sekunde
wf_clients = set()
_wf = {"key": None, "sum": None, "n": 0, "t": 0.0}

def wf_channel_list(f_hz, span_hz):
    """Kanaele des aktuellen Bandes, die im Fenster liegen: [[kanal, kHz], ...]"""
    out = []
    try:
        c_band = radio.config.get("current_band", "EU")
        if c_band == "VFO":                           # VFO: alle 11-m-Kanaele zur Orientierung (EU 1-40 + DE 41-80, dazu UK als U01-U40)
            items = list(BASE_DE.items()) + [("U" + k, v) for k, v in BASE_UK.items()]
        else:
            items = list(bandMatrices.get(c_band, BASE_EU).items())
        for ch, fr in items:
            fh = float(fr) * 1e6
            if abs(fh - f_hz) <= span_hz / 2.0:
                out.append([ch, round(fh / 1000.0, 3)])
    except Exception:
        pass
    return out

def wf_feed(iq, center_hz, f_hz, sample_rate, nfft, tx):
    """Nimmt einen IQ-Block entgegen, mittelt die Leistung ueber ~0.1 s und sendet dann eine Zeile an die Browser."""
    span_hz = float(radio.config.get("wf_span_khz", 60)) * 1000.0
    key = (round(center_hz), round(f_hz), span_hz, bool(tx))
    if _wf["key"] != key:
        _wf.update({"key": key, "sum": None, "n": 0, "t": time.time()})
    n_blocks = len(iq) // nfft
    if n_blocks < 1:
        return
    win = np.hanning(nfft)
    x = np.asarray(iq[:n_blocks * nfft]).reshape(n_blocks, nfft) * win
    pw = np.mean(np.abs(np.fft.fft(x, axis=1)) ** 2, axis=0) / (nfft * float(np.sum(win ** 2)))
    _wf["sum"] = pw if _wf["sum"] is None else _wf["sum"] + pw
    _wf["n"] += 1
    if time.time() - _wf["t"] < WF_ROW_S:
        return
    avg = _wf["sum"] / max(1, _wf["n"])
    _wf.update({"sum": None, "n": 0, "t": time.time()})
    k0 = int(round((f_hz - span_hz / 2.0 - center_hz) / sample_rate * nfft))
    k1 = int(round((f_hz + span_hz / 2.0 - center_hz) / sample_rate * nfft))
    if k1 - k0 < 8 or abs(k0) > nfft // 2 * 0.95 or abs(k1) > nfft // 2 * 0.95:
        return                                   # Fenster liegt ausserhalb des Empfangsbereichs
    p = avg[np.arange(k0, k1) % nfft]
    wf_send_row(10.0 * np.log10(np.maximum(p, 1e-12)), f_hz, span_hz, tx)

def wf_send_row(db_bins, f_hz, span_hz, tx):
    """Eine Zeile (dB je Frequenzbin, niedrigste Frequenz zuerst) auf WF_COLS Spalten verdichten und an die Browser senden."""
    db_bins = np.asarray(db_bins, dtype=np.float64)
    cols = min(WF_COLS, len(db_bins))
    edges = np.linspace(0, len(db_bins), cols + 1).astype(int)
    db = np.maximum.reduceat(db_bins, edges[:-1])      # Maximum je Spalte: schmale Traeger bleiben sichtbar
    row = (np.clip(db, -127.0, 0.0) + 127.0).astype(np.uint8)
    socketio.emit('wf', {
        "r": base64.b64encode(row.tobytes()).decode("ascii"),
        "f": round(f_hz / 1000.0, 3), "span": span_hz / 1000.0, "tx": bool(tx),
        "ch": str(radio.current_ch).zfill(2), "chans": wf_channel_list(f_hz, span_hz),
    }, to='wf')

# --- Wasserfall-Zeilen aus OpenWebRX: Binaernachricht Typ 0x01 = FFT-Zeile ueber die ganze Bandbreite (samp_rate) um center_freq.
#     Kompression "adpcm": IMA-ADPCM (je Byte zwei Nibbles, niederwertiges zuerst, Start predictor=0/step=0/index=0, pro Zeile neu),
#     die ersten 10 Werte sind Fuellwerte, danach dB*100 als int16. Kompression "none": float32 dB. (Nach htdocs/openwebrx.js und
#     htdocs/lib/AudioEngine.js von OpenWebRX+.) Je Zeile unabhaengig dekodierbar - nicht benoetigte Zeilen werden uebersprungen.
_IMA_IDX = (-1, -1, -1, -1, 2, 4, 6, 8) * 2
_IMA_STEP = (7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118,
             130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060,
             1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484,
             7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767)
OWRX_FFT_PAD = 10

def owrx_adpcm_decode(data, max_out=None):
    out = []
    ap = out.append
    idx_tab, step_tab = _IMA_IDX, _IMA_STEP
    idx = pred = step = 0
    for b in data:
        for nib in (b & 0x0F, b >> 4):
            idx += idx_tab[nib]
            idx = 0 if idx < 0 else (88 if idx > 88 else idx)
            diff = step >> 3
            if nib & 1: diff += step >> 2
            if nib & 2: diff += step >> 1
            if nib & 4: diff += step
            if nib & 8: diff = -diff
            pred += diff
            pred = -32768 if pred < -32768 else (32767 if pred > 32767 else pred)
            step = step_tab[idx]
            ap(pred)
        if max_out is not None and len(out) >= max_out:
            break
    return out

_wf_owrx = {"t": 0.0}

def wf_feed_owrx(payload, center_hz, samp_rate, compression, f_hz, tx):
    """payload = Bytes der OpenWebRX-FFT-Nachricht ohne das Typ-Byte."""
    if time.time() - _wf_owrx["t"] < WF_ROW_S:
        return
    span_hz = float(radio.config.get("wf_span_khz", 60)) * 1000.0
    if not samp_rate or not center_hz:
        return
    if compression == "adpcm":
        # Zeile ist lang (z.B. 4096 Werte); wir brauchen nur bis zum Ende des Fensters. Dafuer erst die Laenge schaetzen.
        n_est = (len(payload) * 2) - OWRX_FFT_PAD
        k1_est = int(((f_hz + span_hz / 2.0 - (center_hz - samp_rate / 2.0)) / samp_rate) * n_est) + 2
        vals = owrx_adpcm_decode(payload, OWRX_FFT_PAD + max(8, min(n_est, k1_est)) + 4)
        n = n_est
        arr = np.asarray(vals[OWRX_FFT_PAD:], dtype=np.float64) / 100.0
    elif compression == "none":
        arr = np.frombuffer(payload[:len(payload) // 4 * 4], dtype="<f4").astype(np.float64)
        n = len(arr)
    else:
        return
    if n < 16:
        return
    lo_hz = center_hz - samp_rate / 2.0
    k0 = int(round((f_hz - span_hz / 2.0 - lo_hz) / samp_rate * n))
    k1 = int(round((f_hz + span_hz / 2.0 - lo_hz) / samp_rate * n))
    if k1 - k0 < 8 or k0 < 0 or k1 > n or k1 > len(arr):
        return                                   # Fenster liegt (teilweise) ausserhalb des OpenWebRX-Bereichs
    _wf_owrx["t"] = time.time()
    wf_send_row(arr[k0:k1], f_hz, span_hz, tx)


@socketio.on('wf_join')
def handle_wf_join():
    from flask_socketio import join_room
    join_room('wf')
    wf_clients.add(request.sid)

@socketio.on('wf_leave')
def handle_wf_leave():
    from flask_socketio import leave_room
    leave_room('wf')
    wf_clients.discard(request.sid)

@socketio.on('disconnect')
def handle_disconnect_wf(*args):
    wf_clients.discard(request.sid)

@app.route('/api/ui/set')
def api_ui_set():
    """Anzeige-Einstellungen (Display-Modus, Wasserfall-Kontrast/-Tempo, HF-Kontrast) dauerhaft in der config.json,
    damit sie auf allen Geraeten des Nutzers gelten. Nicht uebergebene Werte bleiben unveraendert."""
    a = request.args
    new = {}
    try:
        if 'viz' in a:
            if a.get('viz') not in ('bars', 'waterfall', 'both', 'rf'):
                return jsonify({"status": "error", "message": "invalid display mode"}), 400
            new["ui_viz_mode"] = a.get('viz')
        if 'wf_contrast' in a:
            new["ui_wf_contrast"] = max(0.05, min(2.0, float(a.get('wf_contrast'))))
        if 'wf_speed' in a:
            new["ui_wf_speed"] = max(0.01, min(1.0, float(a.get('wf_speed'))))
        if 'rf_range' in a:
            new["ui_rf_range"] = max(20, min(80, int(float(a.get('rf_range')))))
    except ValueError:
        return jsonify({"status": "error", "message": "invalid number"}), 400
    if new:
        with radio.lock:
            radio.config.update(new)
            radio.save_config()
    return jsonify({"status": "success"})

@app.route('/api/wf')
def api_wf_info():
    c = radio.config
    return jsonify({"enabled": bool(c.get("wf_enabled")), "span": c.get("wf_span_khz", 60), "spans": list(WF_SPANS),
                    "tx": bool(c.get("wf_tx")), "source": c.get("smeter_source", "esp32"), "wf_source": wf_source(),
                    "wf_addr": _addr("wf_owrx_addr"), "state": wf_state(), "viewers": len(wf_clients)})

@app.route('/api/wf/set')
def api_wf_set():
    a = request.args
    new = {}
    if 'enabled' in a:
        new["wf_enabled"] = a.get('enabled') in ('1', 'true')
    if 'source' in a:
        if a.get('source') not in ('owrx', 'sdr'):
            return jsonify({"status": "error", "message": "invalid source"}), 400
        new["wf_source"] = a.get('source')
    if 'addr' in a:
        addr = a.get('addr', '').strip() or "127.0.0.1:8073"
        host, _, port = addr.partition(":")
        if not host or (port and not port.isdigit()) or len(addr) > 80 or any(c in addr for c in " /\\?#"):
            return jsonify({"status": "error", "message": "Address must look like host:port"}), 400
        new["wf_owrx_addr"] = addr
    if 'tx' in a:
        new["wf_tx"] = a.get('tx') in ('1', 'true')
    if 'span' in a:
        try:
            sp = int(float(a.get('span')))
        except ValueError:
            return jsonify({"status": "error", "message": "invalid span"}), 400
        if sp not in WF_SPANS:
            return jsonify({"status": "error", "message": "unsupported span"}), 400
        new["wf_span_khz"] = sp
    with radio.lock:
        radio.config.update(new)
        radio.save_config()
    return jsonify({"status": "success"})

def sdr_smeter_worker():
    """Liest rohe IQ-Daten ueber das Kommandozeilenwerkzeug 'rtl_sdr' (Paket rtl-sdr). Bewusst KEIN pyrtlsdr:
    das braucht je nach Version eine neuere librtlsdr als die Distribution mitbringt (rtlsdr_set_dithering)."""
    import shutil, tempfile
    SR = 1024000
    NFFT = 8192
    NBLK = 4
    NBYTES = 2 * NFFT * NBLK
    proc = None
    errf = None
    center = None
    run_gain = None
    smoothed = None
    skip = 0

    def stop_proc():
        nonlocal proc, errf
        if proc is not None:
            try: proc.kill()
            except Exception: pass
            try: proc.wait(timeout=2)
            except Exception: pass
            proc = None
        if errf is not None:
            try: errf.close()
            except Exception: pass
            errf = None

    while True:
        try:
            sm = (radio.config.get("smeter_source", "esp32") == "sdr")
            info = smeter_info if sm else wf_info
            if not (sm or (wf_source() == "sdr" and wf_wanted())):
                stop_proc()
                wf_info["state"] = "-"
                if smeter_info.get("src") == "sdr":
                    smeter_info.update({"state": "off", "db": None, "src": None})
                smoothed = None
                time.sleep(1.0)
                continue
            if sm:
                smeter_info["src"] = "sdr"
            # NEU: Mit eingeschaltetem Wasserfall + "auch beim Senden" laeuft der Dongle waehrend des Sendens weiter.
            wf_on = wf_wanted() and wf_source() == "sdr"
            wf_keep_tx = wf_on and bool(radio.config.get("wf_tx"))
            tx_now = radio.is_tx or radio.is_device_sending
            if tx_now and not wf_keep_tx:
                # Waehrend des Sendens nicht lesen und den Dongle freigeben (Pipe wuerde sonst veralten).
                stop_proc()
                smoothed = None
                time.sleep(0.1)
                continue
            if shutil.which("rtl_sdr") is None:
                info.update({"state": "rtl_sdr not found (sudo apt install rtl-sdr)", "db": None})
                time.sleep(5.0)
                continue
            gain_cfg = str(radio.config.get("sdr_gain", "30")).strip().lower()
            f = current_channel_freq_hz()
            want = 27180000.0 if abs(f - 27180000.0) <= 400000.0 else f + 60000.0
            if proc is None or proc.poll() is not None or abs(want - (center or 0)) > 1.0 or gain_cfg != run_gain:
                stop_proc()
                cmd = ["rtl_sdr", "-f", str(int(want)), "-s", str(SR)]
                if gain_cfg != "auto":
                    cmd += ["-g", str(float(gain_cfg))]
                cmd += ["-"]
                errf = tempfile.TemporaryFile()
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf)
                center, run_gain, smoothed, skip = want, gain_cfg, None, 2  # erste Bloecke: Einschwingen
            buf = proc.stdout.read(NBYTES)
            if len(buf) < NBYTES:
                try:
                    proc.wait(timeout=2)
                    errf.seek(0)
                    lines = [l.strip() for l in errf.read().decode('utf-8', 'ignore').splitlines() if l.strip()]
                    reason = lines[-1] if lines else "no data"
                except Exception:
                    reason = "no data"
                info.update({"state": "rtl_sdr: " + reason[:80], "db": None})
                stop_proc()
                time.sleep(3.0)
                continue
            if skip > 0:
                skip -= 1
                continue
            tx_now = radio.is_tx or radio.is_device_sending
            if tx_now and not wf_keep_tx:
                continue  # Block stammt aus der Zeit vor dem Senden - verwerfen
            raw = np.frombuffer(buf, dtype=np.uint8).astype(np.float32)
            raw = (raw - 127.5) / 127.5
            iq = raw[0::2] + 1j * raw[1::2]
            if wf_on:
                wf_feed(iq, center, f, SR, NFFT, tx_now)
            if tx_now or not sm:
                continue  # S-Meter wird waehrend des Sendens nicht aktualisiert
            db = sdr_band_power_db(iq, center, f, SR, NFFT)
            if db is not None:
                smoothed = db if smoothed is None else smoothed + (db - smoothed) * max(0.05, min(1.0, float(radio.config.get("sdr_smooth", 0.5))))
                lo = float(radio.config.get("sdr_floor_db", -60.0))
                hi = float(radio.config.get("sdr_full_db", -20.0))
                pct = (smoothed - lo) / max(3.0, hi - lo)
                radio.owrx_rssi_live = int(max(0.0, min(1.0, pct)) * 100)
                smeter_info.update({"state": "ok", "db": round(float(smoothed), 1)})
        except Exception as e:
            info.update({"state": "error: " + str(e)[:60], "db": None})
            stop_proc()
            time.sleep(3.0)

threading.Thread(target=sdr_smeter_worker, daemon=True).start()

# =========================================================================
# S-METER-QUELLE "OPENWEBRX" (lokale OpenWebRX-Installation, nur vom selben Nutzer verwendet)
# Das Backend haengt sich als EIN Client per WebSocket an OpenWebRX (ws://host:port/ws/), stellt dort den Demodulator
# auf die Frequenz des AE-5900-Kanals und liest die "smeter"-Nachrichten (lineare Leistung -> dB).
# Protokoll nach dem OpenWebRX+-Quellcode (owrx/connection.py, htdocs/openwebrx.js). Eigener Mini-WebSocket-Client
# aus der Standardbibliothek, damit keine zusaetzliche Python-Abhaengigkeit noetig ist.
# =========================================================================
class MiniWebSocket:
    def __init__(self, host, port, path="/", timeout=5.0):
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET %s HTTP/1.1\r\nHost: %s:%s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n") % (path, host, port, key)
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk or len(buf) > 65536:
                raise ConnectionError("websocket handshake failed")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError("websocket refused: " + head.split(b"\r\n")[0].decode("latin-1")[:60])
        self._buf = bytearray(rest)
        self._frag = bytearray()
        self._frag_op = None

    def _parse(self):
        b = self._buf
        if len(b) < 2:
            return None
        fin, op, masked, ln, idx = b[0] & 0x80, b[0] & 0x0F, b[1] & 0x80, b[1] & 0x7F, 2
        if ln == 126:
            if len(b) < 4: return None
            ln, idx = int.from_bytes(b[2:4], "big"), 4
        elif ln == 127:
            if len(b) < 10: return None
            ln, idx = int.from_bytes(b[2:10], "big"), 10
        if masked:
            idx += 4
        if len(b) < idx + ln:
            return None
        payload = bytes(b[idx:idx + ln])
        if masked:
            m = b[idx - 4:idx]
            payload = bytes(c ^ m[i % 4] for i, c in enumerate(payload))
        del b[:idx + ln]
        return fin, op, payload

    def recv(self):
        """Naechste Text-/Binaernachricht als (opcode, payload); None bei Zeitueberschreitung (Verbindung bleibt)."""
        while True:
            fr = self._parse()
            if fr is None:
                try:
                    chunk = self.sock.recv(65536)
                except socket.timeout:
                    return None
                if not chunk:
                    raise ConnectionError("websocket closed")
                self._buf += chunk
                continue
            fin, op, payload = fr
            if op == 0x9:
                self._send(0xA, payload)
            elif op == 0x8:
                raise ConnectionError("websocket closed by server")
            elif op in (0x1, 0x2, 0x0):
                if op != 0x0:
                    self._frag, self._frag_op = bytearray(payload), op
                else:
                    self._frag += payload
                if fin:
                    return self._frag_op, bytes(self._frag)

    def _send(self, op, payload):
        mask = os.urandom(4)
        n = len(payload)
        hdr = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big"))
        self.sock.sendall(hdr + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(payload)))

    def send_text(self, text):
        self._send(0x1, text.encode("utf-8"))

    def close(self):
        try: self.sock.close()
        except Exception: pass

OWRX_MODS = {"FM": ("nfm", -4000, 4000), "PA": ("nfm", -4000, 4000), "AM": ("am", -4000, 4000),
             "CW": ("cw", -400, 400), "USB": ("usb", 300, 2700), "LSB": ("lsb", -2700, -300)}

def owrx_worker(role):
    """role 'sm': Verbindung fuers S-Meter (bedient den Wasserfall mit, wenn die Adresse gleich ist);
    role 'wf': eigene Verbindung nur fuer den Wasserfall (andere Adresse oder S-Meter nicht auf OpenWebRX)."""
    ws = None
    cur_addr = None
    center = None
    srate = None
    sent = None          # zuletzt gesendete (offset, mode)
    started = False
    smoothed = None
    fft_comp = "adpcm"   # NEU: Kompression der OpenWebRX-FFT-Zeilen (kommt in der Konfiguration; Standard ist adpcm)
    while True:
        try:
            sm = (role == "sm")
            info = smeter_info if sm else wf_info
            if sm:
                want = (radio.config.get("smeter_source", "esp32") == "owrx")
                addr = _addr("owrx_addr")
                do_wf = want and owrx_shared()
            else:
                want = (wf_source() == "owrx" and wf_wanted() and not owrx_shared())
                addr = _addr("wf_owrx_addr")
                do_wf = want
            if ws is not None and addr != cur_addr:      # Adresse geaendert -> neu verbinden
                ws.close(); ws = None
            if not want:
                if ws is not None:
                    ws.close(); ws = None
                center = srate = sent = None
                started = False
                smoothed = None
                if sm:
                    if smeter_info.get("src") == "owrx":
                        smeter_info.update({"state": "off", "db": None, "src": None})
                else:
                    wf_info["state"] = "-"
                time.sleep(1.0)
                continue
            if sm:
                smeter_info["src"] = "owrx"
            if ws is None:
                cur_addr = addr
                host, _, port = addr.partition(":")
                ws = MiniWebSocket(host or "127.0.0.1", port or 8073, "/ws/", timeout=1.0)
                ws.send_text("SERVER DE CLIENT client=ae5900 type=receiver")
                ws.send_text(json.dumps({"type": "connectionproperties",
                                         "params": {"output_rate": 12000, "hd_output_rate": 44100}}))
                center = srate = sent = None
                started = False
                smoothed = None
                info.update({"state": "connected, waiting for config", "db": None})
            msg = ws.recv()
            if msg is not None and msg[0] == 0x1:
                text = msg[1].decode("utf-8", "ignore")
                if text.startswith("{"):
                    j = json.loads(text)
                    t = j.get("type")
                    if t == "config" and isinstance(j.get("value"), dict):
                        v = j["value"]
                        if "center_freq" in v and center != v["center_freq"]:
                            center, sent = v["center_freq"], None
                        if "samp_rate" in v:
                            srate = v["samp_rate"]
                        if "fft_compression" in v:
                            fft_comp = str(v["fft_compression"])
                    elif t == "smeter":
                        if sm and not (radio.is_tx or radio.is_device_sending) and sent is not None:
                            db = 10.0 * np.log10(max(float(j.get("value", 0.0)), 1e-12))
                            smoothed = db if smoothed is None else smoothed + (db - smoothed) * max(0.05, min(1.0, float(radio.config.get("owrx_smooth", 0.3))))
                            lo = float(radio.config.get("owrx_floor_db", -85.0))
                            hi = float(radio.config.get("owrx_full_db", -30.0))
                            pct = (smoothed - lo) / max(3.0, hi - lo)
                            radio.owrx_rssi_live = int(max(0.0, min(1.0, pct)) * 100)
                            smeter_info.update({"state": "ok", "db": round(float(smoothed), 1)})
            elif msg is not None and msg[0] == 0x2 and msg[1][:1] == b"\x01":
                # NEU: FFT-Zeile fuer den HF-Wasserfall (nur wenn eingeschaltet und jemand zuschaut)
                if do_wf and wf_wanted() and center and srate:
                    try:
                        wf_feed_owrx(msg[1][1:], center, srate, fft_comp, current_channel_freq_hz(), radio.is_tx or radio.is_device_sending)
                    except Exception as e:
                        info.update({"state": "ok (waterfall: " + str(e)[:40] + ")"})
            # Demodulator auf die aktuelle Kanalfrequenz stellen (nur bei Aenderung senden)
            if center is not None:
                f = current_channel_freq_hz()
                half = (srate or 0) / 2.0
                off = int(round(f - center))
                if srate and abs(off) > half - 5000:
                    sent = None
                    smoothed = None
                    info.update({"state": "frequency outside OpenWebRX range", "db": None})
                else:
                    mod, lo_cut, hi_cut = OWRX_MODS.get(MODES[radio.mode_idx].upper(), OWRX_MODS["FM"])
                    want = (off, mod)
                    if want != sent:
                        ws.send_text(json.dumps({"type": "dspcontrol", "params": {
                            "low_cut": lo_cut, "high_cut": hi_cut, "offset_freq": off, "mod": mod,
                            "squelch_level": -150}}))
                        if not started:
                            ws.send_text(json.dumps({"type": "dspcontrol", "action": "start"}))
                            started = True
                        sent = want
                        smoothed = None
        except Exception as e:
            info.update({"state": "OpenWebRX: " + str(e)[:70], "db": None})
            if sm:
                smeter_info["src"] = "owrx"
            if ws is not None:
                ws.close(); ws = None
            center = srate = sent = None
            started = False
            time.sleep(3.0)

def owrx_smeter_worker():
    owrx_worker("sm")

def owrx_wf_worker():
    owrx_worker("wf")

threading.Thread(target=owrx_smeter_worker, daemon=True).start()
threading.Thread(target=owrx_wf_worker, daemon=True).start()

# =========================================================================
# HINTERGRUNDBILD (serverweit, gilt auf allen Geraeten des Nutzers)
#   static/bgr_default.jpg  = mitgeliefertes Standardbild (im Repository, wird nie ueberschrieben)
#   static/bgr.jpg          = persoenliches Bild des Nutzers (steht in der .gitignore -> keine Konflikte bei 'git pull')
# Angezeigt wird bgr.jpg, falls vorhanden, sonst bgr_default.jpg. Der Browser verkleinert das Bild vor dem Upload
# (max. ~1600 px) und sendet ein JPEG als rohen Request-Body. Der Server nimmt nur echte JPEG-Dateien an, begrenzt die
# Groesse und schreibt atomar (das bisherige Bild bleibt bei Abbruch erhalten).
# =========================================================================
BG_DIR = os.path.join(SCRIPT_DIR, "static")
BG_FILE = os.path.join(BG_DIR, "bgr.jpg")
BG_DEFAULT = os.path.join(BG_DIR, "bgr_default.jpg")
BG_MAX_BYTES = 4 * 1024 * 1024

def background_url():
    """Adresse des aktuellen Hintergrundbilds samt Aenderungszeit (?v=), damit ein neues Bild sofort erscheint; '' = keins."""
    for path, web in ((BG_FILE, "/static/bgr.jpg"), (BG_DEFAULT, "/static/bgr_default.jpg")):
        try:
            if os.path.exists(path):
                return "%s?v=%d" % (web, int(os.path.getmtime(path)))
        except Exception:
            pass
    return ""

# --- Roger-Beep-Upload: eigene WAV-Dateien liegen als beeps/user_<name>.wav neben den mitgelieferten ---
BEEP_DIR = os.path.join(SCRIPT_DIR, "beeps")
BEEP_MAX_BYTES = 1024 * 1024
BEEP_MAX_SECONDS = 5.0

def list_beeps():
    try:
        return sorted(f for f in os.listdir(BEEP_DIR) if f.lower().endswith('.wav'))
    except OSError:
        return []

def _beep_name(raw):
    """Nur harmlose Zeichen, immer mit Praefix user_ und Endung .wav."""
    base = os.path.splitext(os.path.basename(str(raw or "")))[0]
    base = re.sub(r'[^A-Za-z0-9_-]+', '_', base).strip('_')[:40] or "beep"
    return "user_" + base + ".wav"

@app.route('/api/beeps')
def api_beeps_list():
    return jsonify({"beeps": list_beeps(), "current": radio.config.get("current_beep", "None")})

@app.route('/api/beeps/upload', methods=['POST'])
def api_beeps_upload():
    import wave, io
    n = request.content_length
    if n is not None and n > BEEP_MAX_BYTES:
        return jsonify({"status": "error", "message": "File too large (max 1 MB)"}), 413
    data = request.get_data(cache=False)
    if len(data) > BEEP_MAX_BYTES:
        return jsonify({"status": "error", "message": "File too large (max 1 MB)"}), 413
    try:
        with wave.open(io.BytesIO(data), 'rb') as w:
            frames, rate, ch, width = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
        if rate <= 0 or ch not in (1, 2) or width not in (1, 2) or frames / float(rate) > BEEP_MAX_SECONDS:
            raise ValueError("limit")
    except Exception:
        return jsonify({"status": "error", "message": "Not a usable WAV (PCM 8/16 bit, mono/stereo, max 5 s)"}), 400
    name = _beep_name(request.args.get('name'))
    try:
        os.makedirs(BEEP_DIR, exist_ok=True)
        tmp = os.path.join(BEEP_DIR, name + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, os.path.join(BEEP_DIR, name))
    except Exception as e:
        return jsonify({"status": "error", "message": "Could not save: " + str(e)[:80]}), 500
    radio.beeps_list = list_beeps()
    return jsonify({"status": "success", "name": name, "beeps": radio.beeps_list})

@app.route('/api/beeps/delete', methods=['POST'])
def api_beeps_delete():
    name = request.args.get('name', '')
    if not name.startswith("user_") or name not in list_beeps():
        return jsonify({"status": "error", "message": "Only your own uploaded beeps can be deleted"}), 400
    try:
        os.remove(os.path.join(BEEP_DIR, name))
    except OSError as e:
        return jsonify({"status": "error", "message": str(e)[:80]}), 500
    with radio.lock:
        if radio.config.get("current_beep") == name:
            radio.config["current_beep"] = "None"
            radio.save_config()
    radio.beeps_list = list_beeps()
    return jsonify({"status": "success", "beeps": radio.beeps_list})

@app.route('/api/beeps/file')
def api_beeps_file():
    name = request.args.get('name', '')
    if name not in list_beeps():
        return jsonify({"status": "error"}), 404
    return send_from_directory(BEEP_DIR, name, mimetype="audio/wav")

@app.route('/api/background', methods=['POST'])
def api_background_upload():
    n = request.content_length
    if n is not None and n > BG_MAX_BYTES:
        return jsonify({"status": "error", "message": "Image too large (max 4 MB)"}), 413
    data = request.get_data(cache=False)
    if len(data) > BG_MAX_BYTES:
        return jsonify({"status": "error", "message": "Image too large (max 4 MB)"}), 413
    if len(data) < 1000 or data[:3] != b'\xff\xd8\xff':
        return jsonify({"status": "error", "message": "Not a JPEG image"}), 400
    try:
        os.makedirs(BG_DIR, exist_ok=True)
        # Aeltere Installationen: das mitgelieferte Bild lag als bgr.jpg vor - vor dem ersten Ueberschreiben sichern
        if os.path.exists(BG_FILE) and not os.path.exists(BG_DEFAULT):
            shutil.copy2(BG_FILE, BG_DEFAULT)
        tmp = BG_FILE + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, BG_FILE)
    except Exception as e:
        return jsonify({"status": "error", "message": "Could not save: " + str(e)[:80]}), 500
    return jsonify({"status": "success", "url": background_url()})

@app.route('/api/background/reset', methods=['POST'])
def api_background_reset():
    try:
        # Nur zuruecksetzen, wenn ein Standardbild existiert - sonst bliebe der Nutzer ganz ohne Hintergrund.
        if os.path.exists(BG_DEFAULT) and os.path.exists(BG_FILE):
            os.remove(BG_FILE)
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)[:80]}), 500
    return jsonify({"status": "success", "url": background_url()})

SMETER_CAL_KEYS = {"esp32": ("esp_floor", "esp_full", 60, 98, "esp_smooth", 1.0),
                   "sdr": ("sdr_floor_db", "sdr_full_db", -60.0, -20.0, "sdr_smooth", 0.5),
                   "owrx": ("owrx_floor_db", "owrx_full_db", -85.0, -30.0, "owrx_smooth", 0.3)}

@app.route('/api/smeter')
def api_smeter_info():
    src = request.args.get('src') or radio.config.get("smeter_source", "esp32")
    lo_k, hi_k, lo_d, hi_d, sm_k, sm_d = SMETER_CAL_KEYS.get(src, SMETER_CAL_KEYS["sdr"])
    active = (src == radio.config.get("smeter_source", "esp32"))
    esp_raw = esp_state["raw"] if time.time() - esp_state["t"] < 3 else None
    return jsonify({
        "esp_raw": esp_raw,
        "source": radio.config.get("smeter_source", "esp32"),
        "state": smeter_info["state"] if active and smeter_info.get("src") == src else "-",
        "db": smeter_info["db"] if active and smeter_info.get("src") == src else None,
        "gain": str(radio.config.get("sdr_gain", "30")),
        "addr": radio.config.get("owrx_addr", "127.0.0.1:8073"),
        "floor": radio.config.get(lo_k, lo_d),
        "full": radio.config.get(hi_k, hi_d),
        "smooth": radio.config.get(sm_k, sm_d),
    })

@app.route('/api/smeter/set')
def api_smeter_set():
    """Setzt die S-Meter-Quelle und/oder Parameter. Nicht uebergebene Werte bleiben unveraendert;
    floor/full gelten fuer die (ggf. neu gewaehlte) aktive Quelle."""
    src = request.args.get('src', radio.config.get("smeter_source", "esp32"))
    if src not in ("esp32", "sdr", "owrx", "off"):
        return jsonify({"status": "error", "message": "invalid source"}), 400
    try:
        new = {}
        if 'gain' in request.args:
            gain = request.args.get('gain', '').strip().lower() or '30'
            new["sdr_gain"] = 'auto' if gain == 'auto' else str(max(0.0, min(50.0, float(gain))))
        if 'addr' in request.args:
            addr = request.args.get('addr', '').strip() or "127.0.0.1:8073"
            host, _, port = addr.partition(":")
            if not host or (port and not port.isdigit()) or len(addr) > 80 or any(c in addr for c in " /\\?#"):
                return jsonify({"status": "error", "message": "Address must look like host:port"}), 400
            new["owrx_addr"] = addr
        if src in SMETER_CAL_KEYS and 'smooth' in request.args:
            new[SMETER_CAL_KEYS[src][4]] = max(0.05, min(1.0, float(request.args.get('smooth'))))
        if src in SMETER_CAL_KEYS and ('floor' in request.args or 'full' in request.args):
            lo_k, hi_k, lo_d, hi_d = SMETER_CAL_KEYS[src][:4]
            floor = float(request.args.get('floor', radio.config.get(lo_k, lo_d)))
            full = float(request.args.get('full', radio.config.get(hi_k, hi_d)))
            unit = "steps" if src == "esp32" else "dB"
            if src == "esp32" and not (0 <= floor <= 100 and 0 <= full <= 100):
                return jsonify({"status": "error", "message": "Values must be between 0 and 100"}), 400
            if full < floor + 3.0:
                return jsonify({"status": "error", "message": "Full must be at least 3 %s above Floor" % unit}), 400
            new[lo_k], new[hi_k] = floor, full
    except ValueError:
        return jsonify({"status": "error", "message": "invalid number"}), 400
    with radio.lock:
        if src != radio.config.get("smeter_source", "esp32"):
            radio.owrx_rssi_live = 0
        radio.config["smeter_source"] = src
        radio.config.update(new)
        radio.save_config()
    return jsonify({"status": "success"})

# =========================================================================
# KAMERA (optional, ohne OpenCV: ffmpeg + Video4Linux2, siehe ae_cam.py)
# =========================================================================
try:
    import ae_cam
    cam_stream = ae_cam.CamStream(lambda: radio.config)
except Exception as _e:
    ae_cam = None
    cam_stream = None
    print(f"[CAM] Kamera-Modul nicht verfuegbar: {_e}")

@app.route('/api/cam')
def api_cam_info():
    if ae_cam is None:
        return jsonify({"available": False, "reason": "ae_cam.py missing"})
    c = radio.config
    return jsonify({
        "available": True,
        "ffmpeg": ae_cam.ffmpeg_path() is not None,
        "enabled": bool(c.get("cam_enabled")),
        "read": bool(c.get("cam_read")),
        "devices": ae_cam.list_cameras(),
        "dev": c.get("cam_dev", ""),
        "res": c.get("cam_res", ae_cam.DEFAULT_RES),
        "resolutions": list(ae_cam.RESOLUTIONS),
        "hflip": bool(c.get("cam_hflip")),
        "vflip": bool(c.get("cam_vflip")),
        "state": cam_stream.info()["state"],
        "viewers": cam_stream.info()["viewers"],
    })

@app.route('/api/cam/set')
def api_cam_set():
    if ae_cam is None:
        return jsonify({"status": "error", "message": "Camera module missing"}), 400
    a = request.args
    new = {}
    if 'enabled' in a:
        new["cam_enabled"] = a.get('enabled') in ('1', 'true')
    if 'dev' in a:
        dev = a.get('dev', '')
        if dev and not ae_cam.valid_device(dev):    # nur Geraete aus der Liste - nie ein frei eingegebener Pfad
            return jsonify({"status": "error", "message": "Unknown camera device"}), 400
        new["cam_dev"] = dev
    if 'res' in a:
        if a.get('res') not in ae_cam.RESOLUTIONS:
            return jsonify({"status": "error", "message": "Unsupported resolution"}), 400
        new["cam_res"] = a.get('res')
    if 'read' in a:
        new["cam_read"] = a.get('read') in ('1', 'true')
    for k, key in (('hflip', 'cam_hflip'), ('vflip', 'cam_vflip')):
        if k in a:
            new[key] = a.get(k) in ('1', 'true')
    with radio.lock:
        radio.config.update(new)
        radio.save_config()
    return jsonify({"status": "success"})

@app.route('/cam/stream')
def cam_stream_route():
    from flask import Response
    if ae_cam is None or not radio.config.get("cam_enabled"):
        return jsonify({"status": "error", "message": "Camera is switched off (Setup & Sync)"}), 404
    if not cam_stream.acquire():            # Platz pruefen (max. Zuschauer), danach gleich wieder freigeben - frames() holt sich seinen eigenen
        return jsonify({"status": "error", "message": "Too many viewers"}), 503
    cam_stream.release()
    resp = Response(cam_stream.frames(), mimetype='multipart/x-mixed-replace; boundary=frame')
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['X-Accel-Buffering'] = 'no'
    return resp

CAM_PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AE5900 CAM</title><style>html,body{margin:0;background:#111;color:#0f0;font-family:sans-serif;text-align:center}
img{max-width:100%;height:auto;border:1px solid #333}#m{padding:8px;font-size:.9em;color:#888}</style></head><body>
<div id="m">AE5900 CAM</div><img id="v" alt="">
<div id="mk" style="max-width:520px;margin:10px auto;padding:0 8px">
<div style="display:grid;grid-template-columns:repeat(5,1fr);gap:6px">
<button id="mnBack" disabled>BACK</button><button id="mnUp" disabled>UP &#9650;</button><button id="mnDown" disabled>DOWN &#9660;</button><button id="mnEnter" disabled>ENTER</button><button id="mnMenu" style="border-color:#fa0;color:#fa0">MENU</button>
</div><div id="ms" style="font-size:.8em;font-family:monospace;color:#888;margin-top:6px">Radio menu closed. MENU is held for 2 s.</div></div>
<script>
const v=document.getElementById('v'), m=document.getElementById('m');
// --- Geraete-Menue (wie im Setup & Sync unter dem Kamerabild) ---
let cid='';try{cid=sessionStorage.getItem('ae_cid')||'';}catch(e){}
if(!/^[A-Za-z0-9_-]{8,64}$/.test(cid)){cid='';try{const a=new Uint8Array(12);crypto.getRandomValues(a);a.forEach(b=>{cid+=('0'+b.toString(16)).slice(-2);});}catch(e){}
 if(cid.length<8)cid=(Math.random().toString(36).slice(2)+Date.now().toString(36)+'00000000').slice(0,24);try{sessionStorage.setItem('ae_cid',cid);}catch(e){}}
let mEnds=0, mOpening=0, mBusy=false, mDepth=0;
const MK=['mnBack','mnUp','mnDown','mnEnter'];
function mRender(){const left=Math.max(0,(mEnds-Date.now())/1000),open=left>0,op=Date.now()<mOpening;
 MK.forEach(i=>{document.getElementById(i).disabled=!open||mBusy;});
 document.getElementById('mnMenu').disabled=mBusy; document.getElementById('mnMenu').textContent=op?'MENU ...':'MENU';
 const st=document.getElementById('ms');st.style.color=open?'#fa0':'#888';
 st.textContent=op?'Opening the menu (holding the key for 2 s) ...':open?'Radio menu open, level '+(mDepth+1)+': BACK '+(mDepth+1)+'x closes it (or '+Math.ceil(left)+' s without a key press). Main keys are locked.':'Radio menu closed. MENU is held for 2 s.';}
function mApply(d){if(d.MENU_OPEN!==undefined){mEnds=d.MENU_OPEN?Date.now()+(d.MENU_LEFT||0)*1000:0;mDepth=d.MENU_OPEN?(d.MENU_DEPTH||0):0;if(d.MENU_OPEN)mOpening=0;}
 if(d.MENU_NOTE){m.textContent=d.MENU_NOTE;setTimeout(()=>{m.textContent='AE5900 CAM';},5000);} mRender();}
function mSend(c){if(mBusy)return;mBusy=true;mRender();
 fetch('/api/cmd/'+c,{headers:{'X-Client-Id':cid}}).then(r=>r.json()).then(mApply).catch(()=>{}).finally(()=>{mBusy=false;mRender();});}
document.getElementById('mnBack').onclick=()=>mSend('MENU_BACK');
document.getElementById('mnUp').onclick=()=>mSend('MENU_UP');
document.getElementById('mnDown').onclick=()=>mSend('MENU_DOWN');
document.getElementById('mnEnter').onclick=()=>mSend('MENU_ENTER');
document.getElementById('mnMenu').onclick=()=>{mOpening=Date.now()+2300;mSend('MENU_OPEN');};
function mPoll(){fetch('/api/menu',{headers:{'X-Client-Id':cid}}).then(r=>r.json()).then(d=>{if(!mBusy)mApply(d);}).catch(()=>{});}
setInterval(()=>{if(mEnds&&Date.now()>=mEnds)mEnds=0;mRender();},250);
setInterval(mPoll,1500);mPoll();
function go(){ v.src='/cam/stream?t='+Date.now(); }
v.onload=()=>{ m.textContent='AE5900 CAM'; };
v.onerror=()=>{ m.textContent='No picture - is the camera switched on in Setup & Sync? Retrying ...'; setTimeout(go,4000); };
go();
</script></body></html>"""

@app.route('/api/menu')
def api_menu():
    # Nur Anzeige (Kamera-Seite): zaehlt NICHT als Lebenszeichen fuer den PTT-Waechter
    return jsonify(menu_status_fields())


@app.route('/cam')
def cam_page():
    return CAM_PAGE

def audio_broadcast_task():
    while True:
        try:
            with app.app_context():
                audio_response = get_audio()
                audio_data = audio_response.get_json()
                socketio.emit('audio', {'type': 'audio', 'data': audio_data})
            socketio.sleep(0.0417)  # ~24 Zeilen/Sek. (wie OpenWebRX) - das ist der echte "Speed"-Regler fuer den Wasserfall-Scroll
        except: 
            socketio.sleep(0.5)

socketio.start_background_task(audio_broadcast_task)


@socketio.on('connect')
def handle_connect():
    if _cross_site() or not (auth.configured and _request_authed()):
        return False                      # nicht angemeldet (oder fremde Webseite): Verbindung abgelehnt
    print("WebSocket Client verbunden")
    try: 
        emit('status', get_current_status_dict())
    except: 
        pass



# =========================================================================
# SOFTWARE-VOX: Das Mikrofon-Audio vom Browser kommt ohnehin hier an. Ueberschreitet der Pegel die Schwelle, wird PTT
# ueber dieselbe zentrale Funktion gesetzt wie bei der PTT-Taste (also auch mit T/R-Umschalter). Das Audio dieses
# Pakets wird zurueckgehalten, bis PTT steht - so geht kein Wortanfang verloren. Nach dem Sprachende laeuft der
# eingestellte Nachlauf, dann Rogerbeep und PTT aus.
# =========================================================================
svox = {"level_db": -99.0, "last_pkt": 0.0, "last_voice": 0.0, "cool_until": 0.0}

def svox_thr_db():
    sens = max(0, min(100, int(radio.config.get("svox_sens", 50))))
    return -15.0 - 0.6 * sens          # 0 = -15 dBFS (unempfindlich) ... 100 = -75 dBFS (sehr empfindlich)

def _svox_levels(samples):
    a = np.asarray(samples, dtype=np.float32) / 32768.0
    n = (len(a) // 480) * 480          # 480 Samples = 10 ms bei 48 kHz
    if n == 0:
        return []
    rms = np.sqrt(np.mean(a[:n].reshape(-1, 480) ** 2, axis=1))
    return [20.0 * float(np.log10(max(float(r), 1e-5))) for r in rms]

def _svox_queued_s():
    return min(2.0, mic_tx_queue.qsize() * 8192 / 48000.0 + len(_mic_tx_leftover) / 2 / 48000.0)

def _svox_do_key():
    global svox_gate_closed
    ok = False
    try:
        radio.is_tx = True
        radio.force_rx = False
        radio.ptt_start_time = time.time()
        with radio.lock:
            radio.ptt_wire(True)
        ok = bool(radio.is_tx)
    except Exception as e:
        print(f"[VOX] Fehler beim Tasten: {e}")
    if ok:
        radio.svox_active = True
        svox["last_voice"] = time.time()
        print("[VOX] ---> TX (Sprache erkannt)")
    else:
        radio.svox_active = False
        radio.is_tx = False
        svox["cool_until"] = time.time() + 2.0
        while not mic_tx_queue.empty():
            try: mic_tx_queue.get_nowait()
            except queue.Empty: break
        _mic_tx_leftover.clear()
    svox_gate_closed = False
    try:
        socketio.emit('status', get_current_status_dict())
    except Exception:
        pass

def _svox_do_release():
    radio.svox_active = False
    if not radio.is_tx:
        return
    print("[VOX] <--- TX Ende (Nachlauf abgelaufen)")
    try:
        rade_tail()
        chosen_beep = radio.config.get("current_beep", "None")
        if chosen_beep != "None" and roger_beep_allowed():
            beep_path = os.path.join(SCRIPT_DIR, "beeps", chosen_beep)
            if os.path.exists(beep_path):
                env = os.environ.copy()
                env['PULSE_SINK'] = audio_sink_name()
                subprocess.run(["paplay", beep_path], env=env, check=False)
        time.sleep(0.050)
        with radio.lock:
            radio.is_tx = False
            radio.ptt_wire(False)
            radio.ptt_start_time = time.time()
        radio.last_ptt_release_time = time.time()
    except Exception as e:
        print(f"[VOX] Fehler beim Loslassen: {e}")
        radio.is_tx = False
    try:
        socketio.emit('status', get_current_status_dict())
    except Exception:
        pass

def svox_feed(samples):
    """Wird mit jedem Mikrofon-Paket aufgerufen, BEVOR es in die Ausgabe-Warteschlange kommt."""
    global svox_gate_closed
    now = time.time()
    svox["last_pkt"] = now
    lv = _svox_levels(samples)
    if not lv:
        return
    svox["level_db"] = max(lv)
    thr = svox_thr_db()
    if radio.svox_active:
        if max(lv) >= thr:
            svox["last_voice"] = now
        return
    if not radio.config.get("vox_enabled", False):
        return
    # zwei aufeinanderfolgende 10-ms-Bloecke ueber der Schwelle = Sprache (ein einzelner Knacks loest nicht aus)
    if not any(lv[i] >= thr and lv[i + 1] >= thr for i in range(len(lv) - 1)):
        return
    if radio.is_tx or svox_gate_closed or now < svox["cool_until"]:
        return
    if radio.config.get("svox_block_rx", True) and radio.is_rx:
        return
    svox_gate_closed = True
    threading.Thread(target=_svox_do_key, daemon=True).start()

def svox_watch():
    while True:
        try:
            time.sleep(0.05)
            if not radio.svox_active:
                continue
            if not radio.is_tx:                       # PTT wurde anderweitig geloest (Taste, Kill-Switch, Timeout)
                radio.svox_active = False
                continue
            now = time.time()
            hang = max(200, int(radio.config.get("svox_hang_ms", 800))) / 1000.0
            gone = (now - svox["last_pkt"]) > 1.5 or not radio.config.get("vox_enabled", False)
            if gone or (now - svox["last_voice"]) > hang + _svox_queued_s():
                _svox_do_release()
        except Exception as e:
            print(f"[VOX] Waechter-Fehler: {e}")
            time.sleep(1.0)

threading.Thread(target=svox_watch, daemon=True).start()

@app.route('/api/svox')
def api_svox_info():
    c = radio.config
    return jsonify({"enabled": bool(c.get("vox_enabled", False)), "active": bool(radio.svox_active),
                    "level_db": round(svox["level_db"], 1) if time.time() - svox["last_pkt"] < 1.5 else None,
                    "thr_db": round(svox_thr_db(), 1), "mic_running": (time.time() - svox["last_pkt"]) < 1.5,
                    "sens": int(c.get("svox_sens", 50)), "hang_ms": int(c.get("svox_hang_ms", 800)),
                    "block_rx": bool(c.get("svox_block_rx", True))})

@app.route('/api/svox/set')
def api_svox_set():
    a = request.args
    new = {}
    try:
        if 'sens' in a:
            new["svox_sens"] = max(0, min(100, int(float(a.get('sens')))))
        if 'hang' in a:
            new["svox_hang_ms"] = max(200, min(5000, int(float(a.get('hang')))))
    except ValueError:
        return jsonify({"status": "error", "message": "invalid number"}), 400
    if 'block' in a:
        new["svox_block_rx"] = a.get('block') in ('1', 'true')
    if new:
        with radio.lock:
            radio.config.update(new)
            radio.save_config()
    return jsonify({"status": "success"})


@socketio.on('mic_start')
def handle_mic_start():
    # NEU: kein Mumble-Bot mehr - direkter PyAudio-Ausgabe-Stream statt dem Protokoll-Umweg.
    # ADPCM-Zustand muss hier nicht mehr zurueckgesetzt werden - decode_adpcm() startet jetzt
    # pro Paket selbst frisch (siehe dort).
    while not mic_tx_queue.empty():
        try: mic_tx_queue.get_nowait()
        except queue.Empty: break
    _mic_tx_leftover.clear()
    ok = setup_mic_tx_stream()
    if not ok:
        print("[MIC] Start angefordert, aber Ausgabe-Stream nicht verfuegbar.")
    return {"ok": ok}


@socketio.on('mic_pcm')
def handle_mic_pcm(b64str):
    if mic_tx_stream is None:
        print("[MIC DEBUG] Paket verworfen: Ausgabe-Stream nicht offen.")
        return
    try:
        adpcm_bytes = base64.b64decode(b64str)
        samples = decode_adpcm(adpcm_bytes)
        svox_feed(samples)
        if freedv_running():                       # FreeDV: statt der Stimme geht das Modem-Signal zum Funkgeraet
            modem = FREEDV["engine"].tx_feed(np.asarray(samples, dtype=np.int16), 48000, 48000)
            if not len(modem):
                return
            pcm_bytes = modem.tobytes()
        else:
            pcm_bytes = struct.pack(f"{len(samples)}h", *samples)
        # Gleiches Prinzip wie im Prototyp: bei vollem Puffer aeltestes Paket verwerfen,
        # damit die Latenz nicht immer weiter anwaechst.
        if mic_tx_queue.full():
            try: mic_tx_queue.get_nowait()
            except queue.Empty: pass
        mic_tx_queue.put_nowait(pcm_bytes)
    except Exception as e:
        print(f"[MIC FEHLER] {e}")


@socketio.on('mic_stop')
def handle_mic_stop():
    global svox_gate_closed
    print("[MIC] Browser hat Mikrofon-Senden gestoppt.")
    svox["last_pkt"] = 0.0
    if radio.svox_active:
        threading.Thread(target=_svox_do_release, daemon=True).start()
    svox_gate_closed = False
    while not mic_tx_queue.empty():
        try: mic_tx_queue.get_nowait()
        except queue.Empty: break
    _mic_tx_leftover.clear()


def get_current_status_dict():
    rem = int(radio.config["ptt_timeout"] - (time.time() - radio.ptt_start_time)) if radio.is_tx else radio.config["ptt_timeout"]
    current_ch_str = str(radio.current_ch).zfill(2)
    
    # NEU: Timeouts für den WebSocket-Status berechnen
    now = time.time()
    sq_remains = max(0, int(radio.squelch_timeout_until - now))
    asq_remains = max(0, int(radio.asq_timeout_until - now))
    mute_remains = max(0, int(radio.mute_timeout_until - now))
    
    return {
        "CH": current_ch_str, 
        "MODE": MODES[radio.mode_idx], 
        "PTT": "ON" if radio.is_tx else "OFF", 
        "VOX_TX": bool(radio.svox_active and radio.is_tx),
        "VOX_ENABLED": radio.config.get("vox_enabled", False), 
        "ASQ_ENABLED": radio.config.get("asq_enabled", False), 
        "MUTE_ENABLED": radio.config.get("mute_enabled", False),
        "REMAINING": max(0, rem), 
        "BUSY": radio.is_rx,
        "RSSI_PEGEL": radio.owrx_rssi_live if not radio.is_tx else 0,
        "SW_SCAN": radio.sw_scan_active, 
        "VOL": radio.config.get("vol", 50), 
        "LOCK_ENABLED": radio.config.get("lock_enabled", False), 
        "MW_SCAN": getattr(radio, 'mw_active', False), 
        "SW_STEP": getattr(radio, 'sw_step_active', False), 
        "MW_STEP": getattr(radio, 'mw_step_active', False), 
        **webaudio_status_fields(), 
        "CLAR_STEP": effective_clar_step(), 
        "CLAR_OFFSET": radio.config["clar_offsets"].get(current_ch_str, 0),
        "PTT_HOTKEY": radio.config.get("ptt_hotkey", "F6"), 
        "CURRENT_BEEP": radio.config.get("current_beep", "None"),
        "ROGER_BEEP_ENABLED": radio.config.get("roger_beep_enabled", True),
        "SQ_TIMEOUT": sq_remains,
        "ASQ_TIMEOUT": asq_remains,
        "MUTE_TIMEOUT": mute_remains,
        "SQ_LEVEL": radio.config.get("current_sq_level", 0),
        "AS_LEVEL": radio.config.get("current_asq_level", 1),
        "MAX_SQ": radio.config.get("max_sq_steps", 80),
        "MAX_ASQ": radio.config.get("max_asq_steps", 9),
        "ACTIVE_P_BLOCK": radio.config.get("active_p_block", "standard"),
        **menu_status_fields(),
        "TR_BLOCK": (getattr(radio, "tr_block_msg", "") if time.time() < getattr(radio, "tr_block_until", 0) else ""),
        "AUDIO_RECORDING": getattr(radio, 'is_recording_live', False),
        "CQ_REC_PENDING": getattr(radio, 'cq_rec_pending', False),
        "WEBAUDIO_ENABLED": radio.config.get("webaudio_enabled", False),
        "CURRENT_BAND": radio.config.get("current_band", "EU"),
        "VFO_FREQ": radio.vfo_freq, "VFO_STEP": int(radio.config.get("vfo_step", 1000)),
        "FULL_SYNC_ACTIVE": radio.config.get("full_sync_active", False)
    }

threading.Thread(target=auto_patch_streams, daemon=True).start()



def ensure_valid_cert(domain, cert_path, key_path, renew_within_days=7):
    """
    Gleiche Logik wie in mumble_webrtc_audiobridge.py: prueft Gueltigkeit des
    Tailscale-Zertifikats, stellt bei Bedarf automatisch ein neues aus
    ('tailscale cert <domain>'), heilt den 'Access denied'-Sonderfall per
    'sudo tailscale set --operator' selbst, prueft am Ende die Leserechte.
    Gibt True zurueck, wenn ein gueltiges, lesbares Zertifikatspaar vorliegt.
    """
    from datetime import datetime

    def read_expiry(path):
        try:
            result = subprocess.run(["openssl", "x509", "-enddate", "-noout", "-in", path],
                                     capture_output=True, text=True, timeout=5)
            if result.returncode != 0:
                return None
            end_str = result.stdout.strip().replace("notAfter=", "")
            return datetime.strptime(end_str, "%b %d %H:%M:%S %Y %Z")
        except Exception:
            return None

    needs_renewal = True
    if os.path.exists(cert_path) and os.path.exists(key_path):
        end_date = read_expiry(cert_path)
        if end_date:
            days_left = (end_date - datetime.utcnow()).days
            if days_left > renew_within_days:
                print(f"[SSL] Zertifikat fuer '{domain}' gueltig bis {end_date.strftime('%d.%m.%Y')} ({days_left} Tage) - OK.")
                needs_renewal = False
            else:
                print(f"[SSL] Zertifikat laeuft in {days_left} Tag(en) ab - erneuere vorsorglich...")
        else:
            print(f"[SSL] Zertifikat fuer '{domain}' vorhanden, Ablaufdatum nicht lesbar - erneuere sicherheitshalber...")

    if needs_renewal:
        print(f"[SSL] Fordere neues Zertifikat fuer '{domain}' via Tailscale an...")
        try:
            result = subprocess.run(["tailscale", "cert", domain], capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                print("[SSL] Neues Zertifikat erfolgreich ausgestellt.")
            elif "access denied" in result.stderr.lower() or "operator" in result.stderr.lower():
                import getpass
                user = getpass.getuser()
                print(f"[SSL] Brauche einmalig root-Rechte. Versuche automatisch: sudo tailscale set --operator={user}")
                print("[SSL] Falls jetzt ein Passwort-Prompt im Terminal erscheint: bitte das sudo-Passwort eingeben.")
                try:
                    op_result = subprocess.run(["sudo", "tailscale", "set", f"--operator={user}"], timeout=60)
                    if op_result.returncode == 0:
                        print("[SSL] Operator gesetzt - Tailscale braucht ab jetzt nie wieder sudo. Versuche Zertifikat erneut...")
                        result = subprocess.run(["tailscale", "cert", domain], capture_output=True, text=True, timeout=30)
                        if result.returncode == 0:
                            print("[SSL] Neues Zertifikat erfolgreich ausgestellt.")
                        else:
                            print(f"[SSL WARNUNG] Immer noch fehlgeschlagen:\n{result.stderr.strip()}")
                    else:
                        print(f"[SSL WARNUNG] Bitte einmalig manuell ausfuehren: sudo tailscale set --operator={user}")
                except Exception as e:
                    print(f"[SSL WARNUNG] Konnte Operator nicht automatisch setzen ({e}).")
            else:
                print(f"[SSL WARNUNG] 'tailscale cert' meldete einen Fehler:\n{result.stderr.strip()}")
        except FileNotFoundError:
            print("[SSL WARNUNG] Befehl 'tailscale' nicht gefunden - ist Tailscale installiert und im PATH?")
        except subprocess.TimeoutExpired:
            print("[SSL WARNUNG] 'tailscale cert' hat zu lange gebraucht (Timeout).")
        except Exception as e:
            print(f"[SSL WARNUNG] Unerwarteter Fehler beim Erneuern: {e}")

    if not (os.path.exists(cert_path) and os.path.exists(key_path)):
        return False
    for p in (cert_path, key_path):
        if not os.access(p, os.R_OK):
            print(f"[SSL FEHLER] '{p}' ist fuer diesen Nutzer nicht lesbar. Abhilfe: sudo chown $(whoami):$(whoami) {cert_path} {key_path}")
            return False
    return True


if __name__ == '__main__':
    # Modus-Reihenfolge beim Starten basierend auf dem gespeicherten Band korrigieren
    startup_band = radio.config.get("current_band", "EU")
    if startup_band == "UK":
        MODES = ["PA", "CW", "FM", "UK", "AM", "USB", "LSB"]
        print("[STARTUP] UK-Modus-Matrix erfolgreich geladen.")

    print("AE5900 Remote V2 mit WebSocket gestartet")

    # NEU: optionale Programme pruefen - fehlt eines, laeuft das Programm trotzdem; nur die Funktion ist nicht verfuegbar.
    _opt = [("rigctld", "libhamlib-utils", "Hamlib / OpenWebRX"),
            ("ffmpeg", "ffmpeg", "Camera"),
            ("rtl_sdr", "rtl-sdr", "SDR S-meter")]
    _want = {"rigctld": True, "ffmpeg": bool(radio.config.get("cam_enabled")),
             "rtl_sdr": radio.config.get("smeter_source") == "sdr"}
    for _prog, _pkg, _what in _opt:
        if _want.get(_prog) and shutil.which(_prog) is None:
            print(f"[CHECK] '{_prog}' not found - {_what} will not work.  ->  sudo apt install {_pkg}")

    # NEU: HTTP (Port 5000) und HTTPS (Port 5443) laufen jetzt gleichzeitig, nicht mehr entweder-oder.
    # HTTP reicht fuer Steuerung + Zuhoeren (RX-Audio braucht kein HTTPS). Nur wer uebers Handy-Mikro
    # senden oder den Wake-Lock nutzen will, braucht HTTPS - dafuer steht Port 5443 bereit, wenn ein
    # Tailscale-Zertifikat verfuegbar ist (wird bei Bedarf automatisch ausgestellt/erneuert).
    https_ssl_args = {}
    https_available = False
    try:
        # NEU: '--self --json' statt Zeilen nach '.ts.net' zu durchsuchen - die alte Methode konnte
        # bei mehreren Geraeten im selben Tailnet (Pi, Handy, ...) versehentlich ein FREMDES Geraet
        # treffen statt der eigenen Maschine (genau das ist passiert: 'ae5900berry-2...' statt
        # 'ae5900ctrl...'). '--self' liefert garantiert nur die lokale Maschine.
        ts_self_json = subprocess.check_output(["tailscale", "status", "--self", "--json"], text=True)
        ts_self_info = json.loads(ts_self_json)
        ts_domain = ts_self_info.get("Self", {}).get("DNSName", "").rstrip(".")
        if ts_domain:
            cert_p, key_p = f"{ts_domain}.crt", f"{ts_domain}.key"
            if ensure_valid_cert(ts_domain, cert_p, key_p):
                # NEU: bei async_mode='threading' laeuft socketio.run() ueber Werkzeugs Dev-Server,
                # der kennt keine separaten certfile/keyfile-Kwargs, nur ein fertiges ssl_context-Objekt.
                # Mit certfile=/keyfile= direkt wurde das TLS-Handshake still ignoriert und der Port
                # sprach am Ende Klartext-HTTP - daher "Bad request version" bei echten TLS-Verbindungen.
                import ssl as _ssl
                _ssl_ctx = _ssl.SSLContext(_ssl.PROTOCOL_TLS_SERVER)
                _ssl_ctx.load_cert_chain(certfile=cert_p, keyfile=key_p)
                https_ssl_args = {'ssl_context': _ssl_ctx}
                https_available = True
    except Exception:
        pass

    # NEU: Als Dienst (systemd) hat der Prozess kein Terminal (stdin ist kein TTY). Flask-SocketIO verweigert dann den
    # Werkzeug-Server mit "RuntimeError: The Werkzeug web server is not designed to run in production" - das Programm
    # lief nur von Hand im Terminal. Fuer dieses Heimnetz-/Tailscale-Geraet ist der Werkzeug-Server gewollt, daher
    # allow_unsafe_werkzeug=True. Aeltere Flask-SocketIO-Versionen kennen den Parameter nicht -> dann ohne ihn.
    def _socketio_run(**kw):
        try:
            socketio.run(app, allow_unsafe_werkzeug=True, **kw)
        except TypeError as e:
            if "allow_unsafe_werkzeug" not in str(e):
                raise
            socketio.run(app, **kw)

    # NEU: Der Werkzeug-Server verschluesselt bei ssl_context den LAUSCH-Socket - der TLS-Handshake laeuft dann in der
    # Annahmeschleife selbst. Eine einzige haengende Verbindung (Netzwechsel, Tailscale-Neustart am Handy: der Client
    # verschwindet mitten im Verbindungsaufbau) blockiert damit ALLE weiteren HTTPS-Verbindungen, HTTP lief weiter, nur ein
    # Neustart half. Jetzt: normaler Lausch-Socket, der Handshake laeuft pro Verbindung im eigenen Thread mit Zeitlimit,
    # dazu TCP-Keepalive, damit tote Verbindungen irgendwann aufgeraeumt werden.
    def _make_tls_server(host, port, wsgi_app, ssl_ctx):
        from werkzeug.serving import ThreadedWSGIServer
        class _TlsServer(ThreadedWSGIServer):
            def finish_request(self, request, client_address):
                tls = None
                try:
                    request.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                    for opt, val in (("TCP_KEEPIDLE", 30), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
                        if hasattr(socket, opt):
                            request.setsockopt(socket.IPPROTO_TCP, getattr(socket, opt), val)
                    request.settimeout(10.0)                        # Zeitlimit nur fuer den Handshake
                    tls = ssl_ctx.wrap_socket(request, server_side=True)
                    tls.settimeout(None)
                    super().finish_request(tls, client_address)
                except (ssl.SSLError, OSError):
                    pass                                            # abgebrochener/haengender Handshake oder Verbindungsabriss: still verwerfen
                finally:
                    if tls is not None:
                        try: tls.close()
                        except Exception: pass
        srv = _TlsServer(host, port, wsgi_app)
        srv.ssl_context = ssl_ctx    # damit der Request-Handler SSL-Fehler wie bisher still behandelt (Socket bleibt unverschluesselt)
        return srv

    if https_available:
        def _run_https():
            try:
                try:
                    _tls_srv = _make_tls_server('0.0.0.0', 5443, app, https_ssl_args['ssl_context'])
                except Exception as e:
                    print(f"[HTTPS WARNUNG] Eigener TLS-Server nicht moeglich ({e}) - nutze den Standard-Server.")
                    _tls_srv = None
                if _tls_srv is not None:
                    _tls_srv.serve_forever()
                else:
                    _socketio_run(host='0.0.0.0', port=5443, debug=False, **https_ssl_args)
            except Exception as e:
                print(f"[HTTPS WARNUNG] HTTPS-Server konnte nicht starten: {e}")
        threading.Thread(target=_run_https, daemon=True).start()
        print("[HTTPS] Zusaetzlich erreichbar auf Port 5443 (fuer Mikrofon-Senden/Wake-Lock).")
    else:
        print("[HTTPS] Kein Zertifikat verfuegbar - nur HTTP auf Port 5000. Steuerung und RX-Zuhoeren funktionieren trotzdem vollstaendig.")

    _socketio_run(host='0.0.0.0', port=5000, debug=False)
