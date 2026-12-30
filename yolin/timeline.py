"""Turn a storyboard into exact timings and a soundtrack.

The narration drives everything: each sentence's clip has a known length, so
scenes, captions and animation cues are placed from those lengths.
"""

import json
import math
import os
from pathlib import Path

import soundfile as sf

from yolin import mix, music, sounds, storyboard, voice
from yolin.shapes import SHAPES

LEAD_IN = 0.7  # silence before the first sentence
SENTENCE_GAP = 0.3
SCENE_GAP = 0.9
SCENE_LEAD = 0.45  # how long a scene is on screen before its first sentence
TAIL = 1.4  # time after the last sentence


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
    duration = math.ceil((scenes[-1]["sentences"][-1]["end"] + TAIL) * 15) / 15
    for scene, following in zip(scenes, scenes[1:]):
        scene["end"] = following["start"]
    scenes[-1]["end"] = duration
    shapes = {name: {"width": s.width, "height": s.height, "room": s.room,
                     "padding": [s.top, s.side, s.bottom]} for name, s in SHAPES.items()}
    return {"title": board.title, "theme": board.theme, "motion": board.motion, "shape": board.shape, "shapes": shapes,
            "duration": duration, "scenes": scenes}


def build(project: Path, speak=voice.synthesize) -> dict:
    """Voice what changed, then write cache/timeline.json and cache/audio.wav."""
    project = project.resolve()
    board = storyboard.load(project)
    has_style = storyboard.check_style(project)
    board.prepare(project)
    clips = [
        [voice.clip(board.spoken(s), board.voice, board.speed, project / "cache" / "voice", speak)
         for s in scene.sentences]
        for scene in board.scenes
    ]
    timeline = arrange(board, [[len(c) / voice.RATE for c in scene] for scene in clips])
    timeline["style"] = has_style

    placed = [
        (sentence["start"], audio)
        for scene, scene_clips in zip(timeline["scenes"], clips)
        for sentence, audio in zip(scene["sentences"], scene_clips)
    ]
    duration = timeline["duration"]
    track = None
    if board.music:
        track = music.compose(**board.music.model_dump(exclude={"volume"}), samples=round(duration * voice.RATE),
                              changes=[scene["start"] for scene in timeline["scenes"][1:]])
    events = sounds.find(timeline["scenes"], board.sounds.amount == "all") if board.sounds else []
    extra = sounds.track(events, board.sounds.pack, round(duration * voice.RATE)) * board.sounds.volume if events else None
    audio = mix.soundtrack(placed, duration, track, board.music.volume if board.music else 0, extra)

    cache = project / "cache"
    sf.write(cache / "audio.part", audio, voice.RATE, format="WAV", subtype="PCM_16")
    os.replace(cache / "audio.part", cache / "audio.wav")
    (cache / "timeline.part").write_text(json.dumps(timeline, indent=1))
    os.replace(cache / "timeline.part", cache / "timeline.json")
    return timeline


def same_video(first: dict, second: dict) -> bool:
    """Whether two timelines look and sound the same. Chapters don't show."""
    def shown(timeline):
        # One that was saved as JSON has lists where a new one has tuples.
        return json.dumps({**timeline, "scenes": [{**scene, "chapter": None} for scene in timeline["scenes"]]}, sort_keys=True)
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
