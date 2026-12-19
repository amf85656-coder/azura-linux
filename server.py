from flask import Flask, request, Response, render_template_string
import subprocess, threading, os, json, shlex

app = Flask(__name__)
AZURA_VERSION = "2.0"

# Terminal Linux (ttyd :7681) dan dasbor ini (:5000) dijalankan oleh ~/start-linux.sh.
# Server ini tidak lagi menjalankan ttyd/opencode otomatis agar port 7681 tidak bentrok.

WL = os.path.expanduser("~/.azura_wl.txt")
if not os.path.exists(WL):
    try:
        words = ["admin","login","api","backup","config","uploads","images","css","js",
                 "robots.txt","sitemap.xml",".git",".env","test","dev","panel","dashboard",
                 "wp-admin","wp-login.php","phpinfo.php","server-status",".htaccess",
                 "index.php","home","about","contact","user","users","account","signup",
                 "register","logout","admin.php","login.php","config.php","db","debug"]
        open(WL, "w").write("\n".join(words))
    except Exception:
        pass

TOOLS = {
    "sherlock":     "sherlock {t} --timeout 3",
    "maigret":      "maigret {t} --timeout 3",
    "holehe":       "holehe {t}",
    "ipinfo":       "curl -s ipinfo.io/{t}",
    "theharvester": "cd $HOME/theHarvester && PYTHONPATH=. python3 bin/theHarvester -d {t} -b all",
    "spiderfoot":   "python3 $HOME/spiderfoot/sf.py -s {t} -q",
    "amass":        "amass enum -d {t} -timeout 2",
    "subfinder":    "subfinder -d {t}",
    "httpx":        "httpx -silent -u {t}",
    "nmap":         "nmap -T4 -F --open {t}",
    "nmap_deep":    "nmap -T4 -p- --min-rate 1000 {t}",
    "tcpdump":      "timeout 15 tcpdump -i {t} -c 20 -n",
    "dos":          "ping -c 15 {t}",
    "nikto":        "nikto -h {t} -maxtime 60s",
    "sqlmap":       "sqlmap -u {t} --batch --threads 10 --level 1 --risk 1",
    "nuclei":       "nuclei -u {t} -rate-limit 100",
    "gobuster":     "gobuster dir -u {t} -w $HOME/.azura_wl.txt -t 50",
    "ffuf":         "ffuf -u {t} -w $HOME/.azura_wl.txt -mc 200,204,301,302,307,401,403 -s",
    "commix":       "python3 $HOME/commix/commix.py -u {t} --batch --level 1",
    "dalfox":       "dalfox url {t} --silence",
    "apktool":      "apktool d -f {t} -o $HOME/apktool_out",
}

def build_cmd(tool, target):
    tpl = TOOLS.get(tool)
    if not tpl:
        return None
    if tool == "ffuf" and "FUZZ" not in target:
        target = target.rstrip("/") + "/FUZZ"
    return tpl.replace("{t}", shlex.quote(target))

def _detect_distro():
    # Distro dipilih oleh setup.sh dan disimpan di /tmp/azura-distro.
    # Di Termux native /tmp tidak writable -> cek juga $PREFIX/tmp/azura-distro,
    # ~/azura-linux/.distro, dan env AZURA_DISTRO.
    prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
    home = os.path.expanduser("~")
    sources = [
        "/tmp/azura-distro",
        os.path.join(prefix, "tmp", "azura-distro"),
        os.path.join(home, "azura-linux", ".distro"),
        "env",
    ]
    for src in sources:
        try:
            if src == "env":
                d = os.environ.get("AZURA_DISTRO", "").strip().lower()
            else:
                with open(src) as f:
                    d = f.read().strip().lower()
        except Exception:
            d = ""
        if d in ("ubuntu", "debian", "alpine"):
            return d
    return "ubuntu"

DISTRO_NAME = _detect_distro()
LINUX_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

# Spesifikasi tool Linux yang berjalan DI DALAM proot Ubuntu.
# candidates = nama perintah yang dicek di dalam proot; yang pertama ditemukan dipakai.
LINUX_TOOL_SPECS = [
    # Web / exploit
    {"name": "nmap", "label": "Nmap", "candidates": ["nmap"], "category": "Web / Exploit", "icon": "radar", "ph": "-sV -T4 127.0.0.1",
     "description": "Pemindai port dan layanan jaringan pada host target.", "usage": "Contoh: -sV -T4 127.0.0.1"},
    {"name": "nikto", "label": "Nikto", "candidates": ["nikto"], "category": "Web / Exploit", "icon": "bug", "ph": "-h http://127.0.0.1:8080",
     "description": "Scanner kerentanan web server dan file/direktori sensitif.", "usage": "Contoh: -h http://127.0.0.1:8080"},
    {"name": "sqlmap", "label": "SQLmap", "candidates": ["sqlmap"], "category": "Web / Exploit", "icon": "db", "ph": "-u http://127.0.0.1:8080/?id=1 --batch",
     "description": "Deteksi dan eksploitasi SQL Injection secara otomatis.", "usage": "Contoh: -u http://127.0.0.1:8080/?id=1 --batch"},
    {"name": "nuclei", "label": "Nuclei", "candidates": ["nuclei"], "category": "Web / Exploit", "icon": "atom", "ph": "-u http://127.0.0.1:8080",
     "description": "Scanner kerentanan berbasis template komunitas.", "usage": "Contoh: -u http://127.0.0.1:8080"},
    {"name": "gobuster", "label": "Gobuster", "candidates": ["gobuster"], "category": "Web / Exploit", "icon": "folder", "ph": "dir -u http://127.0.0.1:8080 -w /usr/share/wordlists/dirb/common.txt",
     "description": "Brute-force direktori, file, DNS, dan virtual host.", "usage": "Contoh: dir -u http://127.0.0.1:8080 -w /usr/share/wordlists/dirb/common.txt"},
    {"name": "ffuf", "label": "FFUF", "candidates": ["ffuf"], "category": "Web / Exploit", "icon": "sliders", "ph": "-u http://127.0.0.1:8080/FUZZ -w /usr/share/wordlists/dirb/common.txt",
     "description": "Fuzzing web cepat dengan penanda FUZZ.", "usage": "Contoh: -u http://127.0.0.1:8080/FUZZ -w /usr/share/wordlists/dirb/common.txt"},
    {"name": "commix", "label": "Commix", "candidates": ["commix"], "category": "Web / Exploit", "icon": "terminal", "ph": "-u http://127.0.0.1:8080/?id=1 --batch",
     "description": "Penguji kerentanan command injection pada aplikasi web.", "usage": "Contoh: -u http://127.0.0.1:8080/?id=1 --batch"},
    {"name": "dalfox", "label": "Dalfox", "candidates": ["dalfox"], "category": "Web / Exploit", "icon": "code", "ph": "url http://127.0.0.1:8080",
     "description": "Scanner XSS modern berbasis Go.", "usage": "Contoh: url http://127.0.0.1:8080"},
    {"name": "wpscan", "label": "WPScan", "candidates": ["wpscan"], "category": "Web / Exploit", "icon": "hook", "ph": "--url http://127.0.0.1:8080 --enumerate vp",
     "description": "Scanner kerentanan WordPress.", "usage": "Contoh: --url http://127.0.0.1:8080 --enumerate vp"},
    {"name": "hydra", "label": "Hydra", "candidates": ["hydra"], "category": "Web / Exploit", "icon": "crosshair", "ph": "-h",
     "description": "Pemecah login online untuk berbagai protokol.", "usage": "Contoh: -l admin -P wordlist.txt ssh://127.0.0.1"},
    {"name": "john", "label": "John the Ripper", "candidates": ["john"], "category": "Web / Exploit", "icon": "mask", "ph": "--test",
     "description": "Password cracker offline serbaguna.", "usage": "Contoh: hash.txt --wordlist=wordlist.txt"},
    {"name": "hashcat", "label": "Hashcat", "candidates": ["hashcat"], "category": "Web / Exploit", "icon": "sliders", "ph": "--help",
     "description": "Password recovery/hash cracking berbasis GPU/CPU.", "usage": "Contoh: -m 0 -a 0 hash.txt wordlist.txt"},
    {"name": "metasploit-framework", "label": "Metasploit", "candidates": ["msfconsole"], "category": "Web / Exploit", "icon": "bomb", "ph": "-q -x 'version; exit'",
     "description": "Framework eksploitasi dan pengujian penetrasi.", "usage": "Contoh: -q -x 'version; exit'"},
    {"name": "amass", "label": "Amass", "candidates": ["amass"], "category": "Web / Exploit", "icon": "network", "ph": "enum -d example.com",
     "description": "Pemetaan aset dan enumerasi subdomain OWASP.", "usage": "Contoh: enum -d example.com"},
    {"name": "subfinder", "label": "Subfinder", "candidates": ["subfinder"], "category": "Web / Exploit", "icon": "search", "ph": "-d example.com",
     "description": "Enumerasi subdomain pasif.", "usage": "Contoh: -d example.com"},
    {"name": "httpx", "label": "httpx", "candidates": ["httpx"], "category": "Web / Exploit", "icon": "globe", "ph": "-u http://127.0.0.1:8080 -silent",
     "description": "Probe HTTP/HTTPS cepat untuk host dan URL.", "usage": "Contoh: -u http://127.0.0.1:8080 -silent"},
    {"name": "whatweb", "label": "WhatWeb", "candidates": ["whatweb"], "category": "Web / Exploit", "icon": "eye", "ph": "http://127.0.0.1:8080",
     "description": "Fingerprinting teknologi web server.", "usage": "Contoh: http://127.0.0.1:8080"},
    {"name": "dirb", "label": "Dirb", "candidates": ["dirb"], "category": "Web / Exploit", "icon": "folder", "ph": "http://127.0.0.1:8080",
     "description": "Scanner direktori web berbasis wordlist.", "usage": "Contoh: http://127.0.0.1:8080"},
    {"name": "wfuzz", "label": "Wfuzz", "candidates": ["wfuzz"], "category": "Web / Exploit", "icon": "sliders", "ph": "-c -z file,/usr/share/wordlists/dirb/common.txt http://127.0.0.1:8080/FUZZ",
     "description": "Fuzzing aplikasi web fleksibel.", "usage": "Contoh: -c -z file,/usr/share/wordlists/dirb/common.txt http://127.0.0.1:8080/FUZZ"},

    # OSINT
    {"name": "sherlock-project", "label": "Sherlock", "candidates": ["sherlock"], "category": "OSINT", "icon": "incognito", "ph": "username",
     "description": "Pencarian username di banyak situs/media sosial.", "usage": "Contoh: username"},
    {"name": "maigret", "label": "Maigret", "candidates": ["maigret"], "category": "OSINT", "icon": "mask", "ph": "username",
     "description": "Pencarian username dengan cakupan situs lebih luas.", "usage": "Contoh: username"},
    {"name": "holehe", "label": "Holehe", "candidates": ["holehe"], "category": "OSINT", "icon": "mail", "ph": "user@example.com",
     "description": "Cek email terdaftar di layanan populer.", "usage": "Contoh: user@example.com"},
    {"name": "theHarvester", "label": "theHarvester", "candidates": ["theHarvester", "theharvester"], "category": "OSINT", "icon": "wheat", "ph": "-d example.com -b all",
     "description": "Pengumpul email, subdomain, dan host dari sumber terbuka.", "usage": "Contoh: -d example.com -b all"},
    {"name": "spiderfoot", "label": "SpiderFoot", "candidates": ["spiderfoot", "sf"], "category": "OSINT", "icon": "spider", "ph": "-s 127.0.0.1",
     "description": "Otomasi OSINT dan pemetaan intelijen ancaman.", "usage": "Contoh: -s 127.0.0.1"},
    {"name": "ghunt", "label": "GHunt", "candidates": ["ghunt"], "category": "OSINT", "icon": "incognito", "ph": "--help",
     "description": "Investigasi akun Google berdasarkan email.", "usage": "Contoh: --help"},
    {"name": "ignorant", "label": "Ignorant", "candidates": ["ignorant"], "category": "OSINT", "icon": "pin", "ph": "--help",
     "description": "Cek apakah nomor telepon terdaftar di layanan tertentu.", "usage": "Contoh: --help"},
    {"name": "social-analyzer", "label": "Social Analyzer", "candidates": ["social-analyzer", "social_analyzer"], "category": "OSINT", "icon": "eye", "ph": "search --username username",
     "description": "Analisis profil dan jejak media sosial.", "usage": "Contoh: search --username username"},
    {"name": "emailharvester", "label": "EmailHarvester", "candidates": ["emailharvester", "EmailHarvester"], "category": "OSINT", "icon": "mail", "ph": "-d example.com",
     "description": "Pengumpul alamat email dari mesin pencari.", "usage": "Contoh: -d example.com"},
    {"name": "toutatis", "label": "Toutatis", "candidates": ["toutatis"], "category": "OSINT", "icon": "incognito", "ph": "--help",
     "description": "Pengumpul informasi akun Instagram.", "usage": "Contoh: -u username"},
    {"name": "blackbird", "label": "Blackbird", "candidates": ["blackbird"], "category": "OSINT", "icon": "search", "ph": "-u username",
     "description": "Pencarian akun berdasarkan username/email di banyak situs.", "usage": "Contoh: -u username"},
    {"name": "xsser", "label": "XSSer", "candidates": ["xsser"], "category": "OSINT", "icon": "bug", "ph": "--url http://127.0.0.1:8080",
     "description": "Framework deteksi dan eksploitasi XSS.", "usage": "Contoh: --url http://127.0.0.1:8080"},
    {"name": "photon", "label": "Photon", "candidates": ["photon"], "category": "OSINT", "icon": "globe", "ph": "-u http://127.0.0.1:8080",
     "description": "Crawler OSINT cepat untuk mengumpulkan data dari situs target.", "usage": "Contoh: -u http://127.0.0.1:8080"},

    # Network / RE
    {"name": "tcpdump", "label": "Tcpdump", "candidates": ["tcpdump"], "category": "Network / RE", "icon": "eye", "ph": "-i any -c 5",
     "description": "Sniffer dan analisis paket jaringan.", "usage": "Contoh: -i any -c 5"},
    {"name": "bettercap", "label": "Bettercap", "candidates": ["bettercap"], "category": "Network / RE", "icon": "network", "ph": "-eval 'net.probe on; sleep 2; quit'",
     "description": "Toolkit MITM, sniffing, dan reconnaissance jaringan.", "usage": "Contoh: -eval 'net.probe on; sleep 2; quit'"},
    {"name": "hping3", "label": "hping3", "candidates": ["hping3"], "category": "Network / RE", "icon": "bomb", "ph": "-S -c 3 127.0.0.1",
     "description": "Pengirim paket TCP/IP kustom untuk uji jaringan.", "usage": "Contoh: -S -c 3 127.0.0.1"},
    {"name": "masscan", "label": "Masscan", "candidates": ["masscan"], "category": "Network / RE", "icon": "radar", "ph": "127.0.0.1 -p80 --rate 100",
     "description": "Pemindai port berkecepatan tinggi.", "usage": "Contoh: 127.0.0.1 -p80 --rate 100"},
    {"name": "aircrack-ng", "label": "Aircrack-ng", "candidates": ["aircrack-ng"], "category": "Network / RE", "icon": "network", "ph": "--help",
     "description": "Audit keamanan jaringan Wi-Fi.", "usage": "Contoh: --help"},
    {"name": "radare2", "label": "Radare2", "candidates": ["radare2"], "category": "Network / RE", "icon": "cpu", "ph": "-v",
     "description": "Framework reverse engineering dan analisis biner.", "usage": "Contoh: -v"},
    {"name": "ghidra", "label": "Ghidra", "candidates": ["ghidra"], "category": "Network / RE", "icon": "brain", "ph": "--help",
     "description": "Suite reverse engineering NSA dengan decompiler.", "usage": "Contoh: analyzeHeadless /tmp/proj proj -import file.bin"},
    {"name": "socat", "label": "Socat", "candidates": ["socat"], "category": "Network / RE", "icon": "terminal", "ph": "-V",
     "description": "Relay dan manipulasi koneksi socket/pipe.", "usage": "Contoh: -V"},
    {"name": "netcat-openbsd", "label": "Netcat", "candidates": ["nc"], "category": "Network / RE", "icon": "terminal", "ph": "-h",
     "description": "Swiss-army knife TCP/IP untuk koneksi dan listener.", "usage": "Contoh: -l -p 4444"},
    {"name": "openssh-client", "label": "OpenSSH Client", "candidates": ["ssh"], "category": "Network / RE", "icon": "terminal", "ph": "-V",
     "description": "Klien SSH untuk akses jarak jauh/terowongan.", "usage": "Contoh: -V"},
    {"name": "openssl", "label": "OpenSSL", "candidates": ["openssl"], "category": "Network / RE", "icon": "code", "ph": "version",
     "description": "Toolkit kriptografi dan TLS.", "usage": "Contoh: version"},
    {"name": "curl", "label": "curl", "candidates": ["curl"], "category": "Network / RE", "icon": "globe", "ph": "-I http://127.0.0.1:5000/",
     "description": "Transfer data HTTP/HTTPS dan protokol lain.", "usage": "Contoh: -I http://127.0.0.1:5000/"},
    {"name": "wget", "label": "Wget", "candidates": ["wget"], "category": "Network / RE", "icon": "globe", "ph": "--spider http://127.0.0.1:5000/",
     "description": "Pengunduh file dari web/HTTP/FTP.", "usage": "Contoh: --spider http://127.0.0.1:5000/"},
    {"name": "jq", "label": "jq", "candidates": ["jq"], "category": "Network / RE", "icon": "sliders", "ph": "--version",
     "description": "Pemroses dan filter JSON baris perintah.", "usage": "Contoh: --version"},
]

