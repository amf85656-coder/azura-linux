#!/data/data/com.termux/files/usr/bin/bash
# setup.sh - Siapkan Azura Linux (proot Ubuntu + ttyd + Flask dashboard) di Termux.
# Non-interaktif. Tidak menghapus data/direktori yang tidak dikenal.

set -euo pipefail

HOME_DIR="${HOME:-/data/data/com.termux/files/home}"
APP_DIR="$HOME_DIR/azura-linux"
RAW_BASE="${AZURA_RAW_BASE:-https://raw.githubusercontent.com/amf85656-coder/azura-linux/main}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || pwd)"

export DEBIAN_FRONTEND=noninteractive
export PIP_DISABLE_PIP_VERSION_CHECK=1

say() { echo "[setup] $*"; }

# 1. Paket dasar Termux (non-interaktif)
if command -v pkg >/dev/null 2>&1; then
    say "Memastikan paket Termux: python, proot-distro, curl"
    pkg update -y >/dev/null 2>&1 || true
    pkg install -y python proot-distro curl >/dev/null
fi

# 2. Flask untuk dasbor (pip --quiet, hanya jika belum ada)
if ! python3 -c 'import flask' >/dev/null 2>&1; then
    say "Memasang Flask via pip (quiet)"
    pip install --quiet --no-input flask
fi

# 3. Salin atau unduh server.py dan start-linux.sh
mkdir -p "$APP_DIR"

install_asset() {
    local name="$1" dest="$2"
    if [ -f "$SCRIPT_DIR/$name" ]; then
        if [ -f "$dest" ] && cmp -s "$SCRIPT_DIR/$name" "$dest"; then
            say "$name sudah terpasang di $dest"
        else
            cp "$SCRIPT_DIR/$name" "$dest"
            say "Menyalin $name -> $dest"
        fi
    else
        say "Mengunduh $name dari repositori"
        curl -fsSL "$RAW_BASE/$name" -o "$dest"
    fi
}

install_asset "server.py" "$APP_DIR/server.py"
install_asset "install_linux_tools.sh" "$APP_DIR/install_linux_tools.sh"
install_asset "start-linux.sh" "$HOME_DIR/start-linux.sh"
chmod +x "$HOME_DIR/start-linux.sh" "$APP_DIR/install_linux_tools.sh"

# 4. Pastikan container Ubuntu terpasang
if ! proot-distro list 2>&1 | grep -qE '^[[:space:]]*\*[[:space:]]+ubuntu[[:space:]]*$'; then
    say "Memasang container Ubuntu (proot-distro)"
    proot-distro install -q ubuntu
else
    say "Container Ubuntu sudah terpasang"
fi

# 5. Pastikan ttyd tersedia di dalam Ubuntu (tanpa menghapus paket lain)
if ! proot-distro login ubuntu -- bash -lc 'command -v ttyd >/dev/null 2>&1'; then
    say "Memasang ttyd di dalam Ubuntu (non-interaktif)"
    proot-distro login ubuntu -- bash -lc \
        'export DEBIAN_FRONTEND=noninteractive; apt-get update -y >/dev/null && apt-get install -y --no-install-recommends -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold ttyd ca-certificates >/dev/null'
else
    say "ttyd sudah tersedia di Ubuntu"
fi

# 6. Pasang semua tool Linux di dalam Ubuntu (idempotent, non-interaktif)
if [ "${AZURA_SKIP_LINUX_TOOLS:-0}" != "1" ]; then
    say "Memasang tool Linux di dalam Ubuntu (nmap, sqlmap, metasploit, OSINT, RE, dll)"
    proot-distro login ubuntu -- bash "$APP_DIR/install_linux_tools.sh" || \
        say "Sebagian tool gagal dipasang; cek /tmp/azura_tools_install.log di dalam Ubuntu"
fi

# 7. Verifikasi singkat
proot-distro login ubuntu -- bash -lc 'cat /etc/os-release | sed -n "s/^PRETTY_NAME=\"\\(.*\\)\"/Ubuntu: \\1/p"; ttyd --version' || true

say "Setup selesai."
echo
echo "Langkah berikutnya:"
echo "  1) bash ~/start-linux.sh"
echo "  2) Buka http://127.0.0.1:5000/ di browser atau APK Azura Linux"
echo "  3) Unduh APK: https://github.com/amf85656-coder/azura-linux-apk/releases/download/v1.0/AzuraLinux.apk"
