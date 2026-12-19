#!/usr/bin/env bash
# setup.sh - Installer satu-perintah Azura Linux v2.0 untuk Termux (Android).
#
#   - Non-interaktif, idempotent (aman dijalankan berulang kali).
#   - Memasang SEMUA tool Linux tanpa terkecuali sesuai tools-list.txt:
#     proot-distro + distro (ubuntu -> debian -> alpine), paket apt, tool pip,
#     go, gem, git, framework external (metasploit-framework, ghidra), lalu
#     server.py + start-linux.sh.
#   - Log lengkap + ringkasan status: ~/azura-linux/install-log.txt
#
# Pemakaian:
#   bash ~/setup.sh
#   (atau dari hasil clone: cd ~/azura-linux && bash setup.sh)

set -euo pipefail

AZURA_VERSION="2.0"
REPO_URL="${AZURA_REPO_URL:-https://github.com/amf85656-coder/azura-linux.git}"
RAW_BASE="${AZURA_RAW_BASE:-https://raw.githubusercontent.com/amf85656-coder/azura-linux/main}"
HOME_DIR="${HOME:-/data/data/com.termux/files/home}"
APP_DIR="$HOME_DIR/azura-linux"
LOG_FILE="$APP_DIR/install-log.txt"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || pwd)"
# /tmp/azura-distro sesuai spesifikasi; di Termux native /tmp tidak writable,
# jadi dipakai fallback $PREFIX/tmp/azura-distro (dan cermin .distro di repo).
if [ -d /tmp ] && [ -w /tmp ]; then
    DISTRO_FILE="/tmp/azura-distro"
else
    DISTRO_FILE="${PREFIX:-/data/data/com.termux/files/usr}/tmp/azura-distro"
fi

distro_file_candidates() {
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
    done < <(distro_file_candidates)
}
SKIP_OPTIONAL="${AZURA_SKIP_OPTIONAL:-0}"

export DEBIAN_FRONTEND=noninteractive
export APT_LISTCHANGES_FRONTEND=none
export PIP_DISABLE_PIP_VERSION_CHECK=1

mkdir -p "$APP_DIR"

# Semua output (termasuk pesan error) dicatat ke install-log.txt via tee.
exec > >(tee "$LOG_FILE") 2>&1

say()  { echo "[setup] $*"; }
ok()   { echo "[setup][OK] $*"; }
warn() { echo "[setup][WARN] $*"; }
fail() { echo "[setup][FATAL] $*"; }

echo "================================================================"
echo " Azura Linux v${AZURA_VERSION} - setup.sh"
echo " Waktu : $(date '+%Y-%m-%d %H:%M:%S %z')"
echo " Host  : $(uname -a)"
echo "================================================================"

# ------------------------------------------------------------------
# 0. Cek Termux native (bukan proot / PC)
# ------------------------------------------------------------------
if [ -z "${PREFIX:-}" ] || [ ! -d "${PREFIX:-/nonexistent}" ] \
   || [ ! -d /data/data/com.termux/files/usr ] \
   || ! command -v pkg >/dev/null 2>&1; then
    fail "setup.sh harus dijalankan di Termux native (Android), bukan di dalam proot/PC."
    exit 1
fi

TMP_WORK="$APP_DIR/.setup-tmp"
mkdir -p "$TMP_WORK"

# ------------------------------------------------------------------
# 1. Pastikan berkas repo lengkap di ~/azura-linux
#    (baik dari git clone maupun setup.sh yang diunduh terpisah)
# ------------------------------------------------------------------
ensure_repo_files() {
    local f
    for f in server.py start-linux.sh requirements.txt tools-list.txt; do
        [ -f "$APP_DIR/$f" ] || return 1
    done
    return 0
}

if ! ensure_repo_files; then
    if [ "$SCRIPT_DIR" != "$APP_DIR" ]; then
        for f in setup.sh server.py start-linux.sh requirements.txt tools-list.txt README.md; do
            if [ -f "$SCRIPT_DIR/$f" ] && [ ! -f "$APP_DIR/$f" ]; then
                cp -f "$SCRIPT_DIR/$f" "$APP_DIR/$f" 2>/dev/null || true
            fi
        done
    fi
fi

if ! ensure_repo_files; then
    say "Berkas repo belum lengkap di $APP_DIR; mengunduh dari GitHub ($RAW_BASE)"
    for f in setup.sh server.py start-linux.sh requirements.txt tools-list.txt README.md; do
        if [ ! -s "$APP_DIR/$f" ]; then
            if curl -fsSL --retry 2 -m 60 "$RAW_BASE/$f" -o "$APP_DIR/$f.part" 2>/dev/null; then
                mv -f "$APP_DIR/$f.part" "$APP_DIR/$f"
                say "Terunduh: $f"
            else
                rm -f "$APP_DIR/$f.part" 2>/dev/null || true
                warn "Gagal mengunduh $f"
            fi
        fi
    done
fi

if ! ensure_repo_files; then
    fail "Berkas inti repo tidak lengkap. Clone manual: git clone $REPO_URL $APP_DIR"
    exit 1
fi

TOOLS_LIST="$APP_DIR/tools-list.txt"
REQ_FILE="$APP_DIR/requirements.txt"

