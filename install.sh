#!/bin/bash
# =========================================================================
# AE5900 REMOTE CONTROLLER - SYSTEM INSTALLER
# Raspberry Pi OS (Bookworm/Trixie), Debian, Ubuntu
#
# Aufruf:  bash install.sh [Optionen]     (siehe bash install.sh --help)
# Der Installer ist wiederholbar: er repariert/ergaenzt nur, was fehlt.
# Log: ~/ae5900-install.log
# =========================================================================

set -o pipefail

GREEN='\033[0;32m'; BLUE='\033[0;34m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'

usage() {
cat <<'EOF'
AE5900 Remote Controller - installer

Usage: bash install.sh [options]

  --with-mumble          also install the Mumble client + server (optional - WebAudio does not need it)
  --with-sdr             also set up an RTL-SDR dongle as S-meter (rtl-sdr tools, driver blacklist, quick dongle check)
  --with-cam             also install ffmpeg and tesseract-ocr for the optional USB webcam (Setup & Sync -> Camera)
  --with-datamodes       also install the digimode programs from Debian's 'hamradio-datamodes' (WSJT-X incl. jt9/ft8code for the
                         built-in FT8, JS8Call, fldigi, QSSTV, ...). Large (graphical programs, several hundred MB).
                         The built-in CW, RTTY, PSK31 and SSTV only need alsa-utils and python3-pil, which are always installed (FreeDV needs the library libcodec2, which is installed too if the distribution has it).
  --with-password        ask for the web password right now (otherwise the installer only asks if you want to,
                         and the web page asks for it at the first visit)
  --no-tailscale         skip Tailscale (HTTPS, phone microphone and wake lock need it;
                         plain HTTP on port 5000 works without)
  --no-service           do not set up the autostart service (start by hand: python3 ae_5900_v2.py)
  --keep-onboard-audio   do not change the Raspberry Pi onboard audio settings (config.txt)
  --upgrade              run 'apt full-upgrade' first (slow, off by default)
  --yes                  never ask questions (automatic when there is no terminal)
  -h, --help             show this help

Safe to run again - it only repairs/updates what is missing.
Log file: ~/ae5900-install.log
EOF
}

WITH_MUMBLE=0; WITH_SDR=0; WITH_CAM=0; WITH_DATAMODES=0; WITH_PASSWORD=0; NO_TAILSCALE=0; NO_SERVICE=0; KEEP_ONBOARD=0; DO_UPGRADE=0; ASSUME_YES=0
for arg in "$@"; do
    case "$arg" in
        --with-mumble)         WITH_MUMBLE=1 ;;
        --with-sdr)            WITH_SDR=1 ;;
        --with-cam)            WITH_CAM=1 ;;
        --with-datamodes)      WITH_DATAMODES=1 ;;
        --with-password)       WITH_PASSWORD=1 ;;
        --no-tailscale)        NO_TAILSCALE=1 ;;
        --no-service)          NO_SERVICE=1 ;;
        --keep-onboard-audio)  KEEP_ONBOARD=1 ;;
        --upgrade)             DO_UPGRADE=1 ;;
        --yes|-y)              ASSUME_YES=1 ;;
        -h|--help)             usage; exit 0 ;;
        *) echo "Unknown option: $arg"; echo "Try: bash install.sh --help"; exit 2 ;;
    esac
done

USER_NAME="${USER:-$(id -un)}"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG="$HOME/ae5900-install.log"
CONFIG_TXT="${AE_CONFIG_TXT:-/boot/firmware/config.txt}"   # ueberschreibbar fuer Tests
STATE_DIR="$HOME/.config/ae5900"
WARNINGS=()
INTERACTIVE=0
if [ -t 0 ] && [ "$ASSUME_YES" -eq 0 ]; then INTERACTIVE=1; fi

# Alle Ausgaben zusaetzlich ins Log - wenn jemand um Hilfe bittet, genuegt diese Datei.
exec > >(tee -a "$LOG") 2>&1

step() { echo -e "\n${BLUE}[$1] $2${NC}"; }
ok()   { echo -e "${GREEN}  [ok]${NC} $*"; }
info() { echo -e "  [i] $*"; }
warn() { echo -e "${YELLOW}  [!] $*${NC}"; WARNINGS+=("$*"); }
fail() { echo -e "${RED}  [X] $*${NC}"; echo "      Details are in the log: $LOG"; exit 1; }

