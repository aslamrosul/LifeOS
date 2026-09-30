"""
registry.py — the catalog of AI agents, IDEs and automation runtimes on this laptop.

This is declarative knowledge, not logic. Each :class:`AgentSpec` says *where* an
agent might live, *how* to tell it apart from noise, and *where its session
history is stored*. :mod:`agents.detect` then walks the catalog and reports what
is actually present.

Two sources feed the catalog:

1. ``SPECS`` — curated entries for every agent observed on this machine. Paths
   use ``{home}``, ``{appdata}``, ``{localappdata}``, ``{programdata}``, ``{temp}``
   placeholders so the same entry works on any Windows user profile.

2. :func:`discover_candidates` — a heuristic sweep of every fixed drive for
   dotfolders and install directories that match AI-agent naming patterns. This
   is what catches an agent installed *after* this file was written, including on
   a drive nobody thought to register.

Nothing in here executes the agent. Detection is filesystem-and-PATH only, so a
scan can never trigger a tool's own side effects.
"""

from __future__ import annotations

import getpass
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from core.compat import temp_dir

__all__ = [
    "AgentSpec",
    "SPECS",
    "SessionSource",
    "expand",
    "discover_candidates",
    "all_drive_roots",
    "FAMILY_META",
]

HomeKind = Literal["home", "appdata", "localappdata", "programdata", "temp"]


def _home() -> str:
    return os.environ.get("USERPROFILE") or os.environ.get("HOME") or str(
        Path.home())


def _appdata() -> str:
    if raw := os.environ.get("APPDATA"):
        return raw
    if sys.platform != "win32":
        if raw := os.environ.get("XDG_CONFIG_HOME"):
            return raw
        return str(Path.home() / ".config")
    return str(Path.home() / "AppData" / "Roaming")


def _local() -> str:
    if raw := os.environ.get("LOCALAPPDATA"):
        return raw
    if sys.platform != "win32":
        return str(Path.home() / ".local" / "share")
    return str(Path.home() / "AppData" / "Local")


_PLACEHOLDERS = {
    "home": _home,
    "appdata": _appdata,
    "localappdata": _local,
    # {programdata} & {temp} dipakai spesifikasi agen Windows; di POSIX
    # tetap diberi nilai yang masuk akal supaya tidak jatuh ke path Windows.
    "programdata": lambda: os.environ.get("ProgramData")
    or (r"C:\ProgramData" if sys.platform == "win32" else "/etc"),
    "temp": lambda: os.environ.get("TEMP") or temp_dir(),
    "username": lambda: os.environ.get("USERNAME")
    or os.environ.get("USER") or getpass.getuser(),
}


def expand(path: str) -> Path:
    """Resolve a spec path template against this machine's environment."""
    text = path
    for key, getter in _PLACEHOLDERS.items():
        token = "{" + key + "}"
        if token in text:
            text = text.replace(token, getter())
    return Path(os.path.expandvars(text)).expanduser()


# --------------------------------------------------------------------------- #
# Session history sources
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class SessionSource:
    """Where an agent keeps conversation/session records.

    kind
        ``sqlite``  a database file; scanned with ``read_sqlite_sessions``
        ``jsonl``   newline-delimited JSON records
        ``json``    a single JSON document (object or array)
        ``files``   loose files, newest first, no structured content
    """

    kind: Literal["sqlite", "jsonl", "json", "files"]
    path: str
    label: str = ""
    # For sqlite: which table holds sessions.
    table: str = ""
    # For sqlite: a column holding a JSON blob with the payload.
    data_column: str = ""
    # Statement to list sessions, using named placeholders the reader fills.
    query: str = ""
    priority: int = 50
    # False for stores that merely prove the agent is installed (an extension
    # folder, a plugin dir) — counting those as "sessions" would be a lie.
    counts_as_sessions: bool = True


