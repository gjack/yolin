"""What goes with a video when it's posted: a thumbnail, a description with chapters, and a transcript."""

import json
import math
import tempfile
from pathlib import Path

from yolin import YolinError, media, ocr, review, storyboard, timeline as timelines
from yolin.server import Server
from yolin.shapes import SHAPES

# YouTube's limits
LONGEST_TITLE = 100
LONGEST_DESCRIPTION = 5000
FEWEST_CHAPTERS = 3
SHORTEST_CHAPTER = 10  # seconds
LARGEST_THUMBNAIL = 2_000_000  # bytes

READABLE = 56  # the smallest letters in a thumbnail that can be read in a list of videos
STILL = 10  # seconds into the thumbnail's scene, when everything has arrived


def stamp(seconds: int) -> str:
    hours, minutes = seconds // 3600, seconds // 60 % 60
    return f"{hours}:{minutes:02}:{seconds % 60:02}" if hours else f"{minutes}:{seconds % 60:02}"


def chapters(timeline: dict) -> list[tuple[int, str]]:
    """Whole seconds, rounded up so that a link never shows the end of the scene before."""
    return [(math.ceil(scene["start"]), scene["chapter"]) for scene in timeline["scenes"] if scene["chapter"]]


def chapter_problems(timeline: dict) -> list[str]:
    """Why YouTube would ignore the chapters."""
    found = chapters(timeline)
    if not found:
        return ["no scene has a 'chapter'"]
    problems = []
    if found[0][0] != 0:
        problems.append("the first scene needs one")
    if len(found) < FEWEST_CHAPTERS:
        problems.append(f"there are {len(found)}, and it takes at least {FEWEST_CHAPTERS}")
    ends = [start for start, _ in found[1:]] + [math.floor(timeline["duration"])]
    problems += [f"'{name}' lasts {end - start} seconds, and needs at least {SHORTEST_CHAPTER}"
                 for (start, name), end in zip(found, ends) if end - start < SHORTEST_CHAPTER]
    return problems


def description(board: storyboard.Storyboard, timeline: dict) -> str:
    """Plain text, ready to paste."""
    parts = [board.description.strip()] if board.description else []
    if not chapter_problems(timeline):
        parts.append("\n".join(f"{stamp(start)} {name}" for start, name in chapters(timeline)))
    if board.music and board.music.credit:
        parts.append(f"Music: {board.music.credit}")
    return "\n\n".join(parts) + "\n" if parts else ""


def transcript(timeline: dict) -> str:
    """The narration in Markdown: a paragraph for each scene, under its chapter."""
    parts = [f"# {timeline['title']}"]
    for scene in timeline["scenes"]:
        if scene["chapter"]:
            parts.append(f"## {scene['chapter']}")
        parts.append(" ".join(sentence["text"] for sentence in scene["sentences"]))
    return "\n\n".join(parts) + "\n"


def still(project: Path, board: storyboard.Storyboard, shape: str) -> dict:
    """A timeline with only the thumbnail in it. Without one of its own, it's the first scene."""
    chosen = board.thumbnail or board.scenes[0]
    scene = storyboard.Scene.model_construct(id="thumbnail", component=chosen.component, props=chosen.props, effects=[],
                                             chapter=None, transition=None, sounds=False,
                                             sentences=[storyboard.Sentence(text=board.title)])
    made = timelines.arrange(board.model_copy(update={"scenes": [scene]}), [[STILL]])
    made["style"] = storyboard.check_style(project)
    # There are no captions or buttons to leave room for.
    size = SHAPES[shape]
    made["shapes"][shape].update(room=[size.width - 2 * size.side, size.height - 2 * size.top],
                                 padding=[size.top, size.side, size.top])
    return made


