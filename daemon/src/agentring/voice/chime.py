"""The soft "still thinking" cue played while an agent consultation is on its way.

A quiet, slightly irregular tick-tock, like a clock while someone thinks, with a short two- or
three-note motif on a pentatonic scale popping up every few seconds, different each time. The
loop is 24 s long and drawn from a fixed seed, so it is the same every call (and the same as
MetaClaw's waiting cue) without repeating every couple of seconds. Generated as PCM16 mono so
the play loop can send it instead of silence; nothing is mixed over the model's voice.
"""

from __future__ import annotations

import math
import os
import sys
from array import array
from functools import lru_cache

PERIOD_MS = 24_000
LEVEL = float(os.environ.get("AGENTRING_CHIME_LEVEL", "0.10"))
SEED = 11

# A minor pentatonic over two octaves, A3..E6 (MIDI): nothing can sound wrong.
SCALE = (57, 60, 62, 64, 67, 69, 72, 74, 76, 79, 81, 84, 86, 88)
TICK, TOCK = 81, 76


class _Lcg:
    """Tiny fixed generator (Numerical Recipes LCG), so other ports draw the same notes."""

    def __init__(self, seed: int):
        self.s = seed & 0xFFFFFFFF

    def _next(self) -> int:
        self.s = (1664525 * self.s + 1013904223) & 0xFFFFFFFF
        return self.s >> 8

    def below(self, n: int) -> int:
        return self._next() % n

    def unit(self) -> float:
        return self._next() / float(1 << 24)


def _hz(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def notes() -> list[tuple[float, int, float, float, float, float]]:
    """(start s, MIDI note, gain, length s, decay /s, brightness) for one loop."""
    seconds = PERIOD_MS / 1000
    r = _Lcg(SEED)
    out = []
    t, n = 0.0, 0
    while t < seconds - 0.6:  # soft tick-tock, never perfectly even
        out.append((t, TICK if n % 2 == 0 else TOCK, 0.22, 0.08, 60.0, 0.6))
        t += 0.42 + 0.06 * r.unit()
        n += 1
    t = 1.0
    while t < seconds - 2.0:  # a little idea every few seconds
        base = 4 + r.below(5)
        motif = [base, base + 1 + r.below(2), base + 3 + r.below(2)][: 2 + r.below(2)]
        for j, step in enumerate(motif):
            out.append((t + j * 0.16, SCALE[step], 0.7, 0.8, 5.0, 0.2))
        t += 2.2 + 1.8 * r.unit()
    return out


@lru_cache(maxsize=4)
def period(rate: int) -> bytes:
    """One loop of the cue as PCM16 little-endian mono at `rate` Hz."""
    out = [0.0] * (rate * PERIOD_MS // 1000)
    attack = max(1, rate * 6 // 1000)
    for start, midi, gain, length, decay, bright in notes():
        s, w = int(start * rate), 2 * math.pi * _hz(midi) / rate
        for i in range(min(int(length * rate), len(out) - s)):
            x = w * i
            env = min(i / attack, 1.0) * math.exp(-i / rate * decay)
            out[s + i] += gain * env * (math.sin(x) + bright * math.sin(2 * x) + 0.04 * math.sin(3 * x))
    scale = LEVEL * 32767
    pcm = array("h", (max(-32768, min(32767, round(v * scale))) for v in out))
    if pcm.itemsize != 2:  # pragma: no cover
        raise RuntimeError("array('h') is not 16-bit here")
    return pcm.tobytes() if sys.byteorder == "little" else _swapped(pcm)


def _swapped(pcm: array) -> bytes:  # pragma: no cover - big-endian hosts
    pcm.byteswap()
    return pcm.tobytes()


class Chime:
    """Hands out the cue frame by frame, looping, from wherever it stopped."""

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
