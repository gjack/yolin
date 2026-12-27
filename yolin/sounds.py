"""Sound effects, made in code like the music, and placed where things happen on screen."""

from typing import NamedTuple

import numpy as np

from yolin.voice import RATE

# From the most to the least important, for when two would be too close together
KINDS = ("burst", "bad", "good", "shine", "pop", "whoosh", "stroke", "count", "type")
STANDOUT = ("confetti", "shake", "pop", "shine")  # effects that would feel odd without a sound
CLOSEST = 0.18  # seconds between the starts of two sounds
SWEEPS = {"slide": 0.35, "slide-up": 0.35, "wipe": 0.35, "zoom": 0.3, "move": 0.45, "blur": 0.3}  # when they're fastest


class Pack(NamedTuple):
    """How a pack sounds, and how loud it is compared with the voice."""

    level: float
    pitch: float  # 1 is normal, 0.5 an octave lower
    length: float
    bounce: float  # how far pops rise, in octaves
    air: float  # how bright whooshes are, in Hz


PACKS = {
    "subtle": Pack(0.45, 1, 0.8, 0.5, 900),
    "playful": Pack(0.65, 1.5, 0.9, 1.4, 1600),
    "cinematic": Pack(0.7, 0.5, 1.9, -0.8, 420),
}
# How loud each kind is within its pack
LEVELS = {"burst": 1.5, "bad": 0.9, "good": 0.8, "shine": 0.6, "pop": 0.8, "whoosh": 0.8, "stroke": 0.45,
          "count": 0.3, "type": 0.35}


class Event(NamedTuple):
    at: float  # when it's strongest
    kind: str
    length: float = 0  # for sounds that go on, like typing


# --- When ---------------------------------------------------------------------------------


def _cue(scene: dict, name: str) -> float | None:
    return next((s["cueTime"] for s in scene["sentences"] if s["cue"] == name), None)


def _shown(scene: dict, on: str) -> tuple[float | None, str]:
    """When something in a scene usually appears, if it's known here, and its words."""
    props = scene["props"]
    has = lambda text: isinstance(text, str) and on.lower() in text.lower()
    if on == "heading" or has(props.get("heading")):
        return scene["start"] + 0.15, props.get("heading") or ""
    if on == "number":
        return scene["start"] + 0.1, ""
    if on == "picture":
        return _cue(scene, "media") or scene["start"] + (0.4 if scene["component"] == "title" else 0.15), ""
    for name in ("subheading", "note", "next"):
        if on == name or has(props.get(name)):
            return _cue(scene, name), props.get(name) or ""
    for n, item in enumerate(props.get("items") or [], 1):
        if isinstance(item, dict) and any(has(item.get(key)) for key in ("text", "label")):
            return _cue(scene, f"item-{n}"), item.get("text") or item.get("label")
    return None, on


def _effect(scene: dict, fx: dict) -> Event | None:
    name, at, words = fx["effect"], fx["at"], fx["on"] or ""
    if at is None:
        at, words = _shown(scene, words)
    elif name == "typewriter":
        words = _shown(scene, words)[1]
    if at is None:  # only the page knows when, and a late sound is worse than none
        return None
    match name:
        case "typewriter":
            return Event(at, "type", min(2.5, len(words) / 20))
        case "confetti":
            return Event(at + 0.05, "burst")
        case "shake":
            return Event(at + 0.05, "bad")
        case "shine" | "glow":
            return Event(at + 0.2, "shine")
        case "pop" | "ring":
            return Event(at + 0.08, "pop")
        case "slide-in":
            return Event(at + 0.15, "whoosh")
        case "highlight" | "underline" | "reveal":
            return Event(at + 0.25, "stroke")
    return None


def _cued(scene: dict, sentence: dict) -> Event | None:
    """The sound of what a sentence's cue starts."""
    component, props, cue, at = scene["component"], scene["props"], sentence["cue"], sentence["cueTime"]
    if component == "custom" or not cue:
        return None
    if cue.startswith("item-") and component != "code":
        item = (props.get("items") or [{}] * 99)[int(cue[5:]) - 1]
        if component == "checklist":
            return Event(at + 0.15, "good" if item["ok"] else "bad")
        if component == "status":
            return Event(at + 0.35, {"done": "good", "blocked": "bad"}.get(item["status"], "pop"))
        return Event(at + 0.08, "pop")
    if cue in ("note", "next"):
        return Event(at + 0.08, "pop")
    if cue in ("zoom", "zoom-out"):
        return Event(at + 0.65, "whoosh")
    if cue == "count-up":
        return Event(at, "count", 1.6)
    if cue == "type" and props.get("typing"):
        until = (_cue(scene, "item-1") or scene["end"] - 1) - 0.3
        letters = sum(len(part) for line in props["lines"] for _, part in line) + len(props["lines"])
        return Event(at, "type", max(0.5, min(letters / 24, until - at)))
    return None


