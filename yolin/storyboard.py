"""The storyboard format: scenes, narration and the cues that link them."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator

from yolin import YolinError, brand, custom, media, music, own_voice, sounds, themes
from yolin.brand import CORNERS
from yolin.components import COMPONENTS, Model
from yolin.shapes import SHAPES

# How a scene comes in after the one before it (runtime/transitions.js)
TRANSITIONS = ("fade", "cut", "slide", "slide-up", "wipe", "zoom", "blur", "move")
# Ways to draw attention, ways to appear and camera moves (runtime/effects.js)
ATTENTION = ("highlight", "underline", "ring", "glow", "shine", "shake", "focus", "confetti")
CAMERA = ("drift", "pan", "tilt")
APPEARING = ("typewriter", "words", "pop", "slide-in", "reveal")
MOTIONS = ("calm", "normal", "lively")


class Sentence(Model):
    text: str = Field(min_length=1)
    say: str | None = None  # what the voice reads, when it differs from the caption
    cue: str | None = None
    cue_at: float = Field(0, ge=0, le=1)  # how far through the sentence the cue fires
    pause: float | None = Field(None, ge=0, le=10)  # seconds of silence afterwards


class Effect(Model):
    """Something extra on part of a scene, timed to words in its narration."""

    effect: Literal[(*ATTENTION, *APPEARING, *CAMERA)]
    on: str | None = Field(None, min_length=1)  # words on screen, or one of NAMED
    when: str | None = None  # words in the scene's narration
    until: str | None = None  # the same, for when it ends
    x: float | None = Field(None, ge=0, le=1)  # a spot on a picture
    y: float | None = Field(None, ge=0, le=1)
    to_x: float | None = Field(None, ge=0, le=1)  # where a pan goes
    to_y: float | None = Field(None, ge=0, le=1)
    size: float | None = Field(None, gt=0, le=1)  # how wide the spot is, compared with the picture
    scale: float | None = Field(None, gt=1, le=4)  # how close the camera gets

    @model_validator(mode="after")
    def check_effect(self):
        if self.effect in CAMERA and not self.on:
            self.on = "picture"
        if (self.on is None) != (self.effect == "confetti"):
            raise ValueError("confetti goes over the whole scene, so it takes no 'on'" if self.on
                             else f"'{self.effect}' needs 'on': what it's on")
        if self.effect in ATTENTION and not self.when:
            raise ValueError(f"'{self.effect}' needs 'when': the words in the narration it goes with")
        if self.effect in ("highlight", "underline", "typewriter", "words") and self.on in ("picture", "number", "code"):
            raise ValueError(f"'{self.effect}' works on words, not on '{self.on}'")
        if self.effect in ("drift", "pan") and self.on != "picture":
            raise ValueError(f"'{self.effect}' works on a picture, not on '{self.on}'")
        self.check_spot()
        if self.effect == "ring" and self.on in ("number", "code"):
            raise ValueError(f"a ring goes around words or a spot on a picture, not around '{self.on}'")
        if self.until and not (self.effect in ("ring", "focus", "drift", "pan") and self.when):
            raise ValueError("'until' goes with 'when', on a ring, focus, drift or pan")
        return self

    def check_spot(self) -> None:
        """Check x, y, to_x, to_y, size and scale, and fill in the usual size and scale."""
        spot, end = (self.x, self.y), (self.to_x, self.to_y)
        on_picture = self.on == "picture" and self.effect in ("ring", "focus", "drift", "pan")
        if (self.x is None) != (self.y is None) or (spot != (None, None) and not on_picture):
            raise ValueError("x and y go together, for a ring, focus, drift or pan on a picture")
        if self.x is None and on_picture and self.effect in ("ring", "pan"):
            raise ValueError(f"a {self.effect} on a picture needs x and y")
        if (None in end) if self.effect == "pan" else (end != (None, None)):
            raise ValueError("a pan needs to_x and to_y, and nothing else takes them")
        if self.size and not (self.effect in ("ring", "focus") and self.x is not None):
            raise ValueError("size goes with x and y, on a ring or focus")
        if self.scale and self.effect not in ("drift", "pan"):
            raise ValueError("only drift and pan take a scale")
        self.size = self.size or {"ring": 0.12, "focus": 0.3}.get(self.effect)
        self.scale = self.scale or {"drift": 1.12, "pan": 1.6}.get(self.effect)


class Scene(Model):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    component: str
    props: dict
    sentences: list[Sentence] = Field(min_length=1)
    chapter: str | None = None
    transition: Literal[TRANSITIONS] | None = None  # the storyboard's, unless it has its own
    effects: list[Effect] = []
    sounds: bool = True  # false keeps this scene free of sound effects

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
        for effect in self.effects:
            for words in filter(None, (effect.when, effect.until)):
                self.find_words(words)
            if effect.until and self.find_words(effect.until) <= self.find_words(effect.when):
                raise ValueError(f"'{effect.until}' has to be said after '{effect.when}'")
        cameras = [e.effect for e in self.effects if e.effect in ("drift", "pan")]
        if len(cameras) + any(s.cue == "zoom" for s in self.sentences) > 1:
            raise ValueError("a picture can only have one of drift, pan or the 'zoom' cue in a scene")
        return self

    def find_words(self, words: str) -> tuple[int, float]:
        """Which sentence says some words, and how far through it they start."""
        for n, sentence in enumerate(self.sentences):
            for text in filter(None, (sentence.say, sentence.text)):
                found = re.search(rf"(?<!\w){re.escape(words)}(?!\w)", text, re.I)
                if found:
                    return n, found.start() / len(text)
        raise ValueError(f"no sentence in this scene says '{words}'")


class Thumbnail(Model):
    """A scene of its own that isn't in the video."""

    component: str
    props: dict

    @model_validator(mode="after")
    def check_component(self):
        self.props = Scene(id="thumbnail", component=self.component, props=self.props, sentences=[{"text": "-"}]).props
        return self


