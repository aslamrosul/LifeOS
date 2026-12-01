# -*- coding: utf-8 -*-
"""run_all.py — jalankan seluruh suite verifikasi LifeOS (desk + core).

Pemakaian:
    python tests/run_all.py                # semua suite, state ~/.lifeos dipulihkan
    python tests/run_all.py --ci           # set CI=1 (suite melewatkan screenshot)
    python tests/run_all.py --only verify_theme
    python tests/run_all.py --hotkey       # paksa suite hotkey walau asisten jalan
    python tests/run_all.py --list

Catatan:
  * Tiap suite punya tag platform (lihat SUITES): "any" jalan di Windows,
    Linux, macOS (CLI murni); "gui" butuh display; "win32" butuh API Windows.
    Suite yang tak berlaku di platform ini dicatat LEWAT, bukan gagal — jadi
    run_all tetap bisa dipakai di runner CI Linux/macOS.
  * verify_hotkey butuh TIDAK ada proses ``assistant.py`` yang berjalan,
    karena RegisterHotKey hanya boleh dipegang satu proses. Runner mendeteksi
    hal itu sendiri dan melewatkannya dengan peringatan — kecuali di CI atau
    dengan --hotkey.
  * File state di ~/.lifeos (theme.json, skin.txt, kscale.txt, model.txt)
    disimpan dulu dan dipulihkan di akhir, walau suite gagal.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# Windows (CI maupun lokal) memakai cp1252 sebagai encoding stdout; emoji
# pada keluaran suite membuat print() melempar UnicodeEncodeError.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATE_DIR = Path.home() / ".lifeos"
STATE_FILES = ("theme.json", "skin.txt", "kscale.txt", "model.txt")
OUT_DIR = HERE / "_out"          # log keluaran per suite (di-gitignore)

# (nama, butuh tidak ada asisten yang jalan, platform tempat suite valid)
#   "any"   = lintas platform (stdlib murni, tanpa Tk & tanpa Win32)
#   "gui"   = butuh Tk + display nyata (belum diuji di CI non-Windows)
#   "win32" = butuh API Win32 (GetSystemMetrics / RegisterHotKey)
SUITES = [
    ("verify_cs_scale.py", False, "win32"),
    ("verify_charselect.py", False, "win32"),
    ("verify_scroll.py", False, "gui"),
    ("verify_ui.py", False, "gui"),
    ("verify_theme.py", False, "gui"),
    ("verify_round3.py", False, "gui"),
    ("verify_brain_ph.py", False, "any"),
    ("verify_win.py", False, "gui"),
    ("verify_riwayat.py", False, "gui"),
    ("verify_memories.py", False, "gui"),
    ("verify_chatsync.py", False, "gui"),
    ("verify_telegram_memory.py", False, "any"),
    ("verify_backup.py", False, "any"),
    ("verify_cli.py", False, "any"),
    ("verify_linkedin.py", False, "any"),
    ("test_companion.py", False, "any"),
    ("verify_mobile_api.py", False, "any"),
    ("verify_hotkey.py", True, "win32"),
]

# Alasan suite dilewati di platform ini (dipakai kolom "LEWAT").
SKIP_REASON = {
    "win32": "khusus Windows (Win32)",
    "gui": "butuh GUI/display (belum diuji non-Windows)",
}


def snapshot_state() -> dict:
    """Salin berkas state kecil ~/.lifeos (bila ada) ke memori."""
    snap = {}
    for name in STATE_FILES:
        p = STATE_DIR / name
        try:
            snap[name] = p.read_bytes() if p.exists() else None
        except Exception:
            snap[name] = None if not p.exists() else b""
    return snap


def restore_state(snap: dict) -> None:
    for name, data in snap.items():
        p = STATE_DIR / name
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            if data is None:
                if p.exists():
                    p.unlink()
            else:
                p.write_bytes(data)
        except Exception as exc:            # jangan gagalkan run karena ini
            print(f"  ! gagal pulihkan {name}: {exc}")


def assistant_pids() -> list:
    """PID proses yang sedang menjalankan desk/assistant.py (tanpa diri sendiri)."""
    try:
        sys.path.insert(0, str(ROOT))
        from core.compat import running_pids
        return running_pids("assistant.py", timeout=40)
    except Exception:
        return []


def summarize(out: str):
    """(lulus, gagal) terbaik dari keluaran suite; None bila tak terbaca."""
    m = re.findall(r"(\d+)\s*pass\s*,\s*(\d+)\s*fail", out, re.I)
    if m:
        return int(m[-1][0]), int(m[-1][1])
    m = re.findall(r"(\d+)\s+PASS\s*/\s*(\d+)\s+FAIL", out)
    if m:
        return int(m[-1][0]), int(m[-1][1])
    m = re.findall(r"(\d+)\s*/\s*(\d+)\s*lulus", out, re.I)
    if m:
        a, b = int(m[-1][0]), int(m[-1][1])
        return a, max(0, b - a)
    m = re.findall(r"LULUS\s*:\s*(\d+)\s*gagal", out, re.I)
    if m:
        ok = len(re.findall(r"^\s*(?:ok|OK|PASS)\b", out, re.M))
        return ok, int(m[-1])
    return None


def baseline_state() -> None:
    """Tulis state awal yang sama untuk tiap suite (deterministik, CI maupun lokal)."""
    try:
        for p in (str(ROOT), str(ROOT / "desk")):
            if p not in sys.path:
                sys.path.insert(0, p)
        import assistant as A                     # noqa: WPS433 (impor di fungsi)
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        (STATE_DIR / "skin.txt").write_text("kucing", encoding="utf-8")
        (STATE_DIR / "kscale.txt").write_text("1.000", encoding="utf-8")
        (STATE_DIR / "theme.json").write_text(
            json.dumps(A.DEFAULT_THEME, ensure_ascii=False, indent=2),
            encoding="utf-8")
    except Exception as exc:
        print(f"  ! baseline state dilewati: {exc}")


def tail(out: str) -> str:
    """Semua baris gagal + ekor singkat — cukup untuk diagnosa di CI."""
    lines = [ln for ln in out.splitlines() if ln.strip()]
    bad = [ln for ln in lines
           if re.search(r"\bFAIL\b|Traceback|\bError\b|gagal:|SKIP", ln)]
    ekor = lines[-8:]
    seen = []
    for ln in bad + ekor:
        if ln not in seen:
            seen.append(ln)
    return "\n".join(seen)


def main() -> int:
    ap = argparse.ArgumentParser(description="Jalankan suite verifikasi LifeOS.")
    ap.add_argument("--ci", action="store_true",
                    help="set CI=1 untuk anak proses (suite melewatkan screenshot)")
    ap.add_argument("--only", help="jalankan satu suite saja (mis. verify_ui.py)")
    ap.add_argument("--hotkey", action="store_true",
                    help="paksa suite hotkey walau asisten sedang berjalan")
    ap.add_argument("--list", action="store_true", help="tampilkan daftar suite")
    args = ap.parse_args()

    suites = SUITES
    if args.only:
        want = args.only if args.only.endswith(".py") else args.only + ".py"
        suites = [s for s in SUITES if s[0] == want]
        if not suites:
            print(f"suite tidak dikenal: {args.only}")
            return 2
    if args.list:
        for name, need, plat in suites:
            extra = "butuh asisten mati" if need else plat
            print(f"  {name:24} {extra}")
        return 0

    is_win = sys.platform == "win32"
    only_win = [s for s in suites if s[1]]
    others = [s for s in suites if not s[1]]
    ordered = others + only_win

    env_extra = {"PYTHONIOENCODING": "utf-8"}
    if args.ci:
        env_extra["CI"] = "1"

    running = assistant_pids()
    snap = snapshot_state()
    totals = [0, 0]
    rows = []
    try:
        for name, needs_quiet, plat in ordered:
            path = HERE / name
            if not path.exists():
                rows.append((name, "LEWAT", "berkas tidak ada", "", ""))
                continue
            if plat != "any" and not is_win:
                rows.append((name, "LEWAT", SKIP_REASON.get(plat, plat),
                             "-", "-"))
                continue
            if needs_quiet and running and not args.hotkey:
                rows.append((name, "LEWAT",
                             f"asisten jalan (PID {', '.join(map(str, running))})",
                             "-", "-"))
                continue
            env = dict(os.environ)
            env.update(env_extra)
            baseline_state()
            p = subprocess.run([sys.executable, str(path)], cwd=str(ROOT),
                               capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env)
            out = (p.stdout or "") + (p.stderr or "")
            try:                      # simpan log penuh (debug gagal di CI)
                OUT_DIR.mkdir(parents=True, exist_ok=True)
                (OUT_DIR / f"{name}.log").write_text(out, encoding="utf-8")
            except Exception:
                pass
            sm = summarize(out)
            if sm:
                totals[0] += sm[0]
                totals[1] += sm[1]
            ok = p.returncode == 0 and (sm is None or sm[1] == 0)
            status = "OK" if ok else "GAGAL"
            detail = (f"{sm[0]} pass, {sm[1]} fail" if sm else
                      (f"exit {p.returncode}" if not ok else "exit 0"))
            if not ok:
                detail += f"  (log: tests/_out/{name}.log)"
            rows.append((name, status, detail, "", ""))
            if not ok:
                print(f"--- {name} (gagal) ---")
                print(tail(out))
                print()
    finally:
        restore_state(snap)

    for name, status, detail, _a, _b in rows:
        print(f"  {status:6} {name:24} {detail}")
    print(f"\n  TOTAL {totals[0]} pass, {totals[1]} gagal")
    bad = [r for r in rows if r[1] == "GAGAL"]
    if bad:
        print("  suite gagal:", ", ".join(r[0] for r in bad))
    return 1 if bad or totals[1] else 0


if __name__ == "__main__":
    sys.exit(main())
