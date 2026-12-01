"""
telegram.py — the two-way Telegram surface for LifeOS.

This is the piece that makes the system usable from a phone with nothing
installed. The earlier ``notify/send-telegram.py`` prototype could only *push*;
this module also *listens*, so reminders can be acted on directly:

    /status  /agents  /sessions  /repos  /disks
    /note <text>        capture an insight
    /task <text>        create a reminder from plain Indonesian
    /tasks  /done <n>   list and complete tasks
    /logbook            this month's status, with inline buttons
    /pdf                render and send the logbook PDF
    /wa <template>      a filled WhatsApp message, ready to copy
    /insights  /digest  /scan

Implementation notes
  * stdlib ``urllib`` only — no python-telegram-bot, no ``pip install``.
  * Long polling, single thread, exponential backoff on network failure.
  * ``offset`` is persisted so a restart never replays the whole backlog.
  * The bot token is read from the environment or a git-ignored secrets file and
    is never logged: every log line goes through the redacting filter.
"""

from __future__ import annotations

import html
import json
import os
import re
import threading
import time
# urllib.* (request -> http.client -> ssl/hashlib, pemuatan ekstensi-C yang
# lambat di Windows) diimpor malas di tiap metode transport, supaya perintah
# baca-saja seperti `lifeos status` (yang hanya butuh `.configured`) tidak
# membayar biaya impor jaringan.
from pathlib import Path
from typing import Any, Callable

from core.config import config
from core.db import get_db
from core.log import get_logger
from core.vault import wib

log = get_logger("lifeos.telegram")

__all__ = ["TelegramBot", "get_bot", "API"]

API = "https://api.telegram.org"


def _fmt_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num) < 1024 or unit == "TB":
            return f"{num:.1f} {unit}" if unit != "B" else f"{int(num)} B"
        num /= 1024
    return f"{num:.1f} TB"


def _fmt_when(epoch: float | None) -> str:
    if not epoch:
        return "-"
    return wib().fromtimestamp(epoch).strftime("%d %b %H:%M")


class TelegramError(RuntimeError):
    pass