# ------------------------------------------------------------------
# 2. Parser tools-list.txt per kategori
# ------------------------------------------------------------------
extract_section() {
    local key="$1"
    awk -v sec="$key" '
        function trim(s) { gsub(/^[ \t\r]+|[ \t\r]+$/, "", s); return s }
        {
            t = trim($0)
            if (t ~ /^#/) {
                l = tolower(t)
                if (l ~ /^# apt packages/) cur = "apt"
                else if (l ~ /^# pip packages/) cur = "pip"
                else if (l ~ /^# go tools/) cur = "go"
                else if (l ~ /^# ruby/) cur = "gem"
                else if (l ~ /^# git repos/) cur = "git"
                else if (l ~ /^# external/ || l ~ /^# opsional/ || l ~ /^# optional/) cur = "external"
                next
            }
            if (t != "" && cur == sec) print t
        }
    ' "$TOOLS_LIST"
}

extract_section apt      > "$TMP_WORK/apt.list"
extract_section pip      > "$TMP_WORK/pip.list"
extract_section go       > "$TMP_WORK/go.list"
extract_section gem      > "$TMP_WORK/gem.list"
extract_section git      > "$TMP_WORK/git.list"
extract_section external > "$TMP_WORK/external.list"
grep -v '^metasploit-framework$' "$TMP_WORK/external.list" > "$TMP_WORK/external-other.list" || true
grep '^metasploit-framework$' "$TMP_WORK/external.list" > "$TMP_WORK/external-msf.list" || true

count_lines() { wc -l < "$1" 2>/dev/null | tr -d '[:space:]'; }
say "Daftar tool: apt=$(count_lines "$TMP_WORK/apt.list") pip=$(count_lines "$TMP_WORK/pip.list") go=$(count_lines "$TMP_WORK/go.list") gem=$(count_lines "$TMP_WORK/gem.list") git=$(count_lines "$TMP_WORK/git.list") external=$(count_lines "$TMP_WORK/external.list")"

# ------------------------------------------------------------------
# 3. Paket dasar Termux + Flask untuk server.py
# ------------------------------------------------------------------
say "== [1/10] Paket dasar Termux =="
if pkg update -y >/dev/null 2>&1; then
    ok "pkg update selesai"
else
    warn "pkg update gagal sebagian; lanjut dengan cache yang ada"
fi
if pkg install -y proot-distro ttyd curl wget git jq openssh >/dev/null 2>&1; then
    ok "paket Termux (proot-distro, ttyd, curl, wget, git, jq, openssh) siap"
else
    warn "pkg install melaporkan error; memeriksa satu per satu"
    for p in proot-distro ttyd curl wget git jq openssh; do
        pkg install -y "$p" >/dev/null 2>&1 || warn "paket Termux $p gagal dipasang"
    done
fi
for c in proot-distro ttyd curl wget git jq; do
    if command -v "$c" >/dev/null 2>&1; then ok "perintah $c tersedia"; else warn "perintah $c TIDAK ditemukan"; fi
done

if ! command -v proot-distro >/dev/null 2>&1; then
    fail "proot-distro tidak bisa dipasang; setup dihentikan."
    exit 1
fi

if python3 -c 'import flask' >/dev/null 2>&1; then
    ok "Flask (Termux) sudah terpasang"
else
    if pip install --quiet --no-input flask >/dev/null 2>&1; then
        ok "Flask (Termux) terpasang via pip"
    elif pkg install -y python-flask >/dev/null 2>&1 && python3 -c 'import flask' >/dev/null 2>&1; then
        ok "Flask (Termux) terpasang via pkg python-flask"
    else
        warn "Flask (Termux) gagal dipasang; server.py tidak akan jalan sebelum flask tersedia"
    fi
fi

# ------------------------------------------------------------------
# 4. Distro proot: pakai yang ada, atau install ubuntu -> debian -> alpine
# ------------------------------------------------------------------
say "== [2/10] Distro proot =="
distro_installed() {
    proot-distro list 2>&1 | grep -qE "^[[:space:]]*\*[[:space:]]+$1[[:space:]]*$"
}

DISTRO=""
while IFS= read -r df; do
    [ -f "$df" ] || continue
    cand="$(tr -d '[:space:]' < "$df" 2>/dev/null || true)"
    case "$cand" in
        ubuntu|debian|alpine)
            if distro_installed "$cand"; then DISTRO="$cand"; break; fi ;;
    esac
done < <(distro_file_candidates)
if [ -z "$DISTRO" ]; then
    for d in ubuntu debian alpine; do
        if distro_installed "$d"; then DISTRO="$d"; break; fi
    done
fi
if [ -z "$DISTRO" ]; then
    for d in ubuntu debian alpine; do
        say "Memasang distro $d (proot-distro install -q $d) ..."
        if timeout 1500 proot-distro install -q "$d"; then
            if distro_installed "$d"; then DISTRO="$d"; ok "Distro $d terpasang"; break; fi
        fi
        warn "Gagal memasang distro $d; mencoba fallback berikutnya"
    done
fi
if [ -z "$DISTRO" ]; then
    fail "Tidak ada distro proot yang bisa dipasang (ubuntu/debian/alpine)."
    exit 1
fi
save_distro "$DISTRO"
ok "Distro aktif: $DISTRO (disimpan di $DISTRO_FILE)"

pdist() { proot-distro login "$DISTRO" -- "$@"; }

if pdist sh -c 'command -v bash >/dev/null 2>&1' >/dev/null 2>&1; then
    ok "bash tersedia di dalam $DISTRO"
else
    say "Memasang bash di dalam $DISTRO ..."
    if pdist sh -c 'apt-get update -y >/dev/null 2>&1; apt-get install -y bash >/dev/null 2>&1'; then
        ok "bash terpasang"
    else
        warn "bash gagal dipasang di dalam $DISTRO"
    fi
fi

# ------------------------------------------------------------------
# 5. Paket apt dari tools-list.txt
# ------------------------------------------------------------------
say "== [3/10] Paket apt di dalam $DISTRO =="

if pdist bash -c 'command -v apt-get >/dev/null 2>&1'; then
    cat > "$TMP_WORK/in_apt.sh" <<'EOS_APT'
#!/bin/bash
set -u
export DEBIAN_FRONTEND=noninteractive APT_LISTCHANGES_FRONTEND=none
LIST="$1"
mapfile -t PKGS < <(grep -v '^[[:space:]]*$' "$LIST")
[ "${#PKGS[@]}" -eq 0 ] && { echo "[apt] daftar kosong"; exit 0; }
OPTS=(-y --no-install-recommends -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
if apt-get update -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold >/dev/null 2>&1; then
    echo "[apt] apt-get update selesai"
else
    echo "[apt][WARN] apt-get update gagal; memakai cache yang ada"
fi
if apt-get install "${OPTS[@]}" "${PKGS[@]}" >/dev/null 2>&1; then
    echo "[apt] batch ${#PKGS[@]} paket selesai"
else
    echo "[apt][WARN] batch gagal; mencoba per paket"
    for p in "${PKGS[@]}"; do
        if dpkg-query -W -f='${Status}\n' "$p" 2>/dev/null | grep -q "install ok installed"; then
            echo "[apt][OK] $p (sudah terpasang)"
        elif apt-get install "${OPTS[@]}" "$p" >/dev/null 2>&1; then
            echo "[apt][OK] $p"
        else
            echo "[apt][FAIL] $p"
        fi
    done
fi
okc=0; miss=0
for p in "${PKGS[@]}"; do
    if dpkg-query -W -f='${Status}\n' "$p" 2>/dev/null | grep -q "install ok installed"; then
        okc=$((okc+1))
    else
        miss=$((miss+1)); echo "[apt][MISS] $p"
    fi
done
echo "[apt] terpasang=$okc gagal=$miss total=${#PKGS[@]}"
EOS_APT
    pdist bash "$TMP_WORK/in_apt.sh" "$TMP_WORK/apt.list" || warn "Tahap apt melaporkan error (lihat log di atas)"
elif pdist sh -c 'command -v apk >/dev/null 2>&1'; then
    say "Distro berbasis Alpine terdeteksi; memakai apk"
    cat > "$TMP_WORK/in_apk.sh" <<'EOS_APK'
#!/bin/sh
set -u
LIST="$1"
apk update >/dev/null 2>&1 || true
okc=0; miss=0
while IFS= read -r p; do
    [ -z "$p" ] && continue
    case "$p" in
        python3-pip) ap="py3-pip" ;;
        python3-venv) ap="" ;;
        build-essential) ap="build-base" ;;
        libpq-dev) ap="postgresql-dev" ;;
        libpcap-dev) ap="libpcap-dev" ;;
        ruby-dev) ap="ruby-dev" ;;
        libssl-dev) ap="openssl-dev" ;;
        zlib1g-dev) ap="zlib-dev" ;;
        libcurl4-openssl-dev) ap="curl-dev" ;;
        libxml2-dev) ap="libxml2-dev" ;;
        libxslt1-dev) ap="libxslt-dev" ;;
        libjpeg-dev) ap="libjpeg-turbo-dev" ;;
        libfreetype-dev) ap="freetype-dev" ;;
        pkg-config) ap="pkgconf" ;;
        openjdk-21-jre-headless) ap="openjdk21-jre-headless" ;;
        golang-go) ap="go" ;;
        ttyd) ap="" ;;
        ffuf|gobuster|whatweb|dirb|wfuzz|openssh-client|bettercap|hping3|masscan|aircrack-ng|radare2) ap="" ;;
        *) ap="$p" ;;
    esac
    if [ -z "$ap" ]; then
        echo "[apk][WARN] $p tidak tersedia sebagai paket apk; dilewati"
        miss=$((miss+1)); continue
    fi
    if apk info -e "$ap" >/dev/null 2>&1 || apk add --no-cache --quiet "$ap" >/dev/null 2>&1; then
        okc=$((okc+1)); echo "[apk][OK] $p ($ap)"
    else
        miss=$((miss+1)); echo "[apk][FAIL] $p ($ap)"
    fi
