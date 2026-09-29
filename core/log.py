"""
log.py — logging with automatic secret redaction and size-capped rotation.

Every log line passes through :func:`redact` first. The vault is frequently
committed or shared, and a leaked bot token or API key in a log file is the kind
of mistake that is only noticed months later.
"""

from __future__ import annotations

import datetime as _dt
import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import WIB, config

__all__ = ["setup_logging", "get_logger", "redact", "Logger"]

_SECURITY = re.compile(
    r"""
      \b\d{6,}:[A-Za-z0-9_-]{30,}\b                    # Telegram bot token
    | \bsk-[A-Za-z0-9_-]{16,}\b                       # OpenAI-style key
    | \bgh[pousr]_[A-Za-z0-9]{20,}\b                  # GitHub token
    | \bAIza[0-9A-Za-z_-]{30,}\b                      # Google API key
    | \bAKIA[0-9A-Z]{16}\b                           # AWS access key id
    | \beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b   # JWT
    """,
    re.VERBOSE,
)

_KV = re.compile(
    r"(?i)\b((?:api[_-]?key|secret|passw(?:or)?d|token|authorization|bearer|"
    r"chat[_-]?id|client[_-]?secret)\s*[:=]\s*)([\"']?)([^\s\"',;)\]}]{4,})\2"
)

_PLACEHOLDER = "[REDACTED]"


def redact(value: object) -> str:
    """Return ``value`` as text with anything secret-shaped masked."""
    text = value if isinstance(value, str) else repr(value)
    text = _SECURITY.sub(_PLACEHOLDER, text)
    text = _KV.sub(lambda m: f"{m.group(1)}{m.group(2)}{_PLACEHOLDER}{m.group(2)}", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact(record.msg)
            if record.args:
                if isinstance(record.args, dict):
                    record.args = {k: redact(v) for k, v in record.args.items()}
                else:
                    record.args = tuple(redact(a) for a in record.args)
        except Exception:
            pass
        return True


class _WibFormatter(logging.Formatter):
    converter = staticmethod(lambda ts: _dt.datetime.fromtimestamp(ts, _dt.timezone(_dt.timedelta(seconds=WIB))))

    def formatTime(self, record, datefmt=None):  # noqa: N802 - stdlib API
        stamp = self.converter(record.created)
        return stamp.strftime(datefmt or "%Y-%m-%d %H:%M:%S")


class Logger:
    """Thin namespaced wrapper so modules do not juggle logging names."""

    def __init__(self, name: str) -> None:
        self._log = logging.getLogger(name)

    @staticmethod
    def _prep(msg: object, args: tuple) -> str:
        """Interpolate first, redact second.

        Redacting before interpolation would turn every argument into a string
        and break printf-style formats such as ``"%d repo"``.
        """
        text = str(msg)
        if args:
            try:
                text = text % args
            except (TypeError, ValueError, KeyError):
                text = f"{text} {args}"
        return redact(text)

    def debug(self, msg: object, *a, **k) -> None:
        self._log.debug(self._prep(msg, a), **k)

    def info(self, msg: object, *a, **k) -> None:
        self._log.info(self._prep(msg, a), **k)

    def warn(self, msg: object, *a, **k) -> None:
        self._log.warning(self._prep(msg, a), **k)

    warning = warn

    def error(self, msg: object, *a, **k) -> None:
        self._log.error(self._prep(msg, a), **k)

    def exception(self, msg: object, *a, **k) -> None:
        self._log.exception(self._prep(msg, a), **k)


_configured = False


def make_console_utf8() -> None:
    """Reconfigure stdout/stderr to UTF-8 with replacement.

    The Windows console still defaults to cp1252 here, so printing an emoji
    (a very reasonable thing for a Telegram/WhatsApp-oriented tool) would raise
    UnicodeEncodeError and kill the process. Replacement keeps output flowing;
    the text itself is correct either way.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def setup_logging(force: bool = False) -> None:
    """Idempotent root logger setup: console + rotating file, both redacted."""
    global _configured
    if _configured and not force:
        return

    make_console_utf8()
    level_name = str(config.get("logging.level", "info")).upper()
    level = getattr(logging, level_name, logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(
        _WibFormatter("%(asctime)s %(levelname)-5s %(name)-22s %(message)s")
    )
    console.addFilter(RedactingFilter())
    root.addHandler(console)

    try:
        log_dir: Path = config.log_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / "lifeos.log",
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(
            _WibFormatter("%(asctime)s %(levelname)-5s %(name)-22s %(message)s")
        )
        file_handler.addFilter(RedactingFilter())
        root.addHandler(file_handler)
    except OSError:
        pass

    _configured = True


def get_logger(name: str) -> Logger:
    if not _configured:
        setup_logging()
    return Logger(name)
