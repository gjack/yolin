"""Reads sentences in a copied voice. It runs by itself, in the environment that requirements-voice.txt sets up,
so it can't import the rest of Yolin. It takes a request as JSON and prints a line of JSON for each result."""

import json
import re
import sys
from difflib import SequenceMatcher
from itertools import combinations

import numpy as np

TAKES, ROUNDS = 4, 2  # how many times to read a scene at once, and how often to do that when none is right
PASSABLE = 0.88  # how well the worst sentence has to go, counting mistakes, rushing and odd pauses
GOOD = 0.95  # how much of a sentence has to be heard as written
PACE = 6, 22  # characters a second that sound natural
SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
TOGETHER = 0.7  # the same, below which sentences are read one by one instead
EXTRA = "Thank you."  # read after the last sentence and thrown away, since the voice tends to cut off whatever comes last
TEMPERATURE = 0.6  # how freely it reads. Higher ones pause in odd places more often
UNLIKE = 12  # likeness is measured in very small steps. With this, the same voice is about 0.98, and others 0.2 or less
RUSHED = 18.5  # letters a second, above which a slower try is better
SHORTEST_PAUSE, LONGEST_PAUSE = 0.2, 0.7  # seconds between sentences
ODD_PAUSE = 0.17  # the longest that sounds right in the middle of a phrase. The rests between sounds are shorter
SHORTEST_DIP = 0.08  # the same after a comma, when there's no real pause
BREATH = 0.65  # the shortest rest after a full sentence, so it doesn't sound rushed
LEAD, GAP = 0.04, 0.3  # what's kept before a sentence, and the pause that Yolin adds (SENTENCE_GAP in timeline.py)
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


