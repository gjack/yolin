"""Background music, composed in code so there's nothing to license or credit."""

import subprocess
from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np

from yolin import YolinError, media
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


# --- Composed for the length of a video ---------------------------------------------------

ENERGIES = ("low", "medium", "high")
RING = 3.0  # seconds the last chord has to fade away
PHRASE = 8  # bars before something changes, if no scene does it first


class Mood(NamedTuple):
    """What a mood is made of. Each chord is a bass note and the notes above it."""

    tempo: int
    chords: tuple[tuple[int, tuple[int, ...]], ...]
    lead: str  # the instrument that plays the notes over the chords
    notes: float  # how many of the 8 half beats in a bar it plays, from 0 to 1
    pad: float  # how loud the held chords are
    bass: str  # "long", "pulse" or "bounce"
    drums: str | None  # the kind, once there's enough energy for them
    room: float  # how much echo


MOODS = {
    "calm": Mood(60, tuple((c[0], c[1:]) for c in CHORDS), "pluck", 0.4, 1.0, "long", None, 0.25),
    "warm": Mood(84, ((41, (57, 60, 64, 67)), (38, (57, 60, 62, 65)), (46, (58, 62, 65, 69)), (36, (55, 60, 62, 67))),
                 "keys", 0.5, 0.7, "long", "soft", 0.2),
    "upbeat": Mood(112, ((43, (59, 62, 67, 69)), (38, (57, 62, 66, 69)), (40, (59, 62, 64, 67)), (36, (55, 60, 64, 67))),
                   "pluck", 0.75, 0.45, "pulse", "beat", 0.14),
    "focused": Mood(96, ((38, (53, 57, 60, 64)), (41, (57, 60, 64, 67)), (45, (55, 60, 64, 67)), (43, (55, 59, 62, 69))),
                    "keys", 0.8, 0.5, "pulse", "ticks", 0.16),
    "dreamy": Mood(66, ((45, (56, 59, 61, 64)), (45, (54, 59, 63, 66)), (42, (57, 61, 64, 68)), (38, (54, 57, 61, 64))),
                   "bell", 0.35, 1.0, "long", None, 0.45),
    "playful": Mood(120, ((48, (60, 64, 67, 69)), (45, (60, 64, 67, 69)), (38, (60, 62, 65, 69)), (43, (59, 62, 65, 67))),
                    "marimba", 0.65, 0.25, "bounce", "snaps", 0.12),
    "dramatic": Mood(76, ((36, (55, 60, 63, 67)), (44, (56, 60, 63, 67)), (39, (55, 58, 63, 67)), (34, (53, 58, 62, 65))),
                     "strings", 0.3, 1.0, "pulse", "deep", 0.35),
}

ABOUT = {  # for choosing one by name
    "calm": "soft and slow",
    "warm": "electric piano",
    "upbeat": "bright and quick",
    "focused": "steady, for code",
    "dreamy": "slow bells",
    "playful": "marimba and snaps",
    "dramatic": "dark strings",
}


