"""Narration that the user records, matched to the sentences of the script. Everything happens on this computer.

A recording is of one scene, or of the whole video. Either way it's kept by scene, in the video's narration folder,
with where each sentence is. A sentence whose words have changed since is read by the video's voice instead.
"""

import json
import re
import tempfile
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import soundfile as sf

from yolin import YolinError, media, own_voice, storyboard
from yolin.copier import alike, cut, level, words

RATE = 24_000
LONGEST = 20 * 60  # seconds
FOUND = 0.6  # how much of a sentence has to be heard to take it as that sentence
EXACT = 0.9  # the same, below which the words are probably different


def folder(project: Path) -> Path:
    return project / "narration"


def index(project: Path) -> dict:
    """What's recorded: for each scene, its file and where the sentences are in it."""
    path = folder(project) / "narration.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        raise YolinError(f"{path} can't be read. Delete the narration folder and record again") from None


def write(project: Path, scenes: dict) -> None:
    path = folder(project) / "narration.json"
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(scenes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    part.replace(path)


def match(sentences: list[str], heard: list[tuple[str, float, float]]) -> list[tuple[int, int, float] | None]:
    """Which of the heard words are each sentence: the first, the one after the last, and how alike they are.

    The sentences are in order, but there can be anything between them. When one was read twice, it's the last time.
    """
    tokens = [(token, n) for n, (word, _, _) in enumerate(heard) for token in words(word)]
    # best[j]: how much is matched using only the first j tokens, and the windows that were used
    best = [(0.0, ())] * (len(tokens) + 1)
    for number, sentence in enumerate(sentences):
        wanted = words(sentence)
        wanted_letters = "".join(wanted)
        shortest, longest = max(1, int(len(wanted) * 0.6)), int(len(wanted) * 1.4) + 2
        after = list(best)  # when this sentence isn't there
        for end in range(1, len(tokens) + 1):
            if after[end - 1][0] > after[end][0]:
                after[end] = after[end - 1]
            for start in range(max(0, end - longest), end - shortest + 1):
                matcher = SequenceMatcher(None, wanted_letters, "".join(token for token, _ in tokens[start:end]), autojunk=False)
                if matcher.real_quick_ratio() < FOUND or matcher.quick_ratio() < FOUND or (ratio := matcher.ratio()) < FOUND:
                    continue
                total = best[start][0] + ratio * len(wanted)
                if total >= after[end][0]:
                    after[end] = total, (*best[start][1], (number, start, end, ratio))
        best = after
    found = [None] * len(sentences)
    for number, start, end, ratio in best[-1][1]:
        found[number] = start, end, ratio
    # When a sentence was read again, take the last time, even if it matches a little less.
    for number, spot in enumerate(found):
        limit = next((later[0] for later in found[number + 1:] if later), len(tokens))
        while spot:
            count = len(words(sentences[number]))
            again = [(ratio, start, end) for start in range(spot[1], limit) for end in range(start + max(1, int(count * 0.8)), min(limit, start + int(count * 1.2) + 1) + 1)
                     if end <= limit and (ratio := alike(sentences[number], " ".join(token for token, _ in tokens[start:end]))) >= max(FOUND, spot[2] - 0.1)]
            if not again:
                break
            ratio, start, end = max(again)
            spot = found[number] = start, end, ratio
    return [spot and (tokens[spot[0]][1], tokens[spot[1] - 1][1] + 1, spot[2]) for spot in found]


def edges(audio: np.ndarray, heard: list[tuple[str, float, float]], first: int, last: int) -> tuple[int, int]:
    """Where the speech of some words really starts and ends, since the times of words are only about right."""
    step = RATE // 100
    loud = np.sqrt((audio[: len(audio) // step * step].reshape(-1, step) ** 2).mean(1))
    loud = np.convolve(loud, np.ones(3) / 3, "same")
    quiet = loud < max(np.percentile(loud, 10) * 2.5, np.percentile(loud, 95) * 0.04)
    # Look for silence next to the first and last words, without going into the neighbors.
    low = round(100 * (heard[first - 1][2] - 0.1 if first else 0))
    high = round(100 * (heard[last][1] + 0.15)) if last < len(heard) else len(loud)
    start, end = round(100 * (heard[first][1] + 0.05)), round(100 * (heard[last - 1][2] - 0.05))
    low, high = max(0, min(low, start)), min(len(loud), max(high, end))
    start, end = min(start, len(loud) - 1), min(max(end, 0), len(loud) - 1)

    def silence(points: range) -> int | None:
        for length in (16, 8):  # a shorter one can also be inside a word, before a "t" or a "d"
            run = 0
            for point in points:
                run = run + 1 if quiet[point] else 0
                if run == length:
                    return point - (length - 1) * points.step
        return None

    before, after = silence(range(start, low - 1, -1)), silence(range(end, high))
    if before is None:  # there's no silence, so cut where it's quietest
        before = 0 if not first else low + int(loud[low:start + 1].argmin())
    if after is None:
        after = len(loud) if last == len(heard) else end + int(loud[end:max(high, end + 1)].argmin())
    after = max(after, before + 1)
    voiced = np.flatnonzero(~quiet[before:after])  # the times can also start or end inside a pause
    if len(voiced):
        before, after = before + int(voiced[0]), before + int(voiced[-1]) + 1
    # A little more, for the soft sounds that words can start or end with
    return max(low, before - 4) * step, min(high, after + 3) * step


def receive(project: Path, source: Path, scene: str | None = None) -> list[dict]:
    """Match a recording to a scene, or to the whole video, and keep it. Returns how each sentence went."""
    board = storyboard.load(project)
    scenes = [s for s in board.scenes if scene in (None, s.id)]
    if not scenes:
        raise YolinError(f"There's no scene called '{scene}'. There are: {', '.join(s.id for s in board.scenes)}")
    if not own_voice.is_ready("listener"):
        raise YolinError(own_voice.SETUP_LISTENER)
    if media.about_sound(source)["duration"] > LONGEST:
        raise YolinError(f"The recording is longer than {LONGEST // 60} minutes")
    with tempfile.TemporaryDirectory() as temporary:
        clean = Path(temporary) / "clean.wav"
        media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-vn", "-ac", "1", "-af", "highpass=f=60",
                   "-ar", str(RATE), "-c:a", "pcm_s16le", str(clean)])
        audio = sf.read(clean, dtype="float32")[0]
        if not len(audio) or np.abs(audio).max() < 0.003:
            raise YolinError("Nothing can be heard in the recording. Check that the right microphone is on")
        heard = [tuple(word) for word in own_voice.ask({"times": str(clean)})[0]["times"]]
    sentences = [(s.id, n, sentence.text) for s in scenes for n, sentence in enumerate(s.sentences)]
    found = match([text for *_, text in sentences], heard)
    if not any(found):
        said = " ".join(word.strip() for word, _, _ in heard)
        raise YolinError("The recording doesn't match the script" + (f". It sounds like: '{said[:200]}'" if said else ", since no words can be heard in it"))
    audio = level(audio, RATE)
    kept, report = index(project), []
    folder(project).mkdir(exist_ok=True)
    for one in scenes:
        mine = [(text, spot) for (which, _, text), spot in zip(sentences, found) if which == one.id]
        places = [edges(audio, heard, spot[0], spot[1]) if spot else None for _, spot in mine]
        there = [place for place in places if place]
        if there:
            # Some of what's around it, to hear how it ends and to keep the pauses
            begin, end = max(0, there[0][0] - RATE // 4), min(len(audio), there[-1][1] + RATE // 2)
            name = f"{one.id}.wav"
            part = folder(project) / f"{name}.part"
            sf.write(part, audio[begin:end], RATE, format="WAV", subtype="PCM_16")
            part.replace(folder(project) / name)
            kept[one.id] = {"file": name, "sentences": [
                {"text": text, "start": place[0] - begin, "end": place[1] - begin} for (text, _), place in zip(mine, places) if place]}
        for (text, spot), place in zip(mine, places):
            said = "".join(word for word, _, _ in heard[spot[0]:spot[1]]).strip() if spot else None
            report.append({"scene": one.id, "text": text, "found": bool(place), "heard": said if spot and spot[2] < EXACT else None})
    write(project, kept)
    return report


def clips(project: Path, board: "storyboard.Storyboard") -> dict[tuple[str, int], np.ndarray]:
    """The recorded audio of every sentence that still has the same words, by scene and place in it."""
    found = {}
    if not board.recorded:
        return found
    for scene in board.scenes:
        entry = index(project).get(scene.id)
        path = folder(project) / f"{scene.id}.wav"
        if not entry or not path.is_file():
            continue
        places, at = [], 0
        for n, sentence in enumerate(scene.sentences):
            spot = next((i for i in range(at, len(entry["sentences"])) if entry["sentences"][i]["text"] == sentence.text), None)
            if spot is not None:
                places.append((n, spot))
                at = spot + 1
        audio = sf.read(path, dtype="float32")[0]
        spans = [(s["start"], s["end"]) for s in entry["sentences"]]
        # With their own pauses, since that's how the user said it
        pieces = cut(audio, RATE, spans, [s["text"] for s in entry["sentences"]], len(audio), breath=0) if spans else []
        found |= {(scene.id, n): pieces[spot] for n, spot in places}
    return found


def listed(project: Path) -> dict:
    """Every scene with its words, and whether it's recorded."""
    board = storyboard.load(project)
    kept = index(project)
    have = clips(project, board.model_copy(update={"recorded": True}))
    scenes = []
    for scene in board.scenes:
        done = sum((scene.id, n) in have for n in range(len(scene.sentences)))
        state = "recorded" if done == len(scene.sentences) else "part" if done else "changed" if scene.id in kept else "none"
        scenes.append({"id": scene.id, "sentences": [{"text": s.text, "recorded": (scene.id, n) in have} for n, s in enumerate(scene.sentences)], "state": state})
    return {"on": board.recorded, "voice": board.voice, "scenes": scenes}


def remove(project: Path, scene: str) -> None:
    kept = index(project)
    if scene not in kept:
        raise YolinError(f"There's no recording of '{scene}'")
    del kept[scene]
    write(project, kept)
    (folder(project) / f"{scene}.wav").unlink(missing_ok=True)


def files(project: Path) -> list[Path]:
    """What a preview has to watch."""
    return [folder(project) / "narration.json"]


def describe(report: list[dict]) -> list[str]:
    lines = [f"Matched {sum(r['found'] for r in report)} of {len(report)} sentences"]
    lines += [f"  Not heard: '{r['text']}'" for r in report if not r["found"]]
    lines += [f"  The script says: '{r['text']}'\n  It sounds like: '{re.sub(r'\s+', ' ', r['heard'])}'" for r in report if r["heard"]]
    return lines