# Schreibt stdin nach <pfad>; eine bereits vorhandene, abweichende Datei wird einmalig als .ae5900.bak gesichert.
write_file() {
    local path="$1" tmp
    tmp="$(mktemp)"; cat > "$tmp"
    mkdir -p "$(dirname "$path")"
    if [ -f "$path" ] && ! cmp -s "$tmp" "$path"; then cp -n "$path" "$path.ae5900.bak" 2>/dev/null; fi
    mv "$tmp" "$path"; chmod 644 "$path"
}

echo -e "${BLUE}====================================================${NC}"
echo -e "${BLUE}   AE5900 Remote Controller - System Installer      ${NC}"
echo -e "${BLUE}====================================================${NC}"
echo "Started: $(date)   |   Project folder: $PROJECT_DIR"

# -------------------------------------------------------------------------
step "0/8" "Pre-flight checks"
[ "$(id -u)" -ne 0 ] || fail "Please run this as a normal user - not as root and not with 'sudo bash install.sh'."
command -v apt-get >/dev/null 2>&1 || fail "This installer needs a Debian-based system (Raspberry Pi OS, Debian, Ubuntu)."
[ -f "$PROJECT_DIR/ae_5900_v2.py" ] || fail "ae_5900_v2.py not found next to install.sh. Run the installer from inside the project folder."
sudo -v || fail "sudo is required (you will be asked for your password)."
ok "System looks fine."

# -------------------------------------------------------------------------
step "1/8" "Updating package sources"
APT="sudo env DEBIAN_FRONTEND=noninteractive apt-get"
$APT update || fail "'apt update' failed - please check your internet connection."
if [ "$DO_UPGRADE" -eq 1 ]; then
    info "Running a full system upgrade (this can take a long time)..."
    $APT full-upgrade -y || warn "'apt full-upgrade' reported errors - continuing."
fi

# -------------------------------------------------------------------------
step "2/8" "Installing packages"
CRITICAL_PKGS=(git curl openssl python3 python3-flask python3-flask-socketio python3-socketio \
    python3-pyaudio python3-numpy python3-serial portaudio19-dev \
    pipewire pipewire-alsa pipewire-pulse wireplumber pulseaudio-utils dbus-user-session)
OPTIONAL_PKGS=(alsa-utils python3-pil python3-eventlet python3-build python3-pip pipewire-audio pipewire-audio-client-libraries \
    libpipewire-0.3-modules ladspa-sdk swh-plugins pavucontrol openssh-server libhamlib-utils jq mc htop)

$APT install -y "${CRITICAL_PKGS[@]}" || fail "Installing the required packages failed (details in the log)."
ok "Required packages installed."
if ! $APT install -y "${OPTIONAL_PKGS[@]}"; then
    info "Some optional packages are not available - trying them one by one..."
    for pkg in "${OPTIONAL_PKGS[@]}"; do
        $APT install -y "$pkg" >/dev/null 2>&1 || warn "Optional package '$pkg' could not be installed (continuing without it)."
    done
fi
# FreeDV braucht die Bibliothek libcodec2 (Paketname je nach Debian-Version libcodec2-1.2, libcodec2-1.0, ...)
CODEC2_PKG="$(apt-cache search --names-only '^libcodec2-[0-9.]+$' 2>/dev/null | awk '{print $1}' | sort -V | tail -n1 || true)"
if [ -n "$CODEC2_PKG" ]; then
    $APT install -y "$CODEC2_PKG" >/dev/null 2>&1 || warn "Package '$CODEC2_PKG' (needed for FreeDV) could not be installed (continuing without it)."
else
    info "No libcodec2 package found - the FreeDV tab will not appear (see DIGIMODES_INTERN.md)."
fi
$APT remove -y pipewire-media-session >/dev/null 2>&1 || true   # altes Session-Modul, kollidiert mit WirePlumber

