# -*- coding: utf-8 -*-
"""secret_scan.py — cari rahasia (token/password/key) di berkas yang dilacak git.

Dijalankan lokal maupun di CI sebelum suite uji. Bila ada temuan, keluar
dengan kode 1 sehingga pipeline gagal.

Aturan main:
  * hanya berkas yang di-track git (artefak lokal tak pernah dipindai)
  * cuplikan yang dicetak dipotong — rahasia tidak pernah dicetak utuh
  * berkas pemindai ini sendiri dilewati (agar polanya tak match dirinya)
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = Path(__file__).name

PATTERNS = [
    ("telegram bot token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b")),
    ("github token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("openai-style key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("api key literal", re.compile(
        r"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[=:]\s*"
        r"[\"'][^\"'\s]{12,}[\"']")),
]

BANNED = [
    re.compile(r"(^|/)\.env(\.|$)"),
    re.compile(r"(^|/)secrets?\.json$"),
    re.compile(r"(^|/)config\.json$"),
    re.compile(r"\.(pem|key|pfx|p12)$"),
    re.compile(r"(^|/)id_rsa"),
    re.compile(r"(^|/)botfather-task\.json$"),
]


def tracked_files() -> list:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=str(ROOT),
                             capture_output=True, text=True, timeout=60).stdout
        files = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if files:
            return files
    except Exception:
        pass
    skip = {".git", "__pycache__", "node_modules", ".venv", "venv"}
    return [str(p.relative_to(ROOT)).replace("\\", "/")
            for p in ROOT.rglob("*")
            if p.is_file() and not (skip & set(p.parts))]


def main() -> int:
    files = tracked_files()
    findings = []
    for rel in files:
        if rel == f"tests/{SELF}" or rel == SELF:
            continue
        path = ROOT / rel
        for banned in BANNED:
            if banned.search(rel):
                findings.append((rel, 0, "nama berkas terlarang", rel))
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for label, pat in PATTERNS:
            for m in pat.finditer(text):
                line = text[:m.start()].count("\n") + 1
                snippet = m.group(0)[:10] + "…"
                findings.append((rel, line, label, snippet))

    print(f"  pindai {len(files)} berkas ter-track")
    if not findings:
        print("  AMAN: tidak ada rahasia terdeteksi")
        return 0
    for rel, line, label, snip in findings:
        loc = f"{rel}:{line}" if line else rel
        print(f"  TEMU  {loc}  [{label}]  {snip}")
    print(f"\n  {len(findings)} temuan — berhenti (jangan commit rahasia)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
