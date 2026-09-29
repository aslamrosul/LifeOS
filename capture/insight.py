"""Catat insight cepat ke Obsidian (stdlib only).
Contoh: python insight.py "Jev pilih, code yang pastikan" --sumber youtube --tag jev --tag agent
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

VAULT = Path("D:/ObsidianVault")
INSIGHTS = VAULT / "50_Insights"
DAILY = VAULT / "10_Daily"


def slugify(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())[:5]
    return "-".join(words) or "insight"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("teks", help="isi insight (tulis dalam kutip)")
    ap.add_argument("--sumber", default="manual", help="youtube|x|web|buku|manual...")
    ap.add_argument("--link", default="", help="URL sumber bila ada")
    ap.add_argument("--tag", action="append", default=[], help="boleh banyak")
    ap.add_argument("--project", default="umum")
    a = ap.parse_args()

    now = datetime.now()
    stamp = now.strftime("%Y-%m-%d-%H%M")
    day = now.strftime("%Y-%m-%d")
    clock = now.strftime("%H:%M")
    slug = slugify(a.teks)
    INSIGHTS.mkdir(parents=True, exist_ok=True)
    DAILY.mkdir(parents=True, exist_ok=True)

    tags = " ".join(f"#{t.strip('#')}" for t in a.tag)
    path = INSIGHTS / f"{stamp}-{slug}.md"
    path.write_text(
        "---\n"
        f"date: {now:%Y-%m-%d %H:%M}\n"
        f"source: {a.sumber}\n"
        f"project: {a.project}\n"
        f"tags: [{', '.join(a.tag)}]\n"
        + (f"link: {a.link}\n" if a.link else "")
        + "---\n\n"
        f"# {a.teks[:80]}\n\n"
        f"{a.teks}\n\n"
        f"{tags}\n",
        encoding="utf-8",
    )

    daily = DAILY / f"{day}.md"
    if not daily.exists():
        daily.write_text(f"# {day}\n", encoding="utf-8")
    with daily.open("a", encoding="utf-8") as f:
        f.write(f"- {clock} [insight]({path.relative_to(VAULT).as_posix()}) (manual) — {a.teks[:100]}\n")

    print(f"OK: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