# -------------------------------------------------------------------------
step "3/8" "User groups and folders"
sudo usermod -a -G audio,dialout "$USER_NAME" \
    || warn "Could not add '$USER_NAME' to the groups 'audio' and 'dialout' (needed for sound card and serial port)."
mkdir -p "$PROJECT_DIR/ARC" "$STATE_DIR"
# Der Installer wird mit 'bash install.sh' gestartet. Wer ihn frueher mit 'chmod +x' ausfuehrbar gemacht hat, wuerde
# sonst bei 'git pull' eine "lokale Aenderung" an install.sh haben (Dateirechte) und das Update waere blockiert.
git -C "$PROJECT_DIR" config core.fileMode false 2>/dev/null || true
ok "Groups set (a re-login or reboot is needed for them to take effect)."

# -------------------------------------------------------------------------
step "4/8" "Audio configuration"
write_file "$HOME/.config/pipewire/pipewire.conf.d/custom.conf" <<'EOF'
context.properties = {
    default.clock.rate = 48000
    default.clock.allowed-rates = [ 44100 48000 88200 96000 ]
}
EOF
ok "PipeWire clock configured."

if [ ! -f "$HOME/.config/pavucontrol.ini" ]; then
    write_file "$HOME/.config/pavucontrol.ini" <<'EOF'
[window]
width=800
height=400
sinkInputType=1
sourceOutputType=1
sinkType=0
sourceType=1
showVolumeMeters=1
EOF
fi

# Raspberry Pi: Onboard-Audio abschalten, damit die USB-Soundkarte der einzige Audio-Weg ist
if [ "$KEEP_ONBOARD" -eq 1 ]; then
    info "Leaving the Raspberry Pi onboard audio settings untouched (--keep-onboard-audio)."
elif [ -f "$CONFIG_TXT" ]; then
    sudo cp -n "$CONFIG_TXT" "$CONFIG_TXT.ae5900.bak" 2>/dev/null
    sudo sed -i 's/^dtparam=audio=on/#dtparam=audio=on/' "$CONFIG_TXT"
    grep -q '^dtparam=audio=off' "$CONFIG_TXT" || echo 'dtparam=audio=off' | sudo tee -a "$CONFIG_TXT" >/dev/null
    grep -q '^dtoverlay=vc4-kms-v3d,noaudio' "$CONFIG_TXT" || echo 'dtoverlay=vc4-kms-v3d,noaudio' | sudo tee -a "$CONFIG_TXT" >/dev/null
    ok "Onboard audio disabled in $CONFIG_TXT (backup: $CONFIG_TXT.ae5900.bak). Takes effect after a reboot."
else
    info "No Raspberry Pi boot configuration found - skipping the onboard audio setting."
fi

# -------------------------------------------------------------------------
step "5/8" "Tailscale (HTTPS for phone microphone and wake lock)"

ts_state() {
    local j
    j="$(tailscale status --json 2>/dev/null)" || return 0
    if command -v jq >/dev/null 2>&1; then
        printf '%s' "$j" | jq -r '.BackendState // empty' 2>/dev/null
    else
        printf '%s' "$j" | grep -o '"BackendState": *"[^"]*"' | head -1 | sed 's/.*"\([^"]*\)"$/\1/'
    fi
}
ts_domain() {
    local j d
    j="$(tailscale status --self --json 2>/dev/null)" || return 0
    if command -v jq >/dev/null 2>&1; then
        d="$(printf '%s' "$j" | jq -r '.Self.DNSName // empty' 2>/dev/null)"
    else
        d="$(printf '%s' "$j" | grep -o '"DNSName": *"[^"]*"' | head -1 | sed 's/.*"\([^"]*\)"$/\1/')"
    fi
    printf '%s' "${d%.}"
}

TS_DOMAIN=""; HTTPS_READY=0
if [ "$NO_TAILSCALE" -eq 1 ]; then
    info "Skipping Tailscale (--no-tailscale). Control and listening work over HTTP on port 5000."
