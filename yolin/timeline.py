"""Turn a storyboard into exact timings and a soundtrack.

The narration drives everything: each sentence's clip has a known length, so
scenes, captions and animation cues are placed from those lengths.
"""

import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np
import soundfile as sf

from yolin import brand, media, mix, music, narration, own_voice, sounds, storyboard, voice
from yolin.shapes import SHAPES

LEAD_IN = 0.7  # silence before the first sentence
SENTENCE_GAP = 0.3
SCENE_GAP = 0.9
SCENE_LEAD = 0.45  # how long a scene is on screen before its first sentence
TAIL = 1.4  # time after the last sentence
CLOSING_TAIL = 2.5  # the same after a closing scene, unless its last sentence has a pause
MUSIC_LEVELS = {"on": 1.0, "quieter": 0.5, "off": 0.0}  # what can be chosen when saving


def arrange(board: storyboard.Storyboard, lengths: list[list[float]]) -> dict:
    """Place every scene and sentence, given the length of each clip in seconds."""
    scenes = []
    now = LEAD_IN
    for scene, scene_lengths in zip(board.scenes, lengths, strict=True):
        start = max(0.0, now - SCENE_LEAD) if scenes else 0.0
        sentences = []
        for sentence, length in zip(scene.sentences, scene_lengths, strict=True):
            sentences.append({
                "text": sentence.text,
                "start": round(now, 4),
                "end": round(now + length, 4),
                "cue": sentence.cue,
                "cueTime": round(now + length * sentence.cue_at, 4),
            })
            last = sentence is scene.sentences[-1]
            gap = SCENE_GAP if last else SENTENCE_GAP
            now += length + (gap if sentence.pause is None else sentence.pause)

        def moment(words: str | None) -> float | None:
            """About when some words are said, going by the letters before them."""
            if not words:
                return None
            n, share = scene.find_words(words)
            return round(sentences[n]["start"] + share * (sentences[n]["end"] - sentences[n]["start"]), 4)

        effects = [{**effect.model_dump(exclude={"when", "until"}), "at": moment(effect.when),
                    "until": moment(effect.until)} for effect in scene.effects]
        scenes.append({"id": scene.id, "component": scene.component, "props": scene.props,
                       "chapter": scene.chapter,
                       "transition": scene.transition or board.transition, "start": round(start, 4), "sentences": sentences,
                       "effects": effects, "sounds": scene.sounds})
    # A whole number of frames at 15, 30 and 60 fps.
    last = board.scenes[-1]
    tail = TAIL
    if last.component == "closing":
        tail = max(TAIL, CLOSING_TAIL if last.sentences[-1].pause is None else last.sentences[-1].pause)
    duration = math.ceil((scenes[-1]["sentences"][-1]["end"] + tail) * 15) / 15
    for scene, following in zip(scenes, scenes[1:]):
        scene["end"] = following["start"]
    scenes[-1]["end"] = duration
    shapes = {name: {"width": s.width, "height": s.height, "room": s.room,
                     "padding": [s.top, s.side, s.bottom]} for name, s in SHAPES.items()}
    return {"title": board.title, "theme": board.theme, "motion": board.motion, "shape": board.shape, "shapes": shapes,
            "duration": duration, "scenes": scenes}


def sound_file(music_level: str) -> str:
    return "audio.wav" if music_level == "on" else f"audio-{music_level}.wav"


def soundtrack(project: Path, board: storyboard.Storyboard, timeline: dict, clips: list[list[np.ndarray]], level: float) -> np.ndarray:
    """The voice, the music at some level and the sound effects."""
    placed = [
        (sentence["start"], audio)
        for scene, scene_clips in zip(timeline["scenes"], clips)
        for sentence, audio in zip(scene["sentences"], scene_clips)
    ]
    duration = timeline["duration"]
    samples = round(duration * voice.RATE)
    chosen, track = board.music, None
    if chosen and level:
        if chosen.file:
            track = music.from_file(media.find(project, chosen.file), samples, chosen.start)
        else:
            track = music.compose(chosen.track, samples, chosen.tempo, chosen.energy, chosen.variation,
                                  [scene["start"] for scene in timeline["scenes"][1:]])
    events = sounds.find(timeline["scenes"], board.sounds.amount == "all") if board.sounds else []
    extra = sounds.track(events, board.sounds.pack, samples) * board.sounds.volume if events else None
    return mix.soundtrack(placed, duration, track, chosen.volume * level if chosen else 0, extra)