def find(scenes: list[dict], everything: bool) -> list[Event]:
    """Every sound a video has. Without `everything`, only its standout effects have one."""
    events = []
    for i, scene in enumerate(scenes):
        if not scene["sounds"]:
            continue
        if everything:
            if i and scene["transition"] in SWEEPS:
                events.append(Event(scene["start"] + SWEEPS[scene["transition"]], "whoosh"))
            events += [_cued(scene, sentence) for sentence in scene["sentences"]]
        events += [_effect(scene, fx) for fx in scene["effects"] if everything or fx["effect"] in STANDOUT]
    return thin([event for event in events if event])


def thin(events: list[Event]) -> list[Event]:
    """Leave out the less important of any two that would be heard as one.

    Sounds that go on, like typing, are still heard after a short one."""
    kept = []
    for event in sorted(events, key=lambda e: (KINDS.index(e.kind), e.at)):
        if all(abs(event.at - other.at) >= CLOSEST for other in kept if bool(other.length) == bool(event.length)):
            kept.append(event)
    return sorted(kept)


# --- How they sound -----------------------------------------------------------------------


def _time(seconds: float) -> np.ndarray:
    return np.arange(round(seconds * RATE)) / RATE


def _hiss(seconds: float, band, width: float, seed: int) -> np.ndarray:
    """Noise around a frequency that can change: band(p) in Hz, for p from 0 to 1."""
    size, hop = 1024, 256
    samples = round(seconds * RATE)
    noise = np.random.default_rng(seed).standard_normal(samples + 2 * size)
    window = np.hanning(size + 1)[:-1]
    freqs = np.maximum(np.fft.rfftfreq(size, 1 / RATE), 1)
    out = np.zeros_like(noise)
    for at in range(0, len(noise) - size, hop):
        center = band(min(1, max(0, (at - size / 2) / samples)))
        shape = np.exp(-((np.log2(freqs / center) / width) ** 2))
        out[at : at + size] += np.fft.irfft(np.fft.rfft(noise[at : at + size] * window) * shape) * window
    return out[size : size + samples]


def _bell(pitch: float, seconds: float, bright: float = 0.3) -> np.ndarray:
    t = _time(seconds)
    tone = np.sin(2 * np.pi * pitch * t)
    tone += bright * np.sin(2 * np.pi * pitch * 2 * t) * np.exp(-6 * t / seconds)
    tone += bright * 0.5 * np.sin(2 * np.pi * pitch * 3.01 * t) * np.exp(-12 * t / seconds)
    return tone * np.minimum(1, t / 0.004) * np.exp(-5 * t / seconds)


def _layer(parts: list[tuple[float, np.ndarray]]) -> np.ndarray:
    ends = [round(at * RATE) + len(sound) for at, sound in parts]
    out = np.zeros(max(ends))
    for (at, sound), end in zip(parts, ends):
        out[end - len(sound) : end] += sound
    return out


def _clicks(times: np.ndarray, pitch: float, seed: int) -> np.ndarray:
    """Little taps, each slightly different."""
    rng = np.random.default_rng(seed)
    t = _time(0.03)
    parts = []
    for at in times:
        tone = np.sin(2 * np.pi * pitch * rng.uniform(0.85, 1.15) * t) + 0.5 * rng.standard_normal(len(t))
        parts.append((at, tone * np.minimum(1, t / 0.001) * np.exp(-t / 0.005) * rng.uniform(0.6, 1)))
    return _layer(parts)


def _between(sound: np.ndarray, low: float, high: float) -> np.ndarray:
    """Only the part of a sound between two frequencies, with soft edges."""
    freqs = np.maximum(np.fft.rfftfreq(len(sound), 1 / RATE), 1)
    shape = 1 / np.sqrt((1 + (low / freqs) ** 8) * (1 + (freqs / high) ** 8))
    return np.fft.irfft(np.fft.rfft(sound) * shape, len(sound))


def _fizz(pitch: float) -> np.ndarray:
    """A drink just poured: thousands of tiny crackles over a soft hiss, with no notes in it."""
    rng = np.random.default_rng(1)
    t = _time(2.8)
    bursting = rng.random(len(t)) < (5000 * np.exp(-t / 0.7) + 150) / RATE
    bubbles = _between(bursting * rng.choice([-1, 1], len(t)) * rng.lognormal(0, 0.7, len(t)), 3000 * pitch, 11000)
    foam = _between(rng.standard_normal(len(t)), 4500 * pitch, 11000)
    sound = bubbles / loudest(bubbles) + 0.5 * foam / loudest(foam) * np.exp(-t / 0.5)
    sound *= np.minimum(1, t / 0.06) * np.exp(-t / 1.1)
    return sound / loudest(sound)


