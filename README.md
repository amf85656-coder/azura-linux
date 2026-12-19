# Azura Linux v2.0

Satu repo untuk install **semua tool Linux tanpa terkecuali** + Azura + terminal web di Termux lewat proot, dibungkus dengan APK Azura Linux.

Sekali clone (atau satu perintah `curl`), jalankan `setup.sh`, maka Flask dashboard (`:5000`), terminal web Linux (`ttyd :7681`), dan **46 tool Linux** (50 perintah/alias; total 54 cek verifikasi installer) langsung terpasang dan siap dipakai — termasuk framework berat seperti Metasploit dan Ghidra.

## Baru di v2.0

- **Semua tool terpasang tanpa terkecuali** — tidak ada lagi tool yang dilewati:
  - Tool yang sebelumnya belum ada di installer kini ikut dipasang: `whatweb`, `dirb`, `wfuzz`, `photon`, `ghidra`, `openssh-client`.
  - Tool yang sebelumnya "opsional jika muat" kini dipasang default: `metasploit-framework`, `radare2`, `bettercap`, `masscan`, `aircrack-ng`, `hping3`.
- `setup.sh` memverifikasi **54 cek tool** (`OK`/`MISS`) dan menulis ringkasan lengkap ke `~/azura-linux/install-log.txt`.
- `server.py` menampilkan versi **v2.0** dan `/api/linux-tools` menyertakan field `"version": "2.0"`.
- `ghidra` dipasang dari rilis GitHub resmi (Ghidra 12.2 + OpenJDK 21 + `unzip`), dengan fallback salinan lokal `~/ghidra_12.2_PUBLIC` bila ada.
- `photon` di-clone ke `/root/photon` (wrapper `/usr/local/bin/photon`) dengan dependensi pip di `/opt/azura-venv`.

## Prasyarat

- Termux dari F-Droid (bukan Play Store)
- Storage 4 GB free (disarankan lebih — Metasploit + Ghidra cukup besar)
- Android 8+ (minSdk 26 untuk APK)

## Install Sekali Jalan

```bash
pkg update -y && pkg install -y curl
curl -fsSL https://raw.githubusercontent.com/amf85656-coder/azura-linux/main/setup.sh -o ~/setup.sh
bash ~/setup.sh
```

Atau lewat clone repo:

```bash
pkg update -y && pkg install -y git curl
git clone https://github.com/amf85656-coder/azura-linux.git ~/azura-linux
cd ~/azura-linux && bash setup.sh
```

`setup.sh` bersifat non-interaktif dan idempotent (aman dijalankan berulang kali). Log lengkap dan ringkasan status ditulis ke `~/azura-linux/install-log.txt`.

## Menjalankan

```bash
bash ~/start-linux.sh
```

Perintah di atas menyalakan:

| Layanan | URL | Log |
|---|---|---|
| Dasbor Flask Azura | http://127.0.0.1:5000/ | `~/azura_linux.log` |
| Terminal web Linux (ttyd) | http://127.0.0.1:7681/ | `~/ttyd.log` |

URL juga ditulis ke `~/azura-linux/urls.txt` (dan `~/linux_urls.txt` untuk kompatibilitas APK).

Buka salah satu:

