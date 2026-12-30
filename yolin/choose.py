"""Choices made in the preview that are kept in the video's storyboard."""

import json
import os
import re
from pathlib import Path

from pydantic import ValidationError

from yolin import YolinError, brand, media, music, storyboard

SPACE = re.compile(r"\s*")


def put(text: str, key: str, value) -> str:
    """Set one of the main fields in a JSON file, and leave the rest of it as it was written."""
    new, decoder = json.dumps(value, ensure_ascii=False), json.JSONDecoder()
    at = SPACE.match(text).end() + 1  # past the first brace
    found = None
    while (at := SPACE.match(text, at).end()) < len(text) and text[at] == '"':
        name, at = decoder.raw_decode(text, at)
        start = SPACE.match(text, SPACE.match(text, at).end() + 1).end()  # past the colon
        _, at = decoder.raw_decode(text, start)
        if name == key:
            found = start, at
        at = SPACE.match(text, at).end() + 1  # past the comma
    if found:
        return text[:found[0]] + new + text[found[1]:]
    first = text.index('"')
    return f'{text[:first]}{json.dumps(key)}: {new},{text[text.index("{") + 1:first] or " "}{text[first:]}'


def write(project: Path, key: str, value) -> None:
    path = (project / "storyboard.json").resolve()
    text = put(path.read_text(encoding="utf-8"), key, value)
    try:
        storyboard.Storyboard.model_validate(json.loads(text))
    except (ValueError, ValidationError) as error:
        raise YolinError(f"The {key} couldn't be changed: {error}") from None
    part = path.with_suffix(".part")
    part.write_text(text, encoding="utf-8")
    os.replace(part, path)


class BrandMenu:
    """The user's brands, for a video that shows one."""

    def __init__(self, project: Path, saver):
        self.project = project
        self.saver = saver

    def listed(self, _=None) -> dict:
        board = storyboard.load(self.project)
        return {"chosen": board.brand or brand.usual(), "used": board.uses_brand(),
                "brands": [{"id": which, "name": brand.load(which).name} for which in brand.names()]}

    def choose(self, request: dict) -> dict:
        wanted = request.get("brand")
        if wanted not in brand.names():
            raise YolinError("That brand isn't there")
        if self.saver.state["running"]:
            raise YolinError("A video is being saved. Change the brand when it's done")
        if storyboard.load(self.project).brand != wanted:
            write(self.project, "brand", wanted)
        return self.listed()


class MusicMenu:
    """The moods, the user's own files and no music."""

    def __init__(self, project: Path, saver):
        self.project = project
        self.saver = saver
        self.before = {}  # how each one was set up, for going back to it
        self.volume = None

    def files(self) -> list[str]:
        inputs = self.project / "inputs"
        return [str(f.relative_to(self.project)) for f in sorted(inputs.rglob("*"))
                if f.suffix.lower() in media.SOUNDS and not f.name.startswith(".") and f.is_file()
                and f.resolve().is_relative_to(inputs.resolve())]

    def listed(self, _=None) -> dict:
        return {"chosen": self.key(storyboard.load(self.project).music), "files": self.files(),
                "moods": [{"name": name, "about": music.ABOUT[name]} for name in music.MOODS]}

    def key(self, chosen: storyboard.Music | None) -> str:
        return "none" if chosen is None else f"file:{chosen.file}" if chosen.file else f"track:{chosen.track}"

    def choose(self, request: dict) -> dict:
        wanted = request.get("music")
        if wanted not in ("none", *(f"track:{name}" for name in music.MOODS), *(f"file:{name}" for name in self.files())):
            raise YolinError("That music isn't there. Choose a mood, or a file in the inputs folder")
        if self.saver.state["running"]:
            raise YolinError("A video is being saved. Change the music when it's done")
        now = storyboard.load(self.project).music  # read again, since it can change outside the preview
        if self.key(now) != wanted:
            if now:
                self.before[self.key(now)] = now.model_dump(exclude_unset=True)
                self.volume = now.volume
            kind, _, name = wanted.partition(":")
            new = None if wanted == "none" else {**self.before.get(wanted, {kind: name})}
            if new and self.volume is not None:
                new["volume"] = self.volume
            write(self.project, "music", new)
        return self.listed()
