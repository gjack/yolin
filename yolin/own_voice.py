"""Voices copied from a recording, such as the user's own. Everything happens on this computer.

The recordings stay in the user's settings, and never go in the plugin or in a video's files. The model that
copies them is an optional download with an environment of its own (yolin/copier.py runs in it).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from yolin import ROOT, YolinError, media

FOLDER = Path.home() / ".config" / "yolin" / "voices"
HOME = Path.home() / ".cache" / "yolin" / "own-voice"  # outside the plugin, so updating it doesn't remove them
PYTHON = HOME / "venv" / "bin" / "python"
# The model that speaks, and a small one that listens for mistakes. Both have an open license, Apache 2.0.
MODELS = {
    "speaker": ("mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16", "a6eb4f68e4b056f1215157bb696209bc82a6db48"),
    "listener": ("mlx-community/whisper-small.en-asr-fp16", "0184174e26a8143e8bc4289394006bd37aeed7c4"),
}
SHORTEST, LONGEST = 6, 40  # seconds of recording
READING = 4  # goes up when sentences are read in a better way, so they're all read again
LONGEST_READ = 350  # letters in one go, about 25 seconds
progress = None  # how many sentences are read, and of how many, for the preview to show
SETUP = "Copied voices need an extra download of about 6 GB. Get it with: yolin voices --setup"


class Interrupted(YolinError):
    """Something changed, so the rest doesn't need to be read."""


SETUP_LISTENER = "Matching a recording to the script needs an extra download of about 1 GB. Get it with: yolin narration --setup"


def is_own(voice: str) -> bool:
    return "_" not in voice  # Kokoro's all have one, such as af_heart


def files() -> list[Path]:
    """What a preview has to watch."""
    return sorted(FOLDER.glob("*/voice.json"))


def is_possible() -> bool:
    return sys.platform == "darwin" and os.uname().machine == "arm64"


def names() -> list[str]:
    return sorted(f.parent.name for f in FOLDER.glob("*/voice.json"))


def known(name: str) -> str:
    if name not in names():
        raise YolinError(f"There's no voice called '{name}' ({'yours: ' + ', '.join(names()) if names() else 'you have none of your own'}). "
                         "Yolin's own are named like af_heart")
    return name


def installed() -> dict:
    try:
        return {role: tuple(model) for role, model in json.loads((HOME / "ready").read_text()).items()}
    except (FileNotFoundError, ValueError, AttributeError):
        return {}


def is_ready(*roles: str) -> bool:
    """Whether everything is downloaded, or only what's named."""
    have = installed()
    return all(have.get(role) == MODELS[role] for role in roles or MODELS)


def setup(report=lambda what: print(f"{what}...", flush=True), roles=tuple(MODELS)) -> None:
    """Install what copies voices, and download its models, or only some of them. The recordings aren't part of this."""
    if not is_possible():
        raise YolinError("This needs a Mac with Apple Silicon")
    HOME.mkdir(parents=True, exist_ok=True)
    fetch = "import sys; from huggingface_hub import snapshot_download as get; get(sys.argv[1], revision=sys.argv[2], local_dir=sys.argv[3])"
    steps = [("Making a place for it", [sys.executable, "-m", "venv", str(HOME / "venv")]),
             ("Installing", [str(PYTHON), "-m", "pip", "install", "-q", "-U", "pip"]),
             ("Installing", [str(PYTHON), "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements-voice.txt")]),
             *((f"Downloading the {role}", [str(PYTHON), "-c", fetch, *MODELS[role], str(HOME / role)]) for role in roles)]
    said = None
    for what, command in steps:
        if what != said:
            report(what)
        said = what
        done = subprocess.run(command, capture_output=True, text=True, env={**os.environ, "HF_HUB_DISABLE_TELEMETRY": "1"})
        if done.returncode:
            raise YolinError(f"{what} didn't work:\n{done.stderr.strip()[-800:]}")
    have = {**installed(), **{role: MODELS[role] for role in roles}}
    (HOME / "ready").write_text(json.dumps({role: have[role] for role in MODELS if role in have}))


