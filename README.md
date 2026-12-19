# Azura Linux

Dashboard Flask Azura + terminal web Ubuntu (proot-distro + ttyd) untuk Termux Android.

## Komponen

- **Flask dashboard** — `server.py`, port `5000`, seluruh modul Azura + kategori **LINUX** dengan tile **Terminal Linux** (iframe layar penuh ke `http://127.0.0.1:7681/`).
- **Terminal web** — `ttyd` di dalam Ubuntu proot, port `7681`.
- **Launcher** — `start-linux.sh` menyalakan ttyd dan Flask sekaligus, lalu memverifikasi HTTP 200.
- **Setup** — `setup.sh` menyiapkan dependensi Termux, Ubuntu, ttyd, dan menyalin/mengunduh `server.py` + `start-linux.sh`.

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