done < "$LIST"
echo "[apk] terpasang=$okc gagal=$miss"
EOS_APK
    pdist sh "$TMP_WORK/in_apk.sh" "$TMP_WORK/apt.list" || warn "Tahap apk melaporkan error"
else
    warn "Tidak menemukan apt-get maupun apk di dalam $DISTRO; tahap paket dilewati"
fi

# ------------------------------------------------------------------
# 6. Paket pip (ke /opt/azura-venv, lalu console-script di-symlink)
# ------------------------------------------------------------------
say "== [4/10] Paket pip di dalam $DISTRO =="
cat > "$TMP_WORK/in_pip.sh" <<'EOS_PIP'
#!/bin/sh
set -u
export PIP_DISABLE_PIP_VERSION_CHECK=1
LIST="$1"
VENV=/opt/azura-venv
PIP="$VENV/bin/pip"

if [ ! -x "$VENV/bin/python" ]; then
    if python3 -m venv "$VENV" >/dev/null 2>&1; then
        echo "[pip] venv dibuat di $VENV"
    else
        rm -rf "$VENV" 2>/dev/null || true
        if python3 -m venv --without-pip "$VENV" >/dev/null 2>&1 \
           && curl -fsSL -m 90 https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py \
           && "$VENV/bin/python" /tmp/get-pip.py --quiet >/dev/null 2>&1; then
            echo "[pip] venv tanpa pip dibuat + get-pip.py"
        else
            echo "[pip][WARN] gagal membuat venv; fallback ke pip sistem"
        fi
    fi
fi