else
    if ! command -v tailscale >/dev/null 2>&1; then
        info "Installing Tailscale..."
        curl -fsSL https://tailscale.com/install.sh | sh || warn "Tailscale could not be installed - HTTPS will not be available."
    fi
    if command -v tailscale >/dev/null 2>&1; then
        if [ "$(ts_state)" != "Running" ]; then
            if [ "$INTERACTIVE" -eq 1 ]; then
                info "Tailscale needs a login. Open the link shown below in a browser (you have 3 minutes)."
                sudo timeout 180 tailscale up || true
            else
                warn "Tailscale is not logged in. Run 'sudo tailscale up' later, then run this installer again."
            fi
        fi
        if [ "$(ts_state)" = "Running" ]; then
            # Damit die App das Zertifikat spaeter selbst erneuern darf (ohne sudo-Passwort im Dienst)
            sudo tailscale set --operator="$USER_NAME" >/dev/null 2>&1 || true
            TS_DOMAIN="$(ts_domain)"
            if [ -n "$TS_DOMAIN" ]; then
                info "Tailscale name of this machine: $TS_DOMAIN"
                if [ -f "$PROJECT_DIR/$TS_DOMAIN.crt" ] && [ -f "$PROJECT_DIR/$TS_DOMAIN.key" ] \
                   && openssl x509 -checkend 1209600 -noout -in "$PROJECT_DIR/$TS_DOMAIN.crt" >/dev/null 2>&1; then
                    ok "A valid HTTPS certificate already exists."
                    HTTPS_READY=1
                elif ( cd "$PROJECT_DIR" && sudo tailscale cert "$TS_DOMAIN" ); then
                    sudo chown "$USER_NAME:" "$PROJECT_DIR/$TS_DOMAIN.crt" "$PROJECT_DIR/$TS_DOMAIN.key" 2>/dev/null
                    chmod 644 "$PROJECT_DIR/$TS_DOMAIN.crt"; chmod 600 "$PROJECT_DIR/$TS_DOMAIN.key"
                    ok "HTTPS certificate issued for $TS_DOMAIN."
                    HTTPS_READY=1
                else
                    warn "No HTTPS certificate yet. In the Tailscale admin console (https://login.tailscale.com/admin/dns) enable 'MagicDNS' and 'HTTPS Certificates'. The app retries automatically when it starts."
                fi
            else
                warn "Could not determine the Tailscale name of this machine."
            fi
        fi
    fi
fi

# -------------------------------------------------------------------------
step "6/8" "Optional extras (Mumble, SDR dongle)"
if [ "$WITH_MUMBLE" -eq 0 ]; then
    info "Not installed - the web audio does not need it. Add it any time with: bash install.sh --with-mumble"
else
    $APT install -y mumble mumble-server || warn "Mumble could not be installed completely."

    # PipeWire-Regeln: Mumble darf die Eingangslautstaerke nicht per Auto-Gain veraendern
    write_file "$HOME/.config/pipewire/pipewire-pulse.conf.d/99-disable-autogain.conf" <<'EOF'
pulse.rules = [
    {
        matches = [
            { application.process.binary = "mumble" }
            { application.process.binary = "mumble-worker" }
        ]
        actions = { quirks = [ block-source-volume ] }
    }
]
EOF
    write_file "$HOME/.config/pipewire/pipewire-pulse.conf.d/block-autoscale.conf" <<'EOF'
pulse.rules = [
    {
        matches = [ { application.process.binary = "mumble" } ];
        actions = { quirks = [ block-source-volume ] }
    }
]
EOF

    # Mumble-Voreinstellungen nur anlegen, wenn es noch keine gibt (nichts ueberschreiben)
    if [ ! -f "$HOME/.config/Mumble/Mumble/mumble_settings.json" ]; then
        write_file "$HOME/.config/Mumble/Mumble/mumble_settings.json" <<EOF
{
    "audio": {
        "cue_volume": 0.0009765625,
        "echo_cancel_mode": "Disabled",
        "external_applications_volume": 1.0,
        "input_system": "PulseAudio",
        "loudness": 20000,
        "noise_cancel_mode": "Off",
        "notification_volume": 0.0009765625,
        "output_delay": 1,
        "output_system": "PulseAudio",
        "transmit_mode": "Continuous",
        "vad_max": 0.9800103902816772,
        "vad_min": 0.8000122308731079
    },
    "last_connection": {
        "server_name": "ae5900ctrl",
        "username": "ae5900"
    },
    "misc": {
        "audio_wizard_has_been_shown": true,
        "database_location": "$HOME/.local/share/Mumble/Mumble/mumble.sqlite",
        "viewed_server_ping_consent_message": true
    },
    "mumble_has_quit_normally": true,
    "network": {
        "auto_connect_to_last_server": true,
        "frames_per_packet": 1
    },
    "settings_version": 1,
    "tts": { "tts_volume": 0 }
}
EOF
    fi
    mkdir -p "$HOME/.local/share/Mumble/Mumble/"; touch "$HOME/.local/share/Mumble/Mumble/mumble.sqlite"

    write_file "$HOME/.config/autostart/ae5900-mumble.desktop" <<'EOF'
