"""Check a saved video for cut-off text, private details and problems with its timing."""

import json
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from yolin import YolinError, frames, inspect, media, ocr, timeline as timelines
from yolin.server import Server
from yolin.shapes import SHAPES

QUIET = 10.0  # seconds with nothing new on screen, apart from captions
FAST = 22  # characters a second, more than most people can read
SHORT = 1.0  # seconds something needs on screen before its scene ends
LATE = 0.08  # seconds the sound can be off
SOUND = 8000  # samples a second, enough to compare sound
MOST_READ = 150  # pictures to read the text in

PRIVATE = {
    "an email address": r"[\w.+-]+@(?!example\.)[\w-]+(?:\.[\w-]+)+",
    "a key or token": r"\b(?:sk|pk|rk)[-_][\w-]{16,}|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\bAKIA[0-9A-Z]{12,}"
                      r"|\bAIza[\w-]{20,}|\bxox[abprs]-[\w-]{10,}|\beyJ[\w-]{15,}|BEGIN [A-Z ]*PRIVATE KEY",
    "a password": r"(?i)\b(?:password|passwd|secret|api[ _-]?key|token)\b\s*[:=]\s*[\"']?[^\s\"'•*.]{6,}",
    "a phone number": r"(?<![\w.])(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\) ?|\d{3}[ .-])(?!555)\d{3}[ .-]\d{4}(?![\w.])",
    "a card number": r"(?<!\d)(?:\d{4}[ -]){3}\d{4}(?!\d)",
    "a private network address": r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2}(?![\d.])",
    "a home folder with a name": r"/(?:Users|home)/(?!you\b|me\b|user\b|name\b|username\b)[\w.-]+",
}


@dataclass
class Finding:
    at: float
    message: str
    boxes: list[tuple] = field(default_factory=list)  # left, top, right, bottom, as fractions
    sure: bool = True


def is_card(number: str) -> bool:
    """Whether the last digit is the one a real card number would have (the Luhn check)."""
    digits = [int(d) for d in number if d.isdigit()][::-1]
    return sum(digits[::2] + [sum(divmod(2 * d, 10)) for d in digits[1::2]]) % 10 == 0


def private_details(text: str, names: list[str]) -> list[tuple[str, str]]:
    """What in some text may be private: the kind, and the words themselves."""
    found, taken = [], []
    for kind, pattern in PRIVATE.items():
        for m in re.finditer(pattern, text):
            # "api_key = sk-..." is one thing, not two.
            if (kind != "a card number" or is_card(m.group())) and not any(m.start() < b and a < m.end() for a, b in taken):
                found.append((kind, m.group()))
                taken.append(m.span())
    # Text in a picture comes in pieces, so spaces and line breaks don't count in names.
    squeezed = re.sub(r"\s+", "", text).casefold()
    return found + [("a name you asked to hide", n) for n in names if re.sub(r"\s+", "", n).casefold() in squeezed]


def mask(words: str) -> str:
    return words[:4] + "…" if len(words) > 4 else words


def shorten(words: str) -> str:
    return words if len(words) <= 60 else words[:57] + "…"


