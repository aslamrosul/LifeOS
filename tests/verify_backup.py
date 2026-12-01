# -*- coding: utf-8 -*-
"""Suite: `lifeos backup` / `restore` / `--version` / `doctor` + log crash asisten.

Semua uji jalan di `LIFEOS_HOME` tiruan (folder temp), jadi `~/.lifeos` asli
tidak pernah disentuh. Jalankan: python -u -X utf8 tests/verify_backup.py
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar
sys.path.insert(0, str(ROOT / "desk"))
sys.argv = ["verify_backup.py"]

PASS, FAIL = 0, 0
PY = sys.executable
T = Path(tempfile.mkdtemp(prefix="lifeos-verify-"))
HOME = T / "home"
DUMMY_KEY = "kunci-rahasia-ujian"


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS  {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}  {extra}")


def run(*args, home=HOME, timeout=180):
    """Jalankan `lifeos.py <args>` dengan HOME tiruan (terisolasi)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if home is not None:
        env["LIFEOS_HOME"] = str(home)
    return subprocess.run([PY, str(ROOT / "lifeos.py"), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=str(ROOT),
                          timeout=timeout)


def daemon_hidup() -> bool:
    """Cek apakah mesin punya daemon di port 8130 (CI: pasti tidak)."""
    import urllib.error
    import urllib.request

    try:
        urllib.request.urlopen("http://127.0.0.1:8130/", timeout=1.2)
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


# ---- 1. --version & daftar perintah --------------------------------------
r = run("--version")
out = r.stdout + r.stderr
check("--version exit 0", r.returncode == 0, f"exit {r.returncode}")
from core.config import APP_VERSION

check("--version mencetak versi APP_VERSION",
      APP_VERSION in out, out.strip()[:80])
r = run("--help")
out = r.stdout + r.stderr
check("perintah backup terdaftar", "backup" in out, out[:200])
check("perintah restore terdaftar", "restore" in out, out[:200])

# ---- 2. fixture rumah tiruan ---------------------------------------------
# catatan: `lifeos --version` tadi sudah membuat folder logs/ sendiri
(HOME / "state").mkdir(parents=True, exist_ok=True)
(HOME / "logs").mkdir(parents=True, exist_ok=True)
(HOME / "skin.txt").write_text("aplikasi", encoding="utf-8")
(HOME / "kscale.txt").write_text("0.660", encoding="utf-8")
(HOME / "model.txt").write_text("jev", encoding="utf-8")
(HOME / "theme.json").write_text(json.dumps({"preset": "bunny"}),
                                 encoding="utf-8")
(HOME / "secrets.json").write_text(
    json.dumps({"OPENROUTER_API_KEY": DUMMY_KEY}), encoding="utf-8")
(HOME / "logs" / "lifeos.log").write_text("log lama di zip", encoding="utf-8")
(HOME / "logs" / "lokal.txt").write_text("log lokal", encoding="utf-8")
c = sqlite3.connect(str(HOME / "state" / "lifeos.db"))
c.execute("create table activity (id integer primary key, title text)")
c.execute("insert into activity (title) values ('uji')")
c.commit()
c.close()
# WAL/SHM bekas yang wajib hilang setelah DB ditulis balik
(HOME / "state" / "lifeos.db-wal").write_bytes(b"\x00" * 512)
(HOME / "state" / "lifeos.db-shm").write_bytes(b"\x00" * 64)

# ---- 3. backup ------------------------------------------------------------
r = run("backup", "--out", str(T / "zip"))
check("backup exit 0", r.returncode == 0,
      (r.stdout + r.stderr).strip()[:160])
zips = sorted((T / "zip").glob("*.zip"))
check("zip dibuat", len(zips) == 1, str(zips))
z = zips[0] if zips else T / "zip" / "tidak-ada.zip"

with zipfile.ZipFile(z) as zf:
    names = zf.namelist()
    mentah = zf.read("skin.txt") if "skin.txt" in names else b""
check("state UI ikut (skin/kscale/model/theme)",
      all(n in names for n in ("skin.txt", "kscale.txt", "model.txt",
                               "theme.json")), str(names))
check("DB ikut", "state/lifeos.db" in names, str(names))
check("WAL/SHM tidak ikut",
      not any(n.endswith(("-wal", "-shm")) for n in names), str(names))
check("log diarsipkan", "logs/lifeos.log" in names, str(names))
check("rahasia TIDAK ikut backup", "secrets.json" not in names, str(names))
zip_bytes = z.read_bytes() if z.exists() else b""
check("tak ada bocoran kunci di seluruh isi zip",
      DUMMY_KEY.encode() not in zip_bytes, f"ukuran {len(zip_bytes)}")
check("isi skin tertulis benar", mentah == b"aplikasi", str(mentah))

# ---- 4. kerusakan ---------------------------------------------------------
(HOME / "skin.txt").write_text("RUSAK", encoding="utf-8")
(HOME / "model.txt").unlink()
(HOME / "logs" / "lifeos.log").unlink()      # agar tes skip-restore jelas
(HOME / "secrets.json").write_text(
    json.dumps({"OPENROUTER_API_KEY": "kunci-baru-umum"}), encoding="utf-8")

# ---- 5. restore saat daemon hidup harus ditolak (bila mesin punya daemon) --
ada_daemon = daemon_hidup()
r = run("restore", str(z), "--yes")
if ada_daemon:
    out = r.stdout + r.stderr
    check("restore ditolak selama daemon hidup",
          r.returncode == 1 and "daemon" in out, out.strip()[:200])
    check("data tak tersentuh saat ditolak",
          (HOME / "skin.txt").read_text(encoding="utf-8") == "RUSAK")
else:
    print("SKIP  restore ditolak saat daemon hidup (mesin ini tanpa daemon)")
    check("restore jalan langsung tanpa --force (tanpa daemon)",
          r.returncode == 0, (r.stdout + r.stderr).strip()[:200])

# ---- 6. restore --force ---------------------------------------------------
if r.returncode != 0 or not ada_daemon:
    r = run("restore", str(z), "--yes", "--force")
    out = r.stdout + r.stderr
    check("restore --force exit 0", r.returncode == 0, out.strip()[:200])
    check("5 berkas ditulis (log dilewati)",
          "5 berkas ditulis" in out, out.strip()[:200])

check("skin.txt pulih",
      (HOME / "skin.txt").read_text(encoding="utf-8") == "aplikasi")
check("kscale.txt pulih",
      (HOME / "kscale.txt").read_text(encoding="utf-8") == "0.660")
check("model.txt pulih (tadi dihapus)",
      (HOME / "model.txt").read_text(encoding="utf-8") == "jev")
check("theme.json pulih",
      json.loads((HOME / "theme.json").read_text(encoding="utf-8"))
      == {"preset": "bunny"})
check("rahasia lokal tak tertimpa zip tanpa rahasia",
      json.loads((HOME / "secrets.json").read_text(encoding="utf-8"))
      .get("OPENROUTER_API_KEY") == "kunci-baru-umum")
check("WAL/SHM lama dibuang (cegah korupsi DB)",
      not (HOME / "state" / "lifeos.db-wal").exists()
      and not (HOME / "state" / "lifeos.db-shm").exists())
c = sqlite3.connect(str(HOME / "state" / "lifeos.db"))
n = c.execute("select count(*) from activity").fetchone()[0]
c.close()
check("isi DB pulih utuh", n == 1, f"{n} baris")
check("log lokal tak disentuh",
      (HOME / "logs" / "lokal.txt").read_text(encoding="utf-8") == "log lokal")
log_txt = ((HOME / "logs" / "lifeos.log").read_text(encoding="utf-8")
           if (HOME / "logs" / "lifeos.log").exists() else "")
check("log di zip TIDAK ditulis balik", "log lama di zip" not in log_txt,
      log_txt[:80])

# ---- 7. backup --with-secrets --------------------------------------------
r = run("backup", "--with-secrets", "--out", str(T / "zip2"))
check("backup --with-secrets exit 0", r.returncode == 0,
      (r.stdout + r.stderr).strip()[:160])
z2 = sorted((T / "zip2").glob("*.zip"))
check("zip kedua dibuat", bool(z2), str(z2))
if z2:
    with zipfile.ZipFile(z2[-1]) as zf:
        nm = zf.namelist()
        isi = zf.read("secrets.json") if "secrets.json" in nm else b""
    check("rahasia ikut HANYA bila diminta", "secrets.json" in nm, str(nm))
    check("isi rahasia ikut utuh",
          b"kunci-baru-umum" in isi, str(isi[:60]))

# ---- 8. penolakan tak wajar ----------------------------------------------
r = run("restore", str(T / "tak-ada.zip"), "--yes")
check("zip hilang -> exit 1 dengan pesan",
      r.returncode == 1 and "tak ditemukan" in (r.stdout + r.stderr),
      (r.stdout + r.stderr).strip()[:200])

# ---- 9. doctor ------------------------------------------------------------
r = run("doctor")
dok = r.stdout + r.stderr
check("doctor exit 0", r.returncode == 0, f"exit {r.returncode}")
check("doctor menampilkan banner", "LifeOS doctor" in dok, dok[:200])
check("doctor cek asisten desktop", "Asisten desktop" in dok, dok[:400])
check("doctor cek hotkey Ctrl+Alt+K", "Hotkey Ctrl+Alt+K" in dok, dok[:400])
check("doctor cek daemon", "Daemon (dashboard)" in dok, dok[:400])
if sys.platform == "win32":
    check("launcher VBS bebas BOM (repo maupun startup)",
          "tanpa BOM" in dok,
          [ln for ln in dok.splitlines() if "VBS" in ln])
else:
    check("launcher POSIX dilaporkan (install/install.sh)",
          "install/install.sh" in dok,
          [ln for ln in dok.splitlines()
           if "VBS" in ln or "install/install" in ln])

# ---- 10. log crash asisten (tanpa menyentuh berkas asli) ------------------
try:
    try:
        import assistant as A                      # noqa: E402
    except ModuleNotFoundError as _exc:
        # runner tanpa tkinter -> dilewati, bukan dihitung gagal
        raise _state.NoDisplay(f"tkinter tak tersedia ({_exc})") from _exc

    fake = T / "logs" / "assistant.log"
    A.CRASH_LOG = fake
    check("log_crash tertulis ke berkas",
          A.log_crash("uji crash baris") is None and fake.exists()
          and "uji crash baris" in fake.read_text("utf-8"), str(fake))
    A.CRASH_LOG = Path(r"Z:\tak-ada-drive\x.log")
    try:
        A.log_crash("harus diam")
        diam = True
    except Exception as exc:                    # noqa: BLE001
        diam = False
        print(f"        -> {exc}")
    check("log_crash diam (tak meledak) walau folder tak tertulis", diam)
    A.CRASH_LOG = T / "logs" / "gede.log"
    A.CRASH_LOG.write_text("x" * (600 * 1024), encoding="utf-8")
    A.log_crash("setelah rotasi")
    check("rotasi log 512 KB",
          A.CRASH_LOG.with_suffix(".log.old").exists()
          and "setelah rotasi" in A.CRASH_LOG.read_text("utf-8"))
    check("Assistant punya jaring pengaman callback Tk",
          hasattr(A.Assistant, "report_callback_exception"))

    A.CRASH_LOG = T / "logs" / "callback.log"
    if sys.platform == "win32":
        if not _state.display_ok():
            raise _state.NoDisplay("jendela Tk tak bisa dibuat (runner headless)")
        app = A.Assistant()
    else:
        # Suite bertag "any": uji report_callback_exception langsung tanpa
        # membuka jendela overlay desktop di runner CI POSIX.
        app = A.Assistant.__new__(A.Assistant)
    try:
        try:
            raise ValueError("ledakan dari callback")
        except ValueError:
            tb = sys.exc_info()[2]
            app.report_callback_exception(ValueError, ValueError("ledakan"),
                                          tb)
        check("callback Tk yang meledak ikut terekam",
              A.CRASH_LOG.exists() and "ledakan" in A.CRASH_LOG.read_text("utf-8"),
              str(A.CRASH_LOG))
    finally:
        if sys.platform == "win32":
            app.destroy()
except _state.NoDisplay as exc:
    print(f"SKIP: {exc} -> uji instance asisten dilewati")
except Exception as exc:                        # noqa: BLE001
    check("modul asisten bisa diimpor", False,
          f"{exc.__class__.__name__}: {exc}")

print(f"\n{PASS} PASS / {FAIL} FAIL (total {PASS + FAIL})")
sys.exit(1 if FAIL else 0)