def _time(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def _shape(t: np.ndarray, attack: float, decay: float) -> np.ndarray:
    """Rise quickly, die away, and reach zero at the end so nothing clicks."""
    return np.minimum(1, t / attack) * np.exp(-decay * t) * np.minimum(1, (t[-1] - t) / 0.05)


@cache
def _note(instrument: str, note: int, seconds: float) -> np.ndarray:
    """One note, in mono."""
    f = 2 * np.pi * _pitch(note)
    match instrument:
        case "pluck":
            t = _time(1.8)
            return (np.sin(f * t) + 0.3 * np.sin(2 * f * t) * np.exp(-5 * t) + 0.12 * np.sin(3 * f * t) * np.exp(-9 * t)) * _shape(t, 0.006, 3.2)
        case "keys":  # an electric piano
            t = _time(2.2)
            return np.sin(f * t + 0.9 * np.exp(-4 * t) * np.sin(f * t) + 0.25 * np.exp(-14 * t) * np.sin(7 * f * t)) * _shape(t, 0.008, 2.2)
        case "bell":
            t = _time(3.5)
            return (np.sin(f * t) + 0.35 * np.sin(2.76 * f * t) * np.exp(-3 * t) + 0.15 * np.sin(5.4 * f * t) * np.exp(-6 * t)) * _shape(t, 0.01, 1.5) * 0.8
        case "marimba":
            t = _time(0.9)
            return (np.sin(f * t) + 0.35 * np.sin(3.9 * f * t) * np.exp(-22 * t)) * _shape(t, 0.003, 7)
        case "strings":
            t = _time(seconds + 0.6)
            wave = sum(np.sin(h * f * t * d + h) / h**1.7 for h in range(1, 6) for d in (0.997, 1.003)) / 2
            return wave * np.minimum(1, t / 0.25) * np.minimum(1, (t[-1] - t) / 0.5) * 0.7
        case "bass":
            t = _time(seconds)
            return (np.sin(f * t) + 0.35 * np.sin(2 * f * t) + 0.12 * np.sin(3 * f * t)) * np.minimum(1, t / 0.015) * np.exp(-0.8 * t) * np.minimum(1, (t[-1] - t) / 0.08)
    raise ValueError(instrument)


@cache
def _pad(note: int, seconds: float) -> np.ndarray:
    """A held note in stereo, a little out of tune with itself."""
    t = _time(seconds + 1.2)
    f = 2 * np.pi * _pitch(note)
    sides = [sum(np.sin(f * d * h * t) / h**2.2 for h in (1, 2, 3)) for d in (0.9985, 1.0015)]
    return np.stack(sides, axis=1) * (np.minimum(1, t / 0.9) * np.minimum(1, (t[-1] - t) / 1.2))[:, None]


@cache
def _drum(kind: str) -> np.ndarray:
    noise = np.random.default_rng(3).standard_normal(RATE)
    bright = (noise - np.roll(noise, 2)) / 1.4  # without the lowest and highest parts, which hiss
    match kind:
        case "kick":
            t = _time(0.3)
            return np.sin(2 * np.pi * (48 * t + 2.2 * (1 - np.exp(-30 * t)))) * _shape(t, 0.003, 13)
        case "deep":
            t = _time(1.1)
            return np.sin(2 * np.pi * (41 * t + 1.6 * (1 - np.exp(-18 * t)))) * _shape(t, 0.006, 4.5)
        case "hat":
            t = _time(0.07)
            return bright[:len(t)] * _shape(t, 0.002, 70) * 0.7
        case "shaker":
            t = _time(0.12)
            return bright[:len(t)] * np.sin(np.pi * t / t[-1]) ** 2 * 0.32
        case "snap":
            t = _time(0.14)
            return (np.sin(2 * np.pi * 1700 * t) * 0.5 + noise[:len(t)] * 0.4) * _shape(t, 0.001, 45) * 1.3
        case "clap":
            t = _time(0.2)
            return noise[:len(t)] * _shape(t, 0.002, 24) * 0.8
    raise ValueError(kind)


DRUMS = {  # for each kind, what plays on which half beats of a bar, and how loud
    "soft": (("kick", (0, 4), 0.7), ("shaker", (1, 2, 3, 5, 6, 7), 0.8)),
    "beat": (("kick", (0, 2, 4, 6), 0.8), ("clap", (2, 6), 0.5), ("hat", (1, 3, 5, 7), 0.9)),
    "ticks": (("kick", (0, 5), 0.6), ("hat", (0, 1, 2, 3, 4, 5, 6, 7), 0.5)),
    "snaps": (("kick", (0, 4), 0.5), ("snap", (2, 6), 0.8), ("shaker", (1, 3, 5, 7), 0.6)),
    "deep": (("deep", (0, 5), 0.9),),
}


def _phrase(rng: np.random.Generator, notes: float) -> list[tuple[int, int]]:
    """Which half beats of a bar have a note, and which note of the chord each one is."""
    # Strong beats come first, so few notes still sound like a rhythm.
    weight = np.array([1, 0.35, 0.7, 0.5, 0.85, 0.35, 0.7, 0.45]) + rng.uniform(0, 0.45, 8)
    steps = sorted(np.argsort(-weight)[:max(1, round(notes * 8))])
    place, phrase = int(rng.integers(1, 4)), []
    for step in steps:
        phrase.append((int(step), place))
        place = int(np.clip(place + rng.choice((-2, -1, 1, 1, 2)), 0, 5))
    return phrase


def _sections(bars: int, bar: float, changes: list[float]) -> list[int]:
    """How full each bar is, from 0 to 2. It changes with the scenes, or after a while without one."""
    starts = {0}
    for at in changes:
        nearest = round(at / bar)
        if nearest - max(starts) >= 2 and nearest < bars - 1:
            starts.add(nearest)
    for n in range(bars):
        if n - max(s for s in starts if s <= n) >= PHRASE:
            starts.add(n)
    levels, section = [], -1
    for n in range(bars):
        section += n in starts
        levels.append(0 if n < 2 and bars > 4 else 1 if section % 4 in (0, 3) else 2)
    return levels


def _echo(audio: np.ndarray, amount: float) -> np.ndarray:
    """Put the music in a room."""
    t = _time(1.8)
    room = np.random.default_rng(5).standard_normal((len(t), 2)) * np.exp(-3.5 * t)[:, None]
    room = np.cumsum(room - room.mean(0), axis=0) * 0.05 + room * 0.3  # duller than plain noise
    room /= np.sqrt((room**2).sum(0))
    size = 2 ** int(np.ceil(np.log2(len(audio) + len(room))))
    wet = np.fft.irfft(np.fft.rfft(audio, size, axis=0) * np.fft.rfft(room, size, axis=0), size, axis=0)[:len(audio)]
    return audio * (1 - amount / 2) + wet * amount


def arrange(mood: Mood, seconds: float, tempo: float | None, energy: str, variation: int, changes: list[float]) -> np.ndarray:
    """Compose a stereo track that builds up, follows the scenes and ends when the video does."""
    rng = np.random.default_rng(variation)
    ring = min(RING, seconds / 3)
    # A whole number of bars, by playing a little faster or slower than asked
    bars = max(1, round((seconds - ring) / (240 / (tempo or mood.tempo))))
    bar = (seconds - ring) / bars
    beat = bar / 8  # half a beat
    out = np.zeros((int(seconds * RATE) + 6 * RATE, 2))

    def add(at: float, sound: np.ndarray, level: float, pan: float = 0.5) -> None:
        start = max(0, int(at * RATE))
        if sound.ndim == 1:
            sound = sound[:, None] * (np.array([1 - pan, pan]) * 1.4)
        out[start:start + len(sound)] += sound[:len(out) - start] * level

    power = ENERGIES.index(energy)
    notes = min(1.0, mood.notes * (0.65, 1, 1.35)[power])
    first, second = _phrase(rng, notes), _phrase(rng, notes)
    levels = _sections(bars, bar, changes)
    for n in range(bars):
        root, chord = mood.chords[n % len(mood.chords)]
        full, at = levels[n], n * bar
        for note in chord:
            add(at, _pad(note, bar), 0.13 * mood.pad)
        if mood.bass == "long" or full == 0:
            add(at, _note("bass", root, bar), 0.2 if full else 0.13)
        elif mood.bass == "pulse":
            for step in range(0, 8, 2 if full == 1 or not power else 1):
                add(at + step * beat, _note("bass", root, beat * 0.95), 0.22 if step % 4 == 0 else 0.15)
        else:
            for step, up in ((0, 0), (3, 12), (4, 7), (6, 0)):
                add(at + step * beat, _note("bass", root + up, beat * 0.8), 0.22)
        # The same phrase three times, then another
        tones = [*chord, *(c + 12 for c in chord)]
        for step, place in (second if n % 4 == 3 else first):
            if full == 0 and step % 4:
                continue
            late = rng.uniform(0, 0.012)  # nobody plays exactly on time
            level = rng.uniform(0.24, 0.32) * (1.1 if step % 4 == 0 else 0.85)
            add(at + step * beat + late, _note(mood.lead, tones[place] + 12 * (mood.lead != "strings"), beat * 2), level, 0.3 + 0.4 * (place % 2))
        # Calm moods get drums only when asked for more energy, and no mood does at low energy.
        drums = mood.drums or ("soft" if power == 2 else None)
        if drums and power and (full == 2 or (power == 2 and full)):
            for kind, steps, level in DRUMS[drums]:
                for step in steps:
                    add(at + step * beat, _drum(kind), level * 0.5 * (1 if step % 2 == 0 else 0.75), 0.5)
    # Home again, and let it ring
    root, chord = mood.chords[0]
    end = bars * bar
    add(end, _note("bass", root, max(0.5, ring)), 0.2)
    for i, note in enumerate(chord):
        add(end, _pad(note, max(0.3, ring - 1.2)), 0.13 * max(0.5, mood.pad))
        add(end + i * 0.05, _note(mood.lead, note + 12 * (mood.lead != "strings"), 1.5), 0.22, 0.3 + 0.13 * i)
    out = _echo(out, mood.room)[:round(seconds * RATE)]
    fade = max(1, int(ring / 2 * RATE))
    out[-fade:] *= np.linspace(1, 0, fade)[-len(out):, None] ** 2
    return out


def compose(track: str, samples: int, tempo: float | None = None, energy: str | None = None,
            variation: int = 1, changes: list[float] = ()) -> np.ndarray:
    """Return a stereo track of the given length, with an average level of 1."""
    if track == "calm" and tempo is None and energy is None and variation == 1:  # the first track there was
        loop = calm_loop()
        return np.tile(loop, (samples // len(loop) + 1, 1))[:samples]
    made = arrange(MOODS[track], samples / RATE, tempo, energy or "medium", variation, list(changes))
    made = np.pad(made, ((0, max(0, samples - len(made))), (0, 0)))[:samples]
    return (made * audible(calm_loop()) / audible(made)).astype(np.float32)


def from_file(path: Path, samples: int, start: float = 0) -> np.ndarray:
    """A music file as loud as the composed tracks, repeated if it's shorter than the video."""
    if path.suffix.lower() not in media.SOUNDS:
        raise YolinError(f"'{path.name}' isn't a supported music file ({', '.join(sorted(media.SOUNDS))})")
    length = media.about_sound(path)["duration"]
    if start and start >= length - 1:
        raise YolinError(f"The music can't start at {start:g} seconds, because {path.name} is {length:.0f} seconds long")
    wanted = samples / RATE + 60  # with some to spare, in case it starts with silence
    done = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(start), "-i", str(path), "-vn", "-ac", "2", "-ar", str(RATE),
                           "-t", str(wanted), "-f", "f32le", "-"], capture_output=True)
    if done.returncode:
        raise YolinError(f"{path.name} can't be read:\n{done.stderr.decode().strip()[-500:]}")
    audio = np.frombuffer(done.stdout, np.float32).reshape(-1, 2)
    loud = np.flatnonzero(np.abs(audio).max(axis=1) > 0.003) if len(audio) else []
    if not len(loud):
        raise YolinError(f"{path.name} is silent" + (f" after {start:g} seconds" if start else ""))
    audio = audio[loud[0]:loud[-1] + 1]  # without the silence around it, which would leave gaps
    if len(audio) < 2 * RATE:
        raise YolinError(f"{path.name} is too short for music. It needs at least 2 seconds")
    made = repeat(audio, samples)
    return (made * audible(calm_loop()) / audible(made)).astype(np.float32)


def repeat(audio: np.ndarray, samples: int) -> np.ndarray:
    """Play a piece again and again, each time fading in over the end of the last."""
    if len(audio) >= samples:
        return audio[:samples]
    blend = min(2 * RATE, len(audio) // 4)
    out = np.zeros((samples, 2), np.float32)
    rise = np.sin(np.linspace(0, np.pi / 2, blend))[:, None]
    for at in range(0, samples, len(audio) - blend):
        part = audio.copy()
        if at:
            part[:blend] *= rise
        part[-blend:] *= rise[::-1]
        out[at:at + len(part)] += part[:samples - at]
    return out


def audible(audio: np.ndarray) -> float:
    """The average level of what laptops and phones can play, which leaves out the deepest notes."""
    heard = np.abs(np.fft.rfft(audio, axis=0)) ** 2 * (np.fft.rfftfreq(len(audio), 1 / RATE) > 180)[:, None]
    return float(np.sqrt(2 * heard.sum() / audio.size / len(audio)))