def layout(project: Path, saved: dict) -> list[Finding]:
    """Look at the text in every scene once it has settled."""
    from playwright.sync_api import Error, sync_playwright

    timeline, shape = saved["timeline"], SHAPES[saved["shape"]]
    server = Server(project)
    server.start()
    found, seen, read = [], set(), {}
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": shape.width, "height": shape.height})
            page.goto(f"{server.url}/runtime/stage.html?theme={saved['theme']}&shape={saved['shape']}"
                      f"&captions={int(saved['captions'])}")
            page.evaluate("""async () => {
                window.yolin = await window.yolinReady;
                window.layout = await import("/runtime/layout.js");
            }""")
            for scene in timeline["scenes"]:
                spoken = [(s["start"] + s["end"]) / 2 for s in scene["sentences"]]
                settled = [t for t in {*spoken, *frames.moments(scene)} if t > scene["start"] + frames.SETTLE]
                for t in sorted(settled):
                    page.evaluate("t => window.yolin.seek(t)", t)
                    result = page.evaluate("window.layout.inspect(document.getElementById('stage'))")
                    for problem in result["problems"]:
                        key = (scene["id"], problem["kind"], problem["text"])
                        if key in seen:
                            continue
                        seen.add(key)
                        words = shorten(problem["text"])
                        message = {"cut": f"'{words}' is cut off", "covered": f"'{words}' is behind the caption",
                                   "small": f"'{words}' is very small",
                                   "tall-caption": f"The caption takes more than two lines: '{words}'"}[problem["kind"]]
                        found.append(Finding(t, message, [tuple(problem["box"])]))
                for picture in result["pictures"]:  # how the scene ends
                    if cut := cut_words(project, picture, read):
                        found.append(Finding(t, f"The edge of the picture cuts {len(cut)} lines of text in it, such as "
                                                f"'{shorten(cut[0][0])}'", [box for _, box in cut], sure=False))
            browser.close()
    except Error as error:
        raise YolinError(f"The browser couldn't show the video: {error.message}") from None
    finally:
        server.shutdown()
        server.server_close()
    return found


def cut_words(project: Path, picture: dict, read: dict) -> list[tuple[str, tuple]]:
    """Lines inside a zoomed picture that its frame cuts through, and where they are on screen."""
    if not picture["src"] or not ocr.available():
        return []
    path = project / picture["src"].split("?")[0].removeprefix("/project/")
    if path not in read:
        read[path] = ocr.read(path)
    left, top, right, bottom = picture["part"]
    x0, y0, x1, y1 = picture["box"]
    cut = []
    for line in read[path]:
        a, b, c, d = line.x, line.y, line.x + line.width, line.y + line.height
        wide = max(0.0, min(c, right) - max(a, left)) / line.width
        high = max(0.0, min(d, bottom) - max(b, top)) / line.height
        if (wide > 0.1 and 0.2 < high < 0.8) or (high > 0.5 and 0.05 < wide < 0.95):
            across, down = (x1 - x0) / (right - left), (y1 - y0) / (bottom - top)
            cut.append((line.text, (x0 + (max(a, left) - left) * across, y0 + (max(b, top) - top) * down,
                                    x0 + (min(c, right) - left) * across, y0 + (min(d, bottom) - top) * down)))
    return cut


def to_read(pictures: np.ndarray, rate: float) -> list[int]:
    """The frames to read: each time something different has settled, and now and then while it moves."""
    chosen = [0]
    for n in range(1, len(pictures)):
        if inspect.difference(pictures[chosen[-1]], pictures[n]) < inspect.NOTICEABLE / 4:
            continue
        settled = inspect.difference(pictures[n - 1], pictures[n]) < inspect.NOTICEABLE / 4
        if settled or n - chosen[-1] >= rate:
            chosen.append(n)
    if len(chosen) > MOST_READ:
        chosen = [chosen[i] for i in np.linspace(0, len(chosen) - 1, MOST_READ).round().astype(int)]
    return chosen


def images(project: Path, used) -> list[Path]:
    """The still pictures a scene shows, which its props describe by themselves or by name."""
    if not isinstance(used, dict):
        return []
    each = [used] if "src" in used else used.values()
    return [project / m["src"].split("?")[0].removeprefix("/project/") for m in each if m["kind"] == "image"]