def _all_linux_candidates():
    cmds = []
    for spec in LINUX_TOOL_SPECS:
        for c in spec["candidates"]:
            if c not in cmds:
                cmds.append(c)
    return cmds

def check_linux_tools():
    """Cek ketersediaan tool di dalam proot (hanya PATH Ubuntu, bukan Termux)."""
    cmds = _all_linux_candidates()
    loop = " ".join(shlex.quote(c) for c in cmds)
    script = (
        "export PATH=" + shlex.quote(LINUX_PATH) + "; "
        "for c in " + loop + "; do "
        "if command -v \"$c\" >/dev/null 2>&1; then echo \"OK $c\"; else echo \"MISS $c\"; fi; "
        "done"
    )
    try:
        out = subprocess.check_output(
            ["proot-distro", "login", DISTRO_NAME, "--", "bash", "-c", script],
            stderr=subprocess.STDOUT, text=True, timeout=45
        )
    except Exception as e:
        return [], cmds, str(e)
    found = set()
    for line in out.splitlines():
        if line.startswith("OK "):
            found.add(line[3:].strip())
    tools = []
    missing = []
    for spec in LINUX_TOOL_SPECS:
        cmd = next((c for c in spec["candidates"] if c in found), None)
        if cmd:
            tools.append({
                "name": spec["name"], "label": spec["label"], "command": cmd,
                "category": spec["category"], "icon": spec["icon"], "ph": spec["ph"],
                "description": spec["description"], "usage": spec["usage"], "status": "OK"
            })
        else:
            missing.append(spec["name"])
    return tools, missing, None

def resolve_linux_tool(tool):
    """Kembalikan (spec, actual_command) untuk tool yang diizinkan, atau (None, None)."""
    t = (tool or "").strip()
    if not t:
        return None, None
    for spec in LINUX_TOOL_SPECS:
        if t == spec["name"] or t == spec["label"] or t in spec["candidates"]:
            return spec, t if t in spec["candidates"] else spec["candidates"][0]
    low = t.lower()
    for spec in LINUX_TOOL_SPECS:
        if low == spec["name"].lower() or low == spec["label"].lower():
            return spec, spec["candidates"][0]
    return None, None