[Desktop Entry]
Name=Mumble (AE5900)
Exec=mumble mumble://ae5900ADM@127.0.0.1:64738
Icon=mumble
Type=Application
EOF
    ok "Mumble installed and set to start with the desktop."

    # Einmaliger Erststart (Datenbank/Zertifikat bestaetigen) - nur mit Terminal+Desktop, mit Zeitlimit statt Endlos-Sperre
    if [ "$INTERACTIVE" -eq 1 ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
        echo "  Mumble can run once now to finish its own setup: confirm its questions, then close Mumble."
        if read -r -t 60 -p "  Press ENTER to start Mumble (skips by itself after 60 seconds)... " _; then
            timeout 300 mumble "mumble://ae5900ADM@127.0.0.1:64738" || true
        else
            echo; info "Skipped - start Mumble once by hand later."
        fi
    fi
fi


# --- RTL-SDR-Dongle als S-Meter (optional) -------------------------------
# Die App liest den Pegel ueber das Programm 'rtl_sdr' (Paket rtl-sdr). Vorab wird geprueft, ob der Dongle da ist,
# ob der DVB-Treiber ihn blockiert und ob ihn gerade ein anderes Programm (z.B. OpenWebRX) benutzt.
RTL_USB_RE='0bda:(2832|2838)'
RTL_BLACKLIST_FILE="${AE_RTL_BLACKLIST:-/etc/modprobe.d/ae5900-rtlsdr.conf}"
sdr_dongle_seen() { command -v lsusb >/dev/null 2>&1 && lsusb 2>/dev/null | grep -qiE "$RTL_USB_RE"; }

echo
if [ "$WITH_SDR" -eq 0 ]; then
    if sdr_dongle_seen; then
        info "An RTL-SDR dongle was found. To use it as S-meter, run: bash install.sh --with-sdr"
    else
        info "SDR dongle (S-meter): not requested. Add it any time with: bash install.sh --with-sdr"
    fi
else
    $APT install -y rtl-sdr usbutils || warn "The package 'rtl-sdr' could not be installed - the SDR S-meter will not work."
    if command -v rtl_sdr >/dev/null 2>&1; then ok "rtl_sdr tool is installed."
    else warn "'rtl_sdr' was not found after installing the package - the SDR S-meter will not work."; fi

    # Der DVB-Fernsehtreiber des Kernels belegt RTL-Dongles sonst. Nur eintragen, falls noch keine Sperre existiert.
    if grep -rhsE '^[[:space:]]*blacklist[[:space:]]+dvb_usb_rtl28xxu' /etc/modprobe.d /lib/modprobe.d /usr/lib/modprobe.d \
           "$(dirname "$RTL_BLACKLIST_FILE")" 2>/dev/null | grep -q .; then
        ok "The DVB driver is already blocked for RTL-SDR dongles."
    else
        if printf '# AE5900: keep the DVB TV driver away from RTL-SDR dongles\nblacklist dvb_usb_rtl28xxu\n' \
               | sudo tee "$RTL_BLACKLIST_FILE" >/dev/null; then
            ok "DVB driver blocked ($RTL_BLACKLIST_FILE). Takes effect after a reboot."
        else
            warn "Could not write $RTL_BLACKLIST_FILE - block the module 'dvb_usb_rtl28xxu' by hand if the dongle is not found."
        fi
    fi
    if lsmod 2>/dev/null | grep -q '^dvb_usb_rtl28xxu'; then
        warn "The DVB driver is loaded right now and holds the dongle. Reboot once (or: sudo modprobe -r dvb_usb_rtl28xxu)."
    fi
    if getent group plugdev >/dev/null 2>&1; then
        sudo usermod -a -G plugdev "$USER_NAME" 2>/dev/null || true
    fi

    if sdr_dongle_seen; then
        ok "RTL-SDR dongle detected on USB."
        if command -v rtl_test >/dev/null 2>&1; then
            RTL_OUT="$(sudo timeout 10 rtl_test -t 2>&1)"
            if echo "$RTL_OUT" | grep -qiE 'usb_claim_interface|device or resource busy|kernel driver'; then
                warn "The dongle is in use by another program (for example OpenWebRX) or by the DVB driver. The SDR S-meter needs a dongle of its own - or use the 'OpenWebRX' S-meter source instead."
            elif echo "$RTL_OUT" | grep -qE 'Found [1-9]'; then
                ok "Dongle check passed."
            else
                warn "The dongle check gave no clear result - see the log. After a reboot try: rtl_test -t"
            fi
        fi
    else
        info "No RTL-SDR dongle detected right now - plug it in before using the SDR S-meter."
    fi
    info "Then choose 'SDR dongle (RTL-SDR)' under Setup & Sync -> S-Meter source."
fi

# -------------------------------------------------------------------------
# Web password (optional here - otherwise the web page asks for it at the first visit, from your own network only)
echo
WAS_ACTIVE=0
if grep -q '"auth_hash"' "$PROJECT_DIR/config.json" 2>/dev/null; then
    info "Web password: already set. Change it in the web page (Setup & Sync) or with: python3 ae_auth.py --set-password"
else
    DO_PW=$WITH_PASSWORD
    if [ "$DO_PW" -eq 0 ] && [ "$INTERACTIVE" -eq 1 ]; then
        read -r -p "  Set the web password now? (Otherwise the web page asks for it at the first visit.) [y/N] " PW_ANS
        case "$PW_ANS" in y|Y|j|J) DO_PW=1 ;; esac
    fi
    if [ "$DO_PW" -eq 1 ] && [ "$INTERACTIVE" -ne 1 ]; then
        warn "No terminal for the password question - the web page asks for the password at the first visit."
    elif [ "$DO_PW" -eq 1 ]; then
        # laeuft der Dienst schon (Installer erneut gestartet), wuerde er das neue Passwort beim naechsten Speichern ueberschreiben
        if systemctl --user is-active --quiet ae5900.service 2>/dev/null; then
            WAS_ACTIVE=1; systemctl --user stop ae5900.service 2>/dev/null
        fi
        if python3 "$PROJECT_DIR/ae_auth.py" --set-password; then
            ok "Web password set."
        else
            warn "No password set - the web page asks for it at the first visit."
        fi
        [ "$WAS_ACTIVE" -eq 1 ] && systemctl --user start ae5900.service 2>/dev/null
    else
        info "Web password: not set now - the web page asks for it at the first visit (from your own network only)."
    fi
