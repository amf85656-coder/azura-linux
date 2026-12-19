# Azura Linux

Satu repo untuk install semua tools Linux + Azura + terminal web di Termux lewat proot, dibungkus dengan APK Azura Linux.

Sekali clone (atau satu perintah `curl`), jalankan `setup.sh`, maka Flask dashboard (`:5000`), terminal web Ubuntu (`ttyd :7681`), dan puluhan tool Linux (apt, pip, Go, gem, git) langsung terpasang dan siap dipakai.

## Prasyarat

- Termux dari F-Droid (bukan Play Store)
- Storage 4 GB free (metasploit opsional, lebih besar)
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
| Terminal web Ubuntu (ttyd) | http://127.0.0.1:7681/ | `~/ttyd.log` |

URL juga ditulis ke `~/azura-linux/urls.txt` (dan `~/linux_urls.txt` untuk kompatibilitas APK).

Buka salah satu:

- Browser Android: `http://127.0.0.1:5000/`
- **APK Azura Linux** (WebView ke dasbor yang sama): [AzuraLinux.apk — Release v1.0](https://github.com/amf85656-coder/azura-linux-apk/releases/download/v1.0/AzuraLinux.apk) (repo: [azura-linux-apk](https://github.com/amf85656-coder/azura-linux-apk), package `com.r9k.azuralinux`)

## Isi repo

| Berkas | Fungsi |
|---|---|
| `setup.sh` | Installer satu-perintah: cek lingkungan Termux, pasang `proot-distro` + distro (ubuntu → debian → alpine), pasang paket apt, pip, Go, gem, git, opsional, lalu salin berkas aplikasi dan verifikasi tool. |
| `start-linux.sh` | Launcher: membaca distro dari `/tmp/azura-distro` (fallback `$PREFIX/tmp/azura-distro` / `~/azura-linux/.distro`), menyalakan `ttyd` (`:7681`) di dalam proot dan Flask `server.py` (`:5000`), menunggu 3 detik, lalu mengecek HTTP kedua port dan menulis URL ke `~/azura-linux/urls.txt`. |
| `server.py` | Dasbor Flask berisi 30 tool Azura lama + kategori **LINUX** (tile terminal ke `:7681`) + kategori **LINUX TOOLS** (46 tool Linux di dalam proot dengan overlay argumen dan streaming output SSE). |
| `requirements.txt` | Dependensi Python (Flask untuk dasbor + paket pendukung tool Azura/OSINT). |
| `tools-list.txt` | Daftar tool Linux yang di-install `setup.sh`, dikelompokkan per kategori: `# apt packages`, `# pip packages`, `# go tools`, `# ruby / gem`, `# git repos`, `# opsional jika muat`. |
| `README.md` | Panduan ini. |

## Daftar tool (tools-list.txt)

- **apt packages** — `nmap`, `nikto`, `sqlmap`, `tcpdump`, `hydra`, `john`, `hashcat`, `git`, `curl`, `wget`, `jq`, `openssl`, `netcat-openbsd`, `socat`, `ruby`, `perl`, `python3`, `python3-pip`, `python3-venv`, `build-essential`, `libpcap-dev`, `libpq-dev`, plus `golang-go`, `ttyd`, `ffuf`, `gobuster`, `ca-certificates`.
- **pip packages** (di dalam venv `/opt/azura-venv`, lalu console script di-symlink ke `/usr/local/bin`) — `sherlock-project`, `maigret`, `holehe`, `ignorant`, `social-analyzer`, `emailharvester`, `toutatis`, `theHarvester`, `spiderfoot`, `ghunt`, `blackbird`, `xsser` (dan `sqlmap` dari apt).
- **go tools** — `ffuf`, `gobuster`, `nuclei`, `subfinder`, `httpx`, `amass`, `dalfox` (via `go install <module>@latest`; dilewati jika binary sudah ada).
- **ruby / gem** — `wpscan`.
- **git repos** (clone ke `/root/<nama>` di dalam distro + wrapper di `/usr/local/bin`) — `commix`, `router-sploit`, `wifite2`.
- **opsional jika muat** (hanya saat ruang bebas > 4 GB) — `metasploit-framework` (installer Rapid7), `radare2`, `bettercap`, `masscan`, `aircrack-ng`, `hping3`. Jika gagal, tahap ini dilewati dan dicatat di log (tidak menggagalkan setup).

## Optimasi & fallback setup.sh

- Distro: `ubuntu` → fallback `debian` → fallback `alpine`; yang terpilih disimpan di `/tmp/azura-distro` (di Termux native `/tmp` tidak writable, jadi `setup.sh`/`start-linux.sh` memakai fallback `$PREFIX/tmp/azura-distro` dan `~/azura-linux/.distro`; dibaca oleh `start-linux.sh` dan `server.py`).
- Batch apt gagal → dicoba per paket; paket yang tetap gagal dicatat `[apt][FAIL]`.
- Pip: venv `/opt/azura-venv`; jika venv gagal, fallback `pip --break-system-packages`; paket dengan nama PyPI berbeda dicoba alias (`emailharvester` → `EmailHarvester`, dll); `theHarvester`/`spiderfoot`/`blackbird`/`xsser`/`ghunt` punya fallback clone repo / `--no-deps`.
- Tool opsional: `AZURA_SKIP_OPTIONAL=1 bash ~/setup.sh` untuk melewati tahap opsional, atau `AZURA_OPTIONAL_MIN_GB=<GB>` untuk mengubah ambang ruang bebas (default 4).
- Exit code: `0` bila komponen inti (nmap, sqlmap, ttyd, flask, `server.py`) OK; `1` bila gagal total.

## API dasbor

- `GET /api/linux-tools` — daftar tool Linux di proot Ubuntu beserta status.
- `POST /api/run-linux` — jalankan tool dengan streaming SSE. Body JSON: `{"tool":"nmap","args":"-sV 127.0.0.1"}`.

Contoh verifikasi:

```bash
curl -s -o /dev/null -w 'ttyd=%{http_code}\n' http://127.0.0.1:7681/
curl -s -o /dev/null -w 'flask=%{http_code}\n' http://127.0.0.1:5000/
curl -s http://127.0.0.1:5000/api/linux-tools | jq '.count, .tools[0]'
curl -N -X POST http://127.0.0.1:5000/api/run-linux \
  -H 'Content-Type: application/json' \
  -d '{"tool":"nmap","args":"--version"}'
```

## Log & troubleshooting

- Log setup + status akhir: `~/azura-linux/install-log.txt` (cari baris `[apt][FAIL]`, `[pip][FAIL]`, `[go][FAIL]`, `[gem][FAIL]`, `[git][FAIL]`, `MISS`, dan blok `RINGKASAN AZURA LINUX`).
- Log layanan: `~/ttyd.log`, `~/azura_linux.log`.
- Jalankan ulang `bash ~/setup.sh` kapan pun — tool yang sudah ada akan dilewati/diperbarui, tidak ada data pengguna yang dihapus.
- Jika `ttyd` di dalam distro tidak tersedia, `start-linux.sh` otomatis memakai `ttyd` Termux sebagai fallback dan mencatatnya di `~/azura_linux.log`.

## APK Android

- Repositori APK: https://github.com/amf85656-coder/azura-linux-apk
- Rilis v1.0: https://github.com/amf85656-coder/azura-linux-apk/releases/download/v1.0/AzuraLinux.apk
- Package: `com.r9k.azuralinux`

APK memakai WebView native Kotlin dengan state machine `BOOT -> CONNECT -> DASHBOARD/OFFLINE` dan bridge `AndroidBridge`.

## Catatan akses

- Mode utama: **terminal-web** di perangkat yang sama melalui loopback `127.0.0.1` (port 7681 dan 5000).
- Fallback: pasang/konfigurasi `sshd` di dalam distro proot lalu sambungkan klien SSH.
- Jangan menjalankan `opencode` di port 7681 bersamaan dengan ttyd Ubuntu; `opencode` tetap bisa dijalankan dari dalam sesi terminal Linux.

## Catatan etika

Tool di repo ini hanya untuk pengujian keamanan yang sah, riset, dan pembelajaran pada sistem yang Anda miliki atau punya izin tertulis. Penggunaan terhadap target tanpa izin melanggar hukum.
