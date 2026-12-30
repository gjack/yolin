"""Outlines for a video's script: the ones that come with Yolin, and the user's own.

Each is a script.md with blanks in [brackets], after a few settings. Notes in <!-- --> are for
whoever writes the video, so they aren't copied into its script.
"""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from yolin import ROOT, YolinError, brand, script, storyboard, themes
from yolin.music import MOODS
from yolin.shapes import SHAPES

BUILT_IN = ("project-story", "feature-demo", "how-it-works", "quick-tip", "bug-story")
FOLDER = Path.home() / ".config" / "yolin" / "templates"  # the user's own, for all their videos
NOTE = re.compile(r"[ \t]*<!--.*?-->[ \t]*\n?", re.S)
CLOSING = "\n## Closing screen\n\nYour name, logo and links.\n\n> Thanks for watching.\n"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    about: str
    length: str | None = None
    shape: Literal[tuple(SHAPES)] | None = None
    motion: Literal[storyboard.MOTIONS] | None = None
    music: Literal[tuple(MOODS)] | None = None


def own() -> list[str]:
    return sorted(f.stem for f in FOLDER.glob("*.md") if f.stem not in BUILT_IN)


def names() -> list[str]:
    return [*BUILT_IN, *own()]


def path(name: str) -> Path:
    return (ROOT / "templates" if name in BUILT_IN else FOLDER) / f"{name}.md"


def text(name: str) -> str:
    if name not in names():
        raise YolinError(f"There's no template called '{name}' (there's {', '.join(names())})")
    return path(name).read_text(encoding="utf-8")


def load(name: str) -> tuple[Settings, str]:
    """A template's settings and its outline."""
    found = re.fullmatch(r"---\n(.*?)\n---\n(.*)", text(name), re.S)
    try:
        if not found:
            raise ValueError("it has to start with its settings, between two lines of ---")
        lines = [line.partition(":") for line in found[1].splitlines() if line.strip()]
        settings = Settings.model_validate({key.strip(): value.strip() for key, _, value in lines})
        outline = NOTE.sub("", found[2])
        script.read(outline)
    except (ValueError, YolinError) as error:
        reason = brand.explain(error).replace("script.md needs fixing:\n ", "") if isinstance(error, (ValidationError, YolinError)) else error
        raise YolinError(f"{path(name)} needs fixing: {reason}") from None
    return settings, outline


def copy(name: str, base: str) -> Path:
    """Start one of the user's own from another."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise YolinError("A template's name can only have lowercase letters, numbers and dashes")
    if name in names():
        raise YolinError(f"There's already a template called '{name}'")
    made = text(base)
    FOLDER.mkdir(parents=True, exist_ok=True)
    path(name).write_text(made, encoding="utf-8")
    return path(name)


def remove(name: str) -> None:
    if name in BUILT_IN:
        raise YolinError(f"'{name}' comes with Yolin, so it can't be removed")
    text(name)
    path(name).unlink()


def begin(project: Path, name: str, theme: str | None = None, shape: str | None = None, which: str | None = None) -> dict:
    """Make a video's folder, with an outline to fill in and its settings. The scenes come after the script."""
    settings, outline = load(name)
    for file in ("script.md", "storyboard.json"):
        if (project / file).exists():
            raise YolinError(f"There's already a video in {project}")
    which = brand.known(which) if which else brand.usual()
    mine = brand.load(which) if which else None
    # What was asked for comes first, then the user's usual choices, then what suits the template.
    chosen = {
        "title": script.read(outline).title,
        "theme": theme or (mine and mine.theme),
        "shape": shape or settings.shape,
        "voice": mine and mine.voice,
        "motion": settings.motion,
        "music": {"track": mood} if (mood := (mine and mine.music) or settings.music) else None,
        "brand": which,
        "corner": mine and mine.corner,
    }
    chosen = {key: value for key, value in chosen.items() if value}
    if theme := chosen.get("theme"):
        try:
            themes.known(theme)
        except ValueError as error:
            raise YolinError(str(error)) from None
    (project / "inputs").mkdir(parents=True, exist_ok=True)
    (project / "script.md").write_text(outline.strip() + "\n" + (CLOSING if mine else ""), encoding="utf-8")
    (project / "storyboard.json").write_text(json.dumps({**chosen, "scenes": []}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return chosen


def describe() -> list[str]:
    lines = []
    for name in names():
        settings, outline = load(name)
        details = ", ".join(filter(None, (settings.length, settings.shape)))
        lines += [f"{name}{'' if name in BUILT_IN else ' (yours)'}: {settings.about}" + (f" ({details})" if details else ""),
                  "  " + " > ".join(scene.name for scene in script.read(outline).scenes)]
    return lines
