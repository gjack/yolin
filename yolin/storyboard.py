"""The storyboard format: scenes, narration and the cues that link them."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator

from yolin import YolinError, custom
from yolin.components import COMPONENTS, Model
from yolin.shapes import SHAPES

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


class Storyboard(Model):
    title: str
    theme: Literal[THEMES] = "midnight"
    shape: Literal[tuple(SHAPES)] = "wide"
    voice: str = "af_heart"
    speed: float = Field(1.0, ge=0.5, le=2)
    pronunciations: dict[str, str] = {}  # word -> spelling that the voice reads correctly
    music: Music | None = Music()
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
        for scene in self.scenes:
            component = COMPONENTS[scene.component]
            if component.own_cues:
                custom.check_cues(project, scene.props["file"], {s.cue for s in scene.sentences if s.cue})
            if component.prepare:
                scene.props = component.prepare(project, scene.props)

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