def privacy(project: Path, video: Path, saved: dict, names: list[str], pictures: np.ndarray, rate: float) -> list[Finding]:
    """Read the text in the saved video itself, since that's what people will see."""
    found, seen = [], set()

    def note(t, kind, words, boxes=()):
        # The same words can be read a little differently each time, mostly at the end.
        key = (kind, re.sub(r"\s+", "", words).casefold()[:10])
        if key not in seen:
            seen.add(key)
            found.append(Finding(t, f"{kind[0].upper()}{kind[1:]}: '{words if 'name you' in kind else mask(words)}'", list(boxes)))

    def search(t, path, show=True):
        lines = ocr.read(path)
        for kind, words in private_details("\n".join(line.text for line in lines), names):
            first = re.sub(r"\s+", "", words).casefold()
            note(t, kind, words, [(n.x, n.y, n.x + n.width, n.y + n.height) for n in lines
                                  if show and first in re.sub(r"\s+", "", n.text).casefold()])

    if ocr.available():
        times = [n / rate for n in to_read(pictures, rate)]
        with tempfile.TemporaryDirectory() as folder:
            for t, path in zip(times, stills(video, times, saved["fps"], Path(folder))):
                search(t, path)
        # Small text is easier to read in the pictures themselves, with their blurs.
        for scene in saved["timeline"]["scenes"]:
            for path in images(project, scene["props"].get("media")):
                search(scene["end"] - 0.6, path, show=False)
    for scene in saved["timeline"]["scenes"]:
        for sentence in scene["sentences"]:
            for kind, words in private_details(sentence["text"], names):
                note(sentence["start"], kind, words)
    return found


def either(frames: list[int]) -> str:
    """An FFmpeg expression for any of some frames. FFmpeg refuses a long flat list, so it's nested."""
    if len(frames) == 1:
        return f"eq(n\\,{frames[0]})"
    half = len(frames) // 2
    return f"({either(frames[:half])}+{either(frames[half:])})"


def stills(video: Path, times: list[float], fps: int, folder: Path) -> list[Path]:
    """Full-size pictures of a video at some times."""
    wanted = sorted({round(t * fps) for t in times})
    media.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-an", "-vf", f"select='{either(wanted)}'",
               "-fps_mode", "passthrough", "-q:v", "2", f"{folder}/%04d.jpg"])
    files = dict(zip(wanted, sorted(folder.glob("*.jpg"))))
    return [files[min(files, key=lambda n: abs(n - round(t * fps)))] for t in times]


def pace(saved: dict, pictures: np.ndarray, rate: float) -> list[Finding]:
    """Captions that go by too fast, things that barely show, and stretches where nothing happens."""
    timeline, shape = saved["timeline"], SHAPES[saved["shape"]]
    found = []
    for scene in timeline["scenes"]:
        for sentence in scene["sentences"]:
            speed = len(sentence["text"]) / max(sentence["end"] - sentence["start"], 0.1)
            if speed > FAST:
                found.append(Finding(sentence["start"], f"The caption goes by too fast to read: '{shorten(sentence['text'])}'"))
            if sentence["cue"] and scene["end"] - sentence["cueTime"] < SHORT:
                found.append(Finding(max(0, scene["end"] - 0.2), f"What appears on '{sentence['cue']}' is only on screen "
                                     f"for {scene['end'] - sentence['cueTime']:.1f} seconds"))
    above = pictures[:, :round(pictures.shape[1] * (1 - shape.bottom / shape.height))]
    for start, end in inspect.still(above, rate):
        if end - start >= QUIET:
            found.append(Finding((start + end) / 2, f"Nothing new on screen for {end - start:.0f} seconds, "
                                 f"from {inspect.clock(start)} to {inspect.clock(end)}", sure=False))
    return found


def listen(path: Path) -> np.ndarray:
    result = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SOUND),
                             # Keep any silence before the sound starts, which FFmpeg leaves out otherwise.
                             "-af", "aresample=async=1:first_pts=0", "-f", "f32le", "-"], capture_output=True)
    return np.frombuffer(result.stdout, np.float32)


