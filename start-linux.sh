#!/usr/bin/env bash
# start-linux.sh (Azura Linux v2.0) - Jalankan terminal web Linux (ttyd :7681) + dasbor Azura (Flask :5000).
# Non-interaktif dan idempotent: jika port sudah dipakai, proses yang ada dipakai ulang.
#
#   - Distro dibaca dari /tmp/azura-distro (fallback: deteksi ubuntu/debian/alpine, lalu "ubuntu").
#   - ttyd : proot-distro login <distro> -- ttyd -p 7681 -W bash  (log: ~/ttyd.log)
#   - Flask: python3 ~/azura-linux/server.py                      (log: ~/azura-linux.log)
#   - URL  : ~/azura-linux/urls.txt  (juga ~/linux_urls.txt untuk kompatibilitas APK)

set -u

HOME_DIR="${HOME:-/data/data/com.termux/files/home}"
APP_DIR="$HOME_DIR/azura-linux"
TTYD_PORT="${AZURA_TTYD_PORT:-7681}"
FLASK_PORT="${AZURA_FLASK_PORT:-5000}"
TTYD_LOG="$HOME_DIR/ttyd.log"
FLASK_LOG="$HOME_DIR/azura_linux.log"
URL_FILE="$APP_DIR/urls.txt"
LEGACY_URL_FILE="$HOME_DIR/linux_urls.txt"
DISTRO_FILE="/tmp/azura-distro"   # fallback Termux native: $PREFIX/tmp/azura-distro

distro_candidates() {
    echo "/tmp/azura-distro"
    echo "${PREFIX:-/data/data/com.termux/files/usr}/tmp/azura-distro"
    echo "$APP_DIR/.distro"
}

save_distro() {
    local d="$1" f dir
    while IFS= read -r f; do
        dir="$(dirname "$f")"
        if [ -d "$dir" ] && [ -w "$dir" ]; then
            printf '%s\n' "$d" > "$f" 2>/dev/null || true
        fi
    done < <(distro_candidates)
}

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

distro_installed() {
    proot-distro list 2>&1 | grep -qE "^[[:space:]]*\*[[:space:]]+$1[[:space:]]*$"
}

if ! command -v proot-distro >/dev/null 2>&1; then
    echo "[!] proot-distro tidak ditemukan. Jalankan setup.sh terlebih dahulu."
    exit 1
fi

if [ ! -f "$APP_DIR/server.py" ]; then
    echo "[!] $APP_DIR/server.py tidak ditemukan. Jalankan setup.sh terlebih dahulu."
    exit 1
fi

# --- 0. Tentukan distro: /tmp/azura-distro -> deteksi yang terpasang -> fallback ubuntu
DISTRO=""
while IFS= read -r df; do
    [ -f "$df" ] || continue
    cand="$(tr -d '[:space:]' < "$df" 2>/dev/null || true)"
    case "$cand" in
        ubuntu|debian|alpine)
            if distro_installed "$cand"; then DISTRO="$cand"; break; fi ;;
    esac
done < <(distro_candidates)
[ -z "$DISTRO" ] && [ -n "${AZURA_DISTRO:-}" ] && DISTRO="$AZURA_DISTRO"
if [ -z "$DISTRO" ]; then
    for d in ubuntu debian alpine; do
        if distro_installed "$d"; then DISTRO="$d"; break; fi
    done
fi
if [ -z "$DISTRO" ]; then
    echo "[!] Tidak ada distro proot yang terpasang. Jalankan setup.sh terlebih dahulu."
    exit 1
fi
save_distro "$DISTRO"

# --- 1. Tentukan mode ttyd: di dalam proot (utama) atau ttyd Termux (fallback)
TTYD_MODE=""
if proot-distro login "$DISTRO" -- bash -c 'command -v ttyd >/dev/null 2>&1' >/dev/null 2>&1; then
    TTYD_MODE="proot"
elif command -v ttyd >/dev/null 2>&1; then
    TTYD_MODE="termux"
    echo "[!] ttyd tidak ditemukan di dalam $DISTRO; memakai ttyd Termux sebagai fallback."
else
    echo "[!] ttyd tidak tersedia di dalam $DISTRO maupun di Termux. Jalankan setup.sh atau: pkg install -y ttyd"
    exit 1
fi

# --- 2. Terminal web (ttyd) port 7681
if port_in_use "$TTYD_PORT"; then
    echo "[*] ttyd sudah aktif di port $TTYD_PORT; memakai proses yang ada."
else
    echo "[*] Menjalankan ttyd ($DISTRO) di port $TTYD_PORT..."
    if [ "$TTYD_MODE" = "proot" ]; then
        nohup proot-distro login "$DISTRO" -- ttyd -p "$TTYD_PORT" -W bash \
            > "$TTYD_LOG" 2>&1 < /dev/null &
    else
        nohup ttyd -p "$TTYD_PORT" -W bash \
            > "$TTYD_LOG" 2>&1 < /dev/null &
    fi
    echo $! > "$HOME_DIR/.azura_linux_ttyd.pid"
fi

# --- 3. Dasbor Flask Azura port 5000
if port_in_use "$FLASK_PORT"; then
    echo "[*] Flask sudah aktif di port $FLASK_PORT; memakai proses yang ada."
else
    echo "[*] Menjalankan Flask Azura di port $FLASK_PORT..."
    (
        cd "$APP_DIR" || exit 1
        AZURA_DISTRO="$DISTRO" nohup python3 server.py > "$FLASK_LOG" 2>&1 < /dev/null &
        echo $! > "$HOME_DIR/.azura_linux_flask.pid"
    )
fi

# --- 4. Tunggu 3 detik, lalu pastikan Flask merespons (maks tambahan ~7 detik)
sleep 3
for _ in $(seq 1 14); do
    if port_in_use "$FLASK_PORT"; then break; fi
    sleep 0.5
done

# --- 5. Tulis URL
mkdir -p "$APP_DIR"
{
    echo "TTYD_URL=http://127.0.0.1:${TTYD_PORT}/"
    echo "DASHBOARD_URL=http://127.0.0.1:${FLASK_PORT}/"
    echo "DISTRO=${DISTRO}"
} | tee "$URL_FILE" > "$LEGACY_URL_FILE"
echo "http://127.0.0.1:${TTYD_PORT}/" > "$HOME_DIR/linux_apk_url.txt"

# --- 6. Cek HTTP kedua port
TTYD_CODE="$(http_code "http://127.0.0.1:${TTYD_PORT}/")"
FLASK_CODE="$(http_code "http://127.0.0.1:${FLASK_PORT}/")"

{
    echo "[*] Distro : $DISTRO"
    echo "[*] ttyd   : http://127.0.0.1:${TTYD_PORT}/ (HTTP ${TTYD_CODE:-000}, mode ${TTYD_MODE})"
    echo "[*] Flask  : http://127.0.0.1:${FLASK_PORT}/ (HTTP ${FLASK_CODE:-000})"
    echo "[*] URL    : $URL_FILE"
} | tee -a "$FLASK_LOG"

if [ "$TTYD_CODE" = "200" ] && [ "$FLASK_CODE" = "200" ]; then
    echo "[OK] Azura Linux siap. Buka http://127.0.0.1:${FLASK_PORT}/ atau APK Azura Linux."
    exit 0
fi

echo "[!] Salah satu layanan belum merespons HTTP 200."
echo "    Log ttyd  : $TTYD_LOG"
echo "    Log Flask : $FLASK_LOG"
tail -n 20 "$TTYD_LOG" 2>/dev/null || true
tail -n 20 "$FLASK_LOG" 2>/dev/null || true
exit 1
