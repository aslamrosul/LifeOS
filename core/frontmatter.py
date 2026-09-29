"""
frontmatter.py — Obsidian YAML frontmatter, parsed with the standard library only.

Obsidian already stores every note as Markdown with a YAML frontmatter block, so
LifeOS treats the vault as its database and this module is the data-access layer
for metadata. It is deliberately a *subset* parser: enough for the shapes a vault
actually uses (scalars, block lists, inline lists, nested maps, block scalars),
and it fails soft — a malformed note returns an empty mapping rather than raising,
because one bad file must never stop the daemon.

Supported
    key: value                     -> str | int | float | bool | None
    key: [a, b, c]                 -> list[str]
    key:                            -> nested map or block list
      - item
    key:                            -> nested map
      sub: 1
    key: |                          -> literal block scalar
      line one
      line two
    key: >                          -> folded block scalar
    quoted: "a: b"                 -> colon-safe string

Deliberately unsupported
    anchors/aliases (&x, *x), multi-document (---), complex keys (? a : b),
    flow mappings spanning multiple lines. These do not appear in practice and
    supporting them would mean shipping a YAML engine nobody needs.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any

__all__ = ["parse", "dump", "split", "join", "coerce", "FIELD_RE"]

# A frontmatter key: bare, or quoted. Bare keys may contain letters, digits,
# underscore, dash, dot and spaces (Obsidian users write "due date:").
FIELD_RE = re.compile(r"^(?P<key>[A-Za-z0-9_.\- ]+?|\"[^\"]+\"|'[^']+')\s*:\s*(?P<value>.*)$")

_DELIM = "---"
_TRUE = {"true", "yes", "on"}
_FALSE = {"false", "no", "off"}
_NULL = {"", "null", "~", "none"}


# --------------------------------------------------------------------------- #
# Coercion
# --------------------------------------------------------------------------- #
def coerce(raw: str) -> Any:
    """Turn a raw YAML scalar into a Python value."""
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]

    low = text.lower()
    if low in _NULL:
        return None
    if low in _TRUE:
        return True
    if low in _FALSE:
        return False

    # Only treat as a number when the whole token is numeric, so that version
    # strings like "1.2.3" and ids like "007" survive as strings.
    if re.fullmatch(r"[+-]?\d+", text):
        try:
            return int(text)
        except ValueError:
            pass
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?", text):
        try:
            return float(text)
        except ValueError:
            pass

    if text.startswith("[") and text.endswith("]"):
        return _parse_flow_seq(text)
    if text.startswith("{") and text.endswith("}"):
        return _parse_flow_map(text)
    return text


def _split_flow(body: str) -> list[str]:
    """Split a flow collection on commas that are not inside quotes or brackets."""
    out: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    for ch in body:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            continue
        if ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return [item.strip() for item in out if item.strip()]


def _parse_flow_seq(text: str) -> list:
    return [coerce(item) for item in _split_flow(text[1:-1])]


def _parse_flow_map(text: str) -> dict:
    result: dict[str, Any] = {}
    for item in _split_flow(text[1:-1]):
        if ":" not in item:
            continue
        key, _, val = item.partition(":")
        result[key.strip().strip("\"'")] = coerce(val)
    return result


# --------------------------------------------------------------------------- #
# Block parser
# --------------------------------------------------------------------------- #
def _indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _parse_block(lines: list[str], start: int, indent: int) -> tuple[Any, int]:
    """Parse the block beginning at ``start`` whose items are indented to ``indent``.

    ``indent`` is only a hint. The real indentation is taken from the first
    meaningful line, because YAML block collections are defined by the indent of
    their first item — not by the indent of the parent key. Trusting the parent's
    indent is what produces a spurious extra nesting level on lists and maps.
    """
    i = start
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines):
        return None, len(lines)

    actual = _indent_of(lines[i])
    if actual < indent:
        return None, start

    if lines[i].lstrip().startswith("- "):
        return _parse_seq(lines, i, actual)
    return _parse_map(lines, i, actual)


def _parse_seq(lines: list[str], start: int, indent: int) -> tuple[list, int]:
    items: list[Any] = []
    i = start
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        cur = _indent_of(line)
        if cur < indent:
            break
        if cur > indent:
            # Stray deeper list. Parse it at its own indent and splice the items
            # in flat — never wrap them in a synthetic single-element list.
            nested, j = _parse_block(lines, i, cur)
            if nested is None:
                i += 1
                continue
            if isinstance(nested, list):
                items.extend(nested)
            else:
                items.append(nested)
            i = j
            continue

        stripped = line.strip()
        if not stripped.startswith("- "):
            break
        payload = stripped[2:].strip()
        if payload == "":
            nested, i = _parse_block(lines, i + 1, indent + 2)
            items.append(nested)
            continue

        # "- key: value" opens a map that continues on following lines.
        match = FIELD_RE.match(payload)
        if match and not payload.startswith(("[", "{", '"', "'")):
            block = [" " * (indent + 2) + payload]
            j = i + 1
            while j < len(lines):
                nxt = lines[j]
                if not nxt.strip():
                    block.append("")
                    j += 1
                    continue
                if _indent_of(nxt) <= indent:
                    break
                block.append(nxt)
                j += 1
            value, _ = _parse_map(block, 0, indent + 2)
            items.append(value)
            i = j
            continue

        items.append(coerce(payload))
        i += 1
    return items, i


def _parse_map(lines: list[str], start: int, indent: int) -> tuple[dict, int]:
    result: dict[str, Any] = {}
    i = start
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        cur = _indent_of(line)
        if cur < indent:
            break
        if cur > indent:
            # Stray deeper content with no owning key; skip it.
            i += 1
            continue

        stripped = line.strip()
        if stripped.startswith("- "):
            break

        match = FIELD_RE.match(line)
        if not match:
            i += 1
            continue

        key = match.group("key").strip().strip("\"'")
        raw = match.group("value").strip()

        if raw in ("|", ">", "|-", ">-", "|+", ">+"):
            text, i = _read_block_scalar(lines, i + 1, indent, raw)
            result[key] = text
            continue

        if raw == "":
            value, i = _parse_block(lines, i + 1, indent + 1)
            result[key] = value if value is not None else None
            continue

        result[key] = coerce(raw)
        i += 1
    return result, i


def _read_block_scalar(
    lines: list[str], start: int, indent: int, marker: str
) -> tuple[str, int]:
    """Read a literal (|) or folded (>) block scalar."""
    body: list[str] = []
    i = start
    block_indent: int | None = None
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            body.append("")
            i += 1
            continue
        cur = _indent_of(line)
        if cur <= indent:
            break
        if block_indent is None:
            block_indent = cur
        body.append(line[block_indent:] if len(line) >= block_indent else line.strip())
        i += 1

    while body and not body[-1]:
        body.pop()

    if marker.startswith("|"):
        text = "\n".join(body)
        if not marker.endswith("-"):
            text += "\n"
    else:
        # Folded: blank lines become newlines, everything else joins with spaces.
        chunks: list[str] = []
        for piece in body:
            if piece == "":
                chunks.append("\n")
            elif chunks and chunks[-1] not in ("\n",):
                chunks[-1] = chunks[-1] + " " + piece
            else:
                chunks.append(piece)
        text = "".join(chunks)
        if not marker.endswith("-"):
            text += "\n"
    return text, i


def _parse_document(text: str) -> dict:
    lines = text.split("\n")
    if not lines:
        return {}
    parsed, _ = _parse_map(lines, 0, 0)
    return parsed


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def split(content: str) -> tuple[dict, str]:
    """Split a note into (frontmatter mapping, markdown body).

    A note without frontmatter, or with an unterminated block, is treated as
    all-body with empty metadata.
    """
    if not content:
        return {}, ""
    normalised = content.replace("\r\n", "\n").replace("\r", "\n")
    if not normalised.startswith(_DELIM):
        return {}, normalised

    lines = normalised.split("\n")
    if lines[0].strip() != _DELIM:
        return {}, normalised

    for idx in range(1, len(lines)):
        if lines[idx].strip() == _DELIM:
            header = "\n".join(lines[1:idx])
            body = "\n".join(lines[idx + 1 :])
            try:
                return _parse_document(header), body.lstrip("\n")
            except Exception:
                return {}, normalised

    # Unterminated block — treat the whole thing as body.
    return {}, normalised


def join(meta: dict, body: str) -> str:
    """Serialise a mapping and body back into a note."""
    if not meta:
        return body
    lines = [_DELIM]
    for key, value in meta.items():
        if isinstance(key, str) and key == "":
            continue
        _emit(lines, str(key), value, 0)
    lines.append(_DELIM)
    lines.append("")
    return "\n".join(lines) + body.lstrip("\n")


def _emit(lines: list[str], key: str, value: Any, indent: int) -> None:
    pad = " " * indent

    if value is None:
        lines.append(f"{pad}{key}:")
        return
    if isinstance(value, bool):
        lines.append(f"{pad}{key}: {'true' if value else 'false'}")
        return
    if isinstance(value, (int, float)):
        lines.append(f"{pad}{key}: {value}")
        return
    if isinstance(value, (_dt.datetime, _dt.date)):
        lines.append(f"{pad}{key}: {value.isoformat()}")
        return
    if isinstance(value, str):
        if value == "":
            lines.append(f"{pad}{key}:")
        elif "\n" in value:
            # Literal block keeps multi-line values readable and diff-friendly.
            lines.append(f"{pad}{key}: |")
            for row in value.rstrip("\n").split("\n"):
                lines.append(f"{pad}  {row}" if row else "")
        elif _needs_quotes(value):
            lines.append(f'{pad}{key}: "{_escape(value)}"')
        else:
            lines.append(f"{pad}{key}: {value}")
        return
    if isinstance(value, dict):
        lines.append(f"{pad}{key}:")
        for sub_key, sub_value in value.items():
            _emit(lines, str(sub_key), sub_value, indent + 2)
        return
    if isinstance(value, (list, tuple, set)):
        seq = list(value)
        if not seq:
            lines.append(f"{pad}{key}: []")
            return
        if all(isinstance(item, (str, int, float, bool)) or item is None for item in seq):
            rendered = ", ".join(_inline(item) for item in seq)
            if len(rendered) <= 88 and not any("\n" in str(item) for item in seq):
                lines.append(f"{pad}{key}: [{rendered}]")
                return
        lines.append(f"{pad}{key}:")
        for item in seq:
            if isinstance(item, dict):
                block: list[str] = []
                for sub_key, sub_value in item.items():
                    _emit(block, str(sub_key), sub_value, 2)
                block[0] = f"{pad}  - " + block[0].lstrip()
                lines.extend(block)
            else:
                lines.append(f"{pad}  - {_inline(item)}")
        return

    lines.append(f"{pad}{key}: {_inline(str(value))}")


def _needs_quotes(value: str) -> bool:
    if value != value.strip():
        return True
    if value.lower() in _TRUE | _FALSE | _NULL:
        return True
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", value):
        return True
    if value[0] in "[{#*&!|>%@`\"'":
        return True
    if ": " in value or value.endswith(":"):
        return True
    if " #" in value:
        return True
    return False


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _inline(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if "\n" in text:
        return '"' + _escape(text.replace("\n", " ")) + '"'
    if _needs_quotes(text):
        return '"' + _escape(text) + '"'
    return text


def dump(meta: dict) -> str:
    """Render just the frontmatter block, delimiters included."""
    return join(meta, "")


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    import sys

    demo = """---
date: 2026-09-28 01:54
source: manual
project: umum
tags: [lifesos, agentos]
done: false
score: 4.5
files_changed:
  - a/b.py
  - c/d.py
meta:
  origin: telegram
  depth: 2
note: |
  baris satu
  baris dua
---

# Judul
"""
    parsed, body = split(demo)
    print("PARSED:", parsed)
    print("BODY  :", repr(body))
    print("ROUNDTRIP OK:", split(join(parsed, body))[0] == parsed)
    sys.exit(0)