# --------------------------------------------------------------------------- #
# Agent specification
# --------------------------------------------------------------------------- #
@dataclass
class AgentSpec:
    agent_id: str
    name: str
    family: str
    kind: str                     # ide | cli | extension | desktop | automation | platform
    vendor: str = ""
    summary: str = ""
    config_dirs: list[str] = field(default_factory=list)
    data_dirs: list[str] = field(default_factory=list)
    cli_commands: list[str] = field(default_factory=list)
    sessions: list[SessionSource] = field(default_factory=list)
    marks: list[str] = field(default_factory=list)
    notes: str = ""
    tags: list[str] = field(default_factory=list)

    def first_existing(self, paths: list[str]) -> Path | None:
        for raw in paths:
            path = expand(raw)
            if path.exists():
                return path
        return None

    def first_existing_dir(self) -> Path | None:
        return self.first_existing(self.config_dirs + self.data_dirs)

    def resolve_cli(self) -> str:
        """First CLI name that actually resolves on PATH, via shutil.which."""
        import shutil

        for name in self.cli_commands:
            found = shutil.which(name)
            if found:
                return found
        return ""

    def active_session_sources(self) -> list[SessionSource]:
        out: list[SessionSource] = []
        for src in self.sessions:
            if expand(src.path).exists():
                out.append(src)
        return out


FAMILY_META: dict[str, dict[str, str]] = {
    "opencode": {
        "label": "OpenCode",
        "accent": "#7c6cf0",
        "blurb": "Agent CLI + desktop. Menyimpan semua sesi di SQLite.",
    },
    "cline": {
        "label": "Cline",
        "accent": "#3ba7f0",
        "blurb": "Autonomous coding agent, kini juga aplikasi desktop.",
    },
    "antigravity": {
        "label": "Antigravity",
        "accent": "#a978ff",
        "blurb": "Google Antigravity IDE. Ada dua instalasi di laptop ini.",
    },
    "workbuddy": {
        "label": "WorkBuddy",
        "accent": "#f0a63b",
        "blurb": "Genie WorkBuddy + CodeBuddy extension.",
    },
    "claude": {
        "label": "Claude",
        "accent": "#d97757",
        "blurb": "Claude Code — skills, plugins, projects, sessions.",
    },
    "codex": {
        "label": "Codex",
        "accent": "#10a37f",
        "blurb": "OpenAI Codex CLI + computer-use, banyak state SQLite.",
    },
    "gemini": {"label": "Gemini", "accent": "#4285f4", "blurb": "Gemini CLI."},
    "grok": {"label": "Grok", "accent": "#8a8a8a", "blurb": "Grok CLI."},
    "copilot": {
        "label": "GitHub Copilot",
        "accent": "#8957e5",
        "blurb": "Copilot CLI + extension VS Code.",
    },
    "codeium": {
        "label": "Codeium",
        "accent": "#00b4d8",
        "blurb": "Codeium / Windsurf lineage.",
    },
    "kiro": {"label": "Kiro", "accent": "#ff9900", "blurb": "AWS Kiro IDE."},
    "qoder": {"label": "Qoder", "accent": "#6c5ce7", "blurb": "Qoder IDE."},
    "zcode": {"label": "ZCode", "accent": "#2d9cdb", "blurb": "ZCode desktop agent."},
    "hermes": {
        "label": "Hermes",
        "accent": "#e056fd",
        "blurb": "Hermes agent automation + workflow bridge.",
    },
    "n8n": {
        "label": "n8n",
        "accent": "#ff6d5a",
        "blurb": "Workflow automation, dijalankan lewat repo Hermest_N8n.",
    },
    "pinokio": {
        "label": "Pinokio",
        "accent": "#3ecf8e",
        "blurb": "Platform — punya skills, tasks, dan drive sendiri.",
    },
    "misc": {
        "label": "Lainnya",
        "accent": "#94a3b8",
        "blurb": "Tool lain yang ditemukan lewat pemindaian drive.",
    },
}


