# -*- coding: utf-8 -*-
"""Suite lintas platform: LAN pairing auth, CORS, PWA assets, dan CLI `lifeos mobile`.

Menguji jalur konektivitas multi-platform (iOS, Android, macOS, Windows, Linux)
tanpa menyentuh state ~/.lifeos asli.
"""
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

T = Path(tempfile.mkdtemp(prefix="lifeos-mobile-"))
HOME = T / "home"
VAULT = T / "vault"
os.environ["LIFEOS_HOME"] = str(HOME)
os.environ["LIFEOS_VAULT"] = str(VAULT)

from core.compat import is_private_host, local_lan_ips  # noqa: E402
from core.server import LifeOSHandler, serve  # noqa: E402

PASS = FAIL = 0


def ck(name: str, cond: bool, info="") -> None:
    global PASS, FAIL
    print(("OK   " if cond else "FAIL ") + name + ("" if info == "" else f"   [{info}]"))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def http_req(url: str, method: str = "GET", headers: dict | None = None):
    req = urllib.request.Request(url, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, dict(exc.headers), body


# ---- 1. Private host validation (anti DNS-rebinding) ------------------------
for good in ("127.0.0.1", "localhost", "::1", "192.168.1.42", "10.0.0.5", "172.16.4.9", "100.80.12.3", "macbook.local"):
    ck(f"is_private_host terima {good}", is_private_host(good))

for bad in ("evil.com", "8.8.8.8", "1.1.1.1", "example.org", ""):
    ck(f"is_private_host tolak {bad or '<empty>'}", not is_private_host(bad))

ips = local_lan_ips()
ck("local_lan_ips mengembalikan minimal 1 IP", isinstance(ips, list) and len(ips) >= 1, ips)

# ---- 2. Loopback server + PWA assets ---------------------------------------
srv = serve(host="127.0.0.1", port=18130, open_browser=False, lan=False)
port = srv.server_address[1]
base = f"http://127.0.0.1:{port}"
try:
    st, _hdr, body = http_req(f"{base}/api/health")
    health = json.loads(body)
    ck("GET /api/health 200", st == 200 and health.get("ok") is True, body[:120])
    ck("health melaporkan platform & versi", bool(health.get("platform")) and bool(health.get("version")), health)

    st, _hdr, body = http_req(f"{base}/api/mobile/info")
    info = json.loads(body)
    ck("GET /api/mobile/info 200", st == 200 and info.get("pwa_ready") is True, body[:120])
    ck("mobile info mencakup 5 platform",
       set(info.get("platforms", [])) == {"windows", "linux", "macos", "android", "ios"},
       info.get("platforms"))

    st, hdr, body = http_req(f"{base}/manifest.webmanifest")
    manifest = json.loads(body)
    ck("PWA manifest 200 & JSON valid", st == 200 and manifest.get("short_name") == "LifeOS", st)

    st, hdr, body = http_req(f"{base}/sw.js")
    ck("PWA service worker 200", st == 200 and "lifeos-shell" in body, st)

    st, hdr, body = http_req(f"{base}/icon.svg")
    ck("PWA icon.svg 200", st == 200 and "<svg" in body, st)

    st, _hdr, _body = http_req(f"{base}/api/health", headers={"Host": "evil.com"})
    ck("loopback tolak Host publik dengan 403", st == 403, st)
finally:
    srv.shutdown()
    srv.server_close()

# ---- 3. LAN mode + Bearer token enforcement + CORS --------------------------
lan_token = "unit-test-pairing-token-12345"
lan_srv = serve(host="127.0.0.1", port=18140, open_browser=False, lan=True, api_token=lan_token)
lan_port = lan_srv.server_address[1]
lan_base = f"http://127.0.0.1:{lan_port}"
try:
    # Simulasi klien non-loopback (misal iPhone/Android di Wi-Fi 192.168.1.50)
    with mock.patch.object(LifeOSHandler, "_is_loopback_client", return_value=False):
        st, _hdr, body = http_req(f"{lan_base}/api/health", headers={"Host": f"192.168.1.6:{lan_port}"})
        hdata = json.loads(body)
        ck("LAN /api/health publik 200 + auth_required=True",
           st == 200 and hdata.get("lan") is True and hdata.get("auth_required") is True, body[:120])

        st, _hdr, body = http_req(f"{lan_base}/api/mobile/info", headers={"Host": f"192.168.1.6:{lan_port}"})
        ck("LAN API tanpa token ditolak 401", st == 401, f"{st} {body[:80]}")

        st, _hdr, body = http_req(
            f"{lan_base}/api/mobile/info",
            headers={"Host": f"192.168.1.6:{lan_port}", "Authorization": "Bearer wrong-token"},
        )
        ck("LAN API token salah ditolak 401", st == 401, st)

        st, hdr, body = http_req(
            f"{lan_base}/api/mobile/info",
            headers={
                "Host": f"192.168.1.6:{lan_port}",
                "Authorization": f"Bearer {lan_token}",
                "Origin": "http://localhost:3000",
            },
        )
        ck("LAN API Bearer token valid 200", st == 200 and json.loads(body).get("lan_enabled") is True, st)
        ck("LAN CORS header aktif", hdr.get("Access-Control-Allow-Origin") == "http://localhost:3000", hdr)

        st, _hdr, body = http_req(
            f"{lan_base}/api/mobile/info?token={lan_token}",
            headers={"Host": f"192.168.1.6:{lan_port}"},
        )
        ck("LAN API query ?token= valid 200", st == 200, st)

        st, hdr, _body = http_req(
            f"{lan_base}/api/status",
            method="OPTIONS",
            headers={"Host": f"192.168.1.6:{lan_port}", "Origin": "capacitor://localhost"},
        )
        ck("OPTIONS CORS preflight 204", st == 204 and "Authorization" in hdr.get("Access-Control-Allow-Headers", ""), st)

        st, _hdr, _body = http_req(f"{lan_base}/api/health", headers={"Host": "attacker.example.com"})
        ck("LAN tetap tolak Host publik (DNS rebinding) 403", st == 403, st)
finally:
    lan_srv.shutdown()
    lan_srv.server_close()

# ---- 4. CLI lifeos mobile status / pair / rotate ----------------------------
env = dict(os.environ)
env.update({
    "LIFEOS_HOME": str(HOME),
    "LIFEOS_VAULT": str(VAULT),
    "PYTHONIOENCODING": "utf-8",
    "PYTHONUTF8": "1",
})


def run_cli(*args: str):
    p = subprocess.run(
        [sys.executable, str(ROOT / "lifeos.py"), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=60,
    )
    return p.returncode, (p.stdout or "") + (p.stderr or "")


rc, out = run_cli("--json", "mobile", "status")
ck("CLI mobile status --json exit 0", rc == 0, out[-200:])
st_data = json.loads(out[out.index("{"):]) if rc == 0 and "{" in out else {}
ck("mobile status sebut iOS dan Android",
   "iOS" in st_data.get("supported_clients", []) and "Android" in st_data.get("supported_clients", []),
   st_data.get("supported_clients"))

rc, out = run_cli("--json", "mobile", "pair")
ck("CLI mobile pair --json exit 0", rc == 0, out[-200:])
pair1 = json.loads(out[out.index("{"):]) if rc == 0 and "{" in out else {}
tok1 = pair1.get("token", "")
ck("mobile pair menghasilkan token & pair_urls", len(tok1) >= 20 and bool(pair1.get("pair_urls")), len(tok1))

rc, out = run_cli("--json", "mobile", "rotate")
pair2 = json.loads(out[out.index("{"):]) if rc == 0 and "{" in out else {}
tok2 = pair2.get("token", "")
ck("mobile rotate mengganti token baru", rc == 0 and len(tok2) >= 20 and tok2 != tok1, f"{tok1[:6]} -> {tok2[:6]}")

print(f"\n{PASS} PASS / {FAIL} FAIL (total {PASS + FAIL})")
sys.exit(1 if FAIL else 0)
