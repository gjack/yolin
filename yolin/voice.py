"""Voiceover: one cached clip per sentence, spoken by Kokoro."""

import hashlib
import json
import os
import threading
import urllib.request
from functools import cache
from pathlib import Path

import numpy as np
import soundfile as sf

from yolin import YolinError, own_voice

RATE = 24_000

# Voice files live outside the plugin, so updating it doesn't remove them.
MODELS = Path.home() / ".cache" / "yolin" / "kokoro"
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
MODEL_FILES = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}

# The ones that speak English, by the start of their names.
ENGLISH = {
    "af": ("American, female", "heart alloy aoede bella jessica kore nicole nova river sarah sky"),
    "am": ("American, male", "michael adam echo eric fenrir liam onyx puck santa"),
    "bf": ("British, female", "alice emma isabella lily"),
    "bm": ("British, male", "daniel fable george lewis"),
}


def groups() -> list[dict]:
    return [{"name": about, "voices": [f"{start}_{name}" for name in names.split()]} for start, (about, names) in ENGLISH.items()]


def get_model(name: str) -> Path:
    """Return a voice file, downloading and verifying it the first time."""
    path = MODELS / name
    if path.exists():
        return path
    MODELS.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(name + ".part")
    print(f"Downloading {name}...", flush=True)
    try:
        urllib.request.urlretrieve(f"{MODEL_URL}/{name}", partial)
    except OSError as error:
        raise YolinError(f"Couldn't download {name}: {error}") from None
    with partial.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != MODEL_FILES[name]:
        partial.unlink()
        raise YolinError(f"{name} didn't download correctly. Please try again.")
    partial.rename(path)
    return path


@cache
def _kokoro():
    from kokoro_onnx import Kokoro

    return Kokoro(*(str(get_model(name)) for name in MODEL_FILES))


def synthesize(text: str, voice: str, speed: float) -> np.ndarray:
    kokoro = _kokoro()
    if voice not in kokoro.get_voices():
        raise YolinError(f"Unknown voice '{voice}'. Available: {', '.join(kokoro.get_voices())}")
    lang = "en-gb" if voice.startswith("b") else "en-us"
    audio, _ = kokoro.create(text, voice=voice, speed=speed, lang=lang)
    return np.asarray(audio, dtype=np.float32).squeeze()


def part_of(path: Path) -> Path:
    """Where to write a file until it's whole. A preview and a command can be building at the same time."""
    return path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.part")


def place(text: str, voice: str, speed: float, cache_dir: Path, around=()) -> Path:
    """Where a sentence is kept once it's been read. What's around it matters for a copied voice."""
    model = own_voice.fingerprint(voice) if own_voice.is_own(voice) else MODEL_FILES["kokoro-v1.0.onnx"]
    key = json.dumps([text, voice, speed, model, *around])
    return cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()[:20]}.wav"


def surroundings(texts: list[str], voice: str) -> list[tuple]:
    """For each sentence of a scene, the ones it's read with, and its place among them."""
    if not own_voice.is_own(voice):
        return [()] * len(texts)
    return [(group, n) for group in own_voice.together(texts) for n in range(len(group))]


def copy(scenes: list[list[str]], voice: str, speed: float, cache_dir: Path, stale=lambda: False) -> None:
    """Read what isn't cached yet in one of the user's voices, all in one run, since its model is slow to load."""
    groups = {}
    for texts in scenes:
        for group in own_voice.together(texts):
            paths = [place(text, voice, speed, cache_dir, (group, n)) for n, text in enumerate(group)]
            if not all(path.exists() for path in paths):
                groups[tuple(paths)] = list(zip(group, paths))
    if groups:
        cache_dir.mkdir(parents=True, exist_ok=True)
        own_voice.speak(voice, list(groups.values()), speed, stale)


def clip(text: str, voice: str, speed: float, cache_dir: Path, speak=synthesize, around=()) -> np.ndarray:
    """Return the audio for one sentence, speaking it only if it isn't cached."""
    path = place(text, voice, speed, cache_dir, around)
    if not path.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        partial = part_of(path)
        sf.write(partial, speak(text, voice, speed), RATE, format="WAV", subtype="FLOAT")
        partial.rename(path)
    return sf.read(path, dtype="float32")[0]