# --------------------------------------------------------------------------- #
# The catalog
# --------------------------------------------------------------------------- #
SPECS: list[AgentSpec] = [
    # ---------------- OpenCode ----------------
    AgentSpec(
        agent_id="opencode",
        name="OpenCode",
        family="opencode",
        kind="cli",
        vendor="sst",
        summary="Agent terminal + MCP client. Penyimpan sesi utama: SQLite 1.5 GB.",
        config_dirs=[r"{home}\.opencode", r"{home}\.config\opencode"],
        data_dirs=[
            r"{home}\.local\share\opencode",
            r"{localappdata}\opencode",
        ],
        cli_commands=["opencode"],
        sessions=[
            SessionSource(
                kind="sqlite",
                path=r"{home}\.local\share\opencode\opencode.db",
                label="opencode.db (session_v2)",
                table="session_v2",
                data_column="",
                query=(
                    "SELECT id, title, directory, agent, model, time_created, "
                    "time_updated, cost, tokens_input, tokens_output, "
                    "tokens_reasoning, time_archived FROM session_v2 "
                    "ORDER BY time_updated DESC LIMIT 400"
                ),
                priority=10,
            )
        ],
        marks=["auth.json", "opencode.db"],
        tags=["mcp", "agent", "primary"],
    ),
    AgentSpec(
        agent_id="opencode-desktop",
        name="OpenCode Desktop",
        family="opencode",
        kind="desktop",
        vendor="sst",
        summary="Bungkus GUI untuk OpenCode.",
        data_dirs=[
            r"{localappdata}\@opencodedesktop-updater",
            r"{localappdata}\Programs\@opencodedesktop",
            r"{appdata}\ai.opencode.desktop",
            r"{localappdata}\Programs\@opencode-aidesktop",
        ],
        tags=["gui"],
    ),
    # ---------------- Cline ----------------
    AgentSpec(
        agent_id="cline",
        name="Cline",
        family="cline",
        kind="ide",
        vendor="cline",
        summary="Autonomous coding agent. Punya CLI state dan app desktop terpisah.",
        config_dirs=[
            r"{home}\.cline",
            r"{localappdata}\bot.cline.app",
            r"{appdata}\Cline",
        ],
        data_dirs=[r"{home}\.cline\data"],
        sessions=[
            SessionSource(
                kind="json",
                path=r"{home}\.cline\data\globalState.json",
                label="globalState",
                priority=60,
            ),
            SessionSource(
                kind="files",
                path=r"{home}\.cline\data\sessions",
                label="sessions/",
                priority=70,
            ),
            SessionSource(
                kind="files",
                path=r"{home}\.cline\data\workspaces",
                label="workspaces/",
                priority=75,
                counts_as_sessions=False,
            ),
        ],
        marks=["data", "tasks", "cron", "apps"],
        tags=["mcp", "desktop"],
    ),
    # ---------------- Antigravity ----------------
    AgentSpec(
        agent_id="antigravity",
        name="Antigravity",
        family="antigravity",
        kind="ide",
        vendor="google",
        summary="Google Antigravity — basis VS Code, banyak extension AI.",
        config_dirs=[r"{home}\.antigravity", r"{localappdata}\antigravity"],
        data_dirs=[
            r"{localappdata}\Programs\antigravity",
            r"{appdata}\Antigravity",
        ],
        sessions=[
            SessionSource(
                kind="files",
                path=r"{home}\.antigravity\extensions",
                label="extensions/",
                priority=80,
                counts_as_sessions=False,
            )
        ],
        marks=["extensions", "argv.json"],
    ),
    AgentSpec(
        agent_id="antigravity-ide",
        name="Antigravity IDE",
        family="antigravity",
        kind="ide",
        vendor="google",
        summary="Instalasi kedua Antigravity, terpisah dari build utama.",
        config_dirs=[r"{home}\.antigravity-ide"],
        data_dirs=[
            r"{localappdata}\Programs\Antigravity IDE",
            r"{appdata}\Antigravity IDE",
        ],
        tags=["duplicate"],
    ),
    # ---------------- WorkBuddy ----------------
    AgentSpec(
        agent_id="workbuddy",
        name="WorkBuddy",
        family="workbuddy",
        kind="ide",
        vendor="genie",
        summary="Genie WorkBuddy + CodeBuddy extension. Log harian per tanggal.",
        config_dirs=[
            r"{home}\.workbuddy",
            r"{home}\.workbuddy-ai",
            r"{home}\.workbuddy-key-fallback",
            r"{home}\WorkBuddy AI",
        ],
        data_dirs=[
            r"{appdata}\WorkBuddy AI",
            r"{localappdata}\CodeBuddyExtension",
            r"{localappdata}\@genieworkbuddy-desktop-updater",
        ],
        sessions=[
            SessionSource(
                kind="files",
                path=r"{home}\.workbuddy\logs",
                label="logs/ per tanggal",
                priority=40,
            )
        ],
        marks=["device-id", "logs", "automation.log"],
        tags=["daily-logs"],
    ),
    # ---------------- Claude ----------------
    AgentSpec(
        agent_id="claude",
        name="Claude",
        family="claude",
        kind="cli",
        vendor="anthropic",
        summary="Claude Code. Skills + plugins global, projects per direktori.",
        config_dirs=[r"{home}\.claude", r"{home}\.config\claude"],
        data_dirs=[r"{home}\Claude"],
        cli_commands=["claude"],
        sessions=[
            SessionSource(
                kind="jsonl",
                path=r"{home}\.claude\history.jsonl",
                label="history.jsonl",
                priority=30,
            ),
            SessionSource(
                kind="files",
                path=r"{home}\.claude\projects",
                label="projects/",
                priority=45,
            ),
            SessionSource(
                kind="files",
                path=r"{home}\.claude\sessions",
                label="sessions/",
                priority=45,
            ),
        ],
        marks=["settings.json", "skills", "plugins"],
        tags=["skills", "mcp"],
    ),
    # ---------------- Codex ----------------
    AgentSpec(
        agent_id="codex",
        name="Codex",
        family="codex",
        kind="cli",
        vendor="openai",
        summary="OpenAI Codex CLI. State tersebar di beberapa SQLite + plugins.",
        config_dirs=[r"{home}\.codex"],
        cli_commands=["codex"],
        sessions=[
            SessionSource(
                kind="files",
                path=r"{home}\.codex\sessions",
                label="sessions/",
                priority=35,
            ),
            SessionSource(
                kind="files",
                path=r"{home}\.codex\plugins",
                label="plugins/",
                priority=85,
                counts_as_sessions=False,
            ),
        ],
        marks=["config.toml", "auth.json", "AGENTS.md", "computer-use"],
        tags=["mcp", "plugins", "computer-use"],
    ),
    # ---------------- Other CLIs ----------------
    AgentSpec(
        agent_id="gemini",
        name="Gemini",
        family="gemini",
        kind="cli",
        vendor="google",
        summary="Gemini CLI.",
        config_dirs=[r"{home}\.gemini"],
        cli_commands=["gemini"],
    ),
    AgentSpec(
        agent_id="grok",
        name="Grok",
        family="grok",
        kind="cli",
        vendor="xai",
        summary="Grok CLI.",
        config_dirs=[r"{home}\.grok"],
        cli_commands=["grok"],
    ),
    AgentSpec(
        agent_id="copilot",
        name="GitHub Copilot",
        family="copilot",
        kind="extension",
        vendor="github",
        summary="Copilot CLI + extension VS Code.",
        config_dirs=[r"{home}\.copilot", r"{localappdata}\copilot"],
        cli_commands=["copilot"],
        marks=["config.json"],
    ),
    AgentSpec(
        agent_id="codeium",
        name="Codeium",
        family="codeium",
        kind="extension",
        vendor="codeium",
        summary="Codeium state (induk Windsurf).",
        config_dirs=[r"{home}\.codeium"],
    ),
    AgentSpec(
        agent_id="cagent",
        name="cagent",
        family="misc",
        kind="cli",
        summary="Container-native agent stack.",
        config_dirs=[r"{home}\.cagent"],
        cli_commands=["cagent"],
    ),
    AgentSpec(
        agent_id="hermes",
        name="Hermes",
        family="hermes",
        kind="automation",
        summary="Hermes agent + workflow bridge (repo 15_Hermest_N8n).",
        config_dirs=[r"{home}\.hermes"],
        data_dirs=[r"D:\15_Hermest_N8n"],
        cli_commands=["hermes"],
    ),
    AgentSpec(
        agent_id="n8n",
        name="n8n",
        family="n8n",
        kind="automation",
        vendor="n8n",
        summary="Workflow automation, dijalankan dari repo Hermest_N8n.",
        config_dirs=[r"{home}\.n8n"],
        data_dirs=[r"D:\15_Hermest_N8n"],
        cli_commands=["n8n"],
        marks=["hermest-workflow.json"],
    ),
    AgentSpec(
        agent_id="pinokio",
        name="Pinokio",
        family="pinokio",
        kind="platform",
        summary="Platform: punya skills, tasks, dan drive sendiri.",
        config_dirs=[r"{home}\.pinokio"],
        data_dirs=[r"D:\pinokio"],
    ),
    # ---------------- Other IDEs ----------------
    AgentSpec(
        agent_id="kiro",
        name="Kiro",
        family="kiro",
        kind="ide",
        vendor="aws",
        summary="AWS Kiro IDE.",
        config_dirs=[r"{home}\.kiro"],
    ),
    AgentSpec(
        agent_id="qoder",
        name="Qoder",
        family="qoder",
        kind="ide",
        summary="Qoder IDE.",
        config_dirs=[r"{home}\.qoder"],
    ),
    AgentSpec(
        agent_id="zcode",
        name="ZCode",
        family="zcode",
        kind="ide",
        summary="ZCode desktop agent.",
        config_dirs=[r"{home}\.zcode"],
        data_dirs=[r"{appdata}\ZCode", r"{localappdata}\@zcodedesktop-updater"],
    ),
    AgentSpec(
        agent_id="multica",
        name="Multica",
        family="misc",
        kind="cli",
        summary="Multica state.",
        config_dirs=[r"{home}\.multica"],
    ),
    AgentSpec(
        agent_id="pi",
        name="Pi",
        family="misc",
        kind="cli",
        summary="Pi agent state.",
        config_dirs=[r"{home}\.pi"],
    ),
    AgentSpec(
        agent_id="th-client",
        name="th-client",
        family="misc",
        kind="cli",
        summary="th-client state.",
        config_dirs=[r"{home}\.th-client"],
    ),
    AgentSpec(
        agent_id="vscode",
        name="Visual Studio Code",
        family="vscode",
        kind="ide",
        vendor="microsoft",
        summary="Editor utama; agent datang lewat extension.",
        config_dirs=[
            r"{home}\.vscode",
            r"{home}\.vscode-shared",
            r"{localappdata}\Programs\Microsoft VS Code",
        ],
        data_dirs=[r"{appdata}\Code"],
        cli_commands=["code"],
        sessions=[
            SessionSource(
                kind="files",
                path=r"{home}\.vscode\extensions",
                label="extensions/",
                priority=90,
                counts_as_sessions=False,
            )
        ],
        tags=["host"],
    ),
    AgentSpec(
        agent_id="jetbrains",
        name="JetBrains IDEs",
        family="jetbrains",
        kind="ide",
        vendor="jetbrains",
        summary="Terpasang di C: dan D: sekaligus.",
        data_dirs=[
            r"C:\Program Files\JetBrains",
            r"D:\Program Files\JetBrains",
        ],
        tags=["host"],
    ),
]

