"""Save one or more versions of a video, check them, and make what goes with them.

The render command and the preview's panel both use this.
"""

import json
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from yolin import YolinError, presets, publish, record, review
from yolin.choose import BrandMenu, MusicMenu, NarrationPanel, VoiceMenu
from yolin.record import Options

NOT_CHECKED = "Only whole videos with sound and a background are checked, so look through this one yourself"


class Stopped(Exception):
    """Whoever asked for the video doesn't want it any more."""


@dataclass
class Job:
    options: Options
    extras: bool = False


@dataclass
class Result:
    name: str | None  # the preset's
    files: list[Path]
    seconds: float = 0
    notes: list[str] = field(default_factory=list)  # what the check found, or what to look at before posting
    picture: Path | None = None  # of what the check found
    extras: bool = False


def plan(names: list[str] | None, chosen: dict, extras: bool = False) -> list[Job]:
    """What to save. Mistakes come up here, before spending time on the first one."""
    names = list(dict.fromkeys(names or [None]))
    return [Job(presets.options(name, chosen), extras or bool(name and presets.find(name).extras)) for name in names]


def run(project: Path, jobs: list[Job], check: bool = True, report=lambda what, job, done, total: None):
    """Do each job, and give its result as soon as it's done."""
    project = project.resolve()
    looks = {}
    for job in jobs:
        started = time.time()
        files = record.render(project, job.options, lambda done, total: report("Recording", job, done, total))
        result = Result(job.options.name, files, time.time() - started)
        if check and record.reviewable(project, files[0]):
            report("Checking", job, 0, 0)
            result.notes = review.run(project)
            sheet = project / "out" / "review" / f"{files[0].stem}.png"
            if len(result.notes) > 1 and sheet.is_file():
                result.picture = sheet
        elif check:
            result.notes = [NOT_CHECKED]
        if job.extras:
            looks[(job.options.theme, job.options.shape)] = job
        yield result
    if looks:
        together = Result(None, [], extras=True)
        for look, job in looks.items():
            report("Making the extras", job, 0, 0)
            files, notes = publish.run(project, *look)
            together.files = list(dict.fromkeys([*together.files, *files]))
            together.notes = list(dict.fromkeys([*together.notes, *notes]))
        yield together


class Saver:
    """Saves videos in the background for the preview, one request at a time."""

    def __init__(self, project: Path, busy: threading.Lock):
        self.project = project
        self.busy = busy  # held while anything writes the project's cache
        self.state = {"running": False, "stopping": False, "step": "", "done": 0, "total": 0, "results": [], "error": None}
        self.starting = threading.Lock()
        self.thread = None
        self.stop_asked = False
        music, brands, voices = MusicMenu(project, self), BrandMenu(project, self), VoiceMenu(project, self)
        narrated = NarrationPanel(project, self, voices)
        self.actions = {"/save": self.start, "/save/stop": lambda _: self.stop(), "/save/reveal": lambda _: self.reveal(),
                        "/presets": self.keep_preset, "/music": music.choose, "/brand": brands.choose, "/brand/show": brands.show, "/brand/save": brands.save, "/voice": voices.choose,
                        "/voice/setup": voices.download, "/voice/add": voices.add, "/voice/open": voices.open_page, "/voice/remove": voices.remove,
                        "/narration/remove": narrated.remove}
        self.voices = voices
        self.uploads = {"/brand/logo": brands.receive, "/voice/recording": voices.receive, "/narration/recording": narrated.receive}
        self.views = {"/presets": self.presets, "/music": music.listed, "/brand": brands.listed, "/voice": voices.listed, "/narration": narrated.listed}

    def presets(self, _=None) -> dict:
        return {"presets": presets.listed()}

    def keep_preset(self, request: dict) -> dict:
        presets.save(str(request.get("name", "")), checked(request.get("choices") or {}))
        return self.presets()

    def start(self, request: dict) -> None:
        jobs = self.read(request)
        with self.starting:
            if self.state["running"]:
                raise YolinError("Another video is being saved. Wait for it, or stop it first")
            self.stop_asked = False
            self.state = {"running": True, "stopping": False, "step": "Getting ready", "done": 0, "total": 0,
                          "results": [], "error": None}
            self.thread = threading.Thread(target=self.work, args=(jobs,), daemon=True)
            self.thread.start()

    def read(self, request: dict) -> list[Job]:
        """Check what the page asked for the same way as a preset, since anything could be in it."""
        names, part = request.get("presets") or [], request.get("part") or {}
        chosen = checked(request.get("choices") or {}).choices()
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise YolinError("Choose presets by their names")
        numbers = [part.get("start"), part.get("end")]
        if not isinstance(part.get("scene"), str | None) or any(type(n) not in (int, float, type(None)) for n in numbers):
            raise YolinError("Choose a scene, or a part from one time to another")
        jobs = plan(names, {**chosen, "scene": part.get("scene"), "start": numbers[0], "end": numbers[1]},
                    bool(request.get("extras")))
        try:
            current = json.loads((self.project / "cache" / "timeline.json").read_text())
        except FileNotFoundError:
            return jobs  # it's built before saving
        for job in jobs:
            job.options.part(current)
        return jobs

    def work(self, jobs: list[Job]) -> None:
        def report(what, job, done, total):
            if self.stop_asked:
                raise Stopped
            which = f" {job.options.name} ({jobs.index(job) + 1} of {len(jobs)})" if len(jobs) > 1 and what != "Making the extras" else ""
            self.state = {**self.state, "step": what + which, "done": done, "total": total}

        try:
            with self.busy:
                for result in run(self.project, jobs, report=report):
                    self.state = {**self.state, "results": [*self.state["results"], self.describe(result)]}
        except Stopped:
            self.state = {**self.state, "error": "Stopped"}
        except YolinError as error:
            self.state = {**self.state, "error": str(error)}
        except Exception as error:  # keep the preview alive and show what happened
            traceback.print_exc()
            self.state = {**self.state, "error": f"Unexpected problem: {error}"}
        finally:
            self.state = {**self.state, "running": False, "stopping": False, "step": ""}

    def describe(self, result: Result) -> dict:
        def where(path):
            return str(path.relative_to(self.project))
        return {"name": result.name, "extras": result.extras, "seconds": round(result.seconds), "notes": result.notes,
                "files": [{"path": where(f), "size": f.stat().st_size} for f in result.files],
                "picture": where(result.picture) if result.picture else None}

    def stop(self) -> None:
        if self.state["running"]:
            self.stop_asked = True
            self.state = {**self.state, "stopping": True}

    def finish(self) -> None:
        """Stop, and wait until nothing is left half done."""
        self.stop()
        if self.thread:
            self.thread.join(10)

    def reveal(self) -> None:
        """Open the folder with the saved files."""
        out = self.project / "out"
        if sys.platform != "darwin" or not out.is_dir():
            raise YolinError(f"The files are in {out}")
        subprocess.run(["open", str(out)], check=False)


def checked(choices: dict) -> presets.Preset:
    try:
        return presets.Preset.model_validate(choices)
    except ValidationError as error:
        first = error.errors()[0]
        raise YolinError(f"{'.'.join(map(str, first['loc'])) or 'choices'}: {first['msg'].removeprefix('Value error, ')}") from None
