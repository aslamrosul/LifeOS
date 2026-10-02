"""Otak ngobrol bot LifeOS: OpenRouter + memori vault (stdlib only).

Alur chat biasa (bukan /perintah):
1. Kalau minta diingatkan -> buat task LifeOS (bukan ngobrol).
2. Pertanyaan kegiatan/task/buka apa -> tambah ringkasan perekam fokus
   hari ini ke MEMORI supaya jawaban dari data nyata, bukan karangan.
3. Selain itu -> jawab via LLM dengan konteks memori vault, lalu catat
   Tanya-Jawab ke daily note supaya "tambah pintar" dari waktu ke waktu.
4. Kalau model kena rate-limit (429) / error -> otomatis pindah ke model
   gratis berikutnya sampai dapat jawaban (auto ganti model).
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.request

from core.config import config
from core.vault import get_vault, wib

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_URL = "https://openrouter.ai/api/v1/models"
MODEL_DEFAULT = "openrouter/free"
MEMORY_CHARS = 2500

# Auto ganti model: kalau model utama kena rate-limit (429) / error,
# coba model berikutnya sampai dapat jawaban. Daftar ":free" diambil dari
# API OpenRouter (cache 6 jam), cadangan statis dipakai kalau API tak terjangkau.
MODELS_FALLBACK = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "deepseek/deepseek-chat-v3-0324:free",
    "google/gemma-3-27b-it:free",
    "qwen/qwen3-235b-a22b:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
    "openai/gpt-oss-20b:free",
]
CHAIN_MAX = 6        # batas model yang dicoba per pesan (biar nggak kelamaan)
MODELS_CACHE_TTL = 6 * 3600

REMIND_RE = re.compile(
    r"\b(ingat(?:kan|in)?|pengingat|jangan lupa|tolong ingetin|ingetin)\b",
    re.IGNORECASE,
)

# Pertanyaan tentang kegiatan/kerjaan -> sertakan ringkasan perekam fokus
# hari ini ke MEMORI, supaya jawaban LLM dari data nyata (bukan karangan).
# Ditulis LONGGAR (substring, tanpa \b) supaya typo pengguna seperti
# "skarang"/"lgi" dan kata berimbuh seperti "mengerjakan" tetap kena —
# dulu regex-nya ketat sehingga fokus tidak pernah ikut dan otak jawab
# dari ingatan lama ("Dari yang aku ingat..." -> basi).
ACTIVITY_RE = re.compile(
    r"(?:erja|tugas|aktif|aktivit|kegiat|fokus|terekam|rekam|ngapain"
    r"|ngobrol|buka|lagi|lgi|skarang|sekarang|skrg|sedang|aplikasi|tab\b"
    r"|chat|whatsapp|telegram|chrome|opencode|pake|pakai|apa yang|ngobrol apa)",
    re.IGNORECASE,
)

SYSTEM = (
    "Kamu LifeOS, asisten pribadi yang santai, singkat, dan berbahasa Indonesia. "
    "Kamu punya MEMORI berisi catatan harian dan insight pemilik — gunakan untuk menjawab "
    "seolah kamu mengingat percakapan sebelumnya. Jawab ringkas (maks 5 kalimat) karena ini chat Telegram. "
    "MEMORI bisa diawali blok [AKTIVITAS ...]: itu data LANGSUNG perekam fokus "
    "(aplikasi + judul jendela + 'lagi fokus sekarang'). Untuk pertanyaan "
    "lagi ngapain/buka apa/mengerjakan apa/jam berapa lalu di apa, jawab dari blok itu "
    "lebih dulu — bukan dari catatan harian lama; sebut judul jendelanya apa adanya. "
    "Kalau blok itu bilang perekam nonaktif, bilang jujur. "
    "Kalau tidak tahu, bilang tidak tahu. Jangan mengarang jadwal, nama, atau angka."
)


def _memory_snippet() -> str:
    vault = get_vault()
    parts: list[str] = []
    try:
        today = wib().date()
        for day in (today, today.fromordinal(today.toordinal() - 1)):
            p = vault.folder("daily") / f"{day.isoformat()}.md"
            if p.exists():
                lines = p.read_text(encoding="utf-8").splitlines()
                tail = [ln for ln in lines if ln.strip()][-25:]
                if tail:
                    parts.append(f"[daily {day.isoformat()}]\n" + "\n".join(tail))
    except Exception:
        pass
    try:
        insights = sorted(vault.folder("insight").glob("*.md"), reverse=True)[:8]
    except Exception:
        insights = []
    for f in insights:
        try:
            txt = f.read_text(encoding="utf-8")[:300].replace("\n", " ")
            parts.append(f"[insight {f.stem}] {txt}")
        except Exception:
            pass
    blob = "\n".join(parts)
    return blob[:MEMORY_CHARS]


def _focus_snippet() -> str:
    """Ringkas perekam fokus hari ini untuk konteks LLM (SQLite lokal, murah).

    Judul jendela sudah diskrub [REDACTED] saat direkam, aman masuk konteks.
    """
    try:
        from modules import focus as focus_mod
        st = focus_mod.stats()
        if not st.get("enabled", True):
            return ("[AKTIVITAS] perekam fokus NONAKTIF — bilang saja kalau "
                    "ditanya kegiatan hari ini belum terekam.")
        today = st.get("today") or {}
        secs = int(today.get("seconds") or 0)
        if secs <= 0:
            return "[AKTIVITAS] hari ini belum ada kegiatan yang terekam."
        lines = [
            "[AKTIVITAS LAPTOP HARI INI] data nyata perekam fokus — pakai "
            "ini untuk menjawab pertanyaan kegiatan/kerjaan/buka apa. "
            "Judul jendela = tab/jendela AKTIF pada saat itu (mis. "
            "'Judul - Google Chrome' berarti sedang membuka tab itu; "
            "Telegram/WhatsApp = chat yang sedang terbuka):",
            f"total {focus_mod.fmt_dur(secs)}, "
            f"{today.get('apps', 0)} aplikasi, {today.get('segments', 0)} segmen",
            "per aplikasi:",
        ]
        for row in (today.get("top") or []):
            lines.append(f"- {row['proc']}: "
                         f"{focus_mod.fmt_dur(int(row['seconds'] or 0))}")
        # per TUGAS (aplikasi + judul jendela) — inilah yang menjawab
        # "tab chrome buka apa / opencode buka apa / telegram ngapain"
        try:
            tasks = focus_mod.summary(focus_mod.day_start(0),
                                      group="task")[:8]
        except Exception:
            tasks = []
        if tasks:
            lines.append("per tugas (aplikasi + judul jendela, terlama dulu):")
            for r in tasks:
                title = str(r.get("title") or "").strip() or "-"
                lines.append(f"- {r.get('proc')}: {title[:80]} "
                             f"({focus_mod.fmt_dur(int(r['sec'] or 0))})")
        now = st.get("now")
        if now:
            lines.append(f"lagi fokus sekarang: {now['proc']} — "
                         f"{str(now['title'] or '')[:90]}")
        rec = focus_mod.recent(8)
        if rec:
            lines.append("riwayat terakhir, terbaru di atas:")
            for r in rec:
                lines.append(f"- {r.get('proc')}: "
                             f"{str(r.get('title') or '')[:80]}")
        return "\n".join(lines)
    except Exception:
        return ""


def _free_models() -> list[str]:
    """Daftar model gratis OpenRouter, diurutkan konteks terbesar dulu (cache 6 jam)."""
    cache = config.home / "freemodels.json"
    now = time.time()

    def _read_cache() -> list[str]:
        try:
            blob = json.loads(cache.read_text(encoding="utf-8"))
            ids = blob.get("models")
            if isinstance(ids, list):
                return [m for m in ids if isinstance(m, str)]
        except (OSError, ValueError):
            pass
        return []

    try:
        blob = json.loads(cache.read_text(encoding="utf-8"))
        if now - float(blob.get("ts", 0)) < MODELS_CACHE_TTL:
            return _read_cache()
    except (OSError, ValueError, TypeError):
        pass

    try:
        with urllib.request.urlopen(MODELS_URL, timeout=20) as res:
            data = json.loads(res.read().decode())
        found: list[tuple[int, str]] = []
        for m in data.get("data", []):
            try:
                mid = str(m.get("id", ""))
                if not mid.endswith(":free"):
                    continue
                pricing = m.get("pricing") or {}
                if float(pricing.get("prompt", 1) or 1) != 0:
                    continue
                ctx = int(m.get("context_length") or 0)
            except Exception:
                continue  # entri rusak -> lewati, jangan gagalkan daftarnya
            found.append((ctx, mid))
        if found:
            found.sort(reverse=True)
            ids = [mid for _, mid in found]
            try:
                config.home.mkdir(parents=True, exist_ok=True)
                cache.write_text(
                    json.dumps({"ts": now, "models": ids}), encoding="utf-8"
                )
            except OSError:
                pass
            return ids
    except Exception:
        pass  # jaringan lagi mati -> pakai cache lama / daftar statis
    return _read_cache()


def _model_chain() -> list[str]:
    """Urutan model yang dicoba: model terakhir yang berhasil dulu, lalu sisanya."""
    chain: list[str] = []

    def add(raw: object) -> None:
        name = str(raw or "").strip()
        if name and name not in chain:
            chain.append(name)

    configured = str(config.get("brain.model") or "").strip()
    if configured and configured != MODEL_DEFAULT:
        add(configured)  # kalau user set manual, itu prioritas utama
    try:
        add((config.home / "model.txt").read_text(encoding="utf-8"))
    except OSError:
        pass
    add(configured or MODEL_DEFAULT)
    extra = config.get("brain.models") or ""
    if isinstance(extra, str):
        for name in extra.split(","):
            add(name)
    for name in _free_models():
        add(name)
    for name in MODELS_FALLBACK:
        add(name)
    return chain[:CHAIN_MAX]


def _remember_model(model: str) -> None:
    """Catat model yang berhasil dipakai, supaya pesan berikutnya mulai dari situ."""
    path = config.home / "model.txt"
    try:
        if path.exists() and path.read_text(encoding="utf-8").strip() == model:
            return
        config.home.mkdir(parents=True, exist_ok=True)
        path.write_text(model, encoding="utf-8")
    except OSError:
        pass


def _api_key() -> str:
    value = config.secret("OPENROUTER_API_KEY")
    if not value:
        raise RuntimeError("OPENROUTER_API_KEY belum diset")
    return value


def _call_model(model: str, question: str, memory: str) -> str:
    payload = json.dumps({
        "model": model,
        "max_tokens": 400,
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"MEMORI:\n{memory or '(kosong)'}\n\nPERTANYAAN:\n{question}"},
        ],
    }).encode()
    req = urllib.request.Request(
        API_URL, data=payload,
        headers={"Authorization": f"Bearer {_api_key()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        data = json.loads(res.read().decode())
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("respons model tak berformat chat/completions") from exc
    if not isinstance(content, str) or not content.strip():
        # model kadang balas content=null/kosong — anggap GAGAL supaya
        # _llm lanjut ke model berikutnya, bukan meledak jadi "otak offline"
        raise ValueError("konten kosong dari model")
    return content.strip()


def _llm(question: str, memory: str) -> str:
    """Coba rantai model sampai dapat jawaban. 429/error -> otomatis pindah model."""
    _api_key()  # gagal cepat kalau API key belum ada
    last: Exception | None = None
    for index, model in enumerate(_model_chain()):
        try:
            answer = _call_model(model, question, memory)
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code == 401:
                raise  # API key ditolak: pindah model percuma
            continue  # 429/403/400/404/5xx -> coba model berikutnya
            # (403 biasanya model tertentu nolak request, bukan masalah key)
        except (urllib.error.URLError, TimeoutError, OSError,
                ValueError, KeyError, IndexError, AttributeError) as exc:
            last = exc
            continue  # respons aneh/kosong -> lanjut model berikutnya
        if index:
            print(f"[brain] model utama gagal, terpakai fallback: {model}", flush=True)
        _remember_model(model)
        return answer
    raise last or RuntimeError("semua model gagal")


def _recent_chats(limit: int = 8) -> str:
    """Cuplikan Q/A terakhir dari SEMUA permukaan (telegram/desktop/dashboard).

    Inilah yang membuat percakapan bersambung walau ganti perangkat: otak
    melihat apa yang baru dibahas di mana pun sebelum menjawab.
    """
    try:
        from core.db import get_db

        rows = get_db().query(
            "SELECT detail, source FROM activity "
            "WHERE kind='chat' AND detail LIKE 'Q:%' "
            "ORDER BY ts DESC LIMIT ?", (limit,))
    except Exception:
        return ""
    lines = []
    for row in reversed(rows):
        detail = row.get("detail") or ""
        q, _, a = detail.partition("\nA: ")
        q = q[3:].strip() if q.startswith("Q: ") else ""
        a = a.strip()
        if q:
            lines.append("[%s] Tanya: %s" % (row.get("source"), q[:200]))
        if a:
            lines.append("[%s] Jawab: %s" % (row.get("source"), a[:200]))
    return "\n".join(lines)


def _mirror_to_telegram(text: str, answer: str) -> None:
    """Kirim salinan obrolan non-Telegram ke chat Telegram.

    Dipakai ketika pesan datang dari desktop atau dashboard: tanpa ini
    setiap permukaan jadi dunia terpisah — user justru minta semuanya
    sama. Kegagalan diam-diam (bot belum diset) tidak boleh menjatuhkan
    jawaban aslinya.
    """
    try:
        from notify.telegram import get_bot

        bot = get_bot()
        if not bot.configured:
            return
        body = f"{text[:900]}\n\n{answer[:1400]}"
        bot.notify(body, title="LifeOS")
    except Exception:
        pass


def chat(text: str, channel: str = "telegram") -> str:
    """Jawab chat biasa + catat ke daily note dan index aktivitas.

    Selalu balikan string. Salinan *penuh* Q/A masuk tabel ``activity``
    (``kind='chat'``) supaya riwayat bisa disinkron ke dashboard/APK lewat
    ``/api/activity`` — daily note tetap hanya cuplikan agar mudah dibaca.
    """
    vault = get_vault()
    clean = text.strip()

    if REMIND_RE.search(clean):
        from modules import tasks as task_mod

        record = task_mod.add(clean, source="telegram", kind="reminder")
        reply = f"✅ Siap, kuingat.\n\n*{html.escape(record['title'])}*"
        try:
            from core.db import get_db

            get_db().add_activity(
                "chat", clean[:120] or "(pengingat)",
                source=channel, detail=f"Q: {clean}\nA: {reply}",
                project="umum",
            )
        except Exception:
            pass
        return reply

    # blok fokus DULU di depan: kalau di belakang, model lebih percaya
    # catatan harian lama ("Dari riwayat terakhir...") dan fokus terabaikan.
    act = _focus_snippet() if ACTIVITY_RE.search(clean) else ""
    memory = _memory_snippet()
    recent = _recent_chats()
    if recent:
        memory = ("[OBROLAN TERAKHIR lintas-permukaan]\n" + recent
                  + ("\n\n" + memory if memory else ""))
    if act:
        memory = f"{act}\n\n{memory}" if memory else act
    try:
        answer = _llm(clean, memory)
    except Exception as exc:
        answer = (
            "Aku catat dulu ya — otak ngobrolku lagi offline "
            f"({str(exc)[:80]}). Chat ini tetap tersimpan di Obsidian."
        )
    try:
        vault.touch_daily(f"- {wib().strftime('%H:%M')} 💬 Q: {clean[:150]}")
        vault.touch_daily(f"  A: {answer[:200]}")
    except Exception:
        pass
    try:
        from core.db import get_db

        get_db().add_activity(
            "chat",
            clean[:120] or "(kosong)",
            source=channel,
            detail=f"Q: {clean}\nA: {answer}",
            project="umum",
        )
    except Exception:
        pass
    if channel != "telegram":
        # desktop/web = percakapan yang sama, bukan percakapan terpisah
        _mirror_to_telegram(clean, answer)
    return answer