class Music(Model):
    track: Literal[tuple(music.MOODS)] = "calm"
    tempo: int | None = Field(None, ge=50, le=150)  # beats a minute. Each mood has its own
    energy: Literal[music.ENERGIES] | None = None  # how much is playing. Usually medium
    variation: int = Field(1, ge=1, le=99)  # another one gives the same mood a new tune
    file: str | None = None  # the user's own, in inputs, instead of a track
    start: float = Field(0, ge=0)  # where in the file to begin, in seconds
    credit: str | None = None  # what the file's license asks to say
    volume: float = Field(0.12, ge=0, le=1)  # loudness compared with the voice

    @model_validator(mode="after")
    def check_file(self):
        composed = self.model_fields_set & {"track", "tempo", "energy", "variation"}
        if self.file and composed:
            raise ValueError(f"{', '.join(sorted(composed))} can't go with a file, which is already composed")
        if not self.file and (self.start or self.credit):
            raise ValueError("start and credit are for a music file")
        return self


class Sounds(Model):
    pack: Literal[tuple(sounds.PACKS)] = "subtle"
    amount: Literal["some", "all"] = "all"  # some is only for effects that stand out, like confetti
    volume: float = Field(1, ge=0, le=2)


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
    theme: themes.Theme = "midnight"
    shape: Literal[tuple(SHAPES)] = "wide"
    voice: str = "af_heart"
    recorded: bool = False  # use the user's own narration, and the voice only for what isn't recorded
    speed: float = Field(1.0, ge=0.5, le=2)
    pronunciations: dict[str, str] = {}  # word -> spelling that the voice reads correctly
    music: Music | None = Music()
    sounds: Sounds | None = Sounds(amount="some")
    transition: Literal[TRANSITIONS] = "fade"
    motion: Literal[MOTIONS] = "normal"  # how lively things are as they arrive
    brand: str | None = None  # which of the user's, when it's not the usual one
    corner: Literal[CORNERS] | None = None  # where the user's logo stays during the video
    blur: dict[str, list[Blur]] = {}  # file -> what to hide in it, wherever it's used
    private: list[str] = []  # names and other words that must never show
    description: str | None = None  # what goes under the video where it's posted
    thumbnail: Thumbnail | None = None  # the first scene, unless it has its own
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
        if own_voice.is_own(self.voice):
            own_voice.known(self.voice)
        blur = self.find_blurs(project)
        for scene in filter(None, (*self.scenes, self.thumbnail)):
            component = COMPONENTS[scene.component]
            if component.own_cues and scene is not self.thumbnail:
                custom.check_cues(project, scene.props["file"], {s.cue for s in scene.sentences if s.cue})
            if scene.component == "closing":
                scene.props = brand.closing(project, scene.props, blur, self.brand)
            if component.prepare:
                scene.props = component.prepare(project, scene.props, blur)

    def uses_brand(self) -> bool:
        return bool(self.corner) or any(s.component == "closing" and not s.props["name"] for s in filter(None, (*self.scenes, self.thumbnail)))

    def find_blurs(self, project: Path) -> dict[Path, list[dict]]:
        used = set()
        for scene in filter(None, (*self.scenes, self.thumbnail)):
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
    themes.check_css(path.read_text(), "style.css")
    return True


def started(project: Path) -> bool:
    """Whether a new video has any scenes. Before that, its storyboard only has its settings."""
    try:
        return json.loads((project / "storyboard.json").read_text())["scenes"] != []
    except (ValueError, KeyError, TypeError):
        return True  # it has another problem, which loading it explains


def load(project: Path) -> Storyboard:
    path = project / "storyboard.json"
    if path.is_file() and not started(project):
        raise YolinError("This video has no scenes yet. They're added once its script is ready")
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
