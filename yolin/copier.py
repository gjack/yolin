"""Reads sentences in a copied voice. It runs by itself, in the environment that requirements-voice.txt sets up,
so it can't import the rest of Yolin. It takes a request as JSON and prints a line of JSON for each result."""

import json
import re
import sys
from difflib import SequenceMatcher

import numpy as np

TAKES = 3  # how many times to try a sentence that comes out wrong
GOOD = 0.95  # how much of a sentence has to be heard as written
PACE = 6, 22  # characters a second that sound natural
SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
LEVEL, PEAK = 0.09, 0.4  # how loud the speech is on average, and at most


def spell(n: int) -> str:
    if n < 20:
        return SMALL[n]
    if n < 100:
        return TENS[n // 10 - 2] + (f" {SMALL[n % 10]}" if n % 10 else "")
    size, name = next((s, w) for s, w in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")) if n >= s)
    return f"{spell(n // size)} {name}" + (f" {spell(n % size)}" if n % size else "")


def words(text: str) -> list[str]:
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower().replace("-", " ").replace("%", " percent"))
    text = re.sub(r"\d{1,12}", lambda n: f" {spell(int(n[0]))} ", text)
    return [word for word in re.sub(r"[^a-z0-9 ]", "", text).split() if word != "and"]


def alike(written: str, heard: str) -> float:
    """How well two sentences match, from 0 to 1. Spaces don't count, since "web site" and "website" sound the same."""
    return SequenceMatcher(None, "".join(words(written)), "".join(words(heard)), autojunk=False).ratio()


def trim(audio: np.ndarray, rate: int) -> np.ndarray:
    """Cut the silence around the words, and make every sentence equally loud."""
    step = rate // 50
    level = np.sqrt((audio[: len(audio) // step * step].reshape(-1, step) ** 2).mean(1))
    loud = np.flatnonzero(level > max(level.max(initial=0) * 0.02, 1e-4))
    if not len(loud):
        return audio
    start, end = max(0, loud[0] - 2) * step, min(len(audio), (loud[-1] + 7) * step)
    audio, fade = audio[start:end].copy(), min(step, (end - start) // 2)
    audio[:fade] *= np.linspace(0, 1, fade)
    audio[-fade:] *= np.linspace(1, 0, fade)
    audio *= LEVEL / np.sqrt((level[loud] ** 2).mean())
    knee, size = PEAK * 0.7, np.abs(audio)  # round off the highest peaks, so they don't distort
    return np.where(size > knee, np.sign(audio) * (knee + (PEAK - knee) * np.tanh((size - knee) / (PEAK - knee))), audio).astype(np.float32)


def natural(text: str, seconds: float) -> bool:
    """Whether a sentence is neither rushed nor dragged out. A short one can take its time."""
    return len(text) / PACE[1] <= seconds <= len(text) / PACE[0] + 1.5


def main() -> None:
    import mlx.core as mx
    import soundfile as sf
    from mlx_audio.stt import load as load_listener
    from mlx_audio.tts import load as load_voice

    answers, sys.stdout = sys.stdout, sys.stderr  # the libraries print things too
    request = json.load(sys.stdin)
    listener = load_listener(request["listener"])

    def answer(**result):
        print(json.dumps(result), file=answers, flush=True)

    if "transcribe" in request:
        return answer(text=listener.generate(request["transcribe"]).text.strip())
    model = load_voice(request["model"])
    for job in request["jobs"]:
        best = None
        for take in range(TAKES):
            mx.random.seed(take + 1)
            made = list(model.generate(text=job["text"], ref_audio=request["recording"], ref_text=request["words"], lang_code="english"))
            audio = trim(np.concatenate([np.array(r.audio, dtype=np.float32).reshape(-1) for r in made]), made[0].sample_rate)
            sf.write(job["path"], audio, made[0].sample_rate, format="WAV", subtype="FLOAT")
            heard = listener.generate(job["path"]).text.strip()
            score = alike(job["text"], heard) - (0 if natural(job["text"], len(audio) / made[0].sample_rate) else 0.2)
            if best is None or score > best[0]:
                best = score, audio, heard
            if score >= GOOD:
                break
        score, audio, heard = best
        sf.write(job["path"], audio, made[0].sample_rate, format="WAV", subtype="FLOAT")
        answer(path=job["path"], heard=None if alike(job["text"], heard) >= GOOD else heard)


if __name__ == "__main__":
    main()
