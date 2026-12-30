"""Choices made in the preview that are kept in the video's storyboard."""

import json
import os
import re
import tempfile
import threading
import webbrowser
from pathlib import Path

from pydantic import ValidationError

from yolin import YolinError, brand, media, music, narration, own_voice, storyboard, voice

RECORDED = "recorded"  # the choice in the Voice menu that's the user's own narration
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


def write(project: Path, key: str, value, **more) -> None:
    path = (project / "storyboard.json").resolve()
    text = put(path.read_text(encoding="utf-8"), key, value)
    for name, other in more.items():
        text = put(text, name, other)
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


class VoiceMenu:
    """Yolin's voices and the user's own, and adding one of theirs from a recording."""

    def __init__(self, project: Path, saver):
        self.project = project
        self.saver = saver
        self.recording = None  # one that's been checked, until it's added. It's not on the disk
        self.lock = threading.Lock()
        self.address = None  # where the preview is
        self.setup = {"running": False, "step": "", "error": None}

    def listed(self, _=None) -> dict:
        board = storyboard.load(self.project)
        return {"chosen": RECORDED if board.recorded else board.voice, "recorded": bool(narration.index(self.project)), "groups": voice.groups(), "yours": own_voice.names(),
                "possible": own_voice.is_possible(), "ready": own_voice.is_ready(), "setup": self.setup}

    def choose(self, request: dict) -> dict:
        wanted = request.get("voice")
        if wanted == RECORDED:
            if not narration.index(self.project):
                raise YolinError("Nothing is recorded yet. See Read the script yourself")
            if self.saver.state["running"]:
                raise YolinError("A video is being saved. Change the voice when it's done")
            write(self.project, "recorded", True)
            return self.listed()
        if wanted not in (*own_voice.names(), *(name for group in voice.groups() for name in group["voices"])):
            raise YolinError("That voice isn't there")
        if own_voice.is_own(wanted) and not own_voice.is_ready():
            raise YolinError("Your own voices need an extra download first. See Add a voice")
        if self.saver.state["running"]:
            raise YolinError("A video is being saved. Change the voice when it's done")
        board = storyboard.load(self.project)
        if board.recorded:
            write(self.project, "voice", wanted, recorded=False)
        elif board.voice != wanted:
            write(self.project, "voice", wanted)
        return self.listed()

    def remove(self, request: dict) -> dict:
        name = request.get("voice")
        if name not in own_voice.names():
            raise YolinError("That voice isn't there")
        if storyboard.load(self.project).voice == name:
            raise YolinError("This video uses that voice. Choose another in the Voice menu first")
        own_voice.remove(name)
        return self.listed()

    def open_page(self, request: dict) -> None:
        """Show this page in the usual browser, since a preview inside another app may not get the microphone."""
        page = "narration" if request.get("page") == "narration" else "add-voice"
        if not self.address or not webbrowser.open(f"{self.address}/#{page}"):
            raise YolinError("Your browser couldn't be opened. Copy this page's address into it")

    def download(self, request: dict | None = None) -> dict:
        """Get what copies voices, or only what listens to recordings, while the page shows how it's going."""
        roles = ("listener",) if (request or {}).get("only") == "listener" else tuple(own_voice.MODELS)
        if not own_voice.is_possible():
            raise YolinError("This needs a Mac with Apple Silicon")
        with self.lock:
            if not self.setup["running"] and not own_voice.is_ready(*roles):
                self.setup = {"running": True, "step": "Starting", "error": None}
                threading.Thread(target=self.run_setup, args=(roles,), daemon=True).start()
        return self.listed()

    def run_setup(self, roles: tuple[str, ...]) -> None:
        error = None
        try:
            own_voice.setup(lambda what: self.setup.update(step=what), roles)
        except (YolinError, OSError) as problem:
            error = str(problem)
        self.setup = {"running": False, "step": "", "error": error}

    def receive(self, data: bytes, _=None) -> dict:
        """Check a recording and write down what it says. It isn't kept until it's added."""
        if not own_voice.is_ready():
            raise YolinError("Your own voices need an extra download first")
        with self.lock, tempfile.TemporaryDirectory() as folder:
            self.recording = None
            given, kept = Path(folder) / "recording", Path(folder) / "checked.wav"
            given.write_bytes(data)
            seconds, notes = own_voice.prepare(given, kept)
            words = own_voice.transcribe(kept)
            self.recording = kept.read_bytes()
            return {"seconds": round(seconds), "notes": notes, "words": words}

    def add(self, request: dict) -> dict:
        name = re.sub(r"[^a-z0-9]+", "-", str(request.get("name", "")).lower()).strip("-")
        words = str(request.get("words", "")).strip()
        if not name:
            raise YolinError("Give the voice a name")
        if not words:
            raise YolinError("Write what the recording says")
        with self.lock, tempfile.TemporaryDirectory() as folder:
            if not self.recording:
                raise YolinError("Choose a recording first")
            kept = Path(folder) / "checked.wav"
            kept.write_bytes(self.recording)
            own_voice.add(name, str(kept), words, request.get("permission") is True)
            self.recording = None
        return {**self.listed(), "added": name}


class NarrationPanel:
    """The user's own narration, recorded scene by scene or as one file."""

    def __init__(self, project: Path, saver, voices: VoiceMenu):
        self.project = project
        self.saver = saver
        self.voices = voices
        self.lock = threading.Lock()

    def listed(self, _=None) -> dict:
        return {**narration.listed(self.project), "possible": own_voice.is_possible(),
                "ready": own_voice.is_ready("listener"), "setup": self.voices.setup}

    def check(self) -> None:
        if self.saver.state["running"]:
            raise YolinError("A video is being saved. Change the narration when it's done")

    def receive(self, data: bytes, query: dict) -> dict:
        self.check()
        with self.lock, tempfile.TemporaryDirectory() as temporary:
            given = Path(temporary) / "recording"
            given.write_bytes(data)
            report = narration.receive(self.project, given, query.get("scene"))
        if not storyboard.load(self.project).recorded:
            write(self.project, "recorded", True)
        return {"report": report}

    def remove(self, request: dict) -> dict:
        self.check()
        with self.lock:
            narration.remove(self.project, request.get("scene"))
        if not narration.index(self.project) and storyboard.load(self.project).recorded:
            write(self.project, "recorded", False)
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
