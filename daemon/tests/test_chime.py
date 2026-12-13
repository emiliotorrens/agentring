from array import array

from agentring.voice.chime import PERIOD_MS, Chime, period


def _samples(pcm: bytes) -> array:
    return array("h", pcm)


def test_loop_length_and_level():
    pcm = _samples(period(48_000))
    assert len(pcm) == 48_000 * PERIOD_MS // 1000
    assert 1500 < max(abs(v) for v in pcm) < 32767 // 3  # audible but quiet
    assert max(abs(v) for v in pcm[-24_000:]) < 50  # ends quiet: the loop does not click


def test_frames_follow_the_loop_and_wrap_around():
    loop, size = period(48_000), 960
    c = Chime(48_000)
    n = len(loop) // size + 3
    frames = b"".join(c.frame(size) for _ in range(n))
    assert len(frames) == n * size
    assert frames[: len(loop)] == loop
    assert frames[len(loop):] == loop[: len(frames) - len(loop)]


def test_reset_starts_from_the_top():
    c = Chime(48_000)
    first = c.frame(960)
    c.frame(960)
    c.reset()
    assert c.frame(960) == first


def test_not_monotonous_motifs_differ():
    from agentring.voice.chime import notes

    motifs = {}
    for start, midi, gain, *_ in notes():
        if gain > 0.5:
            motifs.setdefault(round(start), []).append(midi)
    shapes = {tuple(m) for m in motifs.values()}
    assert len(motifs) >= 6
    assert len(shapes) >= 4  # the little ideas change, they do not repeat one figure
