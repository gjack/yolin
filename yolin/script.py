"""The script: what the user reads, changes and approves before a video is built.

script.md is ordinary Markdown: the title, a heading for each scene, what's on screen in
plain words, and the narration as quotes, with one sentence on each line.
"""

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from yolin import YolinError, storyboard, timeline

# How long the voice takes, measured on the narration of the examples.
SENTENCE = 0.26  # seconds, whatever the sentence
LETTER = 0.051  # seconds more for each character
CAPTION = 90  # characters that fit comfortably in a caption
BLANK = re.compile(r"(?<!\w)\[[^\[\]]+\](?!\()")  # what a template leaves to fill in, but not a link or code
LENGTH = re.compile(r"^\*About .+, \d+ scenes?\*$")


@dataclass
class Scene:
    name: str
    shows: list[str] = field(default_factory=list)
    sentences: list[str] = field(default_factory=list)

    @property
    def seconds(self) -> float:
        speech = sum(SENTENCE + LETTER * len(s) for s in self.sentences)
        return speech + timeline.SENTENCE_GAP * (len(self.sentences) - 1)


@dataclass
class Script:
    title: str
    scenes: list[Scene]

    @property
    def seconds(self) -> float:
        between = timeline.SCENE_GAP * (len(self.scenes) - 1)
        return timeline.LEAD_IN + sum(s.seconds for s in self.scenes) + between + timeline.TAIL


def read(text: str) -> Script:
    title, scenes, code = "", [], False
    for line in text.splitlines():
        line = line.strip()
        fence = line.startswith("```")
        code ^= fence
        if not code and not fence:
            if line.startswith("# ") and not title:
                title = line[2:].strip()
                continue
            if line.startswith("## "):
                scenes.append(Scene(line[3:].strip()))
                continue
            if line.startswith(">"):
                if not scenes:
                    raise YolinError("script.md has narration before its first scene. Start each scene with '## '")
                if words := line[1:].strip():
                    scenes[-1].sentences.append(words)
                continue
        if scenes and line:
            scenes[-1].shows.append(line)
    problems = [] if title else ["it needs a title, on a line that starts with '# '"]
    problems += [] if scenes else ["it needs scenes, each starting with '## '"]
    for scene in scenes:
        if not scene.sentences:
            problems.append(f"'{scene.name}' has no narration, which goes on lines that start with '> '")
        if not scene.shows:
            problems.append(f"'{scene.name}' doesn't say what's on screen")
    if problems:
        raise YolinError("script.md needs fixing:\n" + "\n".join(f"  {p}" for p in problems))
    return Script(title, scenes)


def load(project: Path) -> Script:
    try:
        return read((project / "script.md").read_text())
    except FileNotFoundError:
        raise YolinError(f"No script.md in {project}") from None
    except UnicodeDecodeError:
        raise YolinError("script.md isn't plain text") from None


def spell(seconds: float) -> str:
    """A length in words, no more exact than an estimate can be."""
    seconds = max(5, round(seconds / 5) * 5)
    minutes, rest = divmod(seconds, 60)
    parts = [f"{minutes} minute{'s' * (minutes > 1)}"] if minutes else []
    return " ".join(parts + ([f"{rest} seconds"] if rest else []))


def write_length(project: Path, script: Script) -> str:
    """Put the estimated length under the title, and change nothing else in the file."""
    count = len(script.scenes)
    length = f"*About {spell(script.seconds)}, {count} scene{'s' * (count > 1)}*"
    path = project / "script.md"
    lines = path.read_text().split("\n")
    title = next(n for n, line in enumerate(lines) if line.strip().startswith("# "))
    old = next((n for n in range(title + 1, len(lines)) if lines[n].strip()), None)
    if old is not None and LENGTH.match(lines[old].strip()):
        lines[old] = length
    else:
        lines[title + 1:title + 1] = ["", length]
    if (text := "\n".join(lines)) != path.read_text():
        path.write_text(text)
    return length.strip("*")


def differences(script: Script, board: storyboard.Storyboard) -> list[str]:
    """Where the storyboard's narration isn't what the script says.

    Line breaks don't count, so a long sentence can become two captions."""
    approved = [w for s in script.scenes for x in s.sentences for w in x.split()]
    built = [(w, s.id) for s in board.scenes for x in s.sentences for w in x.text.split()]
    found = []
    for kind, a, b, c, d in SequenceMatcher(None, approved, [w for w, _ in built], autojunk=False).get_opcodes():
        if kind == "equal":
            continue
        # A word on each side shows where it is.
        before = approved[a - 1:a] if a else []
        after = approved[b:b + 1]
        scene = built[min(c, len(built) - 1)][1]
        old, new = (" ".join([*before, *words, *after]) for words in (approved[a:b], [w for w, _ in built[c:d]]))
        found.append(f"{scene}: the script says '{old}', the storyboard says '{new}'")
    return found


def describe(project: Path) -> list[str]:
    script = load(project)
    lines = [f"'{script.title}': {write_length(project, script).replace('About', 'about')}"]
    lines += [f"  {n}. {s.name}: {s.seconds:.0f} seconds" for n, s in enumerate(script.scenes, 1)]
    lines += [f"  Long for one caption ({len(x)} characters): {x}"
              for s in script.scenes for x in s.sentences if len(x) > CAPTION]
    if left := blanks(script):
        lines += ["Still to fill in:", *(f"  {line}" for line in left)]
    return lines + compare(project)


def blanks(script: Script) -> list[str]:
    """What's still in brackets, in the title and the narration."""
    return [text for text in (script.title, *(x for s in script.scenes for x in s.sentences)) if BLANK.search(text)]


def compare(project: Path) -> list[str]:
    """Check a storyboard against the script, when a project has both."""
    if not (project / "script.md").is_file() or not (project / "storyboard.json").is_file():
        return []
    if not storyboard.started(project):
        return ["The storyboard has no scenes yet"]
    found = differences(load(project), storyboard.load(project))
    if not found:
        return ["The narration is the same as in script.md"]
    return ["The narration isn't the same as in script.md:", *(f"  {line}" for line in found)]