def sound(project: Path, video: Path, saved: dict) -> list[Finding]:
    """Whether the sound is all there, and at the right time."""
    timeline, heard = saved["timeline"], listen(video)
    if not len(heard):
        return [Finding(0, "The video has no sound")]
    found = []
    length = media.probe(video)["duration"]
    if abs(length - timeline["duration"]) > 0.2:
        found.append(Finding(0, f"The video is {length:.1f} seconds long, and should be {timeline['duration']:.1f}"))
    made = listen(project / saved.get("sound", "cache/audio.wav"))
    size = 2 ** int(np.ceil(np.log2(len(heard) + len(made))))
    match = np.fft.irfft(np.fft.rfft(heard, size) * np.conj(np.fft.rfft(made, size)), size)
    late = int(np.argmax(match))
    late = (late - size if late > size / 2 else late) / SOUND
    if abs(late) > LATE:
        found.append(Finding(0, f"The sound is {abs(late):.2f} seconds {'late' if late > 0 else 'early'}"))
    for scene in timeline["scenes"]:
        for sentence in scene["sentences"]:
            part = heard[round(sentence["start"] * SOUND):round(sentence["end"] * SOUND)]
            if not len(part) or np.sqrt(np.mean(part ** 2)) < 0.01:
                found.append(Finding(sentence["start"], f"No voice is heard for '{shorten(sentence['text'])}'"))
    if (np.abs(heard) >= 0.999).mean() > 0.0005:
        found.append(Finding(float(np.argmax(np.abs(heard)) / SOUND), "The sound is so loud that it's distorted"))
    return found


def picture(project: Path, video: Path, saved: dict, found: list[Finding]) -> Path:
    """A sheet with a picture of each finding, and a red box around what it's about."""
    shape = SHAPES[saved["shape"]]
    with tempfile.TemporaryDirectory() as folder:
        shots = []
        for finding, path in zip(found, stills(video, [f.at for f in found], saved["fps"], Path(folder))):
            boxes = []
            for box in finding.boxes[:12]:
                left, top, right, bottom = (min(1, max(0, v)) for v in box)
                boxes.append(f"drawbox={left - 0.004:.4f}*iw:{top - 0.006:.4f}*ih:{right - left + 0.008:.4f}*iw:"
                             f"{bottom - top + 0.012:.4f}*ih:red:t=5")
            scaled = ",".join([f"scale={shape.width}:-2", *boxes, "scale=960:-2" if shape.width > shape.height else "scale=540:-2"])
            shots.append(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-vf", scaled, "-f", "image2pipe",
                                         "-c:v", "png", "-"], check=True, capture_output=True).stdout)
    out = project / "out" / "review"
    out.mkdir(parents=True, exist_ok=True)
    return frames.sheet(out, video.stem, shots, 3 if shape.width > shape.height else 6)


def run(project: Path) -> list[str]:
    """Check the last video saved. Returns what to tell the user."""
    project = project.resolve()
    try:
        saved = json.loads((project / "cache" / "saved.json").read_text())
    except FileNotFoundError:
        raise YolinError("There's no saved video to check yet. Save one with 'yolin render'") from None
    video = project / saved["video"]
    if not video.is_file():
        raise YolinError(f"{saved['video']} isn't there any more. Save it again to check it")
    current = json.loads((project / "cache" / "timeline.json").read_text())
    if not timelines.same_video(current, saved["timeline"]):
        raise YolinError(f"The video has changed since {saved['video']} was saved. Save it again to check it")
    pictures, rate = inspect.look(video, media.probe(video))
    found = [*layout(project, saved), *privacy(project, video, saved, saved["private"], pictures, rate),
             *pace(saved, pictures, rate), *sound(project, video, saved)]
    found.sort(key=lambda f: (not f.sure, f.at))
    lines = [] if ocr.available() else ["The text in pictures wasn't read, because that needs a Mac"]
    if not found:
        return [f"Checked {video.name}: nothing found", *lines]
    lines.insert(0, f"Checked {video.name}: {len(found)} thing{'s' * (len(found) > 1)} to look at")
    scenes = saved["timeline"]["scenes"]
    for n, finding in enumerate(found, 1):
        scene = next(s["id"] for s in reversed(scenes) if finding.at >= s["start"])
        lines.append(f"  {n}. {inspect.clock(finding.at)}, {scene}: {finding.message}{'' if finding.sure else ' (may be fine)'}")
    return [*lines, f"  Saved {picture(project, video, saved, found)}"]
