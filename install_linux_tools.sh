#!/usr/bin/env bash
# install_linux_tools.sh - Install semua tool Linux di dalam Ubuntu proot (idempotent, non-interaktif).
# Jalankan DI DALAM proot Ubuntu:
#   proot-distro login ubuntu -- bash /data/data/com.termux/files/home/azura-linux/install_linux_tools.sh

set -u

export DEBIAN_FRONTEND=noninteractive
export APT_LISTCHANGES_FRONTEND=none
export PIP_DISABLE_PIP_VERSION_CHECK=1
export GOBIN=/usr/local/bin
export GOPATH=/opt/go
export GOCACHE=/opt/go-cache
export GOMAXPROCS=2

LOG=/tmp/azura_tools_install.log
: > "$LOG"
exec >> "$LOG" 2>&1

echo "=== Azura Linux tools install start: $(date) ==="

APT_PKGS=(
    nmap sqlmap nikto hydra john hashcat whatweb dirb wfuzz tcpdump bettercap hping3
    masscan aircrack-ng radare2 socat netcat-openbsd openssh-client openssl curl wget jq
    python3-pip python3-venv golang-go ruby ruby-dev build-essential git libpcap-dev
    libssl-dev zlib1g-dev gobuster ffuf libcurl4-openssl-dev libxml2-dev libxslt1-dev
    pkg-config ca-certificates gnupg unzip openjdk-21-jre-headless
    libjpeg-dev libfreetype-dev
)

echo "--- [1/8] APT ---"
if ! apt-get update -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold; then
    echo "[WARN] apt-get update gagal; lanjut dengan cache yang ada"
fi
if apt-get install -y --no-install-recommends \
    -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
    "${APT_PKGS[@]}"; then
    echo "[OK] apt batch selesai"
else
    echo "[FAIL] apt batch gagal; mencoba per paket"
    for p in "${APT_PKGS[@]}"; do
        apt-get install -y --no-install-recommends \
            -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "$p" \
            && echo "[OK] apt $p" || echo "[FAIL] apt $p"
    done
fi

echo "--- [2/8] Python venv + dependencies ---"
VENV=/opt/azura-venv
if [ ! -x "$VENV/bin/python" ]; then
    python3 -m venv "$VENV" || echo "[FAIL] membuat venv"
fi
PIP="$VENV/bin/pip"
for p in requests beautifulsoup4 lxml dnspython tld termcolor colorama aiohttp rich pyyaml "pillow==11.3.0"; do
    "$PIP" install --quiet --no-input --disable-pip-version-check "$p" \
        && echo "[OK] pip dep $p" || echo "[FAIL] pip dep $p"
done

install_pip_tool() {
    label="$1"; shift
    for pkg in "$@"; do
        if "$PIP" install --quiet --no-input --disable-pip-version-check "$pkg"; then
            echo "[OK] pip $label ($pkg)"
            return 0
        fi
        echo "[WARN] pip $label via $pkg gagal"
    done
    echo "[FAIL] pip $label"
    return 1
}

echo "--- [3/8] Python OSINT/web tools ---"
install_pip_tool sherlock sherlock-project
install_pip_tool maigret maigret
install_pip_tool holehe holehe
# theHarvester & spiderfoot dipasang dari repo git di tahap [4/8] (paket PyPI theHarvester adalah placeholder 0.0.1).
# ghunt dipasang --no-deps karena pin pillow<11 bentrok dengan blackbird (pillow==11.3.0).
if [ ! -x "$VENV/bin/ghunt" ]; then
    if "$PIP" install --quiet --no-input --disable-pip-version-check --no-deps ghunt; then
        echo "[OK] pip ghunt (--no-deps)"
        for dep in alive-progress autoslot beautifultable geopy humanize imagehash inflection jsonpickle packaging protobuf python-dateutil rich-argparse; do
            "$PIP" install --quiet --no-input --disable-pip-version-check "$dep" \
                && echo "[OK] pip ghunt dep $dep" || echo "[FAIL] pip ghunt dep $dep"
        done
        "$PIP" install --quiet --no-input --disable-pip-version-check "httpx[http2]" \
            && echo "[OK] pip ghunt dep httpx[http2]" || echo "[FAIL] pip ghunt dep httpx[http2]"
    else
        echo "[FAIL] pip ghunt (--no-deps)"
    fi
else
    echo "[OK] ghunt sudah ada di venv"
fi
install_pip_tool ignorant ignorant
install_pip_tool social-analyzer social-analyzer social_analyzer
install_pip_tool emailharvester emailharvester EmailHarvester
install_pip_tool toutatis toutatis

echo "--- [4/8] Git clone tools (commix, photon, blackbird, xsser, theHarvester, spiderfoot) ---"
TOOLS_DIR=/opt/azura-tools
mkdir -p "$TOOLS_DIR"

