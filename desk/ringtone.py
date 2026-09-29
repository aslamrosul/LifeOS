"""Generate nada dering LifeOS (stdlib only) -> desk/assets/ringtone.wav.
Chime arpeggio yang ramah, 44.1kHz mono 16-bit, ~2.5 detik.
"""
import math
import struct
import wave
from pathlib import Path

OUT = Path(__file__).resolve().parent / "assets" / "ringtone.wav"
SR = 44100
# A5 E6 C#6 A6 — arpeggio naik yang cerah
NOTES = [(880, 0.0, 0.45), (1318.5, 0.35, 0.45), (1108.7, 0.7, 0.5), (1760, 1.05, 0.9)]


def tone(freq: float, dur: float) -> bytes:
    n = int(SR * dur)
    frames = bytearray()
    for i in range(n):
        t = i / SR
        env = min(1.0, t / 0.02) * max(0.0, 1.0 - t / dur)  # attack + decay
        v = math.sin(2 * math.pi * freq * t) * 0.5 * env
        v += math.sin(4 * math.pi * freq * t) * 0.15 * env  # harmonik
        frames += struct.pack("<h", int(max(-1.0, min(1.0, v)) * 32767))
    return bytes(frames)


def main() -> None:
    total = 2.4
    buf = bytearray(int(SR * total) * 2)
    for freq, start, dur in NOTES:
        raw = tone(freq, dur)
        off = int(SR * start) * 2
        for i in range(0, len(raw) - 1, 2):
            if off + i + 1 < len(buf):
                old = struct.unpack("<h", buf[off + i:off + i + 2])[0]
                new = struct.unpack("<h", raw[i:i + 2])[0]
                mixed = max(-32768, min(32767, old + new // 2))
                buf[off + i:off + i + 2] = struct.pack("<h", mixed)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(buf))
    print(f"OK: {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