def make(kind: str, name: str, length: float = 0) -> tuple[np.ndarray, float]:
    """One sound in stereo, and how far into it it's strongest."""
    pack = PACKS[name]
    k, stretch = pack.pitch, pack.length
    pan = 0.0  # from -1 to 1, or one for each sample
    peak = 0.0
    if kind == "whoosh":
        seconds = 0.75 * stretch
        t = _time(seconds)
        peak = 0.45 * seconds
        sound = _hiss(seconds, lambda p: pack.air * 2 ** (1.6 * np.sin(np.pi * p)), 0.7, 1)
        sound *= np.where(t < peak, np.sin(np.pi / 2 * t / peak), np.cos(np.pi / 2 * (t - peak) / (seconds - peak))) ** 2
        if name == "cinematic":
            sound /= np.abs(sound).max()
            sound += 0.3 * np.sin(2 * np.pi * 110 * t) * np.exp(-(((t - peak) / 0.25) ** 2))
        pan = np.linspace(-0.5, 0.5, len(t))
    elif kind == "pop":
        t = _time(0.16 * stretch if name != "cinematic" else 0.5)
        bend = 1 - np.exp(-t / 0.03)
        pitch = 420 * k * 2 ** (pack.bounce * bend) if name != "cinematic" else 130 + 130 * np.exp(-t / 0.03)
        turns = 2 * np.pi * np.cumsum(np.broadcast_to(pitch, t.shape)) / RATE
        sound = (np.sin(turns) + (0.4 * np.sin(2 * turns) if name == "cinematic" else 0)) * np.minimum(1, t / 0.003) * np.exp(-5 * t / t[-1])
    elif kind == "good":
        first, second = {"subtle": (784, 1047), "playful": (1047, 1568), "cinematic": (392, 523)}[name]
        sound = _layer([(0, 0.7 * _bell(first, 0.45 * stretch)), (0.09 * stretch, _bell(second, 0.8 * stretch))])
    elif kind == "bad":
        first, second = {"subtle": (330, 262), "playful": (440, 311), "cinematic": (131, 98)}[name]
        sound = _layer([(0, _bell(first, 0.25 * stretch, 0.6)), (0.13 * stretch, _bell(second, 0.45 * stretch, 0.6))])
    elif kind == "shine":
        notes = np.array([1047, 1319, 1568, 1976, 2349]) * (0.5 if name == "cinematic" else 1)
        gap = 0.055 * stretch
        sound = _layer([(i * gap, _bell(note, 1.1 * stretch, 0.15) * (0.6 + 0.1 * i)) for i, note in enumerate(notes)])
        pan = np.linspace(-0.4, 0.4, len(sound))
    elif kind == "stroke":
        t = _time(0.45)
        sound = _hiss(0.45, lambda p: 2200 * k**0.5 * (1 + 0.5 * p), 0.5, 2) * np.sin(np.pi * t / t[-1]) ** 1.5
        peak = 0.22
        pan = np.linspace(-0.3, 0.3, len(t))
    elif kind == "count":
        # Quick at first and then slower, like the number itself
        steps = np.linspace(0, 1, 16)
        sound = _clicks(length * (1 - (1 - steps) ** (1 / 2.2)), 1400 * k, 3)
    elif kind == "type":
        gaps = np.random.default_rng(4).uniform(0.07, 0.15, max(1, int(length / 0.11)))
        sound = _clicks(np.cumsum(gaps) - gaps[0], 900 * k, 5)
    elif kind == "burst":
        t = _time(0.5 * stretch)
        puff = _hiss(0.5 * stretch, lambda p: 1500 * k**0.5 * 2 ** (-1.5 * p), 1.2, 6) * np.exp(-9 * t / t[-1])
        thump = np.sin(2 * np.pi * np.cumsum(70 + 160 * np.exp(-t / 0.025)) / RATE) * np.exp(-7 * t / t[-1])
        attack = np.minimum(1, t / 0.002)
        bang = (puff / np.abs(puff).max() + 0.8 * thump) * attack
        sound = _layer([(0, bang / loudest(bang)), (0.03, 0.55 * _fizz(k**0.25))])
    fade = min(len(sound), round(0.01 * RATE))
    sound[-fade:] *= np.linspace(1, 0, fade)
    sound = sound / loudest(sound) * LEVELS[kind] * pack.level
    angle = (np.broadcast_to(pan, sound.shape) + 1) * np.pi / 4
    return np.stack([sound * np.cos(angle), sound * np.sin(angle)], axis=1) * np.sqrt(2), peak


def loudest(sound: np.ndarray) -> float:
    """The average level of its loudest twentieth of a second."""
    window = round(0.05 * RATE)
    power = np.convolve(sound**2, np.ones(window) / window)
    return float(np.sqrt(power.max()))


def track(events: list[Event], pack: str, samples: int) -> np.ndarray:
    """All the sounds of a video in stereo, where 1 is as loud as the voice."""
    out = np.zeros((samples, 2))
    for event in events:
        sound, peak = make(event.kind, pack, event.length)
        at = round((event.at - peak) * RATE)
        sound = sound[max(0, -at) : max(0, samples - at)]
        out[max(0, at) : max(0, at) + len(sound)] += sound
    fade = min(samples, round(0.5 * RATE))  # in case one is still going when the video ends
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return out
