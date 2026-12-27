"""The storyboard format: scenes, narration and the cues that link them."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator

from yolin import YolinError, custom, media
from yolin.components import COMPONENTS, Model
from yolin.shapes import SHAPES

# How a scene comes in after the one before it (runtime/transitions.js)
TRANSITIONS = ("fade", "cut", "slide", "slide-up", "wipe", "zoom", "blur", "move")
THEMES = ("midnight", "daylight", "paper", "mono", "aurora")


class Sentence(Model):
    text: str = Field(min_length=1)
    say: str | None = None  # what the voice reads, when it differs from the caption
    cue: str | None = None
    cue_at: float = Field(0, ge=0, le=1)  # how far through the sentence the cue fires
    pause: float | None = Field(None, ge=0, le=10)  # seconds of silence afterwards


class Scene(Model):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    component: str
    props: dict
    sentences: list[Sentence] = Field(min_length=1)
    chapter: str | None = None
    transition: Literal[TRANSITIONS] | None = None  # the storyboard's, unless it has its own

    @model_validator(mode="after")
    def check_component(self):
        if self.component not in COMPONENTS:
            raise ValueError(f"unknown component '{self.component}' (use {', '.join(COMPONENTS)})")
        component = COMPONENTS[self.component]
        props = component.props.model_validate(self.props)
        cues = component.cues_for(props)
        self.props = props.model_dump(by_alias=True)
        for sentence in self.sentences:
            if sentence.cue and sentence.cue not in cues and not component.own_cues:
                raise ValueError(
                    f"'{self.component}' has no cue '{sentence.cue}' (use {', '.join(sorted(cues))})"
                )
        return self


class Music(Model):
    track: Literal["calm"] = "calm"
    volume: float = Field(0.12, ge=0, le=1)  # loudness compared with the voice


class Blur(Model):
    """A part of a picture or clip to make unreadable, as fractions of its size."""

    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)
    from_: float | None = Field(None, ge=0, alias="from")  # seconds into the clip
    to: float | None = Field(None, gt=0)

    @model_validator(mode="after")
    def check_times(self):
        if self.to is not None and self.to <= (self.from_ or 0):
            raise ValueError("to must be later than from")
        return self


class Storyboard(Model):
    title: str
    theme: Literal[THEMES] = "midnight"
    shape: Literal[tuple(SHAPES)] = "wide"
    voice: str = "af_heart"
    speed: float = Field(1.0, ge=0.5, le=2)
    pronunciations: dict[str, str] = {}  # word -> spelling that the voice reads correctly
    music: Music | None = Music()
    transition: Literal[TRANSITIONS] = "fade"
    blur: dict[str, list[Blur]] = {}  # file -> what to hide in it, wherever it's used
    scenes: list[Scene] = Field(min_length=1)

    @model_validator(mode="after")
    def check_scene_ids(self):
        ids = [scene.id for scene in self.scenes]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"scene ids must be unique (repeated: {', '.join(repeated)})")
        return self

    def prepare(self, project: Path) -> None:
        """Turn the props of scenes that need it into what the page draws."""
        blur = self.find_blurs(project)
        for scene in self.scenes:
            component = COMPONENTS[scene.component]
            if component.own_cues:
                custom.check_cues(project, scene.props["file"], {s.cue for s in scene.sentences if s.cue})
            if component.prepare:
                scene.props = component.prepare(project, scene.props, blur)

    def find_blurs(self, project: Path) -> dict[Path, list[dict]]:
        used = set()
        for scene in self.scenes:
            names = scene.props.get("media") or {}
            used |= {media.find(project, n) for n in ([names] if isinstance(names, str) else names.values())}
        blur = {}
        for name, boxes in self.blur.items():
            path = media.find(project, name)
            if path not in used:  # probably a typo, which would leave something private showing
                raise YolinError(f"blur mentions '{name}', but no scene uses that file")
            blur.setdefault(path, []).extend(box.model_dump(by_alias=True) for box in boxes)
        return blur

    def spoken(self, sentence: Sentence) -> str:
        text = sentence.say or sentence.text
        for word, spelling in self.pronunciations.items():
            text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda _: spelling, text)
        return text


def check_style(project: Path) -> bool:
    """Return whether the project has a style.css, after checking it can be recorded."""
    path = project / "style.css"
    if not path.is_file():
        return False
    css = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
    if re.search(r"(?<![\w-])(animation|transition)[\w-]*\s*:|@keyframes", css):
        raise YolinError(
            "style.css can't use CSS animations or transitions, because they wouldn't match "
            "between the preview and the saved video. Use cues in the storyboard instead."
        )
    if re.search(r"@import|url\(\s*['\"]?\s*(https?:)?//", css, re.I):
        raise YolinError("style.css can't load anything from the web. Put files in inputs instead.")
    return True


def load(project: Path) -> Storyboard:
    path = project / "storyboard.json"
    try:
        return Storyboard.model_validate(json.loads(path.read_text()))
    except FileNotFoundError:
        raise YolinError(f"No storyboard.json in {project}") from None
    except json.JSONDecodeError as error:
        raise YolinError(f"storyboard.json isn't valid JSON: {error}") from None
    except ValidationError as error:
        lines = [
            f"  {'.'.join(map(str, e['loc'])) or 'storyboard'}: {e['msg'].removeprefix('Value error, ')}"
            for e in error.errors()
        ]
        raise YolinError("storyboard.json needs fixing:\n" + "\n".join(lines)) from None