HTML = r'''
<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>AZURA // Termux Arsenal v2.0</title>
<style>
:root{--bg:#04070a;--g:#00ff9c;--c:#00d9ff;--p:#ff2d75;--a:#ffb020;--r:#ff3b4e;--line:rgba(0,255,156,.16)}
*{box-sizing:border-box;margin:0;padding:0}
html,body{min-height:100%;background:var(--bg);color:#cfe5dc;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;overflow-x:hidden}
body{position:relative;padding-bottom:40px}
body::before{content:"";position:fixed;inset:0;z-index:0;pointer-events:none;background:radial-gradient(900px 500px at 50% -10%,rgba(0,255,156,.12),transparent 60%),radial-gradient(700px 400px at 100% 30%,rgba(0,217,255,.07),transparent 60%)}
.bg-grid{position:fixed;inset:0;z-index:0;pointer-events:none;background-image:linear-gradient(var(--line) 1px,transparent 1px),linear-gradient(90deg,var(--line) 1px,transparent 1px);background-size:42px 42px;-webkit-mask-image:radial-gradient(ellipse at 50% 8%,#000 12%,transparent 72%);mask-image:radial-gradient(ellipse at 50% 8%,#000 12%,transparent 72%);opacity:.5;animation:gridPan 20s linear infinite}
@keyframes gridPan{to{background-position:42px 42px,42px 42px}}
.bg-scan{position:fixed;left:0;right:0;top:-30%;height:40%;z-index:0;pointer-events:none;background:linear-gradient(to bottom,transparent,rgba(0,255,156,.06),transparent);animation:scan 7s linear infinite}
@keyframes scan{from{transform:translateY(0)}to{transform:translateY(380%)}}
.wrap{position:relative;z-index:2;max-width:760px;margin:0 auto;padding:12px 16px 0}

.view{display:none}
.view.active{display:block;animation:viewIn .28s ease-out}
@keyframes viewIn{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}

.hero{display:flex;flex-direction:column;align-items:center;gap:12px;padding:16px 6px 8px;text-align:center}
.logo-wide{width:min(92vw,360px);filter:drop-shadow(0 0 18px rgba(0,255,156,.22));animation:floaty 5s ease-in-out infinite}
@keyframes floaty{0%,100%{transform:translateY(0)}50%{transform:translateY(-4px)}}
.logo-wide svg{width:100%;height:auto;display:block;overflow:visible}
.title-box{text-align:center}
.glitch{position:relative;display:inline-block;font-family:"Courier New",monospace;font-size:clamp(26px,7vw,38px);font-weight:900;letter-spacing:.18em;color:#fff;line-height:1;text-shadow:0 0 6px var(--g),0 0 18px rgba(0,255,156,.6),0 0 40px rgba(0,255,156,.35)}
.glitch::before,.glitch::after{content:attr(data-text);position:absolute;left:0;top:0;width:100%;overflow:hidden;pointer-events:none}
.glitch::before{color:var(--p);text-shadow:0 0 8px var(--p);clip-path:polygon(0 0,100% 0,100% 46%,0 46%);animation:g1 3.2s steps(2) infinite}
.glitch::after{color:var(--c);text-shadow:0 0 8px var(--c);clip-path:polygon(0 54%,100% 54%,100% 100%,0 100%);animation:g2 2.6s steps(2) infinite}
@keyframes g1{0%,88%,100%{transform:translate(0)}90%{transform:translate(-2px,1px)}94%{transform:translate(2px,-1px)}}
@keyframes g2{0%,84%,100%{transform:translate(0)}88%{transform:translate(2px,1px)}92%{transform:translate(-2px,-1px)}}
.sub{margin-top:6px;font-family:"Courier New",monospace;font-size:9px;letter-spacing:.3em;text-transform:uppercase;color:var(--g);opacity:.9}
.cursor{display:inline-block;width:7px;height:11px;margin-left:6px;background:var(--g);vertical-align:middle;box-shadow:0 0 8px var(--g);animation:cursor 1s steps(2) infinite}
@keyframes cursor{50%{opacity:0}}

.chips{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin:4px 0 14px}
.chip{display:inline-flex;align-items:center;gap:7px;font-family:"Courier New",monospace;font-size:9px;letter-spacing:.16em;text-transform:uppercase;color:#9fb8ae;padding:6px 10px;border-radius:6px;border:1px solid rgba(0,255,156,.18);background:rgba(0,15,10,.5)}
.chip .dot{width:6px;height:6px;border-radius:50%;background:var(--g);box-shadow:0 0 8px var(--g);animation:blink 2s infinite}
@keyframes blink{50%{opacity:.35}}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px}
.stat{position:relative;text-align:center;padding:12px 6px 10px;border-radius:12px;background:linear-gradient(160deg,rgba(8,24,18,.85),rgba(3,8,7,.92));border:1px solid rgba(0,255,156,.18);overflow:hidden}
.stat::before{content:"";position:absolute;left:0;right:0;top:0;height:2px;background:linear-gradient(90deg,transparent,var(--g),transparent);opacity:.9}
.stat .num{font-family:"Courier New",monospace;font-size:26px;font-weight:900;line-height:1;color:var(--g)}
.stat .lbl{margin-top:6px;font-family:"Courier New",monospace;font-size:8px;letter-spacing:.22em;text-transform:uppercase;color:#8fa79d}

.cat-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin-top:6px}
@media (min-width:560px){.cat-grid{grid-template-columns:repeat(3,1fr)}}
.cat-box{position:relative;display:flex;flex-direction:column;align-items:flex-start;gap:10px;padding:14px 12px 12px;border-radius:14px;border:1px solid rgba(0,255,156,.2);background:linear-gradient(160deg,rgba(8,24,18,.85),rgba(3,8,7,.94));color:#cfe5dc;cursor:pointer;text-align:left;font:inherit;overflow:hidden;-webkit-tap-highlight-color:transparent;transition:transform .14s ease,border-color .2s ease,box-shadow .25s ease}
.cat-box::before{content:"";position:absolute;inset:-40%;background:linear-gradient(115deg,transparent 42%,rgba(0,255,156,.14) 50%,transparent 58%);transform:translateX(-100%);transition:transform .6s ease;pointer-events:none}
.cat-box:active::before{transform:translateX(100%)}
.cat-box:active{transform:scale(.97)}
.cat-box .top{display:flex;align-items:center;gap:10px;width:100%}
.cat-badge{width:32px;height:32px;flex:0 0 32px;display:grid;place-items:center;border-radius:9px;border:1px solid rgba(0,255,156,.4);background:rgba(0,25,18,.7);color:var(--g)}
.cat-badge svg{width:18px;height:18px}
.cat-title{font-family:"Courier New",monospace;font-size:12px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:var(--g);line-height:1.2;flex:1}
.cat-meta{width:100%;display:flex;align-items:center;gap:8px;font-family:"Courier New",monospace;font-size:8px;letter-spacing:.14em;text-transform:uppercase;color:#7f978d}
.cat-count{font-size:9px;color:#8fa79d;padding:2px 6px;border-radius:4px;border:1px solid rgba(0,255,156,.22);background:rgba(0,15,10,.6)}

.cat-top{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin:16px 0 14px;padding-bottom:12px;border-bottom:1px solid rgba(0,255,156,.16)}
.back-btn{padding:8px 12px;border:1px solid rgba(0,255,156,.35);border-radius:8px;background:rgba(0,20,10,.6);color:var(--g);font-family:"Courier New",monospace;font-size:10px;font-weight:700;letter-spacing:.14em;cursor:pointer;-webkit-tap-highlight-color:transparent}
.back-btn:active{background:rgba(0,255,156,.15);box-shadow:0 0 14px rgba(0,255,156,.3)}
.cat-headline{display:flex;align-items:center;gap:10px;flex:1;min-width:0}
.cat-name-big{font-family:"Courier New",monospace;font-size:16px;font-weight:900;letter-spacing:.16em;text-transform:uppercase;color:var(--g);text-shadow:0 0 10px rgba(0,255,156,.5);line-height:1.1}
.cat-sub{font-family:"Courier New",monospace;font-size:9px;letter-spacing:.16em;text-transform:uppercase;color:#7f978d;margin-top:3px}
.tools-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;padding:2px 0 20px}
@media (min-width:560px){.tools-grid{grid-template-columns:repeat(4,1fr)}}

.tool{position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;padding:12px 6px 10px;border-radius:12px;border:1px solid rgba(0,255,156,.14);background:linear-gradient(160deg,rgba(8,24,18,.82),rgba(3,8,7,.92));color:#cfe5dc;cursor:pointer;overflow:hidden;font:inherit;-webkit-tap-highlight-color:transparent;transition:transform .14s ease,border-color .2s ease,box-shadow .2s ease}
.tool::before{content:"";position:absolute;inset:-40%;background:linear-gradient(115deg,transparent 42%,rgba(0,255,156,.16) 50%,transparent 58%);transform:translateX(-100%);transition:transform .55s ease;pointer-events:none}
.tool:active::before{transform:translateX(100%)}
.tool:active{transform:scale(.95);border-color:var(--st);box-shadow:0 0 20px rgba(0,255,156,.25),inset 0 0 14px rgba(0,255,156,.12)}
.tool.ok{--st:var(--g)}
.tool.lim{--st:var(--a)}
.tool.info{--st:var(--c)}
.tool .ic{width:26px;height:26px;display:grid;place-items:center;color:var(--st)}
.tool .ic svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.tool.ok .ic{filter:drop-shadow(0 0 6px rgba(0,255,156,.45))}
.tool.lim .ic{filter:drop-shadow(0 0 6px rgba(255,176,32,.45))}
.tool.info .ic{filter:drop-shadow(0 0 6px rgba(0,217,255,.45))}
.tool .nm{font-family:"Courier New",monospace;font-size:9.5px;font-weight:700;line-height:1.15;text-align:center;word-break:break-word;color:#c8d8d2}
.tool .dot{position:absolute;top:8px;right:8px;width:6px;height:6px;border-radius:50%;background:var(--st);box-shadow:0 0 8px var(--st)}
.tool.ok .dot{animation:blink 2.4s infinite}

.legend{display:flex;flex-wrap:wrap;justify-content:center;gap:16px;margin-top:18px;padding:10px;border:1px solid rgba(0,255,156,.16);border-radius:10px;background:rgba(0,15,10,.5);font-family:"Courier New",monospace;font-size:9px;letter-spacing:.18em;text-transform:uppercase;color:#8fa79d}
.legend span{display:inline-flex;align-items:center;gap:7px}
.legend i{width:7px;height:7px;border-radius:50%;display:inline-block}
.footer{text-align:center;margin-top:16px;font-family:"Courier New",monospace;font-size:9px;letter-spacing:.28em;text-transform:uppercase;color:#3f5149}

/* BOOT */
#boot{position:fixed;inset:0;z-index:100;background:var(--bg);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px;padding:24px;transition:opacity .45s ease, visibility .45s}
#boot.hidden{opacity:0;visibility:hidden;pointer-events:none}
#boot::before{content:"";position:absolute;inset:0;pointer-events:none;background-image:linear-gradient(var(--line) 1px,transparent 1px),linear-gradient(90deg,var(--line) 1px,transparent 1px);background-size:42px 42px;opacity:.3;-webkit-mask-image:radial-gradient(ellipse at 50% 50%,#000 30%,transparent 80%);mask-image:radial-gradient(ellipse at 50% 50%,#000 30%,transparent 80%)}
.boot-logo{position:relative;font-family:"Courier New",monospace;font-size:clamp(32px,10vw,48px);font-weight:900;letter-spacing:.2em;color:#fff;text-shadow:0 0 8px var(--g),0 0 24px rgba(0,255,156,.7);opacity:0;transform:scale(.85);animation:logoIn .8s cubic-bezier(.2,.9,.3,1.1) .2s forwards;z-index:1}
@keyframes logoIn{to{opacity:1;transform:scale(1)}}
.boot-lines{width:100%;max-width:400px;min-height:120px;font-family:"Courier New",monospace;font-size:10.5px;line-height:1.7;color:#8fd8b0;text-align:left;z-index:1}
.boot-lines .ln{opacity:0;transform:translateX(-8px);animation:lineIn .3s ease forwards;white-space:nowrap;overflow:hidden}
.boot-lines .ln.ok{color:var(--g)}
.boot-lines .ln.dim{color:#4d6459}
@keyframes lineIn{to{opacity:1;transform:translateX(0)}}
.boot-progress{width:100%;max-width:300px;height:3px;background:rgba(0,255,156,.12);border-radius:2px;overflow:hidden;z-index:1}
.boot-progress-fill{height:100%;width:0%;background:linear-gradient(90deg,var(--g),var(--c));box-shadow:0 0 12px var(--g);transition:width .35s ease}
.boot-caption{font-family:"Courier New",monospace;font-size:9px;letter-spacing:.3em;text-transform:uppercase;color:var(--g);opacity:.75;z-index:1}
.boot-hint{font-family:"Courier New",monospace;font-size:8px;letter-spacing:.2em;text-transform:uppercase;color:#3f5149;z-index:1}

/* EXPLAIN MODAL */
#explain{position:fixed;inset:0;z-index:97;background:rgba(2,5,3,.78);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:18px;opacity:0;visibility:hidden;transition:opacity .22s ease,visibility .22s}
#explain.show{opacity:1;visibility:visible}
.exp{width:100%;max-width:430px;border-radius:14px;border:1px solid rgba(0,255,156,.28);background:linear-gradient(170deg,rgba(8,24,18,.97),rgba(3,8,7,.99));box-shadow:0 0 40px rgba(0,255,156,.2),0 0 80px rgba(0,0,0,.8);overflow:hidden;transform:translateY(12px) scale(.97);opacity:0;transition:transform .28s cubic-bezier(.2,.9,.3,1.1),opacity .28s}
#explain.show .exp{transform:translateY(0) scale(1);opacity:1}
.ex-head{display:flex;align-items:center;gap:10px;padding:11px 13px;border-bottom:1px solid rgba(0,255,156,.14);background:rgba(0,20,10,.6)}
.ex-ico{width:24px;height:24px;flex:0 0 24px;display:grid;place-items:center;border-radius:7px;border:1px solid rgba(0,255,156,.4);background:rgba(0,25,18,.7);color:var(--g);font-family:"Courier New",monospace;font-size:13px;font-weight:900}
.ex-title{font-family:"Courier New",monospace;font-size:11px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--g);flex:1}
.ex-body{padding:14px 14px 6px}
.ex-k{font-family:"Courier New",monospace;font-size:9px;letter-spacing:.18em;text-transform:uppercase;color:#7f978d;margin-bottom:4px}
.ex-v{font-size:12.5px;line-height:1.55;color:#d7e6df;margin-bottom:14px}
.ex-tag{padding:9px 14px;border-top:1px solid rgba(0,255,156,.1);border-bottom:1px solid rgba(0,255,156,.1);font-family:"Courier New",monospace;font-size:10px;letter-spacing:.12em;color:#7f978d;background:rgba(0,15,8,.6)}
.ex-actions{display:flex;gap:10px;padding:12px 14px}
.ex-cancel,.ex-go{flex:1;padding:11px;border-radius:8px;font-family:"Courier New",monospace;font-size:11px;font-weight:700;letter-spacing:.12em;cursor:pointer;-webkit-tap-highlight-color:transparent}
.ex-cancel{background:none;border:1px solid rgba(0,255,156,.3);color:#8fa79d}
.ex-go{background:rgba(0,255,156,.14);border:1px solid var(--g);color:var(--g)}
.ex-cancel:active,.ex-go:active{transform:scale(.97)}
.ex-go:active{background:var(--g);color:#000}

/* RUN OVERLAY */
#run{position:fixed;inset:0;z-index:90;background:rgba(2,5,3,.72);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:18px;opacity:0;visibility:hidden;transition:opacity .25s ease, visibility .25s}
#run.show{opacity:1;visibility:visible}
.rp{width:100%;max-width:440px;border-radius:14px;border:1px solid rgba(0,255,156,.25);background:linear-gradient(170deg,rgba(8,24,18,.95),rgba(3,8,7,.98));overflow:hidden;box-shadow:0 0 40px rgba(0,255,156,.2),0 0 80px rgba(0,0,0,.8);transform:translateY(14px) scale(.97);opacity:0;transition:transform .3s cubic-bezier(.2,.9,.3,1.1),opacity .3s}
#run.show .rp{transform:translateY(0) scale(1);opacity:1}
.rh{display:flex;align-items:center;gap:10px;padding:11px 13px;border-bottom:1px solid rgba(0,255,156,.14);background:rgba(0,20,10,.55)}
.ri{width:24px;height:24px;flex:0 0 24px;display:grid;place-items:center;border-radius:7px;border:1px solid rgba(0,255,156,.4);background:rgba(0,25,18,.7);color:var(--g)}
.ri svg{width:13px;height:13px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.rt{font-family:"Courier New",monospace;font-size:11px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--g);flex:1}
.rx{background:none;border:1px solid rgba(0,255,156,.3);color:#8fa79d;border-radius:8px;width:24px;height:24px;font-size:14px;line-height:1;cursor:pointer;display:grid;place-items:center}
.rinput{display:flex;gap:8px;padding:11px 13px;border-bottom:1px solid rgba(0,255,156,.12)}
.rinput input{flex:1;padding:10px;background:rgba(0,20,10,.7);border:1px solid rgba(0,255,156,.3);border-radius:8px;color:var(--g);font-family:"Courier New",monospace;font-size:12px;outline:none}
.rinput input::placeholder{color:#3f5149}
.rinput button{padding:10px 14px;background:rgba(0,255,156,.12);border:1px solid var(--g);border-radius:8px;color:var(--g);font-family:"Courier New",monospace;font-size:11px;font-weight:700;letter-spacing:.12em;cursor:pointer}
.rinput button:active{background:var(--g);color:#000}
.rt-terminal{padding:11px 13px;font-family:"Courier New",monospace;font-size:10.5px;line-height:1.6;color:#c8e6d2;max-height:230px;min-height:150px;overflow-y:auto;display:none}
.rt-terminal.show{display:block}
.rt-terminal .rl{opacity:0;transform:translateX(-6px);animation:rline .26s ease forwards;white-space:pre-wrap;word-break:break-word}
.rt-terminal .rl.cmd{color:var(--g);font-weight:700}
.rt-terminal .rl.ok{color:var(--g)}
.rt-terminal .rl.info{color:#8fd8b0}
.rt-terminal .rl.warn{color:var(--a)}
.rt-terminal .rl.err{color:var(--r)}
@keyframes rline{to{opacity:1;transform:translateX(0)}}
.rbar{height:2px;background:rgba(0,255,156,.1);overflow:hidden;position:relative;display:none}
.rbar.show{display:block}
.rbar-fill{position:absolute;top:0;left:0;height:100%;width:35%;background:linear-gradient(90deg,transparent,var(--g),var(--c),transparent);box-shadow:0 0 10px var(--g);animation:slide 1.4s ease-in-out infinite}
@keyframes slide{0%{left:-35%;width:35%}50%{left:30%;width:55%}100%{left:100%;width:35%}}
.rfoot{display:none;align-items:center;gap:9px;padding:9px 13px;border-top:1px solid rgba(0,255,156,.14);background:rgba(0,15,8,.7);font-family:"Courier New",monospace;font-size:10px;letter-spacing:.06em;color:#8fd8b0}
.rfoot.show{display:flex}
.rspin{width:13px;height:13px;flex:0 0 13px;border:2px solid rgba(0,255,156,.2);border-top-color:var(--g);border-radius:50%;animation:spin .8s linear infinite;box-shadow:0 0 8px rgba(0,255,156,.4)}
.rspin.done{animation:none;border-color:var(--g);border-radius:3px;transform:rotate(45deg);box-shadow:0 0 12px var(--g)}
.rstat{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

/* FRAME */
#term{position:fixed;inset:0;z-index:95;background:#04070a;display:none;flex-direction:column}
#term.show{display:flex}
.term-head{display:flex;align-items:center;gap:10px;padding:11px 13px;border-bottom:1px solid rgba(0,255,156,.2);background:rgba(0,20,10,.7)}
.term-title{font-family:"Courier New",monospace;font-size:11px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--g);flex:1}
#term iframe{flex:1;border:none;width:100%;background:#000}

@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body>

<div class="bg-grid"></div>
<div class="bg-scan"></div>

<main class="wrap">

  <svg xmlns="http://www.w3.org/2000/svg" style="position:absolute;width:0;height:0;overflow:hidden" aria-hidden="true">
    <symbol id="i-incognito" viewBox="0 0 24 24"><path d="M4 10h16M7 10l1-4h8l1 4"/><circle cx="9.5" cy="14" r="2.2"/><circle cx="14.5" cy="14" r="2.2"/><path d="M5.5 20c1.6-2.2 3.8-3.2 6.5-3.2s4.9 1 6.5 3.2"/></symbol>
    <symbol id="i-mask" viewBox="0 0 24 24"><path d="M5 7c3 2.4 11 2.4 14 0v5c0 4.2-3 7-7 7s-7-2.8-7-7V7z"/><path d="M8.4 12.2h2.3M13.3 12.2h2.3"/></symbol>
    <symbol id="i-mail" viewBox="0 0 24 24"><rect x="3" y="5.5" width="18" height="13" rx="2"/><path d="m4 7 8 6 8-6"/></symbol>
    <symbol id="i-pin" viewBox="0 0 24 24"><path d="M12 21s6-5.3 6-10a6 6 0 1 0-12 0c0 4.7 6 10 6 10z"/><circle cx="12" cy="11" r="2.2"/></symbol>
    <symbol id="i-wheat" viewBox="0 0 24 24"><path d="M12 21V7"/><path d="M12 7c-2.6 0-4-1.6-4-4 2.6 0 4 1.4 4 4zm0 0c2.6 0 4-1.6 4-4-2.6 0-4 1.4-4 4zM12 12c-2.6 0-4-1.6-4-4 2.6 0 4 1.4 4 4zm0 0c2.6 0 4-1.6 4-4-2.6 0-4 1.4-4 4zM12 17c-2.6 0-4-1.6-4-4 2.6 0 4 1.4 4 4zm0 0c2.6 0 4-1.6 4-4-2.6 0-4 1.4-4 4z"/></symbol>
    <symbol id="i-spider" viewBox="0 0 24 24"><circle cx="12" cy="13.5" r="3"/><circle cx="12" cy="8.5" r="2"/><path d="M9.5 12 5.5 9M14.5 12l4-3M8.7 15.5l-4 .8M15.3 15.5l4 .8M9.5 18l-3 2.5M14.5 18l3 2.5"/></symbol>
    <symbol id="i-network" viewBox="0 0 24 24"><circle cx="12" cy="5" r="2"/><circle cx="5" cy="18" r="2"/><circle cx="19" cy="18" r="2"/><circle cx="12" cy="12" r="2"/><path d="M12 7v3M10.5 13.5 6.5 16.5M13.5 13.5l4 3"/></symbol>
    <symbol id="i-search" viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/></symbol>
    <symbol id="i-globe" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.8 2.5 4.2 5.4 4.2 8.5S14.8 18 12 20.5M12 3.5C9.2 6 7.8 8.9 7.8 12s1.4 6 4.2 8.5"/></symbol>
    <symbol id="i-radar" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 12 17 7"/><circle cx="12" cy="12" r="1.2"/></symbol>
    <symbol id="i-server" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/><path d="M7 7h.01M7 17h.01M11 7h5M11 17h5"/></symbol>
    <symbol id="i-eye" viewBox="0 0 24 24"><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></symbol>
    <symbol id="i-bomb" viewBox="0 0 24 24"><circle cx="11" cy="14" r="5.5"/><path d="M15 10l3-3M18 7l2 2M17 5l2-2"/></symbol>
    <symbol id="i-bug" viewBox="0 0 24 24"><rect x="8" y="7" width="8" height="11" rx="4"/><path d="M8 10H4M16 10h4M8 14H4M16 14h4M9 18l-2 2M15 18l2 2M9.5 7 8 4M14.5 7 16 4"/></symbol>
    <symbol id="i-db" viewBox="0 0 24 24"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/></symbol>
    <symbol id="i-atom" viewBox="0 0 24 24"><circle cx="12" cy="12" r="1.6"/><ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(45 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(-45 12 12)"/></symbol>
    <symbol id="i-folder" viewBox="0 0 24 24"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/><path d="M8 13h8"/></symbol>
    <symbol id="i-sliders" viewBox="0 0 24 24"><path d="M4 7h10M18 7h2M4 12h4M12 12h8M4 17h12"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="17" r="2"/></symbol>
    <symbol id="i-terminal" viewBox="0 0 24 24"><rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="m7 9 3 3-3 3M12.5 15H17"/></symbol>
    <symbol id="i-code" viewBox="0 0 24 24"><path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 6l-3 12"/></symbol>
    <symbol id="i-hook" viewBox="0 0 24 24"><path d="M12 3v10a5 5 0 0 0 10 0"/><path d="M9 7h6"/><circle cx="12" cy="3" r="1.4"/></symbol>
    <symbol id="i-crosshair" viewBox="0 0 24 24"><circle cx="12" cy="12" r="7"/><path d="M12 2.5v4M12 17.5v4M2.5 12h4M17.5 12h4"/><circle cx="12" cy="12" r="1.6"/></symbol>
    <symbol id="i-cpu" viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 3v3M12 3v3M15 3v3M9 18v3M12 18v3M15 18v3M3 9h3M3 12h3M3 15h3M18 9h3M18 12h3M18 15h3"/></symbol>
    <symbol id="i-brain" viewBox="0 0 24 24"><path d="M9 4a3 3 0 0 0-3 3 3 3 0 0 0-1 5.5A3.5 3.5 0 0 0 8 18a3 3 0 0 0 4-2V5a3 3 0 0 0-3-1zM15 4a3 3 0 0 1 3 3 3 3 0 0 1 1 5.5A3.5 3.5 0 0 1 16 18a3 3 0 0 1-4-2V5a3 3 0 0 1 3-1z"/></symbol>
    <symbol id="i-flask" viewBox="0 0 24 24"><path d="M9 3h6M10 3v6l-4.5 8a2 2 0 0 0 1.8 3h9.4a2 2 0 0 0 1.8-3L14 9V3"/><path d="M8.5 15h7"/></symbol>
    <symbol id="i-cloud" viewBox="0 0 24 24"><path d="M7 18h10a4 4 0 0 0 .8-7.9A6 6 0 0 0 6.3 9.5 4.3 4.3 0 0 0 7 18z"/></symbol>
    <symbol id="i-monitor" viewBox="0 0 24 24"><rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M8 20h8M12 16.5V20"/></symbol>
  </svg>

  <!-- HOME -->
  <section id="view-home" class="view active">
    <header class="hero">
      <div class="logo-wide" aria-hidden="true">
        <svg viewBox="0 0 320 96" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <clipPath id="plateClip"><polygon points="14,10 306,10 314,18 314,78 306,86 14,86 6,78 6,18"/></clipPath>
            <linearGradient id="scanGrad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stop-color="rgba(0,255,156,0)"/>
              <stop offset="50%" stop-color="rgba(0,255,156,.35)"/>
              <stop offset="100%" stop-color="rgba(0,255,156,0)"/>
            </linearGradient>
            <filter id="logoGlow" x="-20%" y="-50%" width="140%" height="200%">
              <feGaussianBlur stdDeviation="2.2" result="b"/>
              <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>
          </defs>
          <polygon points="14,10 306,10 314,18 314,78 306,86 14,86 6,78 6,18" fill="rgba(0,255,156,.04)" stroke="#00ff9c" stroke-width="1.6" filter="url(#logoGlow)"/>
          <polygon points="21,17 299,17 307,24 307,72 299,79 21,79 13,72 13,24" fill="none" stroke="rgba(0,255,156,.35)" stroke-width="1"/>
          <path d="M36 30 L52 48 L36 66 M52 30 L68 48 L52 66" fill="none" stroke="#00ff9c" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" opacity=".9" filter="url(#logoGlow)"/>
          <path d="M284 30 L268 48 L284 66 M268 30 L252 48 L268 66" fill="none" stroke="#00ff9c" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" opacity=".9" filter="url(#logoGlow)"/>
          <path d="M160 22 L128 68 M160 22 L192 68 M140 54 H180" fill="none" stroke="#eafff5" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" filter="url(#logoGlow)"/>
          <path d="M112 48 H124 M196 48 H208" stroke="#00d9ff" stroke-width="2" stroke-linecap="round" opacity=".8"/>
          <g stroke="rgba(0,255,156,.35)" stroke-width="1">
            <path d="M84 24v6M100 24v6M116 24v6M204 24v6M220 24v6M236 24v6"/>
            <path d="M84 66v6M100 66v6M116 66v6M204 66v6M220 66v6M236 66v6"/>
          </g>
          <g clip-path="url(#plateClip)">
            <rect x="-90" y="0" width="90" height="96" fill="url(#scanGrad)">
              <animate attributeName="x" values="-90;410" dur="3.6s" repeatCount="indefinite"/>
            </rect>
          </g>
        </svg>
      </div>
      <div class="title-box">
        <h1 class="glitch" data-text="AZURA">AZURA</h1>
        <p class="sub">R9K // TERMUX ARSENAL<span class="cursor"></span></p>
      </div>
    </header>

    <div class="chips">
      <span class="chip"><span class="dot"></span>SYSTEM ONLINE</span>
      <span class="chip">MODULES <strong id="chipTotal">0</strong></span>
      <span class="chip">v2.0 // ARM64 // ANDROID</span>
    </div>

    <section class="stats">
      <div class="stat"><div class="num" id="stModules">0</div><div class="lbl">Modules</div></div>
      <div class="stat"><div class="num" id="stCats">0</div><div class="lbl">Categories</div></div>
      <div class="stat"><div class="num">ON</div><div class="lbl">Service</div></div>
    </section>

    <div id="cat-grid" class="cat-grid"></div>

    <div class="legend">
      <span><i style="background:var(--g);box-shadow:0 0 8px var(--g)"></i>Ready</span>
      <span><i style="background:var(--a);box-shadow:0 0 8px var(--a)"></i>Interactive</span>
      <span><i style="background:var(--c);box-shadow:0 0 8px var(--c)"></i>Info / Link</span>
    </div>
    <div class="footer">R9K // AZURA — TERMUX ARSENAL · v2.0</div>
  </section>

  <!-- CATEGORY -->
  <section id="view-cat" class="view">
    <div class="cat-top">
      <button id="catBack" class="back-btn">&#8592; BACK</button>
      <div class="cat-headline">
        <span class="cat-badge" id="catBadge"><svg><use href="#i-search"/></svg></span>
        <div>
          <div class="cat-name-big" id="catTitle">CATEGORY</div>
          <div class="cat-sub" id="catCount">0 tools</div>
        </div>
      </div>
    </div>
    <div class="tools-grid" id="catTools"></div>
  </section>
</main>

<!-- BOOT -->
<div id="boot">
  <div class="boot-logo">AZURA</div>
  <div class="boot-lines" id="bootLines"></div>
  <div class="boot-progress"><div class="boot-progress-fill" id="bootFill"></div></div>
  <div class="boot-caption" id="bootCaption">Booting...</div>
  <div class="boot-hint">tap to skip</div>
</div>

<!-- EXPLAIN -->
<div id="explain">
  <div class="exp">
    <div class="ex-head">
      <span class="ex-ico">i</span>
      <span class="ex-title" id="exTitle">TOOL</span>
      <button class="rx" onclick="closeExplain()">&#215;</button>
    </div>
    <div class="ex-body">
      <div class="ex-k">Kegunaan</div>
      <div class="ex-v" id="exFunc">-</div>
      <div class="ex-k">Cara Penggunaan</div>
      <div class="ex-v" id="exUse">-</div>
    </div>
    <div class="ex-tag">#hanya pembelajaran</div>
    <div class="ex-actions">
      <button class="ex-cancel" onclick="closeExplain()">KEMBALI</button>
      <button class="ex-go" id="exGo">LANJUT</button>
    </div>
  </div>
</div>

<!-- RUN -->
<div id="run">
  <div class="rp">
    <div class="rh">
      <span class="ri"><svg><use href="#i-radar"/></svg></span>
      <span class="rt" id="runTitle">TOOL</span>
      <button class="rx" onclick="closeRun()">&#215;</button>
    </div>
    <div class="rinput" id="runInput">
      <input id="runTarget" type="text" placeholder="target" autocomplete="off" autocapitalize="off" spellcheck="false">
      <button id="runBtn">RUN</button>
    </div>
    <div class="rt-terminal" id="runTerm"></div>
    <div class="rbar" id="runBar"><div class="rbar-fill"></div></div>
    <div class="rfoot" id="runFoot">
      <span class="rspin" id="runSpin"></span>
      <span class="rstat" id="runStatus">Idle</span>
    </div>
  </div>
</div>

<!-- FRAME -->
<div id="term">
  <div class="term-head">
    <span class="term-title" id="termTitle">TERMINAL</span>
    <button class="rx" onclick="closeFrame()">&#215;</button>
  </div>
  <iframe id="termFrame" src="about:blank"></iframe>
</div>

<script>
(function(){
  const CATS = [
    {id:'linux', name:'LINUX', icon:'terminal', tools:[
      {id:'linux_terminal', name:'Terminal Linux', icon:'terminal', frame:'http://127.0.0.1:7681'}
    ]},
    {id:'linux_tools', name:'LINUX TOOLS', icon:'cpu', tools:[]},
    {id:'osint', name:'OSINT', icon:'search', tools:[
      {id:'sherlock', name:'Sherlock', icon:'incognito', ph:'username'},
      {id:'maigret', name:'Maigret', icon:'mask', ph:'username'},
      {id:'holehe', name:'Holehe', icon:'mail', ph:'email'},
      {id:'ipinfo', name:'IP-LOC', icon:'pin', ph:'IP address'},
      {id:'theharvester', name:'TheHarvester', icon:'wheat', ph:'domain'},
      {id:'spiderfoot', name:'SpiderFoot', icon:'spider', ph:'domain / IP'},
      {id:'amass', name:'Amass', icon:'network', ph:'domain'},
      {id:'subfinder', name:'Subfinder', icon:'search', ph:'domain'},
      {id:'httpx', name:'httpx', icon:'globe', ph:'url'}
    ]},
    {id:'network', name:'NETWORK', icon:'network', tools:[
      {id:'nmap', name:'Nmap Fast', icon:'radar', ph:'IP / domain'},
      {id:'nmap_deep', name:'Nmap Deep', icon:'server', ph:'IP / domain'},
      {id:'tcpdump', name:'Tcpdump', icon:'eye', ph:'interface (wlan0)'},
      {id:'dos', name:'Ping Flood', icon:'bomb', ph:'IP'}
    ]},
    {id:'web', name:'WEB PENTEST', icon:'bug', tools:[
      {id:'nikto', name:'Nikto', icon:'bug', ph:'http://...'},
      {id:'sqlmap', name:'SQLmap', icon:'db', ph:'url with parameter'},
      {id:'nuclei', name:'Nuclei', icon:'atom', ph:'http://...'},
      {id:'gobuster', name:'Gobuster', icon:'folder', ph:'http://...'},
      {id:'ffuf', name:'FFUF', icon:'sliders', ph:'http://.../FUZZ'},
      {id:'commix', name:'Commix', icon:'terminal', ph:'url with parameter'},
      {id:'dalfox', name:'Dalfox', icon:'code', ph:'http://...'}
    ]},
    {id:'phish', name:'PHISH', icon:'hook', tools:[
      {id:'zphisher', name:'Zphisher', icon:'hook', frame:'http://127.0.0.1:7682'},
      {id:'seeker', name:'Seeker', icon:'crosshair', frame:'http://127.0.0.1:7683'}
    ]},
    {id:'re', name:'REVERSE ENG', icon:'cpu', tools:[
      {id:'apktool', name:'apktool', icon:'folder', ph:'/path/to/app.apk'}
    ]},
    {id:'ai', name:'AI', icon:'brain', tools:[
      {id:'opencode', name:'OpenCode', icon:'terminal', frame:'http://127.0.0.1:7681'}
    ]},
    {id:'lab', name:'LAB & INFRA', icon:'flask', tools:[
      {id:'sqli', name:'SQLi Labs', icon:'flask', frame:'http://127.0.0.1:8080/sqli/'},
      {id:'nginx', name:'Nginx', icon:'server', info:['Nginx: serving :8080','root: $PREFIX/share/nginx/html']},
      {id:'mariadb', name:'MariaDB', icon:'db', info:['MariaDB: running :3306','db: security (SQLi Labs)']},
      {id:'php', name:'PHP-FPM', icon:'code', info:['PHP-FPM: active','sock: php-fpm.sock']},
      {id:'cloudflared', name:'Cloudflared', icon:'cloud', info:['Cloudflared: manual','cloudflared tunnel --url http://localhost:8080']},
      {id:'azura', name:'Azura', icon:'monitor', info:['Azura UI: this app','port: 5000']}
    ]}
  ];

  // ==== PENJELASAN TIAP TOOL ====
  const TOOL_META = {
    linux_terminal: {
      f: 'Membuka terminal Linux (proot-distro) yang berjalan di Termux melalui ttyd pada port 7681 dalam tampilan layar penuh.',
      u: 'Jalankan bash ~/start-linux.sh di Termux, lalu tekan LANJUT untuk membuka terminal web di http://127.0.0.1:7681/. Jika ttyd tidak aktif, gunakan SSH ke Ubuntu sebagai alternatif (sshd di dalam proot) atau nyalakan ulang lewat start-linux.sh.'
    },
    sherlock: {
      f: 'Mengecek apakah sebuah username terdaftar di ratusan situs/media sosial berdasarkan pola URL yang umum.',
      u: 'Masukkan username tanpa @ (contoh: nama_user), lalu tekan RUN. Hasil menampilkan situs yang memiliki akun dengan username tersebut.'
    },
    maigret: {
      f: 'Pencarian username yang lebih luas daripada Sherlock, mencakup ribuan situs dan menampilkan detail profil bila tersedia.',
      u: 'Masukkan username target, tekan RUN, tunggu proses selesai. Gunakan untuk target yang sama dengan Sherlock bila ingin cakupan lebih banyak.'
    },
    holehe: {
      f: 'Mengecek apakah sebuah alamat email sudah terdaftar di layanan tertentu (media sosial, e-commerce, forum, dsb) melalui jalur lupa password.',
      u: 'Masukkan alamat email lengkap, tekan RUN. Output menandai layanan yang merespons terdaftar/tidak.'
    },
    ipinfo: {
      f: 'Menampilkan informasi geolokasi kasar, ISP, dan organisasi dari sebuah alamat IP publik.',
      u: 'Masukkan alamat IP publik (contoh: 8.8.8.8), tekan RUN. Alamat IP lokal/privat akan mengembalikan hasil terbatas.'
    },
    theharvester: {
      f: 'Mengumpulkan informasi terbuka seperti email, subdomain, dan host dari mesin pencari untuk sebuah domain.',
      u: 'Masukkan domain (contoh: example.com), tekan RUN. Proses dapat memakan waktu; hasil berupa daftar email/subdomain.'
    },
    spiderfoot: {
      f: 'Otomasi OSINT yang mengumpulkan data dari banyak sumber untuk satu target (domain/IP), meliputi DNS, subdomain, dan metadata publik.',
      u: 'Masukkan domain atau IP, tekan RUN, tunggu pemindaian selesai. Untuk hasil lengkap biasanya perlu konfigurasi modul SpiderFoot.'
    },
    amass: {
      f: 'Enumerasi subdomain dan pemetaan aset untuk sebuah domain melalui teknik OSINT dan resolusi DNS.',
      u: 'Masukkan domain (contoh: example.com), tekan RUN. Proses bisa lama tergantung ukuran domain.'
    },
    subfinder: {
      f: 'Mencari subdomain secara pasif dari berbagai sumber publik untuk sebuah domain.',
      u: 'Masukkan domain, tekan RUN. Hasil berupa daftar subdomain yang ditemukan.'
    },
    httpx: {
      f: 'Memeriksa apakah host/subdomain merespons HTTP/HTTPS dan menampilkan status, judul, serta teknologi yang terdeteksi.',
      u: 'Masukkan URL atau domain, tekan RUN. Cocok dijalankan setelah subdomain ditemukan.'
    },
    nmap: {
      f: 'Memindai port terbuka dan mendeteksi layanan dasar pada host target.',
      u: 'Masukkan IP atau domain, tekan RUN. Mode ini cepat untuk 100 port umum; gunakan Nmap Deep untuk seluruh port.'
    },
    nmap_deep: {
      f: 'Memindai seluruh 65.535 port pada host target untuk menemukan layanan pada port non-standar.',
      u: 'Masukkan IP atau domain, tekan RUN. Proses lebih lama dibanding Nmap Fast.'
    },
    tcpdump: {
      f: 'Menangkap paket jaringan pada interface tertentu untuk keperluan analisis trafik atau diagnosis.',
      u: 'Masukkan nama interface (misal wlan0), tekan RUN. Penangkapan dibatasi durasi; membutuhkan izin jaringan yang memadai.'
    },
    dos: {
      f: 'Mengirim aliran ping dalam jumlah terbatas untuk menguji ketahanan koneksi sebuah host terhadap beban ringan.',
      u: 'Masukkan IP target milik sendiri atau lab yang diizinkan, tekan RUN. Hanya untuk pengujian pada sistem sendiri.'
    },
    nikto: {
      f: 'Memindai celah keamanan dasar pada web server, seperti file/direktori sensitif, konfigurasi keliru, dan header berisiko.',
      u: 'Masukkan URL lengkap (http://...), tekan RUN. Hasil berupa daftar temuan beserta path-nya.'
    },
    sqlmap: {
      f: 'Mendeteksi parameter yang rentan SQL Injection dan mengekstrak informasi basis data pada target yang diizinkan.',
      u: 'Masukkan URL dengan parameter (contoh: http://site/page.php?id=1), tekan RUN. Mode batch berjalan otomatis.'
    },
    nuclei: {
      f: 'Memindai target web menggunakan template kerentanan yang sudah tersedia (CVE, misconfiguration, exposed panel).',
      u: 'Masukkan URL, tekan RUN. Template default akan dipakai; hasil berupa daftar temuan beserta tingkat keparahannya.'
    },
    gobuster: {
      f: 'Melakukan brute-force nama direktori/file pada web server menggunakan daftar kata untuk menemukan path tersembunyi.',
      u: 'Masukkan URL (http://...), tekan RUN. Daftar kata memakai wordlist internal Azura.'
    },
    ffuf: {
      f: 'Mem-fuzz path atau parameter dengan menempatkan kata kunci FUZZ pada URL, lalu menyaring respons berdasarkan status code.',
      u: 'Masukkan URL yang mengandung FUZZ (contoh: http://site/FUZZ), tekan RUN. Jika FUZZ tidak ada, Azura akan menambahkannya otomatis.'
    },
    commix: {
      f: 'Mendeteksi dan menguji parameter yang rentan Command Injection pada aplikasi web.',
      u: 'Masukkan URL dengan parameter, tekan RUN. Mode batch digunakan agar pengujian berjalan tanpa interaksi.'
    },
    dalfox: {
      f: 'Memindai parameter URL untuk potensi Cross-Site Scripting (XSS) secara otomatis.',
      u: 'Masukkan URL, tekan RUN. Hasil menampilkan parameter yang terindikasi serta payload yang memicu.'
    },
    zphisher: {
      f: 'Menyediakan kumpulan halaman uji login untuk kebutuhan simulasi phishing di lingkungan laboratorium.',
      u: 'Buka panel terminal interaktif, pilih salah satu template, lalu jalankan sesuai menu. Untuk akses dari perangkat lain gunakan tunnel.'
    },
    seeker: {
      f: 'Menyajikan halaman uji yang meminta izin lokasi, dipakai untuk memahami cara kerja permintaan geolokasi pada peramban.',
      u: 'Buka panel terminal interaktif, pilih template dan isi parameter yang diminta, lalu jalankan. Untuk akses eksternal gunakan tunnel.'
    },
    apktool: {
      f: 'Membongkar (decompile) berkas APK menjadi resource dan kode smali agar strukturnya bisa dipelajari.',
      u: 'Masukkan path lengkap file .apk di penyimpanan, tekan RUN. Hasil disimpan di folder apktool_out pada direktori home.'
    },
    opencode: {
      f: 'Agen AI di terminal untuk membantu analisis, penulisan kode, dan otomatisasi tugas teknis di perangkat.',
      u: 'Buka panel terminal interaktif, lalu tulis permintaan atau pertanyaan seperti pada sesi chat.'
    },
    sqli: {
      f: 'Lab latihan SQL Injection lokal untuk memahami konsep query, union, error-based, dan blind.',
      u: 'Buka halaman lab di peramban. Pilih level latihan, lalu ikuti petunjuk pada masing-masing halaman.'
    },
    nginx: {
      f: 'Web server yang dipakai untuk melayani halaman lokal (lab, phishing uji, dsb) pada port 8080.',
      u: 'Pastikan proses Nginx berjalan di Termux. Tidak ada aksi tambahan di aplikasi ini.'
    },
    mariadb: {
      f: 'Basis data yang menyimpan data lab SQLi dan tabel lain pada lingkungan lokal.',
      u: 'Pastikan daemon MariaDB berjalan. Data lab umumnya berada pada database security.'
    },
    php: {
      f: 'PHP-FPM bertugas memproses berkas PHP yang dilayani oleh Nginx.',
      u: 'Pastikan layanan PHP-FPM berjalan di Termux agar halaman PHP dapat dieksekusi.'
    },
    cloudflared: {
      f: 'Membuka terowongan aman dari port lokal ke alamat publik agar halaman lab dapat diakses dari perangkat lain.',
      u: 'Jalankan perintah cloudflared tunnel di Termux, lalu gunakan URL yang dihasilkan. Aplikasi ini hanya menampilkan panduan.'
    },
    azura: {
      f: 'Dasbor utama yang menggabungkan seluruh modul dan alat bantu dalam satu antarmuka.',
      u: 'Gunakan dasbor ini untuk memilih kategori, membaca penjelasan, lalu menjalankan modul yang diinginkan.'
    }
  };

  const homeView = document.getElementById('view-home');
  const catView = document.getElementById('view-cat');
  const grid = document.getElementById('cat-grid');
  const catTitle = document.getElementById('catTitle');
  const catBadge = document.getElementById('catBadge');
  const catCount = document.getElementById('catCount');
  const catTools = document.getElementById('catTools');
  const catBack = document.getElementById('catBack');
  let activeCatId = null;

  let total = 0;
  const chipTotal = document.getElementById('chipTotal');
  const stModules = document.getElementById('stModules');
  const stCats = document.getElementById('stCats');

  function recomputeStats(){
    total = 0;
    CATS.forEach(c => total += c.tools.length);
    chipTotal.textContent = total;
    stModules.textContent = total;
    stCats.textContent = CATS.length;
  }

  function renderHome(){
    grid.innerHTML = '';
    CATS.forEach(cat => {
      const box = document.createElement('button');
      box.className = 'cat-box';
      box.dataset.id = cat.id;
      box.innerHTML = `
        <div class="top">
          <span class="cat-badge"><svg><use href="#i-${cat.icon}"/></svg></span>
          <span class="cat-title">${cat.name}</span>
        </div>
        <div class="cat-meta">
          <span class="cat-count">${cat.tools.length} tools</span>
        </div>`;
      box.addEventListener('click', () => {
        if(navigator.vibrate) navigator.vibrate(12);
        showCat(cat, true);
      });
      grid.appendChild(box);
    });
  }

  let linuxToolsLoading = false;
  let linuxToolsLoaded = false;

  function showLinuxToolsMessage(text){
    catTools.innerHTML = '<div style="grid-column:1/-1;padding:18px;text-align:center;color:#7f978d;font:10px/1.6 \'Courier New\',monospace;letter-spacing:.1em">' + text + '</div>';
  }

  function loadLinuxTools(){
    if(linuxToolsLoading || linuxToolsLoaded) return;
    linuxToolsLoading = true;
    fetch('/api/linux-tools', { cache: 'no-store' })
      .then(resp => {
        if(!resp.ok) throw new Error('HTTP ' + resp.status);
        return resp.json();
      })
      .then(data => {
        const cat = CATS.find(c => c.id === 'linux_tools');
        const tools = Array.isArray(data.tools) ? data.tools : [];
        if(!cat) return;
        cat.tools = tools.map(t => ({
          id: 'linux_' + String(t.name || t.command || '').replace(/[^a-zA-Z0-9_]/g, '_'),
          name: t.label || t.name,
          icon: t.icon || 'terminal',
          ph: t.ph || 'argumen',
          linux: true,
          command: t.command || t.name,
          description: t.description || '',
          usage: t.usage || '',
          category: t.category || ''
        }));
        linuxToolsLoaded = true;
        recomputeStats();
        renderHome();
        if(activeCatId === 'linux_tools') showCat(cat, false);
      })
      .catch(err => {
        if(activeCatId === 'linux_tools'){
          showLinuxToolsMessage('GAGAL MEMUAT TOOL LINUX: ' + String(err && err.message ? err.message : err).toUpperCase());
        }
      })
      .finally(() => {
        linuxToolsLoading = false;
      });
  }

  recomputeStats();
  renderHome();
  loadLinuxTools();

  // EXPLAIN
  const explain = document.getElementById('explain');
  const exTitle = document.getElementById('exTitle');
  const exFunc = document.getElementById('exFunc');
  const exUse = document.getElementById('exUse');
  const exGo = document.getElementById('exGo');
  let pendingTool = null;

  function openExplain(tool){
    pendingTool = tool;
    const meta = tool.linux
      ? { f: tool.description || 'Tool Linux di dalam proot Ubuntu.', u: 'Argumen: ' + (tool.usage || '--help') }
      : (TOOL_META[tool.id] || { f:'Kegunaan belum diisi.', u:'Masukkan target lalu jalankan.' });
    exTitle.textContent = tool.name.toUpperCase();
    exFunc.textContent = meta.f;
    exUse.textContent = meta.u;
    explain.classList.add('show');
  }

  function closeExplain(){
    explain.classList.remove('show');
  }
  window.closeExplain = closeExplain;

  exGo.addEventListener('click', () => {
    const t = pendingTool;
    closeExplain();
    if(!t) return;
    if(t.frame) openFrame(t.frame, t.name);
    else if(t.info) showInfo(t.name, t.info);
    else if(t.linux) openLinuxRun(t);
    else openRun(t.id, t.name, t.ph);
  });

  explain.addEventListener('click', (e) => {
    if(e.target === explain) closeExplain();
  });

  function renderCatTools(cat){
    catTools.innerHTML = cat.tools.map(t => {
      const cls = t.frame ? 'lim' : (t.info ? 'info' : 'ok');
      return `<button class="tool ${cls}" data-id="${t.id}">
        <span class="dot"></span>
        <span class="ic"><svg><use href="#i-${t.icon}"/></svg></span>
        <span class="nm">${t.name}</span>
      </button>`;
    }).join('');
    if(cat.tools.length === 0){
      catTools.innerHTML = '<div style="grid-column:1/-1;padding:18px;text-align:center;color:#7f978d;font:10px/1.6 \'Courier New\',monospace;letter-spacing:.1em">MEMUAT TOOL LINUX DARI PROOT UBUNTU...</div>';
    }

    catTools.querySelectorAll('.tool').forEach(btn => {
      btn.addEventListener('click', () => {
        if(navigator.vibrate) navigator.vibrate(16);
        const t = cat.tools.find(x => x.id === btn.dataset.id);
        if(!t) return;
        openExplain(t);
      });
    });
  }

  function showCat(cat, push){
    activeCatId = cat.id;
    catTitle.textContent = cat.name;
    catBadge.innerHTML = `<svg><use href="#i-${cat.icon}"/></svg>`;
    catCount.textContent = cat.tools.length + ' tools';
    renderCatTools(cat);

    homeView.classList.remove('active');
    catView.classList.add('active');
    window.scrollTo(0, 0);
    if(push) history.pushState({view:'cat', id:cat.id}, '', '#' + cat.id);
  }

  function showHome(push){
    activeCatId = null;
    catView.classList.remove('active');
    homeView.classList.add('active');
    window.scrollTo(0, 0);
    if(push) history.pushState({view:'home'}, '', location.pathname);
  }

  catBack.addEventListener('click', () => {
    if(history.state && history.state.view === 'cat') history.back();
    else showHome(true);
  });

  window.addEventListener('popstate', (e) => {
    if(e.state && e.state.view === 'cat'){
      const c = CATS.find(x => x.id === e.state.id);
      if(c) showCat(c, false); else showHome(false);
    } else {
      showHome(false);
    }
  });

  (function initView(){
    const hash = location.hash.replace('#','');
    const c = CATS.find(x => x.id === hash);
    if(c){
      history.replaceState({view:'cat', id:c.id}, '', '#' + c.id);
      showCat(c, false);
    } else {
      history.replaceState({view:'home'}, '', location.pathname);
      showHome(false);
    }
  })();

  // RUN
  const run = document.getElementById('run');
  const runTitle = document.getElementById('runTitle');
  const runInput = document.getElementById('runInput');
  const runTarget = document.getElementById('runTarget');
  const runBtn = document.getElementById('runBtn');
  const runTerm = document.getElementById('runTerm');
  const runBar = document.getElementById('runBar');
  const runFoot = document.getElementById('runFoot');
  const runSpin = document.getElementById('runSpin');
  const runStatus = document.getElementById('runStatus');

  let currentTool = null;
  let currentLinuxTool = null;
  let runMode = 'azura';
  let es = null;
  let streamAbort = null;
  let closeTimer = null;

  function openRun(id, name, ph){
    runMode = 'azura';
    currentTool = id;
    currentLinuxTool = null;
    runTitle.textContent = name.toUpperCase();
    runTarget.value = '';
    runTarget.placeholder = ph || 'target';
    runInput.style.display = 'flex';
    runTerm.classList.remove('show');
    runTerm.innerHTML = '';
    runBar.classList.remove('show');
    runFoot.classList.remove('show');
    runSpin.classList.remove('done');
    runStatus.textContent = 'Idle';
    if(closeTimer){ clearTimeout(closeTimer); closeTimer = null; }
    run.classList.add('show');
    setTimeout(() => runTarget.focus(), 200);
  }

  function openLinuxRun(tool){
    runMode = 'linux';
    currentTool = null;
    currentLinuxTool = tool.command || tool.name;
    runTitle.textContent = 'LINUX // ' + String(tool.name || '').toUpperCase();
    runTarget.value = '';
    runTarget.placeholder = tool.ph || 'argumen tool (contoh: --help)';
    runInput.style.display = 'flex';
    runTerm.classList.remove('show');
    runTerm.innerHTML = '';
    runBar.classList.remove('show');
    runFoot.classList.remove('show');
    runSpin.classList.remove('done');
    runStatus.textContent = 'Idle';
    if(closeTimer){ clearTimeout(closeTimer); closeTimer = null; }
    run.classList.add('show');
    setTimeout(() => runTarget.focus(), 200);
  }

  function closeRun(){
    run.classList.remove('show');
    if(es){ es.close(); es = null; }
    if(streamAbort){ try { streamAbort.abort(); } catch(err) {} streamAbort = null; }
    if(closeTimer){ clearTimeout(closeTimer); closeTimer = null; }
  }
  window.closeRun = closeRun;

  runBtn.addEventListener('click', startRun);

  function appendLine(text, cls){
    const d = document.createElement('div');
    d.className = 'rl ' + (cls || '');
    d.textContent = text === '' ? ' ' : text;
    runTerm.appendChild(d);
    runTerm.scrollTop = runTerm.scrollHeight;
  }

  function classify(line){
    if(line.startsWith('$ ')) return 'cmd';
    if(/error|denied|fail|not found|exception/i.test(line)) return 'err';
    if(/warn|vuln|found|exposed|found:/i.test(line)) return 'warn';
    if(/\[\+\]|\[ok\]|open|success|completed/i.test(line)) return 'ok';
    return 'info';
  }

  function finishStream(statusText){
    runStatus.textContent = statusText;
    runSpin.classList.add('done');
    runBar.classList.remove('show');
    if(es){ es.close(); es = null; }
    if(closeTimer){ clearTimeout(closeTimer); }
    closeTimer = setTimeout(() => closeRun(), 1600);
  }

  function handleStreamMessage(msg){
    if(!msg) return;
    if(msg.done){
      finishStream('Completed');
      return;
    }
    if(typeof msg.line === 'string'){
      appendLine(msg.line, classify(msg.line));
      const l = msg.line.toLowerCase();
      if(l.includes('starting') || l.includes('init')) runStatus.textContent = 'Running';
      else if(l.includes('scan') || l.includes('enum')) runStatus.textContent = 'Scanning target';
      else if(l.includes('found') || l.includes('vuln')) runStatus.textContent = 'Analyzing results';
      else runStatus.textContent = 'Running';
    }
  }

  function handleStreamError(text){
    appendLine(text, 'err');
    runStatus.textContent = 'Error';
    runSpin.classList.add('done');
    runBar.classList.remove('show');
    if(es){ es.close(); es = null; }
    if(closeTimer){ clearTimeout(closeTimer); }
    closeTimer = setTimeout(() => closeRun(), 1600);
  }

  function processSseBlock(block, cb){
    const lines = String(block || '').split('\n');
    for(const line of lines){
      if(!line.startsWith('data:')) continue;
      const raw = line.slice(5).trim();
      if(!raw) continue;
      try { cb(JSON.parse(raw)); } catch(err) {}
    }
  }

  async function startLinuxStream(args){
    const controller = new AbortController();
    streamAbort = controller;
    let finished = false;
    try {
      const resp = await fetch('/api/run-linux', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tool: currentLinuxTool, args: args }),
        signal: controller.signal
      });
      if(!resp.ok){
        let detail = 'HTTP ' + resp.status;
        try {
          const j = await resp.json();
          if(j && j.error) detail = j.error;
        } catch(err) {}
        throw new Error(detail);
      }
      if(!resp.body || !resp.body.getReader){
        const text = await resp.text();
        const blocks = text.split('\n\n');
        blocks.forEach(block => processSseBlock(block, msg => {
          if(msg && msg.done) finished = true;
          handleStreamMessage(msg);
        }));
      } else {
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buf = '';
        while(true){
          const chunk = await reader.read();
          if(chunk.done) break;
          buf += decoder.decode(chunk.value, { stream: true });
          let sep;
          while((sep = buf.indexOf('\n\n')) !== -1){
            const block = buf.slice(0, sep);
            buf = buf.slice(sep + 2);
            processSseBlock(block, msg => {
              if(msg && msg.done) finished = true;
              handleStreamMessage(msg);
            });
          }
        }
        if(buf.trim()){
          processSseBlock(buf, msg => {
            if(msg && msg.done) finished = true;
            handleStreamMessage(msg);
          });
        }
      }
      if(!finished && runStatus.textContent !== 'Error'){
        finishStream('Completed');
      }
    } catch(err){
      if(err && err.name === 'AbortError') return;
      handleStreamError('[ERR] ' + (err && err.message ? err.message : 'request failed'));
    } finally {
      if(streamAbort === controller) streamAbort = null;
    }
  }

  function startRun(){
    const target = runTarget.value.trim();
    if(runMode === 'azura' && !target){
      runTarget.style.borderColor = 'var(--r)';
      runTarget.placeholder = 'target required';
      runTarget.focus();
      setTimeout(() => { runTarget.style.borderColor = ''; }, 900);
      return;
    }
    if(es){ es.close(); es = null; }
    if(streamAbort){ try { streamAbort.abort(); } catch(err) {} streamAbort = null; }
    if(closeTimer){ clearTimeout(closeTimer); closeTimer = null; }

    runInput.style.display = 'none';
    runTerm.classList.add('show');
    runTerm.innerHTML = '';
    runBar.classList.add('show');
    runFoot.classList.add('show');
    runSpin.classList.remove('done');
    runStatus.textContent = 'Initializing';

    if(runMode === 'linux'){
      startLinuxStream(target);
      return;
    }

    const url = '/api/stream?tool=' + encodeURIComponent(currentTool) +
                '&target=' + encodeURIComponent(target);

    es = new EventSource(url);

    es.onmessage = function(e){
      let msg;
      try { msg = JSON.parse(e.data); } catch(err) { return; }
      handleStreamMessage(msg);
    };

    es.onerror = function(){
      handleStreamError('[ERR] connection closed or server error');
    };
  }

  function showInfo(name, lines){
    runTitle.textContent = name.toUpperCase();
    runInput.style.display = 'none';
    runTerm.classList.add('show');
    runTerm.innerHTML = '';
    runBar.classList.remove('show');
    runFoot.classList.add('show');
    runSpin.classList.remove('done');
    runStatus.textContent = 'Information';
    if(closeTimer){ clearTimeout(closeTimer); closeTimer = null; }
    run.classList.add('show');
    lines.forEach((l, i) => {
      setTimeout(() => appendLine(l, 'info'), i * 180);
    });
    setTimeout(() => {
      runStatus.textContent = 'Done';
      runSpin.classList.add('done');
      closeTimer = setTimeout(() => closeRun(), 1600);
    }, lines.length * 180 + 300);
  }

  // FRAME
  const term = document.getElementById('term');
  const termFrame = document.getElementById('termFrame');
  const termTitle = document.getElementById('termTitle');

  function openFrame(url, name){
    termTitle.textContent = (name || 'TERMINAL').toUpperCase();
    termFrame.src = url;
    term.classList.add('show');
  }
  function closeFrame(){
    term.classList.remove('show');
    termFrame.src = 'about:blank';
  }
  window.closeFrame = closeFrame;

  // BOOT
  const boot = document.getElementById('boot');
  const bootLines = document.getElementById('bootLines');
  const bootFill = document.getElementById('bootFill');
  const bootCaption = document.getElementById('bootCaption');

  const APP_VERSION = '2.0';
  const BOOT = [
    ['[BOOT] AZURA OS v' + APP_VERSION, ''],
    ['[BOOT] Initializing kernel...', 'dim'],
    ['[OK]   Kernel initialized', 'ok'],
    ['[BOOT] Loading modules...', 'dim'],
    ['[OK]   ' + total + ' modules registered', 'ok'],
    ['[BOOT] Starting network stack...', 'dim'],
    ['[OK]   Nginx: listening :8080', 'ok'],
    ['[OK]   MariaDB: connected', 'ok'],
    ['[BOOT] Loading core services...', 'dim'],
    ['[OK]   OpenCode: attached', 'ok'],
    ['[OK]   Cloudflared: tunnel ready', 'ok'],
    ['[OK]   Linux tools: 46 verified', 'ok'],
    ['[OK]   All systems nominal', 'ok'],
    ['[BOOT] Welcome, operator.', '']
  ];
  const CAPTIONS = ['Initializing', 'Loading modules', 'Starting services', 'Verifying tools', 'Ready'];

  let bootTimers = [];

  function clearBootTimers(){
    bootTimers.forEach(t => clearTimeout(t));
    bootTimers = [];
  }

  function hideBoot(){
    clearBootTimers();
    boot.classList.add('hidden');
    sessionStorage.setItem('azura_booted', '1');
  }

  function playBoot(){
    clearBootTimers();
    bootLines.innerHTML = '';
    bootFill.style.width = '0%';
    bootCaption.textContent = 'Booting...';
    boot.classList.remove('hidden');

    const totalLines = BOOT.length;
    BOOT.forEach((item, i) => {
      const text = item[0], cls = item[1];
      const t = setTimeout(() => {
        const d = document.createElement('div');
        d.className = 'ln ' + cls;
        d.textContent = text;
        bootLines.appendChild(d);
        bootFill.style.width = Math.round(((i + 1) / totalLines) * 100) + '%';
        if(i < CAPTIONS.length) bootCaption.textContent = CAPTIONS[i];
      }, i * 170);
      bootTimers.push(t);
    });

    const endAt = totalLines * 170;
    bootTimers.push(setTimeout(() => {
      bootFill.style.width = '100%';
      bootCaption.textContent = 'Access granted';
    }, endAt + 200));

    bootTimers.push(setTimeout(hideBoot, endAt + 900));
  }

  boot.addEventListener('click', hideBoot);

  if(!sessionStorage.getItem('azura_booted')){
    setTimeout(playBoot, 150);
  } else {
    boot.classList.add('hidden');
  }

  window.playBoot = playBoot;
})();
</script>

</body>
</html>
'''

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/api/stream')
def api_stream():
    tool = request.args.get('tool', '')
    target = request.args.get('target', '')
    cmd = build_cmd(tool, target)

    if not cmd:
        def gen_err():
            yield 'data: ' + json.dumps({"line": "[ERR] unknown tool"}) + '\n\n'
            yield 'data: ' + json.dumps({"done": True}) + '\n\n'
        return Response(gen_err(), mimetype='text/event-stream',
                        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    env = os.environ.copy()
    env['PATH'] = env.get('PATH', '') + ':' + os.path.expanduser('~/go/bin')

    def gen():
        yield 'data: ' + json.dumps({"line": "$ " + cmd}) + '\n\n'
        try:
            p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
        except Exception as e:
            yield 'data: ' + json.dumps({"line": "[ERR] " + str(e)}) + '\n\n'
            yield 'data: ' + json.dumps({"done": True}) + '\n\n'
            return

        killed = {'v': False}
        def killer():
            killed['v'] = True
            try: p.kill()
            except Exception: pass
        t = threading.Timer(300, killer)
        t.start()
        try:
            for line in iter(p.stdout.readline, ''):
                if line == '':
                    break
                yield 'data: ' + json.dumps({"line": line.rstrip('\n')}) + '\n\n'
            try:
                p.stdout.close()
            except Exception:
                pass
            p.wait()
        except GeneratorExit:
            try: p.kill()
            except Exception: pass
            raise
        finally:
            t.cancel()
        if killed['v']:
            yield 'data: ' + json.dumps({"line": "[TIMEOUT] 300s limit reached"}) + '\n\n'
        yield 'data: ' + json.dumps({"done": True}) + '\n\n'

    return Response(gen(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

@app.route('/api/linux-tools')
def api_linux_tools():
    tools, missing, err = check_linux_tools()
    payload = {"tools": tools, "missing": missing, "count": len(tools),
               "status": "OK", "version": AZURA_VERSION}
    if err:
        payload["error"] = err
    return Response(json.dumps(payload), mimetype='application/json',
                    headers={'Cache-Control': 'no-store'})

@app.route('/api/run-linux', methods=['POST'])
def api_run_linux():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}
    tool = data.get('tool', '')
    args = data.get('args', '')
    if not isinstance(args, str):
        args = '' if args is None else str(args)
    spec, cmd = resolve_linux_tool(tool)
    if not spec:
        return Response(json.dumps({"error": "unknown tool"}), status=400,
                        mimetype='application/json')
    try:
        parts = shlex.split(args)
    except ValueError as e:
        return Response(json.dumps({"error": "invalid args: " + str(e)}), status=400,
                        mimetype='application/json')

    inner = shlex.join([cmd] + parts)
    shell_cmd = "export PATH=" + shlex.quote(LINUX_PATH) + "; " + inner
    preview = "$ " + inner

    def gen():
        yield 'data: ' + json.dumps({"line": preview}) + '\n\n'
        proc = None
        killed = {'v': False}
        try:
            proc = subprocess.Popen(
                ["proot-distro", "login", DISTRO_NAME, "--", "bash", "-c", shell_cmd],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        except Exception as e:
            yield 'data: ' + json.dumps({"line": "[ERR] " + str(e)}) + '\n\n'
            yield 'data: ' + json.dumps({"done": True}) + '\n\n'
            return

        def killer():
            killed['v'] = True
            try:
                proc.kill()
            except Exception:
                pass
        t = threading.Timer(300, killer)
        t.start()
        try:
            for line in iter(proc.stdout.readline, ''):
                if line == '':
                    break
                yield 'data: ' + json.dumps({"line": line.rstrip('\n')}) + '\n\n'
            try:
                proc.stdout.close()
            except Exception:
                pass
            proc.wait()
        except GeneratorExit:
            try:
                proc.kill()
            except Exception:
                pass
            raise
        finally:
            t.cancel()
        if killed['v']:
            yield 'data: ' + json.dumps({"line": "[TIMEOUT] 300s limit reached"}) + '\n\n'
        yield 'data: ' + json.dumps({"done": True}) + '\n\n'

    return Response(gen(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, threaded=True)
