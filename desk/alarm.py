"""Alarm lokal LifeOS (stdlib only): bunyikan nada dering + opsional suara.
Dipakai daemon (task jatuh tempo) dan script toast. Non-blocking, gagal diam-diam.

Lintas platform: Windows = winsound + SAPI (PowerShell); macOS = afplay + say;
Linux = paplay/aplay + espeak/spd-say. Tak ada pemutar yang ketemu? diam saja.
"""
import shutil
import subprocess
import sys
import threading
from pathlib import Path

RINGTONE = Path(__file__).resolve().parent / "assets" / "ringtone.wav"


def ring(times: int = 2) -> None:
    def _play() -> None:
        n = max(1, times)
        if sys.platform == "win32":
            try:
                import winsound

                for _ in range(n):
                    if RINGTONE.exists():
                        winsound.PlaySound(str(RINGTONE),
                                           winsound.SND_FILENAME)
                    else:
                        winsound.Beep(880, 400)
                return
            except Exception:
                pass
        # POSIX: urutan pemutar yang umum ada — yang pertama ketemu dipakai.
        players = (
            (["afplay", str(RINGTONE)]),                     # macOS
            (["paplay", str(RINGTONE)]),                     # PulseAudio
            (["aplay", "-q", str(RINGTONE)]),                # ALSA
            (["ffplay", "-nodisp", "-autoexit", "-loglevel",
              "quiet", str(RINGTONE)]),
        )
        if not RINGTONE.exists():
            return
        for cmd in players:
            if not shutil.which(cmd[0]):
                continue
            for _ in range(n):
                try:
                    subprocess.run(cmd, capture_output=True, timeout=30)
                except Exception:
                    break
            return

    threading.Thread(target=_play, daemon=True).start()


def speak(text: str) -> None:
    """Bicara dengan TTS bawaan sistem. Offline, gagal diam-diam."""
    msg = text[:150]

    def _say() -> None:
        try:
            if sys.platform == "win32":
                ps = (
                    "Add-Type -AssemblyName System.Speech;"
                    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                    f"$s.Speak('{msg.replace(chr(39), chr(96)+chr(39))}')"
                )
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps],
                    capture_output=True, timeout=30,
                )
                return
            if sys.platform == "darwin" and shutil.which("say"):
                subprocess.run(["say", msg], capture_output=True, timeout=30)
                return
            for name in ("spd-say", "espeak", "espeak-ng", "festival"):
                if shutil.which(name):
                    args = ["spd-say", msg] if name == "spd-say" else [name, msg]
                    subprocess.run(args, capture_output=True, timeout=30)
                    return
        except Exception:
            pass

    threading.Thread(target=_say, daemon=True).start()
