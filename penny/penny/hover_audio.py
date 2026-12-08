"""Melodia gentile soltanto quando il mouse passa sul personaggio.

Niente campanelli, registrazioni o suoni automatici. Il file viene sintetizzato
localmente con la libreria standard e riprodotto solo dopo un evento hover,
con una pausa lunga fra una melodia e la successiva.
"""

from __future__ import annotations

import math
import os
import struct
import tempfile
import time
import wave
from typing import Dict, Optional

NOTES = {
    "cat": (523.25, 659.25, 783.99),
    "dog": (440.00, 523.25, 659.25),
    "pen": (587.33, 698.46, 880.00),
}
DURATIONS = (0.24, 0.24, 0.42)
SAMPLE_RATE = 22050


def synthesize_melody(kind: str, path: str) -> str:
    """Scrive una breve melodia morbida, senza attacchi metallici."""
    notes = NOTES.get(kind, NOTES["pen"])
    total = sum(DURATIONS) * 0.88 + 0.34
    samples = [0.0] * int(SAMPLE_RATE * total)
    start = 0.0
    for index, (freq, length) in enumerate(zip(notes, DURATIONS)):
        offset = int(start * SAMPLE_RATE)
        count = int((length + 0.12) * SAMPLE_RATE)
        for i in range(count):
            pos = offset + i
            if pos >= len(samples):
                break
            local = i / SAMPLE_RATE
            attack = min(1.0, local / 0.045)
            release = min(1.0, max(0.0, (length + 0.10 - local) / 0.16))
            env = attack * release
            # Tre note sinusoidali, attacco morbido e coda lunga: una piccola
            # melodia, non un campanello e senza effetti aggiuntivi.
            phase = 2 * math.pi * freq * local
            value = math.sin(phase)
            samples[pos] += value * env * 0.19
        start += length * 0.88
    peak = max(0.001, max(abs(v) for v in samples))
    gain = min(1.0, 0.72 / peak)
    frames = bytearray()
    for value in samples:
        sample = int(max(-1.0, min(1.0, value * gain)) * 32767)
        frames.extend(struct.pack("<h", sample))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(bytes(frames))
    return path


class HoverMelody:
    """Riproduzione hover-only con consenso e pausa di 25 secondi."""

    def __init__(self, enabled: bool = True, cooldown: float = 25.0):
        self.enabled = bool(enabled)
        self.cooldown = float(cooldown)
        self._last = -1.0e9
        self._effects: Dict[str, object] = {}
        self._paths: Dict[str, str] = {}
        self._folder = os.path.join(tempfile.gettempdir(), "penny-hover-melody-v1")

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        if not self.enabled:
            for effect in self._effects.values():
                try:
                    effect.stop()
                except Exception:
                    pass

    def _path(self, kind: str) -> str:
        kind = kind if kind in NOTES else "pen"
        if kind not in self._paths:
            path = os.path.join(self._folder, f"{kind}.wav")
            if not os.path.exists(path):
                synthesize_melody(kind, path)
            self._paths[kind] = path
        return self._paths[kind]

    def play(self, kind: str, now: Optional[float] = None) -> bool:
        """Tenta la melodia; ritorna True solo se parte davvero."""
        if not self.enabled:
            return False
        now = time.monotonic() if now is None else now
        if now - self._last < self.cooldown:
            return False
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QSoundEffect

            key = kind if kind in NOTES else "pen"
            effect = self._effects.get(key)
            if effect is None:
                effect = QSoundEffect()
                effect.setSource(QUrl.fromLocalFile(self._path(key)))
                effect.setLoopCount(1)
                effect.setVolume(0.24)
                self._effects[key] = effect
            if effect.isPlaying():
                return False
            effect.play()
            self._last = now
            return True
        except Exception:
            # Audio assente o non configurato: l'app resta perfettamente muta.
            return False