def ask(request: dict, report=lambda result: None) -> list[dict]:
    """Have the copier do something, with no way to reach the internet for its models."""
    if not is_ready(*(() if "jobs" in request else ("listener",))):
        raise YolinError(SETUP)
    request = {**request, "listener": str(HOME / "listener"), "model": str(HOME / "speaker")}
    with tempfile.TemporaryFile("w+") as log:
        worker = subprocess.Popen([str(PYTHON), "-I", str(ROOT / "yolin" / "copier.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=log, text=True, env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
        try:
            worker.stdin.write(json.dumps(request))
            worker.stdin.close()
            results = []
            for line in worker.stdout:
                results.append(json.loads(line))
                report(results[-1])
            failed = worker.wait()
        finally:
            worker.kill()
            worker.wait()
            worker.stdout.close()
        log.seek(0)
        said = log.read()
    if failed:
        raise YolinError(f"The voice couldn't be copied:\n{said.strip()[-800:]}")
    return results


def listen(path: Path) -> tuple[float, list[str]]:
    """How long a recording's speech is, and what could make a copy of it worse."""
    audio, rate = sf.read(path, dtype="float32")
    step = rate // 20
    level = 20 * np.log10(np.sqrt((audio[: len(audio) // step * step].reshape(-1, step) ** 2).mean(1)) + 1e-9)
    noise, speech = np.percentile(level, 5), np.percentile(level, 80)
    seconds, notes = len(audio) / rate, []
    if seconds < 12:
        notes.append(f"It's {seconds:.0f} seconds long. 15 to 30 usually gives a better copy")
    if speech < -45:
        notes.append("It's very quiet. Record closer to the microphone")
    if speech - noise < 20:
        notes.append("There's a lot of noise behind the voice. Try a quieter room")
    if (np.abs(audio) > 0.999).sum() > 20:
        notes.append("It's distorted, because it was too loud. Turn the microphone down")
    return seconds, notes


def prepare(source: Path, kept: Path) -> tuple[float, list[str]]:
    """Make a clean copy of a recording. Returns how long it is, and what could be better about it."""
    media.about_sound(source)
    quiet = "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.2"
    media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-vn", "-ac", "1",
               "-af", f"highpass=f=60,{quiet},areverse,{quiet},areverse,aresample=24000", str(kept)])
    seconds, notes = listen(kept)
    if not SHORTEST <= seconds <= LONGEST:
        raise YolinError(f"The recording has {seconds:.0f} seconds of speech. It needs {SHORTEST} to {LONGEST}")
    louder(kept)
    return seconds, notes


def transcribe(path: Path) -> str:
    return " ".join(ask({"transcribe": str(path)})[0]["text"].split())


def add(name: str, recording: str, words: str | None, permission: bool) -> list[str]:
    """Keep a recording to copy. Returns what could be better about it."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise YolinError("A voice's name can only have lowercase letters, numbers and dashes")
    if name in names():
        raise YolinError(f"There's already a voice called '{name}'. Remove it first, or choose another name")
    if not permission:
        raise YolinError("Only copy your own voice, or the voice of someone who said yes to it. If that's so, add --permission")
    source = Path(recording).expanduser()
    if not source.is_file():
        raise YolinError(f"Can't find '{recording}'")
    folder = FOLDER / name
    folder.mkdir(parents=True, exist_ok=True)
    kept = folder / "recording.wav"
    try:
        _, notes = prepare(source, kept)
        words = words or transcribe(kept)
        (folder / "voice.json").write_text(json.dumps({"words": " ".join(words.split()), "permission": True}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except BaseException:
        if not (folder / "voice.json").exists():
            shutil.rmtree(folder)
        raise
    return notes


def louder(path: Path) -> None:
    audio, rate = sf.read(path, dtype="float32")
    sf.write(path, audio * (0.85 / max(np.abs(audio).max(), 1e-6)), rate)


def remove(name: str) -> None:
    for file in ("recording.wav", "voice.json"):
        (FOLDER / known(name) / file).unlink(missing_ok=True)
        if file == "voice.json" and not any((FOLDER / name).iterdir()):
            (FOLDER / name).rmdir()


def load(name: str) -> dict:
    folder = FOLDER / known(name)
    try:
        words = json.loads((folder / "voice.json").read_text(encoding="utf-8"))["words"]
    except (ValueError, KeyError, TypeError):
        raise YolinError(f"{folder / 'voice.json'} needs fixing: it should have the words of the recording") from None
    if not (folder / "recording.wav").is_file():
        raise YolinError(f"The recording for '{name}' is missing from {folder}")
    return {"recording": str(folder / "recording.wav"), "words": words}


def fingerprint(name: str) -> str:
    """Changes when the recording, its words, the model or the way of reading do, so everything is read again."""
    voice = load(name)
    return hashlib.sha256(Path(voice["recording"]).read_bytes() + json.dumps([voice["words"], MODELS["speaker"], READING]).encode()).hexdigest()


def together(texts: list[str]) -> list[list[str]]:
    """Which sentences of a scene are read in one go, so they flow. Very long ones would lose their way."""
    groups = [[]]
    for text in texts:
        if groups[-1] and len(" ".join([*groups[-1], text])) > LONGEST_READ:
            groups.append([])
        groups[-1].append(text)
    return groups


def speak(name: str, groups: list[list[tuple[str, Path]]], speed: float = 1, stale=lambda: False) -> None:
    """Read groups of sentences into WAV files, one for each sentence, until they aren't needed any more."""
    from yolin.voice import part_of

    jobs = [{"texts": [text for text, _ in group], "paths": [f"{part_of(path)}-{n}" for n, (_, path) in enumerate(group)]} for group in groups]
    parts = {part: pair for job, group in zip(jobs, groups) for part, pair in zip(job["paths"], group)}
    last = {job["paths"][-1] for job in jobs}
    done = 0
    global progress
    progress = 0, len(parts)

    def finish(result: dict) -> None:
        nonlocal done
        global progress
        done += 1
        progress = done, len(parts)
        text, path = parts[result["path"]]
        part = Path(result["path"])
        if speed != 1:
            changed = part.with_suffix(".speed.wav")
            media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(part), "-af", f"atempo={speed}", "-c:a", "pcm_f32le", str(changed)])
            os.replace(changed, part)
        os.replace(part, path)
        print(f"Voiced {done} of {len(parts)}", flush=True)
        if result["heard"] is not None:
            print(f"  This may be read wrongly: '{text}'\n  It sounds like: '{result['heard']}'", flush=True)
        if done < len(parts) and result["path"] in last and stale():
            raise Interrupted("Something changed while the voice was reading")

    try:
        ask({**load(name), "jobs": jobs}, finish)
    finally:
        progress = None
        for part in parts:
            Path(part).unlink(missing_ok=True)


def sample(name: str, text: str) -> Path:
    path = HOME / "samples" / f"{known(name)}.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    speak(name, [[(text, path)]])
    return path


def describe() -> list[str]:
    lines = [f"{name} (yours): copied from {FOLDER / name / 'recording.wav'}" for name in names()]
    lines += ["Yolin's own voices are named like af_heart, the usual one, and am_michael"]
    return lines + ([] if is_ready() else [SETUP])