clone_repo() {
    name="$1"; url="$2"; dir="$TOOLS_DIR/$1"
    if [ -d "$dir/.git" ]; then
        git -C "$dir" pull --ff-only --quiet && echo "[OK] git update $name" || echo "[WARN] git pull $name (pakai salinan ada)"
    elif [ -d "$dir" ]; then
        echo "[WARN] $dir sudah ada tetapi bukan repo git; tidak ditimpa"
    else
        git clone --depth 1 --quiet "$url" "$dir" && echo "[OK] git clone $name" || echo "[FAIL] git clone $name"
    fi
}

make_py_wrapper() {
    cmd="$1"; script="$2"
    if [ -f "$script" ]; then
        cat > "/usr/local/bin/$cmd" <<EOF
#!/bin/sh
exec $VENV/bin/python $script "\$@"
EOF
        chmod +x "/usr/local/bin/$cmd"
        echo "[OK] wrapper $cmd"
    else
        echo "[FAIL] script $script tidak ditemukan untuk wrapper $cmd"
    fi
}

clone_repo commix https://github.com/commixproject/commix.git
clone_repo Photon https://github.com/s0md3v/Photon.git
clone_repo blackbird https://github.com/p1ngul1n0/blackbird.git
clone_repo xsser https://github.com/epsylon/xsser.git
clone_repo theHarvester https://github.com/laramies/theHarvester.git
clone_repo spiderfoot https://github.com/smicallef/spiderfoot.git

for req in "$TOOLS_DIR/Photon/requirements.txt" "$TOOLS_DIR/blackbird/requirements.txt" "$TOOLS_DIR/xsser/requirements.txt" "$TOOLS_DIR/commix/requirements.txt"; do
    if [ -f "$req" ]; then
        "$PIP" install --quiet --no-input --disable-pip-version-check -r "$req" \
            && echo "[OK] pip requirements $req" || echo "[FAIL] pip requirements $req"
    fi
done
if [ -f "$TOOLS_DIR/theHarvester/pyproject.toml" ]; then
    "$PIP" install --quiet --no-input --disable-pip-version-check "$TOOLS_DIR/theHarvester" \
        && echo "[OK] pip install theHarvester repo" || echo "[FAIL] pip install theHarvester repo"
fi
if [ -d "$TOOLS_DIR/spiderfoot" ]; then
    "$PIP" install --quiet --no-input --disable-pip-version-check \
        adblockparser dnspython ExifRead CherryPy cherrypy-cors Mako beautifulsoup4 lxml netaddr \
        pysocks requests ipwhois ipaddr phonenumbers pygexf PyPDF2 python-whois secure pyOpenSSL \
        python-docx python-pptx networkx cryptography publicsuffixlist openpyxl pyyaml \
        && echo "[OK] pip deps spiderfoot" || echo "[FAIL] pip deps spiderfoot"
fi
make_py_wrapper commix "$TOOLS_DIR/commix/commix.py"
make_py_wrapper photon "$TOOLS_DIR/Photon/photon.py"
make_py_wrapper blackbird "$TOOLS_DIR/blackbird/blackbird.py"
if [ -f "$TOOLS_DIR/xsser/xsser.py" ]; then
    make_py_wrapper xsser "$TOOLS_DIR/xsser/xsser.py"
elif [ -f "$TOOLS_DIR/xsser/xsser" ]; then
    make_py_wrapper xsser "$TOOLS_DIR/xsser/xsser"
else
    echo "[FAIL] entrypoint xsser tidak ditemukan"
fi
make_py_wrapper spiderfoot "$TOOLS_DIR/spiderfoot/sf.py"

