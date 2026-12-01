"""The soft "still working" melody played while an agent consultation is on its way.

A short wandering phrase on a pentatonic scale (about 8 s before it repeats), quiet so it sits
under the conversation. Same melody as MetaClaw's waiting cue. Generated as PCM16 mono so the
play loop can send it instead of silence; nothing is mixed over the model's voice.
"""

from __future__ import annotations

import math
import os
import sys
from array import array
from functools import lru_cache

PERIOD_MS = 8000
NOTE_MS = 520
LEVEL = float(os.environ.get("AGENTRING_CHIME_LEVEL", "0.10"))

A4, C5, D5, E5, G5, A5, C6 = 440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50
NOTES = [
    (0, E5, 1.0), (200, G5, 0.9), (400, A5, 0.8),                      # rising, like a question
    (1700, C6, 0.7), (1900, A5, 0.8), (2100, E5, 0.9),                 # falling back
    (3600, D5, 1.0), (3800, E5, 0.85), (4000, G5, 0.85), (4250, E5, 0.75),  # around the middle
    (5700, A4, 0.9), (5900, C5, 0.9), (6150, D5, 0.7),                 # settling low
]


@lru_cache(maxsize=4)
def period(rate: int) -> bytes:
    """One loop of the melody as PCM16 little-endian mono at `rate` Hz."""
    out = [0.0] * (rate * PERIOD_MS // 1000)
    note = rate * NOTE_MS // 1000
    attack = max(1, rate * 8 // 1000)
    env = [min(i / attack, 1.0) * math.exp(-i / rate * 9.0) for i in range(note)]
    for start_ms, f, gain in NOTES:
        s, w = rate * start_ms // 1000, 2 * math.pi * f / rate
        for i in range(min(note, len(out) - s)):
            x = w * i
            out[s + i] += gain * env[i] * (math.sin(x) + 0.2 * math.sin(2 * x) + 0.05 * math.sin(3 * x))
    scale = LEVEL * 32767
    pcm = array("h", (max(-32768, min(32767, round(v * scale))) for v in out))
    if pcm.itemsize != 2:  # pragma: no cover
        raise RuntimeError("array('h') is not 16-bit here")
    return pcm.tobytes() if sys.byteorder == "little" else _swapped(pcm)


def _swapped(pcm: array) -> bytes:  # pragma: no cover - big-endian hosts
    pcm.byteswap()
    return pcm.tobytes()


class Chime:
    """Hands out the melody frame by frame, looping, from wherever it stopped."""

    def __init__(self, rate: int):
        self.loop = period(rate)
        self.pos = 0

    def reset(self) -> None:
        self.pos = 0

    def frame(self, size: int) -> bytes:
        out = bytearray()
        while len(out) < size:
            take = min(size - len(out), len(self.loop) - self.pos)
            out += self.loop[self.pos:self.pos + take]
            self.pos = (self.pos + take) % len(self.loop)
        return bytes(out)
