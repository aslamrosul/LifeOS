"""Alarm lokal LifeOS (stdlib only): bunyikan nada dering + opsional suara.
Dipakai daemon (task jatuh tempo) dan script toast. Non-blocking, gagal diam-diam.
"""
import threading
from pathlib import Path

RINGTONE = Path(__file__).resolve().parent / "assets" / "ringtone.wav"


def ring(times: int = 2) -> None:
    def _play() -> None:
        try:
            import winsound

            for _ in range(max(1, times)):
                if RINGTONE.exists():
                    winsound.PlaySound(str(RINGTONE), winsound.SND_FILENAME)
                else:
                    winsound.Beep(880, 400)
        except Exception:
            pass

    threading.Thread(target=_play, daemon=True).start()


def speak(text: str) -> None:
    """Bicara via SAPI Windows (offline, tanpa install). Gagal diam-diam."""
    def _say() -> None:
        try:
            import subprocess

            ps = (
                "Add-Type -AssemblyName System.Speech;"
                f"$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                f"$s.Speak('{text[:150].replace(chr(39), chr(96)+chr(39))}')"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, timeout=30,
            )
        except Exception:
            pass

    threading.Thread(target=_say, daemon=True).start()