if [ -x "$PIP" ]; then
    "$PIP" install --quiet --no-input --upgrade pip >/dev/null 2>&1 || true
else
    PIP="pip3"
    echo "[pip][WARN] memakai pip3 sistem"
fi

run_pip() {
    "$PIP" install --quiet --no-input --disable-pip-version-check "$@" >/dev/null 2>&1 && return 0
    "$PIP" install --quiet --no-input --disable-pip-version-check --break-system-packages "$@" >/dev/null 2>&1 && return 0
    return 1
}

pip_try() {
    label="$1"; shift
    for pkg in "$@"; do
        if run_pip "$pkg"; then echo "[pip][OK] $label <- $pkg"; return 0; fi
    done
    echo "[pip][WARN] $label gagal via: $*"
    return 1
}

cmd_for() {
    case "$1" in
        sherlock-project) echo "sherlock" ;;
        maigret)          echo "maigret" ;;
        holehe)           echo "holehe" ;;
        ignorant)         echo "ignorant" ;;
        social-analyzer)  echo "social-analyzer" ;;
        emailharvester)   echo "emailharvester" ;;
        toutatis)         echo "toutatis" ;;
        theHarvester)     echo "theHarvester" ;;
        spiderfoot)       echo "spiderfoot" ;;
        ghunt)            echo "ghunt" ;;
        blackbird)        echo "blackbird" ;;
        xsser)            echo "xsser" ;;
        sqlmap)           echo "sqlmap" ;;
        *)                echo "$1" ;;
    esac
}

make_py_wrapper() {
    cmd="$1"; script="$2"
    [ -f "$script" ] || return 1
    if [ -x "$VENV/bin/python" ]; then
        printf '#!/bin/sh\nexec %s/bin/python %s "$@"\n' "$VENV" "$script" > "/usr/local/bin/$cmd"
    else
        printf '#!/bin/sh\nexec python3 %s "$@"\n' "$script" > "/usr/local/bin/$cmd"
    fi
    chmod +x "/usr/local/bin/$cmd"
}

while IFS= read -r pkg; do
    [ -z "$pkg" ] && continue
    c="$(cmd_for "$pkg")"
    if command -v "$c" >/dev/null 2>&1; then
        echo "[pip][OK] $pkg (sudah ada: $c)"
        continue
    fi
    if [ "$pkg" = "sqlmap" ]; then
        echo "[pip][WARN] sqlmap belum ada dan bukan paket PyPI; mengandalkan apt"
        continue
    fi
    if pip_try "$pkg" "$pkg"; then
        continue
    fi
    case "$pkg" in
        emailharvester)
            pip_try "emailharvester" "EmailHarvester" || echo "[pip][FAIL] emailharvester" ;;
        social-analyzer)
            pip_try "social-analyzer" "social_analyzer" || echo "[pip][FAIL] social-analyzer" ;;
        theHarvester)
            if [ ! -d /root/theHarvester/.git ]; then
                timeout 180 git clone --depth 1 -q https://github.com/laramies/theHarvester.git /root/theHarvester >/dev/null 2>&1 || true
            fi
            if [ -f /root/theHarvester/pyproject.toml ] && run_pip /root/theHarvester; then
                echo "[pip][OK] theHarvester <- git repo"
            else
                echo "[pip][FAIL] theHarvester"
            fi ;;
        spiderfoot)
            if [ ! -d /root/spiderfoot/.git ]; then
                timeout 180 git clone --depth 1 -q https://github.com/smicallef/spiderfoot.git /root/spiderfoot >/dev/null 2>&1 || true
            fi
            if make_py_wrapper spiderfoot /root/spiderfoot/sf.py; then
                echo "[pip][OK] spiderfoot <- git repo"
            else
                echo "[pip][FAIL] spiderfoot"
            fi ;;
        blackbird)
            if [ ! -d /root/blackbird/.git ]; then
                timeout 180 git clone --depth 1 -q https://github.com/p1ngul1n0/blackbird.git /root/blackbird >/dev/null 2>&1 || true
            fi
            [ -f /root/blackbird/requirements.txt ] && run_pip -r /root/blackbird/requirements.txt || true
            if make_py_wrapper blackbird /root/blackbird/blackbird.py; then
                echo "[pip][OK] blackbird <- git repo"
            else
                echo "[pip][FAIL] blackbird"
            fi ;;
        xsser)
            if [ ! -d /root/xsser/.git ]; then
                timeout 180 git clone --depth 1 -q https://github.com/epsylon/xsser.git /root/xsser >/dev/null 2>&1 || true
            fi
            [ -f /root/xsser/requirements.txt ] && run_pip -r /root/xsser/requirements.txt || true
            xs=""
            [ -f /root/xsser/xsser ] && xs=/root/xsser/xsser
            [ -z "$xs" ] && [ -f /root/xsser/xsser.py ] && xs=/root/xsser/xsser.py
            if [ -n "$xs" ] && make_py_wrapper xsser "$xs"; then
                echo "[pip][OK] xsser <- git repo"
            else
                echo "[pip][FAIL] xsser"
            fi ;;
        ghunt)
            if run_pip --no-deps ghunt; then
                echo "[pip][OK] ghunt (--no-deps)"
                for d in alive-progress autoslot beautifultable geopy humanize imagehash inflection jsonpickle packaging protobuf python-dateutil rich-argparse; do
                    run_pip "$d" || true
                done
                run_pip "httpx[http2]" || true
            else
                echo "[pip][FAIL] ghunt"
            fi ;;
        *)
            echo "[pip][MISS] $pkg" ;;
    esac
done < "$LIST"