def write_sound(path: Path, audio: np.ndarray) -> None:
    part = voice.part_of(path)
    sf.write(part, audio, voice.RATE, format="WAV", subtype="PCM_16")
    os.replace(part, path)


def build(project: Path, speak=voice.synthesize, music_level: str = "on", stale=lambda: False) -> dict:
    """Voice what changed, then write cache/timeline.json and cache/audio.wav.

    The preview says when a build is stale, so that a slow voice doesn't read the rest for nothing.
    With another music level, there's a second soundtrack, and the preview keeps the first.
    """
    project = project.resolve()
    board = storyboard.load(project)
    has_style = storyboard.check_style(project)
    board.prepare(project)
    if board.music and board.music.file:
        media.find(project, board.music.file)  # before spending time on the voice
    spoken = [[board.spoken(s) for s in scene.sentences] for scene in board.scenes]
    kept = project / "cache" / "voice"
    kept.mkdir(parents=True, exist_ok=True)
    mine = narration.clips(project, board)
    missing = [texts for scene, texts in zip(board.scenes, spoken) if any((scene.id, n) not in mine for n in range(len(texts)))]
    if own_voice.is_own(board.voice) and missing:
        voice.copy(missing, board.voice, board.speed, kept, stale)
    clips = [
        [mine[scene.id, n] if (scene.id, n) in mine else voice.clip(text, board.voice, board.speed, kept, speak, around)
         for n, (text, around) in enumerate(zip(texts, voice.surroundings(texts, board.voice)))]
        for scene, texts in zip(board.scenes, spoken)
    ]
    timeline = arrange(board, [[len(c) / voice.RATE for c in scene] for scene in clips])
    timeline["style"] = has_style
    if board.corner:
        timeline["corner"] = brand.corner(project, board.corner, board.brand)

    for name, level in MUSIC_LEVELS.items():
        if name == music_level or name == "on":
            write_sound(project / "cache" / sound_file(name), soundtrack(project, board, timeline, clips, level))
    cache = project / "cache"
    # So that changing only the music counts as changing the video
    timeline["sound"] = hashlib.sha256((cache / sound_file("on")).read_bytes()).hexdigest()[:20]
    part = voice.part_of(cache / "timeline.json")
    part.write_text(json.dumps(timeline, indent=1))
    os.replace(part, cache / "timeline.json")
    return timeline


def same_video(first: dict, second: dict) -> bool:
    """Whether two timelines look and sound the same. Chapters don't show."""
    old = "sound" not in first or "sound" not in second  # from before the sound was noted

    def shown(timeline):
        # One that was saved as JSON has lists where a new one has tuples.
        return json.dumps({**timeline, "sound": None if old else timeline["sound"], "scenes": [{**scene, "chapter": None} for scene in timeline["scenes"]]}, sort_keys=True)
    return shown(first) == shown(second)


def to_srt(timeline: dict, start: float = 0, end: float = math.inf) -> str:
    """Return the narration as subtitles, for the whole video or a part of it."""
    def stamp(seconds: float) -> str:
        ms = round(seconds * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

    sentences = [{**s, "start": max(s["start"], start) - start, "end": min(s["end"], end) - start}
                 for scene in timeline["scenes"] for s in scene["sentences"] if s["end"] > start and s["start"] < end]
    return "\n".join(
        f"{n}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}\n"
        for n, s in enumerate(sentences, 1)
    )