SPECS_BY_ID: dict[str, AgentSpec] = {s.agent_id: s for s in SPECS}


# --------------------------------------------------------------------------- #
# Drive-wide discovery
# --------------------------------------------------------------------------- #
_DRIVE_SKIP = {
    "$recycle.bin", "system volume information", "windows", "winsxs",
    "program files", "program files (x86)", "programdata", "recovery",
}

# Dotfolders in the user profile that look like AI tooling.
_NAME_HINTS = re.compile(
    r"^(\.|bot\.)?"
    r"(opencode|cline|antigravity|workbuddy|claude|codex|gemini|grok|"
    r"copilot|codeium|windsurf|continue|aider|roo|kiro|qoder|zcode|hermes|"
    r"cagent|multica|pi|th-?client|pinokio|n8n|goose|openhands|trae|kilo|"
    r"augment|cody|tabnine|devin|docker|ollama|lm-?studio|agent|bot)"
    r"[-._].*$",
    re.IGNORECASE,
)

# Install roots that usually hold agent apps.
_APP_HINTS = re.compile(
    r"(opencode|cline|antigravity|workbuddy|codebuddy|codex|claude|gemini|"
    r"grok|copilot|codeium|windsurf|continue|aider|roo|kiro|qoder|zcode|"
    r"hermes|cagent|pinokio|trae|kilo|augment|cody|tabnine)",
    re.IGNORECASE,
)


