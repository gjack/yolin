"""Named sets of choices for saving a video, such as "youtube"."""

import json
import os
import re
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from yolin import YolinError
from yolin.components import Model
from yolin.record import CAPTIONS, FORMATS, QUALITIES, RESOLUTIONS, Options
from yolin.shapes import SHAPES
from yolin.themes import Theme
from yolin.timeline import MUSIC_LEVELS

FILE = Path.home() / ".config" / "yolin" / "presets.json"  # the user's own, for all their videos


class Preset(Model):
    """What isn't chosen here comes from the storyboard, or is what's usual."""

    about: str | None = None
    theme: Theme | None = None
    shape: Literal[tuple(SHAPES)] | None = None
    resolution: Literal[tuple(RESOLUTIONS)] | None = None
    fps: Literal[15, 30, 60] | None = None
    quality: Literal[tuple(QUALITIES)] | None = None
    format: Literal[tuple(FORMATS)] | None = None
    captions: Literal[CAPTIONS] | None = None
    music: Literal[tuple(MUSIC_LEVELS)] | None = None
    extras: bool = False  # a thumbnail, a description and a transcript too

    def choices(self) -> dict:
        return self.model_dump(exclude_none=True, exclude={"about", "extras"})


BUILT_IN = {
    "youtube": Preset(about="Smooth and high quality, with captions in a separate file, and the extras to post it", shape="wide",
                      fps=60, quality="high", captions="srt", extras=True),
    "blog": Preset(about="For a page on a website, with captions in the picture", captions="burned"),
    "shorts": Preset(about="Vertical, for YouTube Shorts, Reels and TikTok, with captions in the picture", shape="vertical", captions="burned"),
}


def own() -> dict[str, Preset]:
    try:
        return {name: Preset.model_validate(choices) for name, choices in json.loads(FILE.read_text()).items()}
    except FileNotFoundError:
        return {}
    except (ValueError, AttributeError) as error:
        reason = error.errors()[0]["msg"].removeprefix("Value error, ") if isinstance(error, ValidationError) else error
        raise YolinError(f"{FILE} needs fixing: {reason}") from None


def find(name: str) -> Preset:
    every = {**BUILT_IN, **own()}
    if name not in every:
        raise YolinError(f"There's no preset called '{name}' (there's {', '.join(every)})")
    return every[name]


def options(name: str | None, chosen: dict) -> Options:
    """The choices in a preset, with anything chosen by hand on top."""
    chosen = {key: value for key, value in chosen.items() if value is not None}
    usual = find(name).choices() if name else {}
    if chosen.get("quality") == "draft":  # a quick look, without the preset's own size and speed
        usual = {key: value for key, value in usual.items() if key not in ("resolution", "fps")}
    return Options(**{**usual, **chosen}, name=name)


def write(every: dict[str, Preset]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    part = FILE.with_suffix(".part")
    part.write_text(json.dumps({name: p.model_dump(exclude_defaults=True) for name, p in every.items()}, indent=2) + "\n")
    os.replace(part, FILE)


def save(name: str, preset: Preset) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise YolinError("A preset's name can only have lowercase letters, numbers and dashes")
    Options(**preset.choices())  # refuses choices that don't go together
    write({**own(), name: preset})


def remove(name: str) -> None:
    every = own()
    if name not in every:
        raise YolinError(f"'{name}' comes with Yolin, so it can't be removed" if name in BUILT_IN
                         else f"There's no preset called '{name}'")
    del every[name]
    write(every)


def listed() -> list[dict]:
    """Every preset, for the preview's panel."""
    mine = own()
    return [{"name": name, "yours": name in mine, "about": preset.about, "extras": preset.extras, "choices": preset.choices()}
            for name, preset in {**BUILT_IN, **mine}.items()]


def describe() -> list[str]:
    mine = own()
    lines = []
    for name, preset in {**BUILT_IN, **mine}.items():
        about = f": {preset.about}" if preset.about else ""
        choices = [f"{key} {value}" for key, value in preset.choices().items()] + ["extras"] * preset.extras
        lines += [f"{name}{' (yours)' if name in mine else ''}{about}", f"  {', '.join(choices) or 'the usual choices'}"]
    return lines
