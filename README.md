# Azura Linux

Dashboard Flask Azura + terminal web Ubuntu (proot-distro + ttyd) untuk Termux Android.

## Komponen

- **Flask dashboard** — `server.py`, port `5000`, 30 modul Azura lama + kategori **LINUX** (tile **Terminal Linux** ke `http://127.0.0.1:7681/`) + kategori **LINUX TOOLS** (46 tool Linux di dalam proot Ubuntu dengan overlay run/args dan streaming SSE).
- **API Linux** — `GET /api/linux-tools` (daftar tool di proot Ubuntu dengan status `OK`) dan `POST /api/run-linux` payload `{"tool":"nmap","args":"-sV 127.0.0.1"}` (streaming SSE via `proot-distro login ubuntu -- bash -c ...`).
- **Terminal web** — `ttyd` di dalam Ubuntu proot, port `7681`.
- **Launcher** — `start-linux.sh` menyalakan ttyd dan Flask sekaligus, log Flask ke `~/azura_linux.log`, URL akses ke `~/linux_urls.txt`, lalu memverifikasi HTTP 200.
- **Tool Linux** — `install_linux_tools.sh` memasang nmap, sqlmap, nikto, nuclei, gobuster, ffuf, commix, dalfox, wpscan, hydra, john, hashcat, metasploit-framework, amass, subfinder, httpx, whatweb, dirb, wfuzz, seluruh tool OSINT, tcpdump, bettercap, hping3, masscan, aircrack-ng, radare2, ghidra, socat, netcat, OpenSSH, OpenSSL, curl, wget, jq (idempotent, non-interaktif).
- **Setup** — `setup.sh` menyiapkan dependensi Termux, Ubuntu, ttyd, tool Linux, dan menyalin/mengunduh `server.py`, `install_linux_tools.sh`, `start-linux.sh`.

## Instalasi di Termux

```bash
curl -fsSL https://raw.githubusercontent.com/amf85656-coder/azura-linux/main/setup.sh -o ~/setup-azura-linux.sh
bash ~/setup-azura-linux.sh
bash ~/start-linux.sh
```

Verifikasi:

```bash
curl -s -o /dev/null -w 'ttyd=%{http_code}\n' http://127.0.0.1:7681/
curl -s -o /dev/null -w 'flask=%{http_code}\n' http://127.0.0.1:5000/
curl -s http://127.0.0.1:5000/api/linux-tools | jq '.count, .tools[0]'
curl -N -X POST http://127.0.0.1:5000/api/run-linux \
  -H 'Content-Type: application/json' \
  -d '{"tool":"nmap","args":"--version"}'
```

## APK Android

- Repositori APK: https://github.com/amf85656-coder/azura-linux-apk
- Rilis v1.0: https://github.com/amf85656-coder/azura-linux-apk/releases/download/v1.0/AzuraLinux.apk
- Package: `com.r9k.azuralinux`

APK memakai WebView native Kotlin dengan state machine `BOOT -> CONNECT -> DASHBOARD/OFFLINE` dan bridge `AndroidBridge`.

## Catatan akses

- Mode utama: **terminal-web** di perangkat yang sama melalui loopback `127.0.0.1` (port 7681 dan 5000).
- Fallback: pasang/konfigurasi `sshd` di dalam Ubuntu proot lalu sambungkan klien SSH.
- Jangan menjalankan `opencode` di port 7681 bersamaan dengan ttyd Ubuntu; `opencode` tetap bisa dijalankan dari dalam sesi terminal Linux.
