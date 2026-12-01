"""linkedin.py — pipeline konten LinkedIn (stdlib only, semi-otomatis).

Dibangun atas permintaan "analisis LinkedIn, tiru pola postingan orang,
sesuaikan ke saya, autopost, rekomendasi posting" — dengan tiga keputusan
yang sudah dipilih pengguna:

  1. Semi-otomatis, bukan autopost penuh: sistem menyiapkan draft + jadwal,
     pengguna yang menekan publish (salin ke clipboard + buka LinkedIn).
  2. Membaca postingan orang memakai Playwright (opsional, dipanggil lazily);
     kalau LinkedIn menampilkan login wall, jujur bilang dan minta tempel teks.
  3. Rekomendasi + approve: ``propose`` memilih draft terbaik tiap minggu,
     kirim notifikasi Telegram ber tombol Setujui / Tolak.

Aturan keras proyek ini:

  * **Struktur boleh, frasa jangan.** ``analyze_text`` menyimpan pola
    (hook_type, jumlah paragraf, gaya list, CTA) — draft LLM dibuat dari
    deskripsi struktur itu dan DILARANG menyalin kalimat dari post aslinya.
  * **Tanpa metrik karangan.** Kolom metrik bernilai NULL berarti
    "DATA NOT PUBLICLY AVAILABLE"; ``metrics`` hanya mengisi angka yang
    benar-benar diketik pengguna.
  * **Bukti dulu.** Setiap ide punya baris ``evidence`` (file/kalimat di repo
    pengguna); prompt draft menyuruh LLM hanya mengklaim isi bukti itu.

Alur status post::

    draft ──propose──> proposed ──approve──> approved ──schedule──> scheduled
      │                    │                                            │
      └── manual ──────────┴──reject──> rejected          publish ───────┘
                                                              └──> published
                                                                   (+ metrics)
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import subprocess
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from core.db import get_db
from core.log import get_logger

log = get_logger("lifeos.linkedin")

__all__ = [
    "STATUSES", "WIB_OFFSET",
    "analyze_text", "list_patterns", "scrape",
    "add_idea", "list_ideas", "seed_dir",
    "draft_from_idea", "new_post",
    "list_posts", "get_post", "propose", "approve", "reject",
    "schedule", "publish", "mark_published", "record_metrics",
    "status_summary",
]

STATUSES = ("draft", "proposed", "approved", "scheduled", "published", "rejected")
WIB_OFFSET = 7 * 3600  # Asia/Jayapura Jakarta, tanpa libur DST

POST_SYSTEM = (
    "You ghostwrite LinkedIn posts for aslamrosul, an early-career developer "
    "who builds surprisingly serious technical projects (traffic monitoring "
    "with ESP32+AWS, a privacy-first Chrome extension, a stdlib-only Agent OS). "
    "Rules, non-negotiable:\n"
    "- Sound like one real person typing after shipping something. No corporate "
    "voice, no 'excited to announce', no emoji chains, no engagement bait.\n"
    "- NEVER invent metrics, benchmark numbers, user counts or accuracy claims. "
    "Only claims present in the EVIDENCE section may appear as facts; anything "
    "else must be phrased as an open question or left out entirely.\n"
    "- Follow the PATTERN only as a structural recipe (hook style, paragraph "
    "rhythm, list usage, CTA shape). Reuse ZERO sentences from it.\n"
    "- Body: 900-1300 characters, short paragraphs separated by blank lines, "
    "at most one short list, ends with a genuine question to specialists.\n"
    "- Write in English unless the idea text says otherwise.\n"
    "Output format, exactly:\n"
    "HOOK A: <one line>\n"
    "HOOK B: <one line>\n"
    "HOOK C: <one line>\n"
    "\n"
    "<post body, no headings, no hashtags>"
)

_REPO_ALIAS = {
    "traffic": "adaptive-traffic-monitoring",
    "wd": "WomanDefender",
    "lifeos": "LifeOS",
    "aegisid": "AegisID",
}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _now() -> float:
    return time.time()


def _wib_now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone(_dt.timedelta(seconds=WIB_OFFSET)))


def _load_json(raw: Any, default: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def _row(row: dict | None) -> dict | None:
    """Deserialize kolom JSON + tampilkan metrik NULL sebagai label jujur."""
    if not row:
        return None
    out = dict(row)
    if "hooks" in out:
        out["hooks"] = _load_json(out.get("hooks"), [])
    if "structure" in out:
        out["structure"] = _load_json(out.get("structure"), {})
    for key in ("impressions", "reactions", "comments", "reposts",
                "profile_views", "link_clicks"):
        if key in out and out[key] is None:
            out[key] = "DATA NOT PUBLICLY AVAILABLE"
    return out


# --------------------------------------------------------------------------- #
# 1. analisis pola postingan orang (struktur saja)
# --------------------------------------------------------------------------- #
def classify_hook(line: str) -> str:
    """Klasifikasi gaya baris pembuka — struktur, bukan isi."""
    low = (line or "").strip().lower()
    if not low:
        return "empty"
    if low.endswith("?") or low.startswith(("how ", "why ", "what ")):
        return "question"
    if re.match(r"^\d+\b", low) or re.search(r"\b\d+\s+(things|ways|lessons|reasons)\b", low):
        return "numbered"
    if re.match(r"^(i|i've|i spent|i built|i tried|my )\b", low):
        return "first_person"
    if re.match(r"^(stop|don't|nobody|never|stop building|forget)\b", low):
        return "contrarian"
    if re.match(r"^(here'?s|the)\b", low):
        return "statement"
    return "statement"


def analyze_text(text: str, url: str = "", author: str = "",
                 source: str = "manual") -> dict:
    """Ekstrak STRUKTUR satu postingan lalu simpan sebagai pola.

    Teks asli disimpan hanya sebagai referensi bacaan; yang dipakai untuk
    draft selanjutnya adalah hasil ``structure`` — dan prompt draft secara
    eksplisit melarang menyalin frasa apa pun dari teks itu.
    """
    clean = (text or "").strip()
    if len(clean) < 40:
        raise ValueError("teks terlalu pendek untuk dianalisis (min ~40 huruf)")
    lines = [l.strip() for l in clean.splitlines() if l.strip()]
    paragraphs = [p for p in re.split(r"\n\s*\n", clean) if p.strip()]
    hashtags = re.findall(r"#(\w+)", clean)
    structure = {
        "hook": lines[0][:200] if lines else "",
        "hook_type": classify_hook(lines[0] if lines else ""),
        "lines": len(lines),
        "paragraphs": len(paragraphs),
        "words": len(clean.split()),
        "numbered_list": any(re.match(r"^\d+[.)]\s", l) for l in lines),
        "bullets": any(re.match(r"^[-•●▪*]\s", l) for l in lines),
        "cta_question": bool(lines and lines[-1].endswith("?")),
        "hashtags": hashtags[:8],
        "emoji": bool(re.search(r"[\U0001F300-\U0001FAFF☀-➿]", clean)),
        "blank_line_rhythm": len(paragraphs) >= 3,
    }
    db = get_db()
    cur = db.execute(
        "INSERT INTO li_patterns(url,author,text,hook,structure,source,created_at)"
        " VALUES(?,?,?,?,?,?,?)",
        (url, author, clean, structure["hook"],
         json.dumps(structure, ensure_ascii=False), source, _now()),
    )
    log.info("pola LinkedIn tersimpan id=%s hook_type=%s",
             cur.lastrowid, structure["hook_type"])
    return {"id": cur.lastrowid, "hook": structure["hook"], **structure}


def list_patterns(limit: int = 20) -> list[dict]:
    rows = get_db().query(
        "SELECT id,url,author,hook,structure,source,created_at "
        "FROM li_patterns ORDER BY created_at DESC LIMIT ?", (limit,))
    return [_row(r) for r in rows]  # type: ignore[misc]


def scrape(url: str, timeout: int = 30) -> dict:
    """Ambil teks postingan LinkedIn publik memakai Playwright (chromium).

    LinkedIn sering menampilkan login wall ke pengunjung anonim — dalam kasus
    itu fungsi ini mengembalikan ``{"ok": False, "reason": ...}`` dan
    pengguna diarahkan ke ``lifeos linkedin analyze --text "..."`` (tempel).
    """
    if not re.match(r"https?://(www\.)?linkedin\.com/", url or ""):
        raise ValueError("hanya URL linkedin.com yang didukung")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"ok": False,
                "reason": "Playwright belum terpasang (pip install playwright "
                          "& playwright install chromium). Alternatif: tempel "
                          "teks post via `lifeos linkedin analyze --text \"...\"`."}
    authwall = False
    body = ""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(
                user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/124.0 Safari/537.36"))
            page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
            page.wait_for_timeout(2500)
            authwall = page.url.startswith("https://www.linkedin.com/authwall") or \
                page.locator("form.login-form").count() > 0
            # Beberapa kemungkinan wadah teks post (LinkedIn berganti-ganti).
            for selector in (
                "div.feed-shared-update-v2__description",
                "div.update-components-text",
                "article",
                "main",
            ):
                loc = page.locator(selector)
                if loc.count() and (loc.first.inner_text() or "").strip():
                    body = loc.first.inner_text().strip()
                    break
        except Exception as exc:  # noqa: BLE001 — laporkan apa adanya
            return {"ok": False, "reason": f"gagal memuat halaman: {exc}"}
        finally:
            browser.close()
    if authwall:
        return {"ok": False,
                "reason": "LinkedIn menampilkan login wall untuk URL ini. "
                          "Buka post di browser, salin teksnya, lalu jalankan: "
                          "lifeos linkedin analyze --text \"...\" --url <url>"}
    if len(body) < 60:
        return {"ok": False,
                "reason": "teks post tidak terbaca (halaman kosong / butuh "
                          "login). Tempel manual: lifeos linkedin analyze "
                          "--text \"...\""}
    return {"ok": True, "text": body}


# --------------------------------------------------------------------------- #
# 2. bank ide berbasis bukti
# --------------------------------------------------------------------------- #
def add_idea(title: str, evidence: str = "", pillar: str = "",
             audience: str = "", fmt: str = "text", value: str = "") -> dict:
    title = (title or "").strip()
    if not title:
        raise ValueError("judul ide kosong")
    db = get_db()
    cur = db.execute(
        "INSERT INTO li_ideas(title,evidence,pillar,audience,format,value,"
        "created_at) VALUES(?,?,?,?,?,?,?)",
        (title, evidence, pillar, audience, fmt, value, _now()),
    )
    return {"id": cur.lastrowid, "title": title, "status": "new"}


def list_ideas(status: str = "all", limit: int = 100) -> list[dict]:
    where, params = "", []
    if status != "all":
        where, params = "WHERE status=?", (status,)
    return get_db().query(
        f"SELECT * FROM li_ideas {where} ORDER BY id DESC LIMIT ?",
        (*params, limit))


def _parse_ideas_md(path: Path) -> list[dict]:
    """Baris `1. Judul | repo | bukti | PILLAR | audiens | format | nilai`."""
    out: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*(\d+)\.\s+(.+)$", line)
        if not m or "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 6:
            continue
        title = re.sub(r"^\d+\.\s+", "", parts[0])
        repo, evidence, pillar = parts[1], parts[2], parts[3].upper()
        audience = parts[4] if len(parts) > 4 else ""
        fmt = parts[5] if len(parts) > 5 else "text"
        value = parts[6].upper() if len(parts) > 6 else ""
        repo = _REPO_ALIAS.get(repo.lower(), repo)
        if evidence and repo and repo.lower() not in evidence.lower():
            evidence = f"{repo}: {evidence}"
        out.append({"title": title, "evidence": evidence, "pillar": pillar,
                    "audience": audience, "format": fmt, "value": value})
    return out


def _parse_posts_md(path: Path) -> list[dict]:
    """Post final dari 06_final_posts.md (format HOOK A/B/C + FINAL POST)."""
    raw = path.read_text(encoding="utf-8")
    chunks = re.split(r"(?m)^## POST \d+\s*[—-]\s*", raw)[1:]
    out: list[dict] = []
    known = ("HOOK A", "HOOK B", "HOOK C", "FINAL POST", "VISUAL", "CAROUSEL",
             "VIDEO", "CTA", "HASHTAGS", "AUDIENCE", "WHY", "EVIDENCE")
    for chunk in chunks:
        title = chunk.splitlines()[0].strip()
        title = re.sub(r"\s*\(idea #\d+\)\s*$", "", title)
        fields: dict[str, str] = {}
        body_lines: list[str] = []
        current: str | None = None
        for line in chunk.splitlines()[1:]:
            m = re.match(r"^([A-Z][A-Z /]+):\s*(.*)$", line)
            if m and m.group(1).strip() in known:
                current = m.group(1).strip()
                fields[current] = m.group(2).strip()
                if current == "FINAL POST":
                    body_lines = [m.group(2)] if m.group(2) else []
                continue
            if current == "FINAL POST":
                body_lines.append(line)
            elif current and line.strip():
                fields[current] = (fields[current] + " " + line.strip()).strip()
        hooks = [fields.get(f"HOOK {x}", "") for x in "ABC"]
        if not title or not any(hooks):
            continue
        out.append({
            "title": title,
            "body": "\n".join(body_lines).strip(),
            "hooks": [h for h in hooks if h],
            "visual": fields.get("VISUAL", "") or fields.get("VIDEO", ""),
            "cta": fields.get("CTA", ""),
            "hashtags": fields.get("HASHTAGS", ""),
            "audience": fields.get("AUDIENCE", ""),
            "evidence": fields.get("EVIDENCE", ""),
        })
    return out


def seed_dir(directory: str) -> dict:
    """Impor bank ide + post final dari folder laporan LinkedIn Upgrade."""
    base = Path(directory)
    if not base.is_dir():
        raise ValueError(f"folder tidak ditemukan: {base}")
    db = get_db()
    added = {"ideas": 0, "posts": 0}
    ideas_file = next(iter(base.glob("05_ideas*.md")), None)
    if ideas_file:
        for idea in _parse_ideas_md(ideas_file):
            exists = db.query_one(
                "SELECT id FROM li_ideas WHERE title=?", (idea["title"],))
            if exists:
                continue
            add_idea(title=idea["title"], evidence=idea["evidence"],
                     pillar=idea["pillar"], audience=idea["audience"],
                     fmt=idea["format"], value=idea["value"])
            added["ideas"] += 1
    posts_file = next(iter(base.glob("06_final_posts*.md")), None)
    if posts_file:
        for post in _parse_posts_md(posts_file):
            exists = db.query_one(
                "SELECT id FROM li_posts WHERE title=?", (post["title"],))
            if exists:
                continue
            new_post(**post)
            added["posts"] += 1
    return added


# --------------------------------------------------------------------------- #
# 3. draft: manual atau via LLM (struktur pola + bukti ide)
# --------------------------------------------------------------------------- #
def new_post(title: str, body: str = "", hooks: list[str] | None = None,
             pillar: str = "", audience: str = "", fmt: str = "text",
             visual: str = "", cta: str = "", hashtags: str = "",
             evidence: str = "", pattern_id: int | None = None,
             idea_id: int | None = None, status: str = "draft") -> dict:
    title = (title or "").strip()
    if not title:
        raise ValueError("judul post kosong")
    if status not in STATUSES:
        raise ValueError(f"status tidak dikenal: {status}")
    now = _now()
    cur = get_db().execute(
        "INSERT INTO li_posts(title,body,hooks,pillar,audience,format,visual,"
        "cta,hashtags,evidence,pattern_id,idea_id,status,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (title, body, json.dumps(hooks or []), pillar, audience, fmt, visual,
         cta, hashtags, evidence, pattern_id, idea_id, status, now, now),
    )
    return {"id": cur.lastrowid, "title": title, "status": status}


def _llm_post(prompt: str, max_tokens: int = 900) -> str:
    """Panggil rantai model OpenRouter milik brain, dengan sistem post sendiri."""
    from notify import brain

    key = brain._api_key()          # gagal cepat kalau belum ada key
    last: Exception | None = None
    payload = json.dumps({
        "model": "",  # diisi per percobaan di bawah
        "max_tokens": max_tokens,
        "temperature": 0.8,
        "messages": [{"role": "system", "content": POST_SYSTEM},
                     {"role": "user", "content": prompt}],
    }).encode()
    for model in brain._model_chain()[:brain.CHAIN_MAX]:
        body = dict(json.loads(payload))
        body["model"] = model
        req = urllib.request.Request(
            brain.API_URL, data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as res:
                data = json.loads(res.read().decode())
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                brain._remember_model(model)
                return content.strip()
            raise ValueError("konten kosong")
        except Exception as exc:  # noqa: BLE001 — lanjut model berikutnya
            last = exc
            continue
    raise RuntimeError(f"semua model gagal: {last}")


def _parse_draft(text: str) -> dict:
    hooks: list[str] = []
    body_lines: list[str] = []
    in_body = False
    for line in text.splitlines():
        m = re.match(r"^HOOK\s+([ABC])[:.]\s*(.+)$", line.strip(), re.I)
        if m and not in_body:
            hooks.append(m.group(2).strip())
            continue
        if not line.strip() and not hooks:
            continue
        if not hooks or (not in_body and line.strip() == "" and hooks):
            in_body = True
            continue
        in_body = True
        body_lines.append(line)
    body = "\n".join(body_lines).strip()
    if not hooks and body:
        hooks = [body.splitlines()[0][:140]]
    return {"hooks": hooks, "body": body}


def draft_from_idea(idea_id: int, pattern_id: int | None = None) -> dict:
    """Buat draft post dari satu ide (bukti repo) + satu pola (struktur)."""
    db = get_db()
    idea = db.query_one("SELECT * FROM li_ideas WHERE id=?", (idea_id,))
    if not idea:
        raise ValueError(f"ide #{idea_id} tidak ditemukan")
    pattern: dict | None = None
    if pattern_id:
        pattern = db.query_one(
            "SELECT structure FROM li_patterns WHERE id=?", (pattern_id,))
    else:
        pattern = db.query_one(
            "SELECT structure FROM li_patterns ORDER BY RANDOM() LIMIT 1")
    structure = _load_json((pattern or {}).get("structure"), {})

    prompt = (
        "IDEA\n"
        f"Judul: {idea['title']}\n"
        f"Buksi di repo (satu-satunya sumber fakta): {idea.get('evidence') or '-'}\n"
        f"Topik/pilar: {idea.get('pillar') or '-'}   Audiens: {idea.get('audience') or '-'}\n"
        "\nPATTERN (structural recipe ONLY — zero sentence reuse)\n"
        f"{json.dumps(structure, ensure_ascii=False) or '(none — use the house style above)'}\n"
        "\nWrite the post now."
    )
    raw = _llm_post(prompt)
    parsed = _parse_draft(raw)
    if not parsed["body"].strip():
        raise ValueError("model tidak menghasilkan body post")
    record = new_post(
        title=idea["title"],
        body=parsed["body"],
        hooks=parsed["hooks"],
        pillar=idea.get("pillar") or "",
        audience=idea.get("audience") or "",
        fmt=idea.get("format") or "text",
        evidence=idea.get("evidence") or "",
        pattern_id=pattern_id or (pattern and db.query_one(
            "SELECT id FROM li_patterns WHERE structure=?",
            (json.dumps(structure, ensure_ascii=False),)) or {}).get("id"),
        idea_id=idea_id,
    )
    db.execute("UPDATE li_ideas SET status='used' WHERE id=?", (idea_id,))
    return record


# --------------------------------------------------------------------------- #
# 4. alur antrean: propose → approve → schedule → publish → metrics
# --------------------------------------------------------------------------- #
def list_posts(status: str = "all", limit: int = 50) -> list[dict]:
    where, params = "", []
    if status != "all":
        where, params = "WHERE status=?", (status,)
    rows = get_db().query(
        f"SELECT * FROM li_posts {where} "
        "ORDER BY COALESCE(scheduled_at, 1e18) ASC, id DESC LIMIT ?",
        (*params, limit))
    return [_row(r) for r in rows]  # type: ignore[misc]


def get_post(post_id: int) -> dict:
    row = _row(get_db().query_one("SELECT * FROM li_posts WHERE id=?", (post_id,)))
    if not row:
        raise ValueError(f"post #{post_id} tidak ditemukan")
    return row


def propose(count: int = 2, notify: bool = True,
            reminder: bool = False) -> list[dict]:
    """Usulkan `count` draft terbaik untuk minggu ini (pillar dirotasi)."""
    db = get_db()
    drafts = db.query(
        "SELECT * FROM li_posts WHERE status='draft' ORDER BY "
        "CASE pillar WHEN 'SECURITY' THEN 0 WHEN 'ENGINEERING' THEN 1 "
        "WHEN 'BUILDING' THEN 2 ELSE 3 END, id ASC")
    if not drafts:
        raise ValueError("tidak ada draft. Buat dulu: lifeos linkedin draft <ide>")
    picked: list[dict] = []
    used_pillars: set[str] = set()
    for row in drafts:
        pillar = (row.get("pillar") or "").upper()
        if pillar in used_pillars and len(drafts) > count:
            continue
        used_pillars.add(pillar)
        db.execute("UPDATE li_posts SET status='proposed', updated_at=? "
                   "WHERE id=?", (_now(), row["id"]))
        picked.append(_row(db.query_one(
            "SELECT * FROM li_posts WHERE id=?", (row["id"],))))
        if len(picked) >= count:
            break
    if reminder:
        from modules import tasks as task_mod
        exists = db.query_one(
            "SELECT task_uid FROM tasks WHERE title LIKE 'Usulkan post LinkedIn%' "
            "AND status='open'")
        if not exists:
            task_mod.add("Usulkan post LinkedIn (lifeos linkedin propose)",
                         when="setiap Senin jam 9", source="lifeos",
                         project="linkedin", kind="ritual")
    if notify:
        _notify_proposal(picked)
    return picked


def _notify_proposal(posts: list[dict]) -> None:
    try:
        from notify.telegram import get_bot
        bot = get_bot()
        if not bot.configured or not posts:
            return
        lines = ["Terdapat usulan post LinkedIn minggu ini:", ""]
        for p in posts:
            hooks = p.get("hooks") or []
            lines.append(f"#{p['id']} — {p['title']}")
            if hooks:
                lines.append(f"  hook A: {hooks[0]}")
            lines.append("")
        lines.append("Setujui via tombol di bawah, atau jalankan "
                     "`lifeos linkedin approve <id>`.")
        buttons = [[{"text": f"✅ #{p['id']}", "callback_data": f"li_ok:{p['id']}"},
                    {"text": f"❌ #{p['id']}", "callback_data": f"li_no:{p['id']}"}
                    ] for p in posts]
        bot.notify("\n".join(lines), buttons=buttons, title="LinkedIn")
    except Exception as exc:  # noqa: BLE001 — notifikasi tak boleh menjatuhkan
        log.warn("notifikasi proposal LinkedIn gagal: %s", exc)


def approve(post_id: int) -> dict:
    """Setujui usulan. Post yang sudah dijadwalkan tetap scheduled (jadwalnya
    dipertahankan — approve hanya menghapus tanda 'menunggu persetujuan')."""
    post = get_post(post_id)
    if post["status"] not in ("proposed", "draft", "rejected", "scheduled"):
        raise ValueError(f"status {post['status']} tidak bisa di-approve")
    new_status = "scheduled" if post["status"] == "scheduled" else "approved"
    get_db().execute(
        "UPDATE li_posts SET status=?, updated_at=? WHERE id=?",
        (new_status, _now(), post_id))
    return get_post(post_id)


def reject(post_id: int) -> dict:
    post = get_post(post_id)
    if post["status"] not in ("proposed", "draft"):
        raise ValueError(f"status {post['status']} tidak bisa ditolak")
    get_db().execute(
        "UPDATE li_posts SET status='rejected', updated_at=? WHERE id=?",
        (_now(), post_id))
    return get_post(post_id)


def schedule(post_id: int, when: str) -> dict:
    """Jadwalkan post. `when` dipahami parser bahasa Indonesia tasks."""
    from modules.tasks import parse_when

    post = get_post(post_id)
    if post["status"] not in ("approved", "proposed", "draft", "scheduled"):
        raise ValueError(f"status {post['status']} tidak bisa dijadwalkan")
    parsed = parse_when(when)
    due = parsed.get("due_at")
    if not due:
        raise ValueError(f"waktu tidak terbaca: {when!r}")
    get_db().execute(
        "UPDATE li_posts SET status='scheduled', scheduled_at=?, updated_at=? "
        "WHERE id=?", (float(due), _now(), post_id))
    return get_post(post_id)


def _copy_clipboard(text: str) -> bool:
    data = text.encode("utf-16-le") if _is_windows() else text.encode("utf-8")
    try:
        if _is_windows():
            subprocess.run(["clip"], input=data, check=True)
        elif _is_mac():
            subprocess.run(["pbcopy"], input=data, check=True)
        else:
            subprocess.run(["xclip", "-selection", "clipboard"],
                           input=data, check=True)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warn("salin ke clipboard gagal: %s", exc)
        return False


def _is_windows() -> bool:
    return __import__("sys").platform == "win32"


def _is_mac() -> bool:
    return __import__("sys").platform == "darwin"


def publish(post_id: int, open_browser: bool = True,
            url: str = "") -> dict:
    """Mode SEMI-OTOMATIS: salin badan post + buka composer LinkedIn.

    Kita tidak pernah menekan tombol publish di pengguna — teksnya tinggal
    ditempel, pengguna menekan publish sendiri, lalu opsional catat URL:
    ``lifeos linkedin published <id> --url <url>``.
    """
    post = get_post(post_id)
    if post["status"] not in ("approved", "scheduled", "published"):
        raise ValueError(
            f"status {post['status']} belum siap publish "
            "(approve dulu: lifeos linkedin approve <id>)")
    body = (post.get("body") or "").strip()
    if not body:
        raise ValueError("badan post kosong")
    text = body
    if post.get("hashtags"):
        text = f"{body}\n\n{post['hashtags']}"
    copied = _copy_clipboard(text)
    opened = False
    if open_browser:
        try:
            opened = webbrowser.open("https://www.linkedin.com/feed/")
        except Exception:  # noqa: BLE001
            opened = False
    now = _now()
    get_db().execute(
        "UPDATE li_posts SET status='published', published_at=?, "
        "post_url=CASE WHEN ? != '' THEN ? ELSE post_url END, updated_at=? "
        "WHERE id=?", (now, url, url, now, post_id))
    out = get_post(post_id)
    out["_copied"] = copied
    out["_browser"] = opened
    return out


def mark_published(post_id: int, url: str = "") -> dict:
    """Catat post sudah tayang (tanpa aksi clipboard/browser)."""
    get_post(post_id)
    now = _now()
    get_db().execute(
        "UPDATE li_posts SET status='published', published_at=?, "
        "post_url=CASE WHEN ? != '' THEN ? ELSE post_url END, updated_at=? "
        "WHERE id=?", (now, url, url, now, post_id))
    return get_post(post_id)


def record_metrics(post_id: int, **metrics: Any) -> dict:
    """Isi metrik HANYA dari angka yang diketik pengguna.

    Angka yang tidak diberikan tetap NULL == "DATA NOT PUBLICLY AVAILABLE".
    """
    get_post(post_id)
    allowed = ("impressions", "reactions", "comments", "reposts",
               "profile_views", "link_clicks")
    sets, params = [], []
    for key in allowed:
        if key in metrics and metrics[key] not in (None, ""):
            sets.append(f"{key}=?")
            params.append(int(metrics[key]))
    if not sets:
        raise ValueError("tidak ada metrik yang diberikan "
                         "(biarkan kosong = DATA NOT PUBLICLY AVAILABLE)")
    sets.append("updated_at=?")
    params.extend([_now(), post_id])
    get_db().execute(f"UPDATE li_posts SET {', '.join(sets)} WHERE id=?",
                     tuple(params))
    return get_post(post_id)


def status_summary() -> dict:
    db = get_db()
    counts = {s: 0 for s in STATUSES}
    for row in db.query("SELECT status, COUNT(*) AS n FROM li_posts GROUP BY status"):
        counts[row["status"]] = row["n"]
    ideas = {s: 0 for s in ("new", "used")}
    for row in db.query("SELECT status, COUNT(*) AS n FROM li_ideas GROUP BY status"):
        ideas[row["status"]] = row["n"]
    upcoming = _row(db.query_one(
        "SELECT * FROM li_posts WHERE status='scheduled' "
        "ORDER BY scheduled_at ASC LIMIT 1"))
    return {
        "posts": counts,
        "ideas": ideas,
        "patterns": db.scalar("SELECT COUNT(*) FROM li_patterns", default=0),
        "next_scheduled": upcoming,
        "mode": "semi-otomatis (draft + jadwal oleh sistem, publish oleh Anda)",
    }