class TelegramBot:
    """Long-polling bot. Safe to construct even when no token is configured."""

    def __init__(self, token: str = "", chat_id: str = "") -> None:
        self.token = (token or config.secret(config.get("notify.telegram_token_env", "TELEGRAM_BOT_TOKEN"))).strip()
        self.chat_id = (chat_id or config.secret(config.get("notify.telegram_chat_env", "TELEGRAM_CHAT_ID"))).strip()
        self._offset: int = 0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._handlers: dict[str, Callable[[dict], str]] = {}
        self._register_handlers()

    # -- properties ------------------------------------------------------ #
    @property
    def configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def setup_instructions(self) -> str:
        if self.configured:
            return "Telegram sudah terkonfigurasi."
        env_tok = config.get("notify.telegram_token_env", "TELEGRAM_BOT_TOKEN")
        env_chat = config.get("notify.telegram_chat_env", "TELEGRAM_CHAT_ID")
        return (
            "Telegram belum dikonfigurasi. Tiga langkah:\n\n"
            "1. Chat @BotFather di Telegram, kirim /newbot, salin tokennya.\n"
            f"2. Set environment variable:\n"
            f"   $env:{env_tok} = \"123456:ABC...\"\n"
            f"   $env:{env_chat} = \"<chat id kamu>\"\n"
            "3. Kirim satu pesan ke bot itu, lalu buka:\n"
            f"   https://api.telegram.org/bot<TOKEN>/getUpdates\n"
            "   Cari bagian result[].message.chat.id\n\n"
            "Atau pakai shortcut LifeOS:\n"
            f"   lifeos telegram setup --token <TOKEN> --chat <ID>"
        )

    # -- transport ------------------------------------------------------- #
    def _call(self, method: str, payload: dict | None = None, timeout: int = 30) -> dict:
        import urllib.error
        import urllib.request

        if not self.token:
            raise TelegramError("token bot belum diset")
        url = f"{API}/bot{self.token}/{method}"
        data = json.dumps(payload or {}).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise TelegramError(f"{method}: HTTP {exc.code} — {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TelegramError(f"{method}: jaringan — {exc}") from exc
        except ValueError as exc:
            raise TelegramError(f"{method}: balasan tidak valid JSON") from exc
        if not body.get("ok"):
            raise TelegramError(f"{method}: {body.get('description', 'ditolak')}")
        return body.get("result") or {}

    def get_me(self) -> dict:
        return self._call("getMe", timeout=15)

    def send(
        self,
        text: str,
        *,
        chat_id: str | None = None,
        buttons: list[list[dict]] | None = None,
        markdown: bool = False,
        silent: bool = False,
    ) -> dict:
        payload: dict[str, Any] = {
            "chat_id": chat_id or self.chat_id,
            "text": text[:4000],
            "disable_web_page_preview": False,
            "disable_notification": bool(silent),
        }
        if markdown:
            payload["parse_mode"] = "Markdown"
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": buttons}
        return self._call("sendMessage", payload)

    def send_document(
        self, path: str | Path, *, chat_id: str | None = None, caption: str = ""
    ) -> dict:
        import urllib.error
        import urllib.request

        if not self.token:
            raise TelegramError("token bot belum diset")
        target = Path(path)
        if not target.exists():
            raise TelegramError(f"berkas tidak ditemukan: {target}")
        boundary = "----LifeOSBoundary7MA4YWxk"
        fields = {
            "chat_id": chat_id or self.chat_id,
            "caption": caption[:1000],
        }
        with target.open("rb") as fh:
            body = (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n"
                f"{fields['chat_id']}\r\n"
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n"
                f"{fields['caption']}\r\n"
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; "
                f"filename=\"{target.name}\"\r\nContent-Type: application/pdf\r\n\r\n"
            ).encode("utf-8") + fh.read() + f"\r\n--{boundary}--\r\n".encode("utf-8")

        request = urllib.request.Request(
            f"{API}/bot{self.token}/sendDocument",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as resp:
                out = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as exc:
            raise TelegramError(f"sendDocument gagal: {exc}") from exc
        if not out.get("ok"):
            raise TelegramError(str(out.get("description")))
        return out.get("result") or {}

    def download_file(self, file_id: str, timeout: int = 120) -> tuple[str, bytes]:
        """Unduh foto/dokumen dari server Telegram. Kembalikan (nama, biner)."""
        import urllib.error
        import urllib.request

        info = self._call("getFile", {"file_id": file_id}, timeout=30)
        remote = str(info.get("file_path") or "")
        if not remote:
            raise TelegramError("getFile tanpa file_path")
        url = f"{API}/file/bot{self.token}/{remote}"
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                data = resp.read()
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
            raise TelegramError(f"unduh berkas gagal: {exc}") from exc
        name = remote.rsplit("/", 1)[-1] or "telegram.bin"
        return name, data

    def get_updates(self, timeout: int = 25) -> list[dict]:
        import urllib.error
        import urllib.parse
        import urllib.request

        params = {"timeout": timeout, "offset": self._offset or 0}
        if not self._offset:
            params["allowed_updates"] = json.dumps(["message", "callback_query"])
        url = f"{API}/bot{self.token}/getUpdates?" + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(url, timeout=timeout + 10) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as exc:
            raise TelegramError(f"getUpdates: {exc}") from exc
        if not body.get("ok"):
            raise TelegramError(str(body.get("description")))
        updates = body.get("result") or []
        if updates:
            self._offset = max(int(u.get("update_id", 0)) for u in updates) + 1
            self._save_offset()
        return updates

    def _save_offset(self) -> None:
        try:
            get_db().kv_set("telegram_offset", self._offset)
        except Exception:
            pass

    def _load_offset(self) -> None:
        try:
            self._offset = int(get_db().kv_get("telegram_offset", 0) or 0)
        except Exception:
            self._offset = 0

    # -- notifications (used by the scheduler) --------------------------- #
    def notify(self, text: str, *, buttons: list[list[dict]] | None = None,
               title: str = "LifeOS") -> bool:
        if not self.configured:
            return False
        body = f"*{html.escape(title)}*\n\n{text}" if title else text
        try:
            self.send(body, buttons=buttons, markdown=True)
            return True
        except TelegramError as exc:
            log.warn("kirim telegram gagal: %s", exc)
            return False

    def notify_task_due(self, task: dict) -> bool:
        try:
            from desk import alarm

            alarm.ring()
            alarm.speak(f"Pengingat. {task['title']}")
        except Exception:
            pass
        buttons = [[
            {"text": "✅ Selesai", "callback_data": f"done:{task['task_uid']}"},
            {"text": "⏰ Ingat lagi 1 jam", "callback_data": f"snooze:{task['task_uid']}:60"},
        ]]
        when = _fmt_when(task.get("due_at"))
        text = (
            f"⏰ *Pengingat*\n\n"
            f"*{html.escape(task['title'])}*\n"
            f"Jatuh tempo: {when} WIB"
        )
        if task.get("notes"):
            text += f"\n\n{html.escape(task['notes'][:400])}"
        return self.notify(text, buttons=buttons, title="LifeOS · Pengingat")

    # -- polling loop ---------------------------------------------------- #
    def start(self) -> bool:
        if not self.configured:
            log.warn("telegram dilewati: token/chat id belum diset")
            return False
        if self._thread and self._thread.is_alive():
            return True
        self._load_offset()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="telegram", daemon=True)
        self._thread.start()
        log.info("telegram polling aktif (offset %d)", self._offset)
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _loop(self) -> None:
        backoff = 2
        while not self._stop.is_set():
            try:
                updates = self.get_updates(timeout=25)
                backoff = 2
                for update in updates:
                    try:
                        self._dispatch(update)
                    except Exception as exc:
                        log.warn("gagal proses update: %s", exc)
            except TelegramError as exc:
                log.warn("poll telegram: %s", exc)
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 300)
            except Exception:
                log.exception("error tak terduga di loop telegram")
                self._stop.wait(5)

    def _dispatch(self, update: dict) -> None:
        if "callback_query" in update:
            self._handle_callback(update["callback_query"])
            return
        message = update.get("message")
        if not message:
            return
        text = (message.get("text") or "").strip()
        chat_id = str((message.get("chat") or {}).get("id", ""))
        if not chat_id:
            return

        # Only answer the configured chat, otherwise anyone could drive the box.
        if self.chat_id and chat_id != self.chat_id:
            log.warn("chat %s diabaikan (bukan chat terdaftar)", chat_id)
            return

        # Foto / dokumen gambar -> simpan ke 90_Assets + catat insight.
        if not text and (message.get("photo") or message.get("document")):
            try:
                reply = self._handle_photo(message)
            except Exception as exc:
                log.exception("foto gagal")
                reply = f"Gagal menyimpan gambar: {exc}"
            if reply:
                try:
                    self.send(reply, chat_id=chat_id)
                except Exception as exc:
                    log.warn("kirim balasan foto gagal: %s", exc)
            return
        if not text:
            return

        command, _, argument = text.partition(" ")
        command = command.split("@")[0].lower()
        handler = self._handlers.get(command)
        if handler is None:
            if not text.startswith("/"):
                try:
                    reply = self._cmd_chat(text)
                except Exception as exc:
                    log.exception("chat gagal")
                    reply = f"Aku catat dulu ya — ada gangguan ({str(exc)[:80]})."
            else:
                reply = "Perintah tidak dikenal. Kirim /help."
        else:
            try:
                reply = handler(argument.strip())
            except Exception as exc:
                log.exception("handler %s gagal", command)
                reply = f"Terjadi kesalahan: {exc}"
        # /perintah tidak lewat brain.chat, jadi catat di sini supaya
        # riwayat Telegram utuh di activity (kind='chat') dan bisa ditarik
        # dashboard/APK via /api/activity. Chat biasa sudah dicatat di
        # brain.chat — jangan dobel.
        if reply and (handler is not None or text.startswith("/")):
            try:
                get_db().add_activity(
                    "chat", text[:120],
                    source="telegram",
                    detail=f"Q: {text}\nA: {reply}",
                    project="umum",
                )
            except Exception:
                pass
        if reply:
            for attempt in range(3):
                try:
                    self.send(reply, chat_id=chat_id)
                    break
                except Exception as exc:
                    # Jaringan ke api.telegram.org flaky (DNS/putus). Coba lagi.
                    log.warn("kirim balasan gagal (coba %d/3): %s", attempt + 1, exc)
                    time.sleep(3)
            else:
                log.warn("kirim balasan gagal total untuk chat %s", chat_id)

    def _handle_callback(self, query: dict) -> None:
        from modules import tasks as task_mod

        data = str(query.get("data") or "")
        user = (query.get("from") or {}).get("id")
        if self.chat_id and str(user) != self.chat_id:
            self._answer(query["id"], "Tidak diizinkan")
            return

        action, _, rest = data.partition(":")
        note = "\n\n✅ Diproses."
        if action == "done":
            task_mod.complete(rest)
            self._answer(query["id"], "✅ Ditandai selesai")
            from modules import logbook as logbook_mod

            logbook_mod.status()
        elif action == "snooze":
            uid, _, minutes = rest.partition(":")
            get_db().execute(
                "UPDATE tasks SET remind_at=?, reminded_at=NULL WHERE task_uid=?",
                (time.time() + int(minutes or 60) * 60, uid),
            )
            self._answer(query["id"], f"⏰ Diingatkan lagi {minutes or 60} menit")
        elif action == "pdf":
            self._answer(query["id"], "⏳ Sedang membuat PDF…")
            threading.Thread(target=self._send_logbook_pdf, daemon=True).start()
        elif action in ("li_ok", "li_no"):
            from modules import linkedin as li_mod

            try:
                record = (li_mod.approve if action == "li_ok" else li_mod.reject)(
                    int(rest))
                self._answer(query["id"],
                             "✅ Disetujui" if action == "li_ok"
                             else "❌ Ditolak")
                note = (f"\n\nStatus: {record['status']}"
                        + ("\nJadwalkan: `lifeos linkedin schedule "
                           f"{record['id']} \"selasa jam 9\"`"
                           if record["status"] == "approved" else ""))
            except (ValueError, TypeError) as exc:
                self._answer(query["id"], f"Gagal: {exc}")
                note = f"\n\n⚠️ Gagal: {exc}"
        else:
            self._answer(query["id"], "Aksi tidak dikenal")
        try:
            self._call("editMessageText", {
                "chat_id": query["message"]["chat"]["id"],
                "message_id": query["message"]["message_id"],
                "text": query["message"].get("text", "") + note,
            })
        except TelegramError:
            pass

    def _answer(self, callback_id: str, text: str) -> None:
        try:
            self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})
        except TelegramError:
            pass

    def _handle_photo(self, message: dict) -> str:
        """Simpan foto/dokumen gambar ke 90_Assets + catat sebagai insight."""
        from core.vault import get_vault
        from modules import insights

        photos = message.get("photo") or []
        doc = message.get("document") or {}
        if photos:
            biggest = max(photos, key=lambda p: int(p.get("file_size", 0) or 0))
            file_id = str(biggest.get("file_id", ""))
            hint = "foto.jpg"
        elif doc and str(doc.get("file_id", "")):
            # Dokumen apa pun (PDF, teks, audio, gambar, arsip): seleksi
            # ekstensi diserahkan ke vault.save_asset (allowlist).
            file_id = str(doc.get("file_id", ""))
            hint = str(doc.get("file_name", "")) or "dokumen.bin"
        else:
            return "Kirim foto atau dokumen (PDF/teks/gambar/audio)."
        if not file_id:
            return "Berkas tanpa file_id — coba kirim ulang."
        name, data = self.download_file(file_id)
        if "." not in name:
            name = f"{name}-{hint}"
        caption = (message.get("caption") or "").strip()
        try:
            saved = get_vault().save_asset(data, name)
        except ValueError as exc:
            return f"Gagal menyimpan berkas: {exc}"
        is_image = saved.suffix.lower() in {
            ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
        link = f"![[{saved.name}]]" if is_image else f"[[{saved.name}]]"
        body = f"{caption}\n\n{link}".strip()
        result = insights.capture(body, title=caption[:60] or saved.stem,
                                  source="telegram", project="umum")
        try:
            get_db().add_activity(
                "chat", f"📎 {saved.name}",
                source="telegram",
                detail=f"Q: [berkas] {caption}\nA: tersimpan {result['name']}",
                project="umum",
            )
        except Exception:
            pass
        kb = len(data) / 1024
        kind = "Gambar" if is_image else "Berkas"
        return (f"📎 {kind} tersimpan ke Obsidian\n\n`{saved.name}` "
                f"({kb:.0f} KB)\n`{result['name']}`")

    def _send_logbook_pdf(self) -> None:
        from modules import logbook as logbook_mod

        now = wib()
        result = logbook_mod.pdf(now.year, now.month, nama="[Nama]", nim="[NIM]")
        if result.get("ok") and result.get("pdf"):
            self.send_document(result["pdf"], caption=f"Logbook {result['bulan']} — LifeOS")
        else:
            self.send(f"Gagal membuat PDF: {result.get('reason')}")

    # -- command handlers ------------------------------------------------ #
    def _register_handlers(self) -> None:
        self._handlers.update({
            "/start": self._cmd_help,
            "/help": self._cmd_help,
            "/status": self._cmd_status,
            "/agents": self._cmd_agents,
            "/sessions": self._cmd_sessions,
            "/repos": self._cmd_repos,
            "/disks": self._cmd_disks,
            "/note": self._cmd_note,
            "/insight": self._cmd_note,
            "/task": self._cmd_task,
            "/tasks": self._cmd_tasks,
            "/done": self._cmd_done,
            "/logbook": self._cmd_logbook,
            "/pdf": self._cmd_pdf,
            "/wa": self._cmd_wa,
            "/insights": self._cmd_insights,
            "/memori": self._cmd_memori,
            "/riwayat": self._cmd_riwayat,
            "/catatan": self._cmd_catatan,
            "/digest": self._cmd_digest,
            "/scan": self._cmd_scan,
        })

    def _cmd_help(self, _arg: str) -> str:
        return (
            "*LifeOS* — sistem operasi pribadi\n\n"
            "*Perintah*\n"
            "`/status` — ringkasan hari ini\n"
            "`/agents` — daftar agent AI yang terpasang\n"
            "`/sessions [nama]` — sesi terbaru\n"
            "`/repos` — repo yang paling baru disentuh\n"
            "`/disks` — kapasitas C: dan D:\n"
            "`/note <teks>` — simpan ide/link ke Obsidian\n"
            "`/task <teks>` — buat pengingat (bahasa Indonesia)\n"
            "`/tasks` — daftar pengingat aktif\n"
            "`/done <nomor>` — tandai selesai\n"
            "`/logbook` — status logbook bulan ini\n"
            "`/pdf` — kirim PDF logbook\n"
            "`/wa <nama>` — pesan WhatsApp siap kirim\n"
            "`/insights` — insight terbaru\n"
            "`/memori` — insight + log + obrolan + tugas\n"
            "`/riwayat [tanggal]` — catatan harian\n"
            "`/catatan <kata>` — cari di vault\n"
            "`/digest` — rekap harian\n"
            "`/scan` — pindai ulang agent & repo\n"
            "Chat biasa — ngobrol, otomatis diingat"
        )

    def _cmd_status(self, _arg: str) -> str:
        from agents.detect import detect_drives
        from modules import logbook as logbook_mod

        db = get_db()
        agents = [a for a in db.list_agents() if a.get("installed")]
        repos = db.list_repos(limit=500)
        insight_count = len(list(_vault_insights()))
        lb = logbook_mod.status()

        disks = []
        for d in detect_drives():
            if d["drive"] in ("C:\\", "D:\\"):
                disks.append(f"{d['drive']} — sisa {_fmt_size(d['free'])} / {_fmt_size(d['total'])}")

        open_tasks = db.list_tasks("open", limit=50)
        lines = [
            "📊 *Status LifeOS*",
            "",
            f"🤖 Agent AI terpasang: *{len(agents)}*",
            f"📁 Repo git dilacak: *{len(repos)}*",
            f"💡 Insight tersimpan: *{insight_count}*",
            f"⏳ Pengingat aktif: *{len(open_tasks)}*",
            "",
            f"📘 *Logbook {lb['bulan']}* — {lb['phase_label']}",
            f"   Terisi {lb['filled_days']}/{lb['total_workdays']} hari ({lb['progress_pct']}%)",
            f"   Sisa {lb['days_left']} hari",
            "",
        ]
        lines += ["💾 " + d for d in disks]
        lines.append(f"\n🕐 {wib().strftime('%d %B %Y, %H:%M')} WIB")
        return "\n".join(lines)

    def _cmd_agents(self, _arg: str) -> str:
        agents = [a for a in get_db().list_agents() if a.get("installed")]
        if not agents:
            return "Belum ada agent terdeteksi. Kirim /scan."
        by_family: dict[str, list[dict]] = {}
        for rec in agents:
            by_family.setdefault(rec.get("family") or "misc", []).append(rec)
        lines = [f"🤖 *{len(agents)} agent AI terdeteksi*\n"]
        for family, group in sorted(by_family.items()):
            label = family.title()
            lines.append(f"*{label}*")
            for rec in sorted(group, key=lambda r: r["name"]):
                version = f" v{rec['version']}" if rec.get("version") else ""
                when = _fmt_when(rec.get("last_active"))
                lines.append(f"  • {rec['name']}{version} — aktif {when}")
            lines.append("")
        return "\n".join(lines)

    def _cmd_sessions(self, arg: str) -> str:
        from agents import sessions as session_reader

        if arg:
            key = arg.lower()
            agent_id = next(
                (a for a in session_reader.SPECS_BY_ID if key in a), None
            )
            if not agent_id:
                return f"Agent '{arg}' tidak dikenal. Coba /agents."
            records = session_reader.read_agent_sessions(agent_id, 10)
            header = f"💬 *Sesi terbaru — {arg}*\n"
        else:
            records = get_db().recent_sessions(limit=12)
            header = "💬 *Sesi terbaru (semua agent)*\n"
        if not records:
            return header + "\nBelum ada sesi."
        lines = [header]
        for rec in records:
            when = _fmt_when(rec.get("updated_at"))
            title = html.escape(str(rec.get("title") or "(tanpa judul)"))[:70]
            lines.append(f"  • *{when}* — {title}")
            if rec.get("cwd"):
                lines.append(f"      `{rec['cwd'][:60]}`")
        return "\n".join(lines)

    def _cmd_repos(self, _arg: str) -> str:
        repos = get_db().list_repos(limit=12)
        if not repos:
            return "Belum ada repo. Kirim /scan."
        lines = ["📁 *Repo terbaru disentuh*\n"]
        for rec in repos:
            when = _fmt_when(rec.get("last_commit_at"))
            dirty = f" •{rec['dirty_files']}?" if rec.get("dirty_files") else ""
            subject = (rec.get("meta") or {}).get("subject", "")
            lines.append(f"  • *{rec['name']}* `{rec.get('branch','')}`{dirty}")
            lines.append(f"      {when} — {html.escape(subject[:60])}")
        return "\n".join(lines)

    def _cmd_disks(self, _arg: str) -> str:
        from agents.detect import detect_drives

        lines = ["💾 *Kapasitas disk*\n"]
        for disk in detect_drives():
            bar_len = int(disk["used_pct"] / 5)
            bar = "█" * bar_len + "░" * (20 - bar_len)
            lines.append(
                f"`{disk['drive']}` {bar} {disk['used_pct']}%\n"
                f"   sisa {_fmt_size(disk['free'])} dari {_fmt_size(disk['total'])}"
            )
        lines.append("\n⚠️ Kalau < 5 GB, bersihkan cache & pindahkan pagefile ke D:.")
        return "\n".join(lines)

    def _cmd_chat(self, text: str) -> str:
        from notify import brain

        try:
            return brain.chat(text)
        except Exception as exc:
            return f"Aku catat dulu ya — ada gangguan ({str(exc)[:80]})."

    def _cmd_note(self, arg: str) -> str:
        from modules import insights

        if not arg:
            return "Format: /note ide atau link kamu"
        result = insights.capture(arg, source="telegram")
        tags = ", ".join("#" + t for t in result["tags"]) or "-"
        return f"💡 Tersimpan ke Obsidian\n\n`{result['name']}`\n{tags}"

    def _cmd_task(self, arg: str) -> str:
        from modules import tasks as task_mod

        if not arg:
            return "Format: /task isi logbook besok jam 10"
        record = task_mod.add(arg, source="telegram", kind="reminder")
        when = _fmt_when(record.get("due_at"))
        rule = f" • berulang" if record.get("rrule") else ""
        return f"✅ Pengingat dibuat\n\n*{html.escape(record['title'])}*\nJatuh tempo: {when} WIB{rule}"

    def _cmd_tasks(self, _arg: str) -> str:
        rows = get_db().list_tasks("open", limit=15)
        if not rows:
            return "Tidak ada pengingat aktif. Buat dengan /task."
        lines = ["⏳ *Pengingat aktif*\n"]
        for index, row in enumerate(rows, 1):
            when = _fmt_when(row.get("due_at"))
            flag = "⚠️ " if row.get("due_at") and row["due_at"] < time.time() else ""
            lines.append(f"{index}. {flag}*{html.escape(row['title'])}*")
            lines.append(f"   {when}{' • berulang' if row.get('rrule') else ''}")
        lines.append("\nSelesai: `/done <nomor>`")
        return "\n".join(lines)

    def _cmd_done(self, arg: str) -> str:
        from modules import tasks as task_mod

        if not arg.strip().isdigit():
            return "Format: /done 1"
        rows = get_db().list_tasks("open", limit=15)
        index = int(arg.strip())
        if not 1 <= index <= len(rows):
            return f"Tidak ada nomor {index}. Kirim /tasks dulu."
        record = task_mod.complete(rows[index - 1]["task_uid"])
        return f"✅ Selesai: *{html.escape(record['title'])}*"

    def _cmd_logbook(self, _arg: str) -> str:
        from modules import logbook as logbook_mod

        lb = logbook_mod.status()
        buttons = [[
            {"text": "📄 Kirim PDF", "callback_data": "pdf"},
            {"text": "✅ Sudah print", "callback_data": f"done:logbook-{lb['year']}-{lb['month']:02d}"},
        ]]
        lines = [
            f"📘 *Logbook {lb['bulan']}*",
            "",
            f"Status: *{lb['phase_label']}*",
            f"Terisi: {lb['filled_days']}/{lb['total_workdays']} hari ({lb['progress_pct']}%)",
            f"Sisa waktu: *{lb['days_left']} hari* (batas {lb['deadline']})",
        ]
        if not lb["exists"]:
            lines.append("\nBelum ada note logbook bulan ini.")
        return "\n".join(lines)

    def _cmd_pdf(self, _arg: str) -> str:
        from modules import logbook as logbook_mod

        now = wib()
        result = logbook_mod.pdf(now.year, now.month)
        if not result.get("ok"):
            return f"Gagal: {result.get('reason')}"
        return (
            f"📄 PDF *{result['bulan']}* siap ({result['size_kb']} KB)\n"
            f"`{result['pdf']}`\n\n"
            f"Tekan /pdf lagi untuk dikirim ke chat ini."
        )

    def _cmd_wa(self, arg: str) -> str:
        from modules import logbook as logbook_mod

        kinds = {
            "ttd": "minta_ttd", "tandatangan": "minta_ttd",
            "kirim": "kirim_file", "file": "kirim_file",
            "diskusi": "minta_diskusi", "meeting": "minta_diskusi",
            "followup": "followup", "tindak": "followup",
            "makasih": "terima_kasih",
        }
        key = kinds.get(arg.strip().lower())
        if not key:
            return (
                "Pilih templat:\n"
                "`/wa ttd` — minta tanda tangan\n"
                "`/wa kirim` — kirim file\n"
                "`/wa diskusi` — minta waktu diskusi\n"
                "`/wa followup` — follow-up\n"
                "`/wa makasih` — penutup"
            )
        message = logbook_mod.wa_message(key)
        return f"💬 *Templat: {key}*\n\n```\n{message}\n```"

    def _cmd_insights(self, _arg: str) -> str:
        from modules import insights

        rows = insights.list_insights(limit=8)
        if not rows:
            return "Belum ada insight. Kirim /note ide kamu."
        lines = ["💡 *Insight terbaru*\n"]
        for row in rows:
            when = wib().fromtimestamp(row["mtime"]).strftime("%d %b %H:%M")
            lines.append(f"  • *{when}* — {html.escape(row['title'][:70])}")
            if row.get("tags"):
                lines.append("      " + " ".join("#" + t for t in row["tags"][:5]))
        return "\n".join(lines)

    def _cmd_memori(self, arg: str) -> str:
        """Semua yang tersimpan: insight + log activity (bukan cuma insight)."""
        from core.config import config
        from core.vault import get_vault

        vault = get_vault()
        limit = int(arg.strip()) if arg.strip().isdigit() else 8
        lines = ["🗂 *Memori tersimpan*\n"]

        insights = sorted(vault.folder("insights").glob("*.md"),
                          reverse=True)[:limit]
        lines.append(f"_Insight ({len(insights)} terbaru)_")
        lines += [f"  • {f.stem[-42:]}" for f in insights] or ["  (belum ada)"]

        logs = sorted(vault.folder("inbox").glob("*.md"),
                      reverse=True)[:limit]
        lines.append(f"\n_Log kerja ({len(logs)} terbaru)_")
        lines += [f"  • {f.stem[11:][:-3]}" for f in logs] or ["  (belum ada)"]

        chats = get_db().query(
            "SELECT ts, title, source FROM activity WHERE kind='chat' "
            "ORDER BY ts DESC LIMIT ?", (limit,))
        lines.append(f"\n_Obrolan terakhir ({len(chats)})_")
        lines += [f"  • {_fmt_when(c['ts'])} [{c['source']}] "
                  f"{html.escape(str(c['title'])[:50])}" for c in chats] \
            or ["  (belum ada)"]

        tasks = get_db().list_tasks("open", limit=limit)
        lines.append(f"\n_Tugas terbuka ({len(tasks)})_")
        lines += [f"  • {html.escape(str(t['title'])[:55])}" for t in tasks] \
            or ["  (tidak ada)"]

        lines.append(f"\nVault: `{config.vault}`")
        return "\n".join(lines)

    def _cmd_riwayat(self, arg: str) -> str:
        """Daftar tanggal daily note; tanpa argmen = isi hari ini."""
        import re as _re

        from core.vault import get_vault, wib

        vault = get_vault()
        folder = vault.folder("daily")
        files = sorted(folder.glob("*.md"), reverse=True)
        if not files:
            return ("Belum ada catatan harian. Chat biasa apa saja, "
                    "dan LifeOS mencatatnya di sini.")
        arg = arg.strip()
        if not arg:
            target = folder / f"{wib().date().isoformat()}.md"
        elif _re.fullmatch(r"\d{4}-\d{2}-\d{2}", arg):
            target = folder / f"{arg}.md"
        else:
            dates = ", ".join(f.stem for f in files[:10])
            return (f"📅 *Riwayat harian*\n\n{len(files)} tanggal. "
                    f"Kirim `/riwayat 2026-09-30`.\n\n{dates}")

        if not target.is_file():
            return (f"Tidak ada catatan untuk {target.stem}. "
                    f"Yang ada: " + ", ".join(f.stem for f in files[:10]))
        body = vault.read_raw(target)
        head = body[:2600] + ("\n… (potong, buka di vault untuk penuh)"
                              if len(body) > 2600 else "")
        return f"📅 *{target.stem}*\n\n{head}"

    def _cmd_catatan(self, arg: str) -> str:
        """Cari di vault (vault adalah sumber kebenaran)."""
        from core.vault import get_vault

        term = arg.strip()
        if not term:
            return "Format: /catatan kata kunci"
        hits = get_vault().search(term, limit=8)
        if not hits:
            return (f"Tak ada hasil untuk \"{term}\". "
                    f"Coba kata lebih pendek, atau /riwayat untuk daftar tanggal.")
        lines = [f"🔎 *Hasil untuk \"{html.escape(term)}\"*\n"]
        for h in hits:
            lines.append(f"  • {html.escape(h['title'][:60])}\n"
                         f"    {html.escape(h['excerpt'][:110])}")
        return "\n".join(lines)

    def _cmd_digest(self, _arg: str) -> str:
        from modules.digest import build_digest

        return build_digest(as_text=True)

    def _cmd_scan(self, _arg: str) -> str:
        threading.Thread(target=_run_scan, name="scan", daemon=True).start()
        return "🔍 Memindai agent & repo… hasil dikirim ke sini sebentar lagi."


def _run_scan() -> None:
    from agents.detect import detect_all
    from modules import repos as repos_mod

    bot = get_bot()
    try:
        known, auto = detect_all(include_auto=True)
        for rec in known + auto:
            get_db().upsert_agent(rec)
        result = repos_mod.scan()
        installed = [r for r in known + auto if r.get("installed")]
        bot.notify(
            f"✅ Pemindaian selesai\n\n"
            f"🤖 Agent terpasang: *{len(installed)}*\n"
            f"📁 Repo: *{result['count']}* ({result['elapsed_sec']}s)\n"
            f"📝 Vault: *{len(list(_vault_insights()))}* insight",
            title="LifeOS · Scan",
        )
    except Exception as exc:
        log.exception("scan gagal")
        bot.notify(f"❌ Pemindaian gagal: {exc}", title="LifeOS")


def _vault_insights():
    from core.vault import get_vault

    folder = get_vault().folder("insights")
    return folder.glob("*.md") if folder.is_dir() else iter(())


_bot: TelegramBot | None = None


def get_bot() -> TelegramBot:
    global _bot
    if _bot is None:
        _bot = TelegramBot()
    return _bot