# Symlink console-script dari venv ke /usr/local/bin
if [ -d "$VENV/bin" ]; then
    for bin in "$VENV"/bin/*; do
        [ -x "$bin" ] || continue
        name="$(basename "$bin")"
        case "$name" in
            python*|pip*|activate*|wheel|normalizer|idle*|pygmentize|chardetect|tqdm|httpx|flask|f2py*|numpy*|cur*|mako*|markdown*|publicsuffix*|harvest*|galeodes|ipwhois*|playwright) continue ;;
        esac
        if [ -e "/usr/local/bin/$name" ] && [ ! -L "/usr/local/bin/$name" ]; then
            continue
        fi
        ln -sf "$bin" "/usr/local/bin/$name" 2>/dev/null || true
    done
    # alias kapitalisasi yang umum dicari
    for pair in "emailharvester:EmailHarvester" "theHarvester:theharvester" "social-analyzer:social_analyzer"; do
        src="${pair%%:*}"; dst="${pair##*:}"
        if [ -x "/usr/local/bin/$src" ] && [ ! -e "/usr/local/bin/$dst" ]; then
            ln -sf "/usr/local/bin/$src" "/usr/local/bin/$dst" 2>/dev/null || true
        fi
    done
fi
echo "[pip] selesai"
EOS_PIP
pdist sh "$TMP_WORK/in_pip.sh" "$TMP_WORK/pip.list" || warn "Tahap pip melaporkan error (lihat log di atas)"

# ------------------------------------------------------------------
# 7. Tool Go (go install <module>@latest)
# ------------------------------------------------------------------
say "== [5/10] Tool Go di dalam $DISTRO =="
cat > "$TMP_WORK/in_go.sh" <<'EOS_GO'
#!/bin/sh
set -u
LIST="$1"
export PATH="/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/go/bin"
export GOBIN=/usr/local/bin GOPATH=/root/go GOCACHE=/root/.cache/go-build GOMAXPROCS=4
mkdir -p /root/go "$GOCACHE" 2>/dev/null || true
if ! command -v go >/dev/null 2>&1; then
    echo "[go][WARN] go tidak terpasang; tool Go dilewati"
    exit 0
fi
echo "[go] $(go version 2>/dev/null)"
while IFS=' ' read -r cmd module _rest; do
    [ -z "$cmd" ] && continue
    if command -v "$cmd" >/dev/null 2>&1; then
        echo "[go][OK] $cmd (sudah ada)"
        continue
    fi
    if [ -z "${module:-}" ]; then
        echo "[go][FAIL] $cmd (module kosong)"
        continue
    fi
    echo "[go] go install $module ..."
    if timeout 900 go install "$module" >"/tmp/azura-go-$cmd.log" 2>&1 && command -v "$cmd" >/dev/null 2>&1; then
        echo "[go][OK] $cmd <- $module"
    else
        tail -n 3 "/tmp/azura-go-$cmd.log" 2>/dev/null | sed "s/^/[go][log:$cmd] /" || true
        echo "[go][FAIL] $cmd <- $module"
    fi
done < "$LIST"
EOS_GO
pdist sh "$TMP_WORK/in_go.sh" "$TMP_WORK/go.list" || warn "Tahap go melaporkan error (lihat log di atas)"

# ------------------------------------------------------------------
# 8. Gem (wpscan)
# ------------------------------------------------------------------
say "== [6/10] Gem Ruby di dalam $DISTRO =="
cat > "$TMP_WORK/in_gem.sh" <<'EOS_GEM'
#!/bin/sh
set -u
LIST="$1"
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/local/gems/bin:/var/lib/gems/current/bin"
if ! command -v gem >/dev/null 2>&1; then
    echo "[gem][WARN] ruby/gem tidak tersedia; dilewati"
    exit 0
fi
while IFS= read -r g; do
    [ -z "$g" ] && continue
    if command -v "$g" >/dev/null 2>&1; then
        echo "[gem][OK] $g (sudah ada)"
        continue
    fi
    echo "[gem] gem install $g ..."
    if timeout 600 gem install "$g" --no-document --quiet >"/tmp/azura-gem-$g.log" 2>&1 \
       || timeout 600 gem install "$g" --no-document --quiet --user-install >>"/tmp/azura-gem-$g.log" 2>&1; then
        if ! command -v "$g" >/dev/null 2>&1; then
            gbin="$(find /var/lib/gems /usr/local/lib/ruby /usr/lib/ruby /root/.local/share/gem -type f -name "$g" 2>/dev/null | head -n 1)"
            [ -n "$gbin" ] && ln -sf "$gbin" "/usr/local/bin/$g"
        fi
        if command -v "$g" >/dev/null 2>&1; then
            echo "[gem][OK] $g"
        else
            echo "[gem][FAIL] $g (binary tidak ditemukan)"
        fi
    else
        tail -n 3 "/tmp/azura-gem-$g.log" 2>/dev/null | sed "s/^/[gem][log] /" || true
        echo "[gem][FAIL] $g"
    fi
done < "$LIST"
EOS_GEM
pdist sh "$TMP_WORK/in_gem.sh" "$TMP_WORK/gem.list" || warn "Tahap gem melaporkan error (lihat log di atas)"

# ------------------------------------------------------------------
# 9. Git repos (commix, router-sploit, wifite2) -> /root/<nama>
# ------------------------------------------------------------------
say "== [7/10] Repo git di dalam $DISTRO =="
cat > "$TMP_WORK/in_git.sh" <<'EOS_GIT'
#!/bin/sh
set -u
LIST="$1"
while IFS=' ' read -r name url _rest; do
    [ -z "$name" ] && continue
    [ -z "${url:-}" ] && { echo "[git][FAIL] $name (url kosong)"; continue; }
    dir="/root/$name"
    if [ -d "$dir/.git" ]; then
        if timeout 90 git -C "$dir" pull --ff-only -q >/dev/null 2>&1; then
            echo "[git][OK] $name (diperbarui)"
        else
            echo "[git][OK] $name (sudah ada)"
        fi
    elif [ -d "$dir" ]; then
        echo "[git][WARN] $dir sudah ada tetapi bukan repo git; dilewati"
    else
        if timeout 240 git clone --depth 1 -q "$url" "$dir" >/dev/null 2>&1; then
            echo "[git][OK] $name <- $url"
        else
            echo "[git][FAIL] $name <- $url"
        fi
    fi
done < "$LIST"

VENV_PIP=/opt/azura-venv/bin/pip
VENV_PY=/opt/azura-venv/bin/python

make_wrap() {
    cmd="$1"; script="$2"; interp="${3:-python3}"
    [ -f "$script" ] || return 1
    printf '#!/bin/sh\nexec %s %s "$@"\n' "$interp" "$script" > "/usr/local/bin/$cmd"
    chmod +x "/usr/local/bin/$cmd"
    echo "[git][OK] wrapper $cmd -> $script ($interp)"
}

if [ -f /root/commix/commix.py ] && ! command -v commix >/dev/null 2>&1; then
    interp=python3
    [ -x "$VENV_PY" ] && interp="$VENV_PY"
    make_wrap commix /root/commix/commix.py "$interp" || true
fi
for f in /root/router-sploit/rsf.py /root/router-sploit/routersploit.py; do
    if [ -f "$f" ]; then
        interp=python3
        if [ -x "$VENV_PY" ]; then
            # RouterSploit butuh dependensi + pkg_resources (setuptools<81) + backport telnetlib di Python 3.13+
            "$VENV_PIP" install --quiet --no-input paramiko pysnmp pycryptodome standard-telnetlib "setuptools<81" >/dev/null 2>&1 \
                && echo "[git][OK] deps router-sploit terpasang di /opt/azura-venv" \
                || echo "[git][WARN] deps router-sploit gagal sebagian (dicatat)"
            interp="$VENV_PY"
        fi
        make_wrap rsf "$f" "$interp" || true
        make_wrap routersploit "$f" "$interp" || true
        break
    fi
done
if [ -d /root/wifite2 ]; then
    if [ -f /root/wifite2/Wifite.py ]; then
        make_wrap wifite /root/wifite2/Wifite.py python3 || true
    elif [ -f /root/wifite2/wifite.py ]; then
        make_wrap wifite /root/wifite2/wifite.py python3 || true
    fi
fi
if command -v photon >/dev/null 2>&1; then
    echo "[git][OK] photon (sudah ada)"
elif [ -f /root/photon/photon.py ] || [ -f /opt/azura-tools/Photon/photon.py ]; then
    photon_script=/root/photon/photon.py
    [ -f "$photon_script" ] || photon_script=/opt/azura-tools/Photon/photon.py
    photon_req="$(dirname "$photon_script")/requirements.txt"
    if [ -f "$photon_req" ] && [ -x "$VENV_PIP" ]; then
        "$VENV_PIP" install --quiet --no-input --disable-pip-version-check -r "$photon_req" >/dev/null 2>&1 \
            && echo "[git][OK] deps photon terpasang di /opt/azura-venv" \
            || echo "[git][WARN] deps photon gagal sebagian (dicatat)"
    fi
    interp=python3
    [ -x "$VENV_PY" ] && interp="$VENV_PY"
    make_wrap photon "$photon_script" "$interp" || true
fi
echo "[git] selesai"
EOS_GIT
pdist sh "$TMP_WORK/in_git.sh" "$TMP_WORK/git.list" || warn "Tahap git melaporkan error (lihat log di atas)"

# ------------------------------------------------------------------
# 10. Tool external: metasploit-framework + ghidra (SEMUA dipasang, tanpa terkecuali)
# ------------------------------------------------------------------
say "== [8/10] Tool external (framework / reverse engineering) =="
FREE_KB="$(df -Pk "$HOME_DIR" 2>/dev/null | awk 'NR==2 {print $4}' || echo 0)"
FREE_KB="${FREE_KB:-0}"
FREE_GB=$(( FREE_KB / 1024 / 1024 ))
say "Ruang bebas penyimpanan: ${FREE_GB} GB"

if [ "$SKIP_OPTIONAL" = "1" ]; then
    warn "AZURA_SKIP_OPTIONAL=1; tool external (metasploit-framework, ghidra) dilewati"
else
    # 10a. metasploit-framework
    if [ -s "$TMP_WORK/external-msf.list" ]; then
        if pdist bash -c 'command -v msfconsole >/dev/null 2>&1 || [ -x /opt/metasploit-framework/bin/msfconsole ]' >/dev/null 2>&1; then
            ok "metasploit-framework sudah terpasang"
            pdist bash -c 'if [ -x /opt/metasploit-framework/bin/msfconsole ] && [ ! -e /usr/local/bin/msfconsole ]; then ln -sf /opt/metasploit-framework/bin/msfconsole /usr/local/bin/msfconsole; fi' >/dev/null 2>&1 || true
        else
            say "Memasang metasploit-framework via installer Rapid7 (bisa lama) ..."
            if pdist bash -c 'curl -fsSL --retry 2 -m 180 https://install.metasploit.com -o /tmp/msf-install.sh && timeout 1800 bash /tmp/msf-install.sh </dev/null >/tmp/msf-install.log 2>&1'; then
                if pdist bash -c 'command -v msfconsole >/dev/null 2>&1 || [ -x /opt/metasploit-framework/bin/msfconsole ]' >/dev/null 2>&1; then
                    pdist bash -c 'if [ -x /opt/metasploit-framework/bin/msfconsole ] && [ ! -e /usr/local/bin/msfconsole ]; then ln -sf /opt/metasploit-framework/bin/msfconsole /usr/local/bin/msfconsole; fi' >/dev/null 2>&1 || true
                    ok "metasploit-framework terpasang"
                else
                    warn "metasploit-framework: installer selesai tetapi msfconsole tidak ditemukan (dicatat)"
                fi
            else
                warn "metasploit-framework gagal dipasang via Rapid7 installer (dicatat)"
            fi
        fi
    fi
    # 10b. ghidra (release GitHub + JDK 21; fallback salinan lokal dari Termux)
    if grep -qx 'ghidra' "$TMP_WORK/external-other.list" 2>/dev/null; then
        if pdist bash -c 'command -v ghidra >/dev/null 2>&1 || [ -f /opt/ghidra/ghidraRun ]' >/dev/null 2>&1; then
            ok "ghidra sudah terpasang"
            pdist bash -c 'if [ -f /opt/ghidra/ghidraRun ]; then chmod +x /opt/ghidra/ghidraRun /opt/ghidra/support/analyzeHeadless 2>/dev/null || true; [ -e /usr/local/bin/ghidra ] || ln -sf /opt/ghidra/ghidraRun /usr/local/bin/ghidra; fi' >/dev/null 2>&1 || true
        else
            say "Memasang ghidra (release GitHub + JDK 21) ..."
            cat > "$TMP_WORK/in_ghidra.sh" <<'EOS_GHIDRA'
#!/bin/bash
set -u
export DEBIAN_FRONTEND=noninteractive APT_LISTCHANGES_FRONTEND=none
if [ ! -d /opt/ghidra ] || ! command -v java >/dev/null 2>&1; then
    if command -v apt-get >/dev/null 2>&1; then
        apt-get install -y --no-install-recommends openjdk-21-jre-headless unzip >/dev/null 2>&1 \
            || apt-get install -y --no-install-recommends default-jre-headless unzip >/dev/null 2>&1 \
            || echo "[ghidra][WARN] paket JDK/unzip gagal dipasang; lanjut bila java sudah ada"
    fi
fi
if [ ! -d /opt/ghidra ]; then
    local_copy=/data/data/com.termux/files/home/ghidra_12.2_PUBLIC
    if [ -d "$local_copy" ]; then
        echo "[ghidra] menyalin salinan lokal $local_copy ke /opt/ghidra"
        cp -a "$local_copy" /opt/ghidra 2>/dev/null || rm -rf /opt/ghidra 2>/dev/null || true
    fi
fi
if [ ! -d /opt/ghidra ]; then
    zip_url="$(curl -fsSL -m 30 https://api.github.com/repos/NationalSecurityAgency/ghidra/releases/latest 2>/dev/null \
        | python3 -c 'import sys,json
try:
    d=json.load(sys.stdin)
    a=[x.get("browser_download_url","") for x in d.get("assets",[]) if x.get("name","").endswith(".zip")]
    print(a[0] if a else "")
except Exception:
    print("")' 2>/dev/null || true)"
    [ -z "$zip_url" ] && zip_url="https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261016.zip"
    echo "[ghidra] mengunduh $zip_url"
    rm -rf /tmp/azura-dl-ghidra /opt/ghidra-extract
    mkdir -p /tmp/azura-dl-ghidra /opt/ghidra-extract
    if timeout 1500 curl -fsSL --retry 2 -m 1200 "$zip_url" -o /tmp/azura-dl-ghidra/ghidra.zip \
       && unzip -qo /tmp/azura-dl-ghidra/ghidra.zip -d /opt/ghidra-extract; then
        gdir="$(find /opt/ghidra-extract -maxdepth 1 -type d -name 'ghidra_*' | head -1)"
        if [ -n "$gdir" ]; then mv "$gdir" /opt/ghidra; fi
    fi
    rm -rf /tmp/azura-dl-ghidra /opt/ghidra-extract
fi
if [ -d /opt/ghidra ]; then
    chmod +x /opt/ghidra/ghidraRun /opt/ghidra/support/analyzeHeadless 2>/dev/null || true
    ln -sf /opt/ghidra/ghidraRun /usr/local/bin/ghidra
    ln -sf /opt/ghidra/ghidraRun /usr/local/bin/ghidraRun
    ln -sf /opt/ghidra/support/analyzeHeadless /usr/local/bin/analyzeHeadless
    echo "[ghidra][OK] terpasang di /opt/ghidra"
else
    echo "[ghidra][FAIL] gagal memasang Ghidra (dicatat)"
fi
EOS_GHIDRA
            pdist bash "$TMP_WORK/in_ghidra.sh" || warn "Tahap ghidra melaporkan error (dicatat)"
            if pdist bash -c 'command -v ghidra >/dev/null 2>&1 || [ -f /opt/ghidra/ghidraRun ]' >/dev/null 2>&1; then
                pdist bash -c '[ -f /opt/ghidra/ghidraRun ] && { chmod +x /opt/ghidra/ghidraRun /opt/ghidra/support/analyzeHeadless 2>/dev/null || true; [ -e /usr/local/bin/ghidra ] || ln -sf /opt/ghidra/ghidraRun /usr/local/bin/ghidra; }' >/dev/null 2>&1 || true
                ok "ghidra terpasang"
            else
                warn "ghidra gagal dipasang (dicatat)"
            fi
        fi
    fi
fi

# ------------------------------------------------------------------
# 11. Salin / pastikan berkas aplikasi + izin
# ------------------------------------------------------------------
say "== [9/10] Berkas aplikasi =="
for f in server.py start-linux.sh requirements.txt tools-list.txt; do
    if [ -f "$APP_DIR/$f" ]; then
        ok "berkas siap: $APP_DIR/$f"
    else
        warn "berkas hilang: $APP_DIR/$f"
    fi
done
mkdir -p "$APP_DIR"
cp -f "$APP_DIR/start-linux.sh" "$HOME_DIR/start-linux.sh"
chmod +x "$HOME_DIR/start-linux.sh" "$APP_DIR/start-linux.sh" "$APP_DIR/setup.sh" 2>/dev/null || true
ok "launcher: $HOME_DIR/start-linux.sh"

# ------------------------------------------------------------------
# 12. Verifikasi tool di dalam distro
# ------------------------------------------------------------------
say "== [10/10] Verifikasi tool di dalam $DISTRO =="
cat > "$TMP_WORK/in_verify.sh" <<'EOS_VER'
#!/bin/sh
set -u
export PATH="/usr/local/go/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/go/bin:/var/lib/gems/current/bin"
check_one() {
    spec="$1"; found=""
    oldIFS="$IFS"; IFS='|'
    for cand in $spec; do
        if command -v "$cand" >/dev/null 2>&1; then found="$cand"; break; fi
    done
    IFS="$oldIFS"
    if [ -n "$found" ]; then echo "OK $spec"; else echo "MISS $spec"; fi
}
for spec in \
    nmap sqlmap nikto whatweb dirb wfuzz hydra john hashcat tcpdump git curl \
    wget jq openssl nc socat ssh ruby perl python3 \
    gem wpscan ffuf gobuster nuclei subfinder httpx amass dalfox \
    ttyd msfconsole radare2 bettercap masscan aircrack-ng hping3 ghidra \
    sherlock maigret holehe ignorant "social-analyzer|social_analyzer" \
    "emailharvester|EmailHarvester" toutatis "theHarvester|theharvester" \
    spiderfoot ghunt blackbird xsser photon commix "rsf|routersploit" wifite; do
    check_one "$spec"
done
EOS_VER

VERIFY_FILE="$TMP_WORK/verify.txt"
: > "$VERIFY_FILE"
pdist sh "$TMP_WORK/in_verify.sh" > "$VERIFY_FILE" 2>/dev/null || warn "Perintah verifikasi di dalam $DISTRO melaporkan error"

OK_COUNT=$(grep -c '^OK ' "$VERIFY_FILE" 2>/dev/null || true)
MISS_COUNT=$(grep -c '^MISS ' "$VERIFY_FILE" 2>/dev/null || true)
MISS_LIST=$(awk '$1 == "MISS" {printf "%s ", $2}' "$VERIFY_FILE" 2>/dev/null || true)
MISS_LIST="${MISS_LIST% }"

if [ -s "$VERIFY_FILE" ]; then
    while read -r st name; do
        case "$st" in
            OK)   ok "tool $name" ;;
            MISS) warn "tool $name TIDAK ditemukan" ;;
        esac
    done < "$VERIFY_FILE"
fi

# ------------------------------------------------------------------
# 13. Ringkasan + exit code
# ------------------------------------------------------------------
is_ok_tool() { grep -qE "^OK $1$" "$VERIFY_FILE" 2>/dev/null; }

CORE_FAIL=0
if is_ok_tool nmap; then ok "inti: nmap OK"; else warn "inti: nmap TIDAK OK"; CORE_FAIL=1; fi
if is_ok_tool sqlmap; then ok "inti: sqlmap OK"; else warn "inti: sqlmap TIDAK OK"; CORE_FAIL=1; fi
if is_ok_tool ttyd || command -v ttyd >/dev/null 2>&1; then ok "inti: ttyd OK"; else warn "inti: ttyd TIDAK OK"; CORE_FAIL=1; fi
if python3 -c 'import flask' >/dev/null 2>&1; then ok "inti: flask (Termux) OK"; else warn "inti: flask (Termux) TIDAK OK"; CORE_FAIL=1; fi
if [ -f "$APP_DIR/server.py" ] && [ -f "$HOME_DIR/start-linux.sh" ]; then ok "inti: server.py + start-linux.sh OK"; else warn "inti: server.py/start-linux.sh TIDAK OK"; CORE_FAIL=1; fi

STATUS="OK"
[ "$CORE_FAIL" -ne 0 ] && STATUS="GAGAL"

echo
echo "================ RINGKASAN AZURA LINUX v${AZURA_VERSION} ================"
echo " Waktu          : $(date '+%Y-%m-%d %H:%M:%S %z')"
echo " Versi          : $AZURA_VERSION"
echo " Distro         : $DISTRO"
echo " Tool OK        : $OK_COUNT"
echo " Tool MISS      : $MISS_COUNT"
echo " Daftar MISS    : ${MISS_LIST:-(tidak ada)}"
echo " Status inti    : $STATUS"
echo " Mulai aplikasi : bash ~/start-linux.sh"
echo " Dasbor Flask   : http://127.0.0.1:5000/"
echo " Terminal ttyd  : http://127.0.0.1:7681/"
echo " APK Android    : https://github.com/amf85656-coder/azura-linux-apk/releases/download/v2.0/AzuraLinux.apk"
echo " Log lengkap    : $LOG_FILE"
echo "======================================================="

if [ "$CORE_FAIL" -ne 0 ]; then
    fail "Komponen inti (nmap/sqlmap/ttyd/flask/server.py) belum lengkap. Cek log: $LOG_FILE"
    exit 1
fi
exit 0