fi

# -------------------------------------------------------------------------
step "7/8" "Autostart service"
if [ "$NO_SERVICE" -eq 1 ]; then
    info "Skipping the service (--no-service). Start the app by hand: python3 $PROJECT_DIR/ae_5900_v2.py"
else
    # Alte Installation (Terminal-Autostart + Starter-Skript) ersetzen, sonst startet die App doppelt
    OLD_DESKTOP="$HOME/.config/autostart/ae5900start.desktop"
    if [ -f "$OLD_DESKTOP" ]; then
        mv "$OLD_DESKTOP" "$OLD_DESKTOP.old" && info "Old terminal autostart disabled (kept as ae5900start.desktop.old)."
        info "Mumble no longer starts automatically - add it back with: bash install.sh --with-mumble"
    fi
    [ -f /usr/local/bin/ae5900starter ] && sudo mv /usr/local/bin/ae5900starter /usr/local/bin/ae5900starter.old

    PYTHON3="$(command -v python3)"
    UNIT_DIR="$HOME/.config/systemd/user"
    write_file "$UNIT_DIR/ae5900.service" <<EOF
[Unit]
Description=AE5900 Remote Controller
After=pipewire.service pipewire-pulse.service wireplumber.service
Wants=pipewire.service pipewire-pulse.service wireplumber.service