def all_drive_roots() -> list[Path]:
    """Every fixed drive that currently exists, in stable order."""
    roots: list[Path] = []
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        path = Path(f"{letter}:\\")
        if path.exists():
            roots.append(path)
    return roots


def discover_candidates(max_app_dirs: int = 60) -> list[dict]:
    """Sweep user-profile dotfolders and known install roots for unknown agents.

    Only shallow, bounded traversal: the user profile plus a handful of fixed
    install directories per drive. A full ``C:\\`` crawl would take minutes and
    thrash the disk, which is exactly the cost the user asked us to avoid.
    """
    found: dict[str, dict] = {}

    # 1) dotfolders directly in the user profile
    profile = Path(_home())
    try:
        for child in profile.iterdir():
            if not child.is_dir():
                continue
            if not child.name.startswith("."):
                continue
            if not _NAME_HINTS.match(child.name):
                continue
            found[child.name.lower()] = {
                "dir": str(child),
                "origin": "profile",
                "mtime": child.stat().st_mtime,
            }
    except OSError:
        pass

    # 2) bounded install roots per drive
    roots: list[Path] = [
        profile / "AppData" / "Local" / "Programs",
        profile / "AppData" / "Local",
        profile / "AppData" / "Roaming",
        Path("C:/Program Files"),
        Path("C:/Program Files (x86)"),
        Path("D:/Program Files"),
        Path("D:/Program Files (x86)"),
        Path("D:/"),
    ]
    seen_roots = 0
    for root in roots:
        if seen_roots >= max_app_dirs or not root.is_dir():
            continue
        seen_roots += 1
        try:
            children = list(root.iterdir())
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            if not _APP_HINTS.search(child.name):
                continue
            key = child.name.lower()
            if key in found:
                continue
            try:
                mtime = child.stat().st_mtime
            except OSError:
                mtime = 0.0
            found[key] = {"dir": str(child), "origin": str(root), "mtime": mtime}

    out: list[dict] = []
    for key, info in sorted(found.items()):
        name = info["dir"].rstrip("\\/").split("\\")[-1].split("/")[-1]
        out.append(
            {
                "agent_id": "auto:" + re.sub(r"[^a-z0-9]+", "-", key).strip("-"),
                "name": _pretty(name),
                "family": _family_for(name),
                "kind": "extension" if "ext" in key else "cli",
                "vendor": "",
                "summary": f"Ditemukan otomatis lewat pemindaian ({info['origin']}).",
                "config_dirs": [info["dir"]],
                "data_dirs": [],
                "cli_commands": [],
                "sessions": [],
                "marks": [],
                "auto": True,
            }
        )
    return out


def _pretty(raw: str) -> str:
    cleaned = re.sub(r"^[\.\-]+", "", raw)
    cleaned = re.sub(r"[-_]+", " ", cleaned).strip()
    return cleaned.title() if cleaned else raw


def _family_for(name: str) -> str:
    low = name.lower()
    for family in FAMILY_META:
        if family != "misc" and family in low:
            return family
    for hint in ("opencode", "cline", "antigravity", "workbuddy", "claude", "codex"):
        if hint in low:
            return hint
    return "misc"
