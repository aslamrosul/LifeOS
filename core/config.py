"""
config.py — paths, settings, and runtime configuration for LifeOS.

Design rules
  * Zero third-party dependencies.
  * Secrets never live in the vault and never get printed. Telegram credentials
    are read from the environment first, then from a git-ignored config file.
  * Paths are resolved once, at import, and can be overridden by environment
    variables so tests and the CLI can point at a scratch vault.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

__all__ = ["Config", "config", "WIB", "utc_now", "wib_now"]

# This machine is permanently on Asia/Jakarta (UTC+7, no DST).
WIB = 7 * 3600

APP_NAME = "LifeOS"
APP_VERSION = "1.1.0"

ROOT = Path(__file__).resolve().parent.parent


def utc_now() -> float:
    import time

    return time.time()


def wib_now() -> "datetime":  # type: ignore[name-defined]
    import datetime as _dt

    return _dt.datetime.now(_dt.timezone(_dt.timedelta(seconds=WIB)))


def _env_path(name: str, default: Path) -> Path:
    raw = os.environ.get(name, "").strip()
    return Path(raw).expanduser() if raw else default


def _default_vault() -> Path:
    """Vault Obsidian bawaan.

    Windows: mesin ini memakai D:\\ObsidianVault — dipakai kalau memang ada,
    supaya instalasi Windows lain yang tidak punya drive D jatuh ke ~/...
    alih-alih membuat folder yatim di drive yang salah.
    """
    legacy = Path(r"D:\ObsidianVault")
    if sys.platform == "win32" and legacy.is_dir():
        return legacy
    return Path.home() / "ObsidianVault"


DEFAULT_VAULT = _env_path("LIFEOS_VAULT", _default_vault())
# ~/.lifeos di rumah masing-masing — identik dengan %USERPROFILE%\.lifeos
# pada instalasi Windows lama, tetapi juga benar di Linux dan macOS.
DEFAULT_HOME = _env_path("LIFEOS_HOME", Path.home() / ".lifeos")


DEFAULTS: dict[str, Any] = {
    "app": {
        "name": APP_NAME,
        "version": APP_VERSION,
        "timezone": "Asia/Jakarta",
        "locale": "id-ID",
    },
    "paths": {
        "vault": str(DEFAULT_VAULT),
        "home": str(DEFAULT_HOME),
    },
    "server": {
        "host": "127.0.0.1",
        "port": 8130,
        "open_browser": False,
    },
    "vault_layout": {
        "inbox": "00_Inbox",
        "daily": "10_Daily",
        "projects": "20_Projects",
        "agents": "30_Agents",
        "logbook": "40_Logbook",
        "insights": "50_Insights",
        "templates": "Templates",
        "tasks": "60_Tasks",
        "assets": "90_Assets",
    },
    "agents": {
        "enabled": True,
        "scan_interval_sec": 900,
        "include": [],
        "exclude": [],
        "repo_roots": [
            r"D:\01_Development",
            r"D:\15_Hermest_N8n",
            r"D:\16_Samsung Indonesia",
        ],
        "max_repos_per_scan": 400,
    },
    "notify": {
        "telegram_enabled": True,
        "telegram_token_env": "TELEGRAM_BOT_TOKEN",
        "telegram_chat_env": "TELEGRAM_CHAT_ID",
        "toast_enabled": True,
        "quiet_hours": [22, 7],
        "digest_hour": 20,
    },
    "logbook": {
        "enabled": True,
        "remind_day": 25,
        "remind_time": "09:00",
        "deadline_day": 28,
        "print_lead_days": 3,
        "signature_followup_days": [1, 3, 7],
        "deadline_month": 0,
    },
    "insights": {
        "enabled": True,
        "inbox_nudge_hour": 21,
        "auto_tag": True,
    },
    "logging": {
        "level": "info",
        "keep_days": 14,
    },
    "focus": {  # pencatat jendela aktif (task yang dikerjakan di laptop)
        "enabled": True,
        "interval_sec": 5,   # sampling; 0 = hanya saat jendela berganti
        "keep_days": 60,     # data lama dibersihkan otomatis
    },
}


class Config:
    """Deep-merge configuration with dotted-path access."""

    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self._data = _deep_merge(DEFAULTS, data or {})
        self._lock = threading.RLock()

    # -- access ---------------------------------------------------------- #
    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted: str, value: Any) -> None:
        parts = dotted.split(".")
        with self._lock:
            node = self._data
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value

    def as_dict(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._data))

    # -- paths ----------------------------------------------------------- #
    @property
    def home(self) -> Path:
        return Path(self.get("paths.home"))

    @property
    def vault(self) -> Path:
        return Path(self.get("paths.vault"))

    def vault_dir(self, key: str) -> Path:
        name = self.get(f"vault_layout.{key}")
        if not name:
            raise KeyError(f"unknown vault folder: {key}")
        return self.vault / name

    @property
    def state_dir(self) -> Path:
        return self.home / "state"

    @property
    def db_path(self) -> Path:
        return self.state_dir / "lifeos.db"

    @property
    def log_dir(self) -> Path:
        return self.home / "logs"

    @property
    def config_path(self) -> Path:
        return self.home / "config.json"

    @property
    def secrets_path(self) -> Path:
        return self.home / "secrets.json"

    # -- secrets --------------------------------------------------------- #
    def secret(self, name: str) -> str:
        """Environment first, then the git-ignored secrets file."""
        env = os.environ.get(name, "").strip()
        if env:
            return env
        try:
            blob = json.loads(self.secrets_path.read_text(encoding="utf-8"))
            value = blob.get(name, "")
            return value.strip() if isinstance(value, str) else ""
        except (OSError, ValueError):
            return ""

    def set_secret(self, name: str, value: str) -> None:
        try:
            blob = json.loads(self.secrets_path.read_text(encoding="utf-8"))
            if not isinstance(blob, dict):
                blob = {}
        except (OSError, ValueError):
            blob = {}
        blob[name] = value
        self.secrets_path.parent.mkdir(parents=True, exist_ok=True)
        self.secrets_path.write_text(
            json.dumps(blob, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        self._chmod_private(self.secrets_path)

    @staticmethod
    def _chmod_private(path: Path) -> None:
        # Windows: restrict to the current user via icacls, ignore failures.
        if sys.platform != "win32":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            return
        import subprocess

        user = os.environ.get("USERNAME", "")
        if not user:
            return
        try:
            subprocess.run(
                ["icacls", str(path), "/inheritance:r", "/grant", f"{user}:(R,W)"],
                capture_output=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    # -- persistence ----------------------------------------------------- #
    def load(self) -> "Config":
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = _deep_merge(DEFAULTS, raw)
        except (OSError, ValueError):
            pass
        return self

    def save(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        tmp = self.config_path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(self.config_path)

    def ensure_dirs(self) -> None:
        for path in (self.home, self.state_dir, self.log_dir):
            path.mkdir(parents=True, exist_ok=True)
        try:
            layout = self.get("vault_layout", {}) or {}
            for name in layout.values():
                (self.vault / str(name)).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


def _deep_merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


config = Config().load()

if __name__ == "__main__":  # pragma: no cover
    import pprint

    pprint.pprint(config.as_dict())