[Service]
Type=simple
WorkingDirectory=$PROJECT_DIR
Environment=PYTHONUNBUFFERED=1
# Kurze Wartezeit, damit PipeWire/WirePlumber die USB-Soundkarte nach dem Booten schon bereitstellen
ExecStartPre=/bin/sleep 8
ExecStart=$PYTHON3 $PROJECT_DIR/ae_5900_v2.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
EOF
    # Aktivieren per Symlink - funktioniert auch ohne laufende systemd-Benutzersitzung (z.B. per SSH)
    mkdir -p "$UNIT_DIR/default.target.wants"
    ln -sf ../ae5900.service "$UNIT_DIR/default.target.wants/ae5900.service"
    sudo loginctl enable-linger "$USER_NAME" || warn "Could not enable 'linger' - the service would only start after you log in."
    ok "Service 'ae5900' set up - it starts at boot and restarts itself after a crash."

    if systemctl --user daemon-reload >/dev/null 2>&1; then
        if systemctl --user is-active --quiet ae5900.service; then
            systemctl --user restart ae5900.service && ok "Service restarted with the current files."
        fi
    else
        info "No systemd user session reachable from this shell - the service starts at the next boot."
    fi
    if pgrep -f "[a]e_5900_v2.py" >/dev/null 2>&1 && ! systemctl --user is-active --quiet ae5900.service 2>/dev/null; then
        warn "The app is currently running outside the service. Stop it with 'pkill -f ae_5900_v2.py' - after the reboot the service takes over."
    fi
fi

# -------------------------------------------------------------------------
# Optionale USB-Webcam: das Programm braucht dafuer nur 'ffmpeg' (kein OpenCV) und Zugriff auf /dev/video*
echo
if [ "$WITH_CAM" -eq 0 ]; then
    info "USB webcam: not requested. Add it any time with: bash install.sh --with-cam"
else
    $APT install -y ffmpeg || warn "The package 'ffmpeg' could not be installed - the camera will not work."
    if command -v ffmpeg >/dev/null 2>&1; then ok "ffmpeg is installed."
    else warn "'ffmpeg' was not found after installing the package - the camera will not work."; fi
    # tesseract-ocr: dreht die Display-Fotos richtig herum und liest das Display bei "Check display" (Setup & Sync -> Camera)
    $APT install -y tesseract-ocr || warn "The package 'tesseract-ocr' could not be installed - 'Check display' will not work and display pictures may be upside down."
    if command -v tesseract >/dev/null 2>&1; then ok "tesseract-ocr is installed."
    else warn "'tesseract' was not found after installing the package - 'Check display' will not work."; fi
    sudo usermod -a -G video "$USER_NAME" 2>/dev/null \
        || warn "Could not add '$USER_NAME' to the group 'video' (needed to open the webcam)."
    info "Switch the camera on in the web page under SETUP & SYNC -> Camera. It uses no network traffic while it is off."
fi


# -------------------------------------------------------------------------
# Optionale Digimode-Programme (Debian-Metapaket 'hamradio-datamodes'). Die eingebauten Modi CW, RTTY und SSTV brauchen nur
# alsa-utils + python3-pil (siehe oben); FT8 braucht jt9 + ft8code (Paket wsjtx), JS8 das Programm js8call.
echo
if [ "$WITH_DATAMODES" -eq 0 ]; then
    info "Digimode programs: not requested. Add them any time with: bash install.sh --with-datamodes"
else
    info "Installing hamradio-datamodes (WSJT-X, JS8Call, fldigi, QSSTV, ...) - this is large and can take a while."
    if ! $APT install -y hamradio-datamodes; then
        warn "'hamradio-datamodes' could not be installed completely - trying the programs the app uses one by one."
        for pkg in wsjtx js8call; do
            $APT install -y "$pkg" >/dev/null 2>&1 || warn "Package '$pkg' is not available on this system."
        done
    fi
    if command -v jt9 >/dev/null 2>&1 && command -v ft8code >/dev/null 2>&1; then ok "jt9 and ft8code found (built-in FT8)."
    else warn "jt9 / ft8code not found - the built-in FT8 tab will not appear. Try: sudo apt install wsjtx (or wsjtx-improved)."; fi
    if command -v js8call >/dev/null 2>&1 || command -v JS8Call >/dev/null 2>&1; then ok "JS8Call found."
    else info "JS8Call was not found (not in every Debian release) - the JS8 tab needs it; see DIGIMODES_EXTERN.md."; fi