echo "--- [5/8] Symlink CLI Python ke /usr/local/bin ---"
for bin in "$VENV"/bin/*; do
    [ -x "$bin" ] || continue
    name="$(basename "$bin")"
    case "$name" in
        python*|pip*|activate*|wheel|normalizer|idle*|pygmentize|chardetect|tqdm|httpx) continue ;;
    esac
    if [ -e "/usr/local/bin/$name" ] && [ ! -L "/usr/local/bin/$name" ]; then
        echo "[WARN] /usr/local/bin/$name sudah ada (bukan symlink); dilewati"
    else
        ln -sf "$bin" "/usr/local/bin/$name"
        echo "[OK] symlink $name"
    fi
done
# Alias kapitalisasi yang umum
for pair in "emailharvester:EmailHarvester" "theHarvester:theharvester" "social-analyzer:social_analyzer"; do
    src="${pair%%:*}"; dst="${pair##*:}"
    if [ -x "/usr/local/bin/$src" ] && [ ! -e "/usr/local/bin/$dst" ]; then
        ln -sf "/usr/local/bin/$src" "/usr/local/bin/$dst"
        echo "[OK] alias $dst -> $src"
    fi
done

echo "--- [6/8] Ruby gem wpscan ---"
if [ -x /usr/local/bin/wpscan ] || [ -x /usr/bin/wpscan ]; then
    echo "[OK] wpscan sudah ada"
else
    if gem install wpscan --no-document --quiet; then
        echo "[OK] gem wpscan"
    else
        echo "[FAIL] gem wpscan"
    fi
fi
if ! command -v wpscan >/dev/null 2>&1; then
    wpbin="$(find /var/lib/gems /usr/local/lib/ruby /usr/lib/ruby -type f -name wpscan 2>/dev/null | head -1)"
    if [ -n "$wpbin" ]; then
        ln -sf "$wpbin" /usr/local/bin/wpscan
        echo "[OK] symlink wpscan -> $wpbin"
    fi
fi

echo "--- [7/8] Go tools (prebuilt arm64 release, fallback go install) ---"
install_go_release() {
    cmd="$1"; url="$2"; kind="$3"; module="$4"
    if [ -x "/usr/local/bin/$cmd" ] && [ ! -L "/usr/local/bin/$cmd" ]; then
        echo "[OK] $cmd sudah ada di /usr/local/bin"
        return 0
    fi
    if [ -L "/usr/local/bin/$cmd" ]; then
        rm -f "/usr/local/bin/$cmd"
    fi
    dir="/tmp/azura-dl-$cmd"
    mkdir -p "$dir/extract"
    if [ "$kind" = "zip" ]; then
        curl -fsSL --retry 2 -m 180 "$url" -o "$dir/pkg.zip" \
            && unzip -qo "$dir/pkg.zip" -d "$dir/extract"
    else
        curl -fsSL --retry 2 -m 180 "$url" -o "$dir/pkg.tar.gz" \
            && tar -xzf "$dir/pkg.tar.gz" -C "$dir/extract"
    fi
    bin="$(find "$dir/extract" -type f -name "$cmd" 2>/dev/null | head -1)"
    if [ -n "$bin" ]; then
        install -m 755 "$bin" "/usr/local/bin/$cmd"
        echo "[OK] go-release $cmd"
        return 0
    fi
    echo "[WARN] release $cmd gagal; fallback go install $module"
    if /usr/bin/go install "$module"; then
        if [ -x "/usr/local/bin/$cmd" ]; then
            echo "[OK] go-install $cmd"
            return 0
        fi
    fi
    echo "[FAIL] go $cmd"
    return 1
}

install_go_release nuclei "https://github.com/projectdiscovery/nuclei/releases/download/v3.11.1/nuclei_3.11.1_linux_arm64.zip" zip "github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest"
install_go_release subfinder "https://github.com/projectdiscovery/subfinder/releases/download/v2.17.0/subfinder_2.17.0_linux_arm64.zip" zip "github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest"
install_go_release httpx "https://github.com/projectdiscovery/httpx/releases/download/v1.13.1/httpx_1.13.1_linux_arm64.zip" zip "github.com/projectdiscovery/httpx/cmd/httpx@latest"
install_go_release amass "https://github.com/owasp-amass/amass/releases/download/v5.1.3/amass_linux_arm64.tar.gz" targz "github.com/owasp-amass/amass/v4/cmd/amass@latest"
install_go_release dalfox "https://github.com/hahwul/dalfox/releases/download/v3.3.0/dalfox-v3.3.0-linux-aarch64.tar.gz" targz "github.com/hahwul/dalfox/v2@latest"

echo "--- [8/8] Ghidra + dalfox apt gobtool check ---"
if [ ! -d /opt/ghidra ]; then
    if [ -d /data/data/com.termux/files/home/ghidra_12.2_PUBLIC ]; then
        cp -a /data/data/com.termux/files/home/ghidra_12.2_PUBLIC /opt/ghidra \
            && echo "[OK] salin Ghidra ke /opt/ghidra" || echo "[FAIL] salin Ghidra"
    else
        echo "[WARN] sumber Ghidra lokal tidak ada; mencoba unduh release"
        gh_url="$(curl -fsSL -m 30 https://github.com/NationalSecurityAgency/ghidra/releases/latest | grep -oE '/NationalSecurityAgency/ghidra/releases/download/[^"]+\.zip' | head -1)"
        if [ -n "$gh_url" ]; then
            mkdir -p /tmp/azura-dl-ghidra
            curl -fsSL --retry 2 -m 300 "https://github.com$gh_url" -o /tmp/azura-dl-ghidra/ghidra.zip \
                && unzip -qo /tmp/azura-dl-ghidra/ghidra.zip -d /opt/ghidra-extract
            gdir="$(find /opt/ghidra-extract -maxdepth 1 -type d -name 'ghidra_*' | head -1)"
            [ -n "$gdir" ] && ln -sfn "$gdir" /opt/ghidra
        fi
        [ -d /opt/ghidra ] && echo "[OK] Ghidra diunduh" || echo "[FAIL] Ghidra"
    fi
fi
if [ -d /opt/ghidra ]; then
    chmod +x /opt/ghidra/ghidraRun /opt/ghidra/support/analyzeHeadless 2>/dev/null || true
    ln -sf /opt/ghidra/ghidraRun /usr/local/bin/ghidra
    ln -sf /opt/ghidra/ghidraRun /usr/local/bin/ghidraRun
    ln -sf /opt/ghidra/support/analyzeHeadless /usr/local/bin/analyzeHeadless
    echo "[OK] wrapper ghidra, ghidraRun, analyzeHeadless"
else
    echo "[FAIL] Ghidra tidak terpasang"
fi

echo "=== Azura Linux tools install selesai: $(date) ==="
