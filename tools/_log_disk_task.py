"""One-off vault log for the disk-cleanup work. Safe to re-run; it upserts by filename."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.log import setup_logging  # noqa: E402
from core.vault import get_vault  # noqa: E402

SUMMARY = (
    "C: 148.9 GB dengan sisa 0.94 GB (99.4 persen penuh). Penyebab utama: "
    "pagefile.sys 18.61 GB, Chrome OptGuideOnDeviceModel 3.98 GB, Composer cache 3.28 GB, "
    "cache installer 2.88 GB, CapCut cache 1.02 GB, go/rustup/lmstudio 5.15 GB. "
    "Ternyata 14 folder profil sudah berupa junction ke D:, sehingga pengukuran awal keliru "
    "menghitung isi D: sebagai pemakaian C:. "
    "Dibuat tools/free-space.ps1: junction Tier 1, env var Tier 2, hapus cache Tier 3, "
    "pagefile manual Tier 4. Mode dry-run bawaan, perlu -Apply untuk eksekusi. "
    "Total yang bisa dipulihkan sekitar 17 GB, plus 18.6 GB bila pagefile dipindah ke D:."
)

DECISIONS = [
    "Pakai mklink /J (junction) bukan symlink /D: tidak butuh Developer Mode nor admin",
    "Simpan file .ps1 ASCII-only dengan BOM; Windows PowerShell 5.1 membaca file tanpa BOM "
    "sebagai cp1252 sehingga karakter UTF-8 merusak parsing string",
    "opencode_copy.db tidak dihapus otomatis (perlu flag -DropTempDB) karena mungkin masih dipakai",
    "Tidak menghapus apa pun tanpa flag -Apply; dry-run adalah default",
]

NEXT = [
    "Jalankan .\\free-space.ps1 -Apply -Tier 3 untuk hapus cache (sekitar 8 GB, paling aman)",
    "Pindahkan pagefile.sys ke D: lewat sysdm.cpl (hemat 18.6 GB, butuh restart)",
    "Jalankan .\\free-space.ps1 -Apply -Tier 1 untuk junction composer/gopath/rustup/lmstudio",
    "Verifikasi Temp\\opencode_copy.db (1.48 GB) sebelum dihapus",
]


def main() -> int:
    setup_logging()
    path = get_vault().log_task(
        title="LifeOS-skrip-pemspahan-disk-C-penuh",
        summary=SUMMARY,
        source="opencode",
        project="agentos",
        files_changed=["LifeOS/tools/free-space.ps1"],
        prompt="yang aman di symlink ke D apa saja ya?",
        decisions=DECISIONS,
        next_steps=NEXT,
        tags=["disk", "windows", "tooling", "agentos"],
    )
    print("OK ->", path.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