fi

# -------------------------------------------------------------------------
step "8/8" "Self-test"
MISSING="$(python3 - <<'PY' 2>/dev/null
import importlib
bad = []
for m in ("flask", "flask_socketio", "numpy", "pyaudio", "serial"):
    try:
        importlib.import_module(m)
    except Exception as e:
        bad.append("%s (%s)" % (m, e.__class__.__name__))
print(", ".join(bad))
PY
)"
if [ -z "$MISSING" ]; then ok "Python modules: all present."; else warn "Python modules missing or broken: $MISSING"; fi

if pactl info >/dev/null 2>&1; then
    SOURCES="$(pactl list short sources 2>/dev/null)"
    if echo "$SOURCES" | grep -q "alsa_input\.usb"; then
        ok "USB sound card with a recording input detected."
        # Die App findet die Karte nach ROLLE (USB-Geraet mit Ausgabe und Eingang), nicht nach Hersteller- oder Profilnamen.
        if [ "$(echo "$SOURCES" | grep -c "alsa_input\.usb")" -gt 1 ]; then
            info "Several USB audio devices found. If the wrong one is used, put part of the card's name into \"audio_card_match\" in config.json (the app logs the chosen card as '[AUDIO-ROUTING] Karte: ...')."
        fi
    elif echo "$SOURCES" | grep -qi "usb"; then
        warn "A USB audio device was found, but it has no recording input. The radio audio needs a USB sound card WITH an input (microphone / line-in)."
    else
        warn "No USB sound card detected - plug it in (and reboot once if PipeWire was just installed)."
    fi
else
    info "The audio server is not reachable from this session yet - it starts after a reboot."
fi

if ls /dev/ttyUSB* /dev/ttyACM* >/dev/null 2>&1; then ok "Serial port found: $(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | tr '\n' ' ')"
else info "No serial adapter found right now - connect the radio cable before starting the app."; fi

mkdir -p "$STATE_DIR"
{ date; echo "options: mumble=$WITH_MUMBLE sdr=$WITH_SDR cam=$WITH_CAM datamodes=$WITH_DATAMODES password_asked=$WITH_PASSWORD tailscale_skipped=$NO_TAILSCALE service_skipped=$NO_SERVICE"; } > "$STATE_DIR/installed"

# -------------------------------------------------------------------------
IP_ADDR="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo -e "\n${BLUE}=========================================================================${NC}"
echo -e "${GREEN}  Installation finished.${NC}"
if [ "${#WARNINGS[@]}" -gt 0 ]; then
    echo -e "${YELLOW}  Please note (${#WARNINGS[@]}):${NC}"
    for w in "${WARNINGS[@]}"; do echo -e "${YELLOW}   - $w${NC}"; done
fi
echo -e "${BLUE}=========================================================================${NC}"
echo "  1. Reboot once:   sudo reboot      (group changes, audio settings and the service start)"
echo "  2. Then open:     http://${IP_ADDR:-<ip-of-this-pi>}:5000"
if [ "$HTTPS_READY" -eq 1 ]; then
    echo "     With HTTPS (microphone, wake lock):  https://$TS_DOMAIN:5443"
elif [ -n "$TS_DOMAIN" ]; then
    echo "     HTTPS is not set up yet (see the note above) - control and listening work over HTTP."
fi
echo "     On the first visit the page asks you to set a password (unless you did it above)."
echo -e "${YELLOW}  Security: use it only in your own network or through a VPN (Tailscale). Never open the ports 5000, 5443, 4532 and 2442 to the internet (see README).${NC}"
echo
echo "  Service status:   systemctl --user status ae5900"
echo "  Live log:         sudo journalctl _SYSTEMD_USER_UNIT=ae5900.service -f"
echo "  Install log:      $LOG"
echo -e "${BLUE}=========================================================================${NC}"
