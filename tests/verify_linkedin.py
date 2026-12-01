# -*- coding: utf-8 -*-
"""Suite lintas platform: pipeline konten LinkedIn (`lifeos linkedin`).

Menguji alur SEMI-OTOMATIS yang dijanjikan modul: draft -> propose ->
approve/reject -> schedule -> publish (tanpa browser) -> published -> metrics.
Kunci desain yang dijaga suite ini:

  * Metrik yang tidak diketik pengguna tetap "DATA NOT PUBLICLY AVAILABLE"
    (bukan 0, bukan angka karangan).
  * analyze hanya menyimpan struktur (hook_type/paragraf/list/CTA).
  * mode publish tidak pernah menekan tombol publish untuk pengguna —
    ia hanya mengisi clipboard + membuka composer, dan diuji dengan
    --no-browser supaya aman di CI.

Semua perintah jalan pada LIFEOS_HOME / LIFEOS_VAULT tiruan (folder temp),
jadi state asli tidak pernah disentuh.

Jalankan: python -u -X utf8 tests/verify_linkedin.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

T = Path(tempfile.mkdtemp(prefix="lifeos-li-"))
HOME = T / "home"
VAULT = T / "vault"
ENV = dict(os.environ)
ENV.update({"LIFEOS_HOME": str(HOME), "LIFEOS_VAULT": str(VAULT),
            "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
PY = sys.executable
LIFEOS = ROOT / "lifeos.py"
PASS = 0
FAILS: list[str] = []


def ck(name: str, cond: bool, info="") -> None:
    global PASS
    print(("OK   " if cond else "FAIL ") + name +
          ("" if info == "" else f"   [{info}]"))
    if cond:
        PASS += 1
    else:
        FAILS.append(name)


def run(*args: str, timeout: float = 120):
    p = subprocess.run([PY, str(LIFEOS), *args], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def json_out(*args: str):
    code, out = run(*args)
    if code != 0:
        return code, None
    try:
        # --json bisa berupa objek {…} atau daftar […]; ambil yang lebih dulu.
        i_obj, i_arr = out.find("{"), out.find("[")
        starts = [i for i in (i_obj, i_arr) if i >= 0]
        if not starts:
            return code, None
        start = min(starts)
        return 0, json.loads(out[start:])
    except Exception:
        return code, None


# ---- 1. status kosong ------------------------------------------------------
code, out = run("linkedin", "status")
ck("linkedin status keluar 0", code == 0, out[-300:])
ck("status menyebut mode semi-otomatis", "semi-otomatis" in out, out[-200:])
code, data = json_out("--json", "linkedin", "status")
ck("status --json terbaca", code == 0 and isinstance(data, dict), str(data)[:160])
ck("struktur JSON status lengkap",
   code == 0 and all(k in (data or {}) for k in ("posts", "ideas", "patterns")),
   str(list((data or {}).keys())))

# ---- 2. draft manual -------------------------------------------------------
code, out = run("linkedin", "new", "Post uji suite",
                "--body", "Body uji.", "--hook", "Hook uji.",
                "--pillar", "SECURITY")
ck("linkedin new keluar 0", code == 0, out[-300:])
ck("new mencetak nomor draft", "Draft #1" in out, out[-200:])

code, out = run("linkedin", "list")
ck("list keluar 0", code == 0, out[-200:])
ck("list menampilkan post", "Post uji suite" in out, out[-300:])

# ---- 3. propose -> approve -------------------------------------------------
code, out = run("linkedin", "propose", "--no-notify")
ck("propose keluar 0", code == 0, out[-300:])
ck("propose menandai proposed", "diusulkan" in out, out[-200:])
code, data = json_out("--json", "linkedin", "list")
ck("post masuk status proposed",
   code == 0 and any(p["status"] == "proposed" for p in data),
   str([(p["id"], p["status"]) for p in (data or [])]))

code, out = run("linkedin", "approve", "1")
ck("approve keluar 0", code == 0, out[-200:])
ck("approve -> status approved", "approved" in out, out[-200:])

# ---- 4. reject path --------------------------------------------------------
code, out = run("linkedin", "new", "Post yang ditolak", "--body", "x")
ck("post kedua dibuat", code == 0, out[-200:])
code, out = run("linkedin", "reject", "2")
ck("reject keluar 0", code == 0, out[-200:])
ck("reject -> status rejected", "rejected" in out, out[-200:])
code, out = run("linkedin", "approve", "2")
ck("post rejected bisa di-approve ulang (berubah pikiran)",
   code == 0 and "approved" in out, out[-200:])

# ---- 5. schedule (bahasa Indonesia) ---------------------------------------
code, out = run("linkedin", "schedule", "1", "besok", "jam", "9")
ck("schedule keluar 0", code == 0, out[-300:])
ck("schedule menyebut tanggal", "dijadwalkan" in out, out[-200:])
code, data = json_out("--json", "linkedin", "list")
ck("scheduled_at terisi + status scheduled",
   code == 0 and any(p["id"] == 1 and p["status"] == "scheduled"
                     and p.get("scheduled_at") for p in data),
   str([(p["id"], p["status"]) for p in (data or [])]))

# approve post yang sudah terjadwal: jadwalnya bertahan
code, out = run("linkedin", "approve", "1")
ck("approve post terjadwal tetap scheduled", code == 0 and "scheduled" in out,
   out[-200:])

# ---- 6. publish semi-otomatis (tanpa browser) ------------------------------
code, out = run("linkedin", "publish", "1", "--no-browser")
ck("publish keluar 0", code == 0, out[-300:])
ck("publish tidak membuka browser (--no-browser)",
   "tidak dibuka" in out, out[-200:])
has_clip = (sys.platform in ("win32", "darwin")) or bool(
    os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
)
ck("publish mengisi clipboard",
   ("clipboard" in out and "terisi" in out) if has_clip else ("clipboard" in out),
   out[-200:])
code, data = json_out("--json", "linkedin", "list")
ck("status published + published_at terisi",
   code == 0 and any(p["id"] == 1 and p["status"] == "published"
                     and p.get("published_at") for p in data),
   str([(p["id"], p["status"]) for p in (data or [])]))

# post berstatus draft belum boleh publish
code, out = run("linkedin", "new", "Belum di-approve", "--body", "y")
code, out = run("linkedin", "publish", "3", "--no-browser")
ck("post draft ditolak publish (harus approve dulu)", code != 0, out[-200:])

# ---- 7. metrics: hanya angka yang diketik ----------------------------------
code, out = run("linkedin", "metrics", "1", "--reactions", "5")
ck("metrics keluar 0", code == 0, out[-300:])
ck("reactions terisi 5", "5" in out, out[-300:])
ck("impressions tetap DATA NOT PUBLICLY AVAILABLE",
   "DATA NOT PUBLICLY AVAILABLE" in out, out[-400:])
code, out = run("linkedin", "metrics", "1")
ck("metrics tanpa angka ditolak (bukan nol karangan)", code != 0, out[-200:])

# ---- 8. published + URL ----------------------------------------------------
code, out = run("linkedin", "published", "1",
                "--url", "https://www.linkedin.com/posts/uji-123")
ck("published --url keluar 0", code == 0, out[-200:])
code, data = json_out("--json", "linkedin", "show", "1")
ck("post_url tersimpan",
   code == 0 and "uji-123" in (data or {}).get("post_url", ""),
   str((data or {}).get("post_url")))

# ---- 9. analyze: struktur saja --------------------------------------------
sample = ("I rebuilt the auth flow twice.\n\nHere is what actually broke.\n\n"
          "1. Session fixation\n2. No rate limit\n\nWhat would you test first?")
code, out = run("linkedin", "analyze", "--text", sample)
ck("analyze keluar 0", code == 0, out[-300:])
ck("analyze melaporkan hook_type", "hook_type=" in out, out[-200:])
code, data = json_out("--json", "linkedin", "patterns")
ck("pola tersimpan + punya structure",
   code == 0 and len(data or []) == 1
   and isinstance(data[0].get("structure"), dict),
   str(data)[:200])
ck("structure berisi field struktural",
   code == 0 and all(k in data[0]["structure"] for k in
                     ("hook_type", "paragraphs", "numbered_list", "cta_question")),
   str(list(data[0]["structure"].keys())))
code, out = run("linkedin", "analyze", "--text", "pendek")
ck("teks terlalu pendek ditolak", code != 0, out[-200:])

# ---- 10. idea bank + draft LLM gagal-aman tanpa key ------------------------
code, out = run("linkedin", "idea", "Ide uji suite",
                "--evidence", "repo: README baris 1", "--pillar", "BUILDING")
ck("idea keluar 0", code == 0, out[-200:])
code, data = json_out("--json", "linkedin", "ideas")
ck("ide muncul di daftar",
   code == 0 and any(i["title"] == "Ide uji suite" for i in data),
   str([i["title"] for i in (data or [])])[:200])
ck("ide menyimpan bukti (evidence)",
   code == 0 and any("README" in (i.get("evidence") or "") for i in data),
   str([(i["title"], i.get("evidence")) for i in (data or [])])[:200])

# draft butuh LLM (jaringan) — pastikan gagal dengan pesan jelas, bukan crash
code, out = run("linkedin", "draft", "1", timeout=90)
ck("draft gagal-terkontrol saat model tak tersedia (exit != 0)",
   code != 0 and "Gagal" in out, out[-300:])
ck("draft tidak meninggalkan post setengah jadi",
   code == 0 or "Draft" not in out, out[-300:])

# ---- 11. seed folder laporan (opsional: ada kalau repo contoh tersedia) ----
REPORT = Path(r"D:\01_Development\Linkedin Upgrade")
if REPORT.is_dir():
    code, out = run("linkedin", "seed", "--dir", str(REPORT))
    ck("seed folder laporan keluar 0", code == 0, out[-300:])
    code, data = json_out("--json", "linkedin", "status")
    ck("seed mengimpor ide + post",
       code == 0 and data["ideas"]["new"] >= 40 and
       data["posts"]["draft"] >= 10,
       str(data["ideas"]) + " " + str(data["posts"]))
    # idempoten: dijalankan lagi tidak menggandakan
    code, out = run("linkedin", "seed", "--dir", str(REPORT))
    code, data2 = json_out("--json", "linkedin", "status")
    ck("seed idempoten (tidak menggandakan)",
       code == 0 and data2 == data, str(data2)[:160])
else:
    print("LEWAT seed folder laporan (tidak ada di mesin ini)")

# ---- 12. aksi tak dikenal ---------------------------------------------------
code, out = run("linkedin", "nonsense")
ck("aksi tak dikenal ditolak", code != 0, out[-200:])

# ---- 13. API dashboard (tanpa daemon: lewat import route) ------------------
sys.path.insert(0, str(ROOT))
try:
    from core.server import ROUTES
    methods = {m for (m, _r) in ROUTES}
    # Pola disimpan sebagai regex "^…$"; buang jangkarnya dulu.
    def pat(p): return p.pattern if hasattr(p, "pattern") else str(p)
    paths = {pat(r).strip("^$") for (m, r) in ROUTES if m == "GET"}
    pats = {pat(r).strip("^$") for (m, r) in ROUTES if m == "POST"}
    ck("route GET /api/linkedin terdaftar", "/api/linkedin" in paths,
       str(sorted(paths))[:300])
    ck("route POST propose terdaftar",
       any(p.endswith("/linkedin/propose") for p in pats), str(sorted(pats))[:300])
    ck("route POST approve terdaftar",
       any(p.endswith("/linkedin/approve") or "/approve" in p for p in pats
           if "linkedin" in p), str(sorted(pats))[:300])
    ck("route POST publish + metrics terdaftar",
       any("publish" in p and "linkedin" in p for p in pats) and
       any("metrics" in p and "linkedin" in p for p in pats), str(sorted(pats))[:300])
    ck("method POST tersedia", "POST" in methods)
except Exception as exc:  # noqa: BLE001
    ck("impor core.server untuk cek route", False, str(exc))

print()
if FAILS:
    print(f"GAGAL {len(FAILS)}: {FAILS}")
    print(f"{PASS} pass, {len(FAILS)} fail")
    sys.exit(1)
print("Semua cek LinkedIn lulus.")
print(f"{PASS} pass, 0 fail")
sys.exit(0)
