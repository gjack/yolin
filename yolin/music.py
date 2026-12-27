"""Background music, composed in code so there's nothing to license or credit."""

import numpy as np

from yolin.voice import RATE

BAR = 4.0  # seconds per chord
CHORDS = (  # MIDI notes, low to high
    (48, 55, 64, 71, 74),  # Cmaj9
    (45, 52, 60, 67, 71),  # Am9
    (41, 53, 60, 64, 69),  # Fmaj7
    (43, 50, 59, 62, 69),  # Gsus
)


def _pitch(note: int) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def _add(loop: np.ndarray, start: float, sound: np.ndarray) -> None:
    """Mix a sound in, wrapping past the end so that the loop has no seam."""
    index = (int(start * RATE) + np.arange(len(sound))) % len(loop)
    np.add.at(loop, index, sound)


def calm_loop() -> np.ndarray:
    """A soft pad with sparse plucked notes, as a seamless stereo loop."""
    loop = np.zeros((int(BAR * len(CHORDS) * 2 * RATE), 2), dtype=np.float64)
    pad_t = np.arange(int((BAR + 1.6) * RATE)) / RATE
    pad_shape = np.minimum(1, pad_t / 1.6) * np.minimum(1, (pad_t[-1] - pad_t) / 1.6)
    pluck_t = np.arange(int(2.5 * RATE)) / RATE
    pluck_shape = np.minimum(1, pluck_t / 0.01) * np.exp(-2.4 * pluck_t)
    pluck_shape *= np.minimum(1, (pluck_t[-1] - pluck_t) / 0.1)
    for bar in range(len(CHORDS) * 2):
        chord = CHORDS[bar % len(CHORDS)]
        for note in chord:
            f = _pitch(note)
            sides = [
                sum(np.sin(2 * np.pi * f * d * h * pad_t) / h**2.2 for h in (1, 2, 3))
                for d in (0.9985, 1.0015)
            ]
            _add(loop, bar * BAR, np.stack(sides, axis=1) * pad_shape[:, None] * 0.16)
        for step, pick in enumerate((2, 4, 3) if bar % 2 else (3, 2, 4, 3)):
            f = _pitch(chord[pick] + 12)
            tone = np.sin(2 * np.pi * f * pluck_t) + 0.25 * np.sin(4 * np.pi * f * pluck_t)
            pan = 0.35 + 0.3 * (step % 2)
            _add(loop, bar * BAR + step, np.stack([tone * (1 - pan), tone * pan], axis=1)
                 * pluck_shape[:, None] * 0.16)
    return (loop / np.sqrt(np.mean(loop**2))).astype(np.float32)


TRACKS = {"calm": calm_loop}


def compose(track: str, samples: int) -> np.ndarray:
    """Return a stereo track of the given length, with an average level of 1."""
    loop = TRACKS[track]()
    return np.tile(loop, (samples // len(loop) + 1, 1))[:samples]
