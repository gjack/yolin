"""Put the voice and music together into one soundtrack."""

import numpy as np

from yolin.voice import RATE

VOICE_LEVEL = 0.13  # average loudness of the speech
LIFT = 1.8  # how much the music rises between sentences


def music_curve(spans: list[tuple[float, float]], samples: int) -> np.ndarray:
    """Music volume over time: lower under speech, higher in gaps, with fades."""
    step = 100  # points per second
    points = int(samples / RATE * step) + 2
    curve = np.full(points, LIFT)
    for start, end in spans:
        curve[int(start * step) : int(end * step) + 1] = 1.0
    window = int(0.5 * step)
    curve = np.convolve(np.pad(curve, window, mode="edge"), np.ones(window) / window, "same")
    curve = curve[window:-window]
    time = np.arange(points) / step
    total = samples / RATE
    curve = curve * np.clip(time / 1.0, 0, 1) * np.clip((total - time) / 1.5, 0, 1)
    return np.interp(np.arange(samples) / RATE, time, curve)


def limit(audio: np.ndarray, knee: float = 0.8, ceiling: float = 0.97) -> np.ndarray:
    """Round off peaks above the knee so that nothing clips."""
    size = np.abs(audio)
    room = ceiling - knee
    return np.where(size > knee, np.sign(audio) * (knee + room * np.tanh((size - knee) / room)), audio)


def soundtrack(
    clips: list[tuple[float, np.ndarray]], duration: float, music: np.ndarray | None, volume: float,
    sounds: np.ndarray | None = None,
) -> np.ndarray:
    """Mix (start time, clip) pairs, optional music and optional sound effects into stereo audio."""
    samples = round(duration * RATE)
    voice = np.zeros(samples, dtype=np.float32)
    for start, audio in clips:
        at = round(start * RATE)
        voice[at : at + len(audio)] += audio[: samples - at]
    speech = np.concatenate([audio for _, audio in clips])
    loudness = np.sqrt(np.mean(speech**2))
    if loudness > 0:
        voice *= VOICE_LEVEL / loudness
    mixed = np.repeat(voice[:, None], 2, axis=1)
    if music is not None and volume:
        spans = [(start, start + len(audio) / RATE) for start, audio in clips]
        mixed += music[:samples] * (music_curve(spans, samples) * VOICE_LEVEL * volume)[:, None]
    if sounds is not None:
        mixed += sounds * VOICE_LEVEL
    return limit(mixed).astype(np.float32)