def thumbnail(project: Path, board: storyboard.Storyboard, theme: str, shape: str, path: Path) -> list[str]:
    """Save the thumbnail in 4K. Returns what may be wrong with it."""
    from playwright.sync_api import Error, sync_playwright

    size = SHAPES[shape]
    (project / "cache" / "thumbnail.json").write_text(json.dumps(still(project, board, shape)))
    server = Server(project)
    server.start()
    try:
        with sync_playwright() as playwright, tempfile.TemporaryDirectory() as folder:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": size.width, "height": size.height}, device_scale_factor=2)
            page.goto(f"{server.url}/runtime/stage.html?timeline=thumbnail&theme={theme}&shape={shape}&captions=0")
            seen = page.evaluate("""async ([t, readable]) => {
                const yolin = await window.yolinReady;
                await yolin.seek(t);
                return (await import("/runtime/layout.js")).inspect(document.getElementById("stage"), readable);
            }""", [STILL, READABLE])
            shot = Path(folder) / "thumbnail.png"
            page.screenshot(type="png", path=shot)
            browser.close()
            for quality in (2, 4, 7, 11, 16, 24):  # FFmpeg's scale, where lower is better
                media.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(shot), "-q:v", str(quality), str(path)])
                if path.stat().st_size <= LARGEST_THUMBNAIL:
                    break
    except Error as error:
        raise YolinError(f"The browser couldn't show the thumbnail: {error.message}") from None
    finally:
        server.shutdown()
        server.server_close()
    says = {"cut": "is cut off", "small": "is too small to read in a list of videos"}
    return [f"Thumbnail: '{review.shorten(p['text'])}' {says[p['kind']]}" for p in seen["problems"] if p["kind"] in says]


def private(where: str, text: str, names: list[str]) -> list[str]:
    return [f"{where}: {kind}: '{words if 'name you' in kind else review.mask(words)}'"
            for kind, words in review.private_details(text, names)]


def run(project: Path, theme: str | None = None, shape: str | None = None) -> tuple[list[Path], list[str]]:
    """Write everything in out/publish. Returns the files, and what to look at before posting them."""
    project = project.resolve()
    timeline = timelines.build(project)
    board = storyboard.load(project)
    board.prepare(project)
    theme, shape = theme or board.theme, shape or board.shape
    out = project / "out" / "publish"
    out.mkdir(parents=True, exist_ok=True)

    notes = []
    saved = project / "cache" / "saved.json"
    if saved.is_file() and not timelines.same_video(json.loads(saved.read_text())["timeline"], timeline):
        notes.append("The video has changed since it was last saved, so save it again before posting it")
    if len(board.title) > LONGEST_TITLE:
        notes.append(f"The title has {len(board.title)} characters, and YouTube takes {LONGEST_TITLE}")

    # One for each look, when there are several
    look = "_".join(["thumbnail", *([theme] if theme != board.theme else []), *([shape] if shape != board.shape else [])])
    files = [out / f"{look}.jpg"]
    notes += thumbnail(project, board, theme, shape, files[0])
    if ocr.available():
        notes += private("Thumbnail", "\n".join(line.text for line in ocr.read(files[0])), board.private)

    if problems := chapter_problems(timeline):
        notes.append(f"No chapters in the description: {'; '.join(problems)}")
    if board.music and board.music.file and not board.music.credit:
        notes.append(f"{board.music.file} has no credit. Give the music a 'credit' if its license asks for one")
    if not board.description:
        notes.append("The storyboard has no 'description'")
    for name, text in (("description.txt", description(board, timeline)), ("transcript.md", transcript(timeline))):
        path = out / name
        if not text:
            path.unlink(missing_ok=True)  # one from before would be out of date
            continue
        path.write_text(text, encoding="utf-8")
        files.append(path)
        notes += private(name, text, board.private)
        if name == "description.txt":
            if len(text.encode()) > LONGEST_DESCRIPTION:
                notes.append(f"The description is too long for YouTube, which takes {LONGEST_DESCRIPTION} characters")
            if "<" in text or ">" in text:
                notes.append("YouTube doesn't take < or > in a description")
    return files, notes
