#!/data/data/com.termux/files/usr/bin/bash
# start-linux.sh - Jalankan terminal web Ubuntu (ttyd :7681) + dasbor Azura (Flask :5000).
# Non-interaktif, aman dijalankan ulang (tidak menimpa data pengguna).
# Log: ~/ttyd.log, ~/azura_linux.log

set -u

HOME_DIR="${HOME:-/data/data/com.termux/files/home}"
APP_DIR="$HOME_DIR/azura-linux"
TTYD_PORT="${AZURA_TTYD_PORT:-7681}"
FLASK_PORT="${AZURA_FLASK_PORT:-5000}"
TTYD_LOG="$HOME_DIR/ttyd.log"
FLASK_LOG="$HOME_DIR/azura_linux.log"
URL_FILE="$HOME_DIR/linux_urls.txt"

port_in_use() {
    python3 - "$1" <<'PY' >/dev/null 2>&1
import socket, sys
s = socket.socket()
s.settimeout(0.35)
try:
    s.connect(("127.0.0.1", int(sys.argv[1])))
    sys.exit(0)
except OSError:
    sys.exit(1)
finally:
    s.close()
PY
}

http_code() {
    curl -s -o /dev/null -w '%{http_code}' -m 5 "$1" 2>/dev/null || true
}

if ! command -v proot-distro >/dev/null 2>&1; then
    echo "[!] proot-distro tidak ditemukan. Install dulu: pkg install -y proot-distro"
    exit 1
fi

if [ ! -f "$APP_DIR/server.py" ]; then
    echo "[!] $APP_DIR/server.py tidak ditemukan. Jalankan setup.sh terlebih dahulu."
    exit 1
fi

# Pilih distro yang terpasang, prioritas ubuntu.
DISTRO=""
for d in ubuntu debian alpine archlinux; do
    if proot-distro list 2>&1 | grep -qE "^[[:space:]]*\*[[:space:]]+${d}[[:space:]]*$"; then
        DISTRO="$d"
        break
    fi
done

if [ -z "$DISTRO" ]; then
    echo "[!] Tidak ada distro proot yang terpasang."
    echo "    Install Ubuntu dulu: proot-distro install -q ubuntu"
    exit 1
fi

if ! proot-distro login "$DISTRO" -- bash -lc 'command -v ttyd >/dev/null 2>&1'; then
    echo "[!] ttyd tidak tersedia di dalam $DISTRO."
    echo "    Jalankan setup.sh atau install ttyd di dalam distro."
    echo "    Fallback SSH: konfigurasi sshd di $DISTRO lalu sambung dari klien SSH."
    exit 1
fi

# --- 1. Terminal web (ttyd) di dalam proot Linux ---
if port_in_use "$TTYD_PORT"; then
    echo "[*] ttyd sudah aktif di port $TTYD_PORT; memakai proses yang ada."
else
    echo "[*] Menjalankan ttyd ($DISTRO) di port $TTYD_PORT..."
    nohup proot-distro login "$DISTRO" -- ttyd -p "$TTYD_PORT" -W bash \
        > "$TTYD_LOG" 2>&1 < /dev/null &
    echo $! > "$HOME_DIR/.azura_linux_ttyd.pid"
fi

sleep 3

# --- 2. Dasbor Flask Azura (port 5000) ---
if port_in_use "$FLASK_PORT"; then
    echo "[*] Flask sudah aktif di port $FLASK_PORT; memakai proses yang ada."
else
    echo "[*] Menjalankan Flask Azura di port $FLASK_PORT..."
    (
        cd "$APP_DIR" || exit 1
        nohup python3 server.py > "$FLASK_LOG" 2>&1 < /dev/null &
        echo $! > "$HOME_DIR/.azura_linux_flask.pid"
    )
fi

# Tunggu Flask siap (maksimal ~10 detik).
for _ in $(seq 1 20); do
    if port_in_use "$FLASK_PORT"; then
        break
    fi
    sleep 0.5
done

cat > "$URL_FILE" <<EOF
TTYD_URL=http://127.0.0.1:${TTYD_PORT}/
DASHBOARD_URL=http://127.0.0.1:${FLASK_PORT}/
EOF
echo "http://127.0.0.1:${TTYD_PORT}/" > "$HOME_DIR/linux_apk_url.txt"

TTYD_CODE="$(http_code "http://127.0.0.1:${TTYD_PORT}/")"
FLASK_CODE="$(http_code "http://127.0.0.1:${FLASK_PORT}/")"

{
    echo "[*] Distro : $DISTRO"
    echo "[*] ttyd   : http://127.0.0.1:${TTYD_PORT}/ (HTTP ${TTYD_CODE:-000})"
    echo "[*] Flask  : http://127.0.0.1:${FLASK_PORT}/ (HTTP ${FLASK_CODE:-000})"
    echo "[*] URL disimpan di: $URL_FILE"
} | tee -a "$FLASK_LOG"

if [ "$TTYD_CODE" = "200" ] && [ "$FLASK_CODE" = "200" ]; then
    echo "[OK] Azura Linux siap. Buka APK Azura Linux atau http://127.0.0.1:${FLASK_PORT}/"
    exit 0
fi

echo "[!] Salah satu layanan belum merespons HTTP 200."
echo "    Log ttyd  : $TTYD_LOG"
echo "    Log Flask : $FLASK_LOG"
tail -20 "$TTYD_LOG" 2>/dev/null || true
tail -20 "$FLASK_LOG" 2>/dev/null || true
exit 1