def loudness(audio: np.ndarray, rate: int) -> tuple[np.ndarray, int]:
    """How loud each 50th of a second is, and how many samples that is."""
    step = rate // 50
    return np.sqrt((audio[: len(audio) // step * step].reshape(-1, step) ** 2).mean(1)), step


def level(audio: np.ndarray, rate: int) -> np.ndarray:
    """Give the speech its usual loudness, and round off the highest peaks, so they don't distort."""
    loud, _ = loudness(audio, rate)
    heard = loud[loud > max(loud.max(initial=0) * 0.02, 1e-4)]
    if not len(heard):
        return audio
    audio = audio * (LEVEL / np.sqrt((heard ** 2).mean()))
    knee, size = PEAK * 0.7, np.abs(audio)
    return np.where(size > knee, np.sign(audio) * (knee + (PEAK - knee) * np.tanh((size - knee) / (PEAK - knee))), audio).astype(np.float32)


def split(audio: np.ndarray, rate: int, texts: list[str], shortest: float = SHORTEST_PAUSE) -> list[tuple[int, int]] | None:
    """Where each sentence's speech starts and ends, or None when there's no telling.

    A sentence ends at a pause, near the point where its share of the letters is over.
    """
    loud, step = loudness(audio, rate)
    voiced = np.flatnonzero(loud > max(loud.max(initial=0) * 0.02, 1e-4))
    if not len(voiced):
        return None
    first, last = voiced[0], voiced[-1] + 1
    pauses = [(voiced[i] + 1, voiced[i + 1]) for i in np.flatnonzero(np.diff(voiced) > shortest * 50)]
    pauses = sorted(sorted(pauses, key=lambda p: p[0] - p[1])[: len(texts) + 6])
    letters = np.cumsum([len(text) for text in texts])
    shares = letters[:-1] / letters[-1]

    def fit(chosen) -> float:
        return sum(min((end - start) / 50, 0.8) - 5 * abs(((start + end) / 2 - first) / (last - first) - share)
                   for (start, end), share in zip(chosen, shares))

    ends = max(combinations(pauses, len(texts) - 1), key=fit, default=None)
    if ends is None:
        return None
    return [(int(start) * step, int(end) * step) for start, end in
            zip([first, *(end for _, end in ends)], [*(start for start, _ in ends), last])]


def cut(audio: np.ndarray, rate: int, spans: list[tuple[int, int]], texts: list[str], limit: int,
        breath: float = BREATH) -> list[np.ndarray]:
    """One clip for each sentence. The pause after it is in its clip, except for the part that Yolin adds,
    so together they sound as they were read. The limit is where the last one has to end. The last sounds of a sentence fade by themselves."""
    pieces = []
    for i, (start, end) in enumerate(spans):
        start = max(0, start - round(LEAD * rate))
        rest = 0
        if i + 1 < len(spans):
            rest = (breath if texts[i].rstrip("\"'”’) ")[-1:] in (".", "!", "?") else min(breath, SHORTEST_PAUSE + LEAD + GAP)) - LEAD - GAP
            after = spans[i + 1][0] - round((LEAD + GAP) * rate)
            until = min(max(after, end + round(0.12 * rate)), spans[i + 1][0], end + round(LONGEST_PAUSE * rate))
        else:
            until = min(limit, end + round(0.3 * rate))
        piece = audio[start:until].copy()
        fade_in, fade_out = min(rate // 100, len(piece)), min(rate // 10, max(1, until - end))
        piece[:fade_in] *= np.linspace(0, 1, fade_in)
        piece[-fade_out:] *= np.linspace(1, 0, fade_out)
        pieces.append(np.pad(piece, (0, max(0, end + round(rest * rate) - until))))
    return pieces


def odd_pauses(audio: np.ndarray, rate: int, text: str, said: list[tuple[str, float]]) -> list[float]:
    """The pauses inside a sentence that no punctuation explains. What was said comes with when each word ends."""
    if not said:
        return []
    step = rate // 100
    loud = np.sqrt((audio[: len(audio) // step * step].reshape(-1, step) ** 2).mean(1))
    voiced = np.flatnonzero(loud > loud.max(initial=0) * 0.05)
    marked = {word for part in re.findall(r"(\S+?)[\"'”’)]*(?:[,;:.!?…—–)]|\s[-—–(])", text) for word in words(part)[-1:]}
    found = []
    for i in np.flatnonzero(np.diff(voiced) > ODD_PAUSE * 100):
        before = min(said, key=lambda word: abs(word[1] * 100 - voiced[i]))[0]
        if words(before)[-1:] and words(before)[-1] not in marked:
            found.append(float(np.diff(voiced)[i]) / 100)
    return found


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

    if "times" in request:
        found = listener.generate(request["times"], word_timestamps=True)
        return answer(times=[[w["word"], float(w["start"]), float(w["end"])] for s in found.segments for w in s.get("words", [])])
    if "transcribe" in request:
        return answer(text=listener.generate(request["transcribe"]).text.strip())
    model = load_voice(request["model"])

    misheard = set()

    def judge(text: str, path: str, seconds: float) -> tuple[float, str]:
        """How well a sentence was read, up to 1, and what's heard in it."""
        heard = listener.generate(path, word_timestamps=True)
        said = [(word["word"], word["end"]) for segment in heard.segments for word in segment.get("words", [])]
        audio, rate = sf.read(path, dtype="float32")
        match = alike(text, heard.text)
        if match < GOOD and (text, *words(heard.text)) in misheard:
            match = GOOD + 0.04  # it's heard like this every time, so trying again won't help
        misheard.add((text, *words(heard.text)))
        score = match - (0 if natural(text, seconds) else 0.2)
        score -= max(0, len(text) / seconds - RUSHED) * 0.04
        return score - sum(0.05 + pause - ODD_PAUSE for pause in odd_pauses(audio, rate, text, said)), heard.text.strip()

    def who(audio: np.ndarray, rate: int) -> np.ndarray:
        """What a voice is like, as a direction to compare with others."""
        found = np.array(model.extract_speaker_embedding(mx.array(audio.astype(np.float32)), rate)).astype(float).reshape(-1)
        return found / np.linalg.norm(found)

    def tries(texts: list[str]) -> list[tuple]:
        """Read sentences several times at once. Returns the ones that can be split, most like the speaker first."""
        count, found = TAKES, []
        made = [[] for _ in range(count)]
        for part in model.batch_generate(texts=[" ".join([*texts, EXTRA])] * count, ref_audio=request["recording"],
                                         ref_text=request["words"], lang_code="english", temperature=TEMPERATURE):
            made[part.sequence_idx].append(np.array(part.audio, dtype=np.float32).reshape(-1))
        rate = model.sample_rate
        for audio in (np.concatenate(parts) for parts in made if parts):
            spans = split(audio, rate, [*texts, EXTRA])
            if spans is None and any(text.rstrip()[-1:] not in (".", "!", "?") for text in texts):
                spans = split(audio, rate, [*texts, EXTRA], SHORTEST_DIP)
            if spans is None:
                continue
            *spans, (limit, _) = spans
            likeness = 1 - UNLIKE * (1 - float(who(audio[spans[0][0]:spans[-1][1]], rate) @ speaker))
            found.append((likeness, spans, cut(level(audio, rate), rate, spans, texts, limit)))
        return sorted(found, key=lambda one: -one[0])

    def read(texts: list[str], paths: list[str]) -> list[tuple[float, str]] | None:
        """Read sentences together, as they'd be said, and keep the try that's best as a whole, since parts of
        different ones don't join well. Returns how well each sentence went."""
        best, rate = None, model.sample_rate
        for n in range(ROUNDS):
            mx.random.seed(n + 1)
            for likeness, spans, pieces in tries(texts):
                if best and best[0] >= 1 + likeness:
                    break  # the rest can't be better
                results = []
                for text, path, piece, (start, end) in zip(texts, paths, pieces, spans):
                    sf.write(path, piece, rate, format="WAV", subtype="FLOAT")
                    results.append(judge(text, path, (end - start) / rate))
                total = min(score for score, _ in results) + likeness
                if best is None or total > best[0]:
                    best = total, results, pieces
            if best and min(score for score, _ in best[1]) >= PASSABLE:
                break
        if best is None:
            return None
        for path, piece in zip(paths, best[2]):
            sf.write(path, piece, rate, format="WAV", subtype="FLOAT")
        return best[1]

    speaker = who(*sf.read(request["recording"], dtype="float32"))
    for job in request["jobs"]:
        texts, paths = job["texts"], job["paths"]
        results = read(texts, paths)
        if results is None or min(score for score, _ in results) < TOGETHER:  # they ran into each other
            results = [(read([text], [path]) or [(0, "")])[0] for text, path in zip(texts, paths)]
        for text, path, (_, heard) in zip(texts, paths, results):
            answer(path=path, heard=None if alike(text, heard) >= GOOD else heard)


if __name__ == "__main__":
    main()