- Browser Android: `http://127.0.0.1:5000/`
- **APK Azura Linux** (WebView ke dasbor yang sama): [AzuraLinux.apk — Release v1.0](https://github.com/amf85656-coder/azura-linux-apk/releases/download/v1.0/AzuraLinux.apk) (repo: [azura-linux-apk](https://github.com/amf85656-coder/azura-linux-apk), package `com.r9k.azuralinux`)

## Isi repo

| Berkas | Fungsi |
|---|---|
| `setup.sh` | Installer satu-perintah v2.0: cek lingkungan Termux, pasang `proot-distro` + distro (ubuntu → debian → alpine), pasang paket apt (48), pip (13), Go (7), gem (1), git repo (4), external (2: metasploit-framework, ghidra), lalu salin berkas aplikasi dan verifikasi 54 cek tool. |
| `start-linux.sh` | Launcher: membaca distro dari `/tmp/azura-distro` (fallback `$PREFIX/tmp/azura-distro` / `~/azura-linux/.distro`), menyalakan `ttyd` (`:7681`) di dalam proot dan Flask `server.py` (`:5000`), menunggu 3 detik, mengecek HTTP kedua port, lalu menulis URL ke `~/azura-linux/urls.txt`. |
| `server.py` | Dasbor Flask v2.0 berisi 30 tool Azura + kategori **LINUX** (tile terminal ke `:7681`) + kategori **LINUX TOOLS** (46 tool Linux di dalam proot dengan overlay argumen dan streaming output SSE) + `GET /api/linux-tools` + `POST /api/run-linux`. |
| `requirements.txt` | Dependensi Python (Flask untuk dasbor + paket pendukung tool Azura/OSINT). |
| `tools-list.txt` | Daftar lengkap tool Linux yang di-install `setup.sh`, dikelompokkan per kategori: `# apt packages`, `# pip packages`, `# go tools`, `# ruby / gem`, `# git repos`, `# external`. |
| `README.md` | Panduan ini. |

## Daftar tool lengkap (v2.0 — semua terpasang)

### apt packages (48)

`nmap`, `nikto`, `sqlmap`, `whatweb`, `dirb`, `wfuzz`, `tcpdump`, `hydra`, `john`, `hashcat`, `git`, `curl`, `wget`, `jq`, `openssl`, `netcat-openbsd`, `socat`, `openssh-client`, `ruby`, `perl`, `python3`, `python3-pip`, `python3-venv`, `build-essential`, `libpcap-dev`, `libpq-dev`, `ruby-dev`, `libssl-dev`, `zlib1g-dev`, `libcurl4-openssl-dev`, `libxml2-dev`, `libxslt1-dev`, `libjpeg-dev`, `libfreetype-dev`, `pkg-config`, `gnupg`, `unzip`, `openjdk-21-jre-headless`, `golang-go`, `ca-certificates`, `ttyd`, `ffuf`, `gobuster`, `bettercap`, `hping3`, `masscan`, `aircrack-ng`, `radare2`.

### pip packages (13 — venv `/opt/azura-venv`, console script di-symlink ke `/usr/local/bin`)

`sherlock-project` (`sherlock`), `maigret`, `holehe`, `ignorant`, `social-analyzer` (`social_analyzer`), `emailharvester` (`EmailHarvester`), `toutatis`, `theHarvester` (`theharvester`), `spiderfoot`, `ghunt`, `blackbird`, `xsser`, dan `sqlmap` (disediakan via apt).

### go tools (7 — `go install <module>@latest`, dilewati bila binary sudah ada)

`ffuf`, `gobuster`, `nuclei`, `subfinder`, `httpx`, `amass`, `dalfox`.

### ruby / gem (1)

`wpscan`.

### git repos (4 — clone ke `/root/<nama>` + wrapper di `/usr/local/bin`)

`commix`, `router-sploit` (`rsf` / `routersploit`), `wifite2` (`wifite`), `photon`.

### external (2 — diunduh di luar apt/pip)

- `metasploit-framework` — installer resmi Rapid7 (`https://install.metasploit.com`), wrapper `msfconsole`.
- `ghidra` — rilis resmi GitHub (Ghidra 12.2, `ghidra_12.2_PUBLIC_20261016.zip`) + OpenJDK 21, dipasang di `/opt/ghidra`, perintah `ghidra`, `ghidraRun`, `analyzeHeadless`.

## Optimasi & fallback setup.sh

- Distro: `ubuntu` → fallback `debian` → fallback `alpine`; yang terpilih disimpan di `/tmp/azura-distro` (di Termux native `/tmp` tidak writable, jadi `setup.sh`/`start-linux.sh` memakai fallback `$PREFIX/tmp/azura-distro` dan `~/azura-linux/.distro`; dibaca oleh `start-linux.sh` dan `server.py`).
- Batch apt gagal → dicoba per paket; paket yang tetap gagal dicatat `[apt][FAIL]`.
- Pip: venv `/opt/azura-venv`; jika venv gagal, fallback `pip --break-system-packages`; paket dengan nama PyPI berbeda dicoba alias (`emailharvester` → `EmailHarvester`, dll); `theHarvester`/`spiderfoot`/`blackbird`/`xsser`/`ghunt` punya fallback clone repo / `--no-deps`.
- `router-sploit`: dependensi `paramiko`, `pysnmp`, `pycryptodome`, `standard-telnetlib`, `setuptools<81` dipasang ke `/opt/azura-venv`; wrapper `rsf`/`routersploit` memakai Python venv.
- `photon`: dependensi dari `requirements.txt` repo dipasang ke `/opt/azura-venv`; wrapper memakai Python venv.
- `ghidra`: memakai salinan lokal `~/ghidra_12.2_PUBLIC` bila ada; jika tidak, unduh rilis terbaru via GitHub API dengan fallback URL tetap Ghidra 12.2.
- Tool external tetap bisa dilewati secara eksplisit bila diinginkan: `AZURA_SKIP_OPTIONAL=1 bash ~/setup.sh` (default: semua dipasang tanpa terkecuali).
- Exit code: `0` bila komponen inti (nmap, sqlmap, ttyd, flask, `server.py`) OK; `1` bila gagal total.

## API dasbor

- `GET /api/linux-tools` — daftar 46 tool Linux di proot beserta status (`count`, `missing`, `status`, `version`).
- `POST /api/run-linux` — jalankan tool dengan streaming SSE. Body JSON: `{"tool":"nmap","args":"-sV 127.0.0.1"}`.

Contoh verifikasi:

```bash
curl -s -o /dev/null -w 'ttyd=%{http_code}\n' http://127.0.0.1:7681/
curl -s -o /dev/null -w 'flask=%{http_code}\n' http://127.0.0.1:5000/
curl -s http://127.0.0.1:5000/api/linux-tools | jq '.version, .count, .missing'
curl -N -X POST http://127.0.0.1:5000/api/run-linux \
  -H 'Content-Type: application/json' \
  -d '{"tool":"nmap","args":"--version"}'
```

## Log & troubleshooting

- Log setup + status akhir: `~/azura-linux/install-log.txt` (cari baris `[apt][FAIL]`, `[pip][FAIL]`, `[go][FAIL]`, `[gem][FAIL]`, `[git][FAIL]`, `[ghidra][FAIL]`, `MISS`, dan blok `RINGKASAN AZURA LINUX v2.0`).
- Log layanan: `~/ttyd.log`, `~/azura_linux.log`.
- Jalankan ulang `bash ~/setup.sh` kapan pun — tool yang sudah ada akan dilewati/diperbarui, tidak ada data pengguna yang dihapus.
- Jika `ttyd` di dalam distro tidak tersedia, `start-linux.sh` otomatis memakai `ttyd` Termux sebagai fallback dan mencatatnya di `~/azura_linux.log`.
- Jika proses Flask/ttyd lama masih berjalan di port yang sama, `start-linux.sh` memakai ulang proses tersebut (idempotent).

## APK Android

- Repositori APK: https://github.com/amf85656-coder/azura-linux-apk
- Rilis v1.0: https://github.com/amf85656-coder/azura-linux-apk/releases/download/v1.0/AzuraLinux.apk
- Package: `com.r9k.azuralinux`

APK memakai WebView native Kotlin dengan state machine `BOOT -> CONNECT -> DASHBOARD/OFFLINE` dan bridge `AndroidBridge`.

## Catatan akses

- Mode utama: **terminal-web** di perangkat yang sama melalui loopback `127.0.0.1` (port 7681 dan 5000).
- Fallback: pasang/konfigurasi `sshd` di dalam distro proot lalu sambungkan klien SSH.
- Jangan menjalankan `opencode` di port 7681 bersamaan dengan ttyd Linux; `opencode` tetap bisa dijalankan dari dalam sesi terminal Linux.

## Catatan etika

Tool di repo ini hanya untuk pengujian keamanan yang sah, riset, dan pembelajaran pada sistem yang Anda miliki atau punya izin tertulis. Penggunaan terhadap target tanpa izin melanggar hukum.
