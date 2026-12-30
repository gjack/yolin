"""Look through a project's inputs: what each file is, and what happens in its clips."""

import subprocess
import tempfile
from pathlib import Path

import numpy as np

from yolin import YolinError, media
from yolin.frames import sheet

MOST = 12  # pictures of one clip
RATE = 5  # how many times a second to look at a clip
LONGEST = 1500  # looks at one clip, so a long one gets fewer a second
WIDTH = 320  # of what's compared
CHANGED = 25  # how much a pixel has to change to count, from 0 to 255
NOTICEABLE = 0.002  # the share of pixels that have to change for a moment to be worth a picture
STILL = 3.0  # seconds without a change that are worth mentioning


def clock(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def difference(first: np.ndarray, second: np.ndarray) -> float:
    """The share of the picture that changed."""
    return float((np.abs(first.astype(np.int16) - second) > CHANGED).mean())


def look(path: Path, size: dict) -> tuple[np.ndarray, float]:
    """Small gray pictures from a clip, and how many there are a second."""
    rate = min(RATE, LONGEST / max(size["duration"], 0.1))
    height = max(2, round(WIDTH * size["height"] / size["width"]))
    command = ["ffmpeg", "-loglevel", "error", "-i", str(path), "-an", "-vf",
               f"fps={rate},scale={WIDTH}:{height}:flags=area,format=gray", "-f", "rawvideo", "-"]
    result = subprocess.run(command, capture_output=True)
    if result.returncode or not result.stdout:
        raise YolinError(f"{path.name} can't be read:\n{result.stderr.decode(errors='replace').strip()[-500:]}")
    return np.frombuffer(result.stdout, np.uint8).reshape(-1, height, WIDTH), rate


def choose(pictures: np.ndarray) -> list[int]:
    """The moments that differ most from each other, with the first and the last."""
    last = len(pictures) - 1
    steps = np.array([difference(a, b) for a, b in zip(pictures, pictures[1:])] or [0.0])
    # Somewhere the picture has settled is clearer than halfway through a change.
    settled = [n for n in range(1, last) if max(steps[n - 1], steps[n]) < NOTICEABLE]
    evenly = np.linspace(0, last, MOST).round().astype(int).tolist()
    left = sorted({*settled, *evenly} - {0, last})
    chosen = [0]
    apart = {n: difference(pictures[0], pictures[n]) for n in [*left, last]}
    if apart.get(last, 0) >= NOTICEABLE:
        chosen.append(last)
        apart = {n: min(d, difference(pictures[last], pictures[n])) for n, d in apart.items()}
    while len(chosen) < MOST and left:
        best = max(left, key=lambda n: apart[n])
        if apart[best] < NOTICEABLE:
            break
        chosen.append(best)
        left.remove(best)
        apart = {n: min(apart[n], difference(pictures[best], pictures[n])) for n in left}
    return sorted(chosen)


def still(pictures: np.ndarray, rate: float) -> list[tuple[float, float]]:
    """The long stretches where nothing changes, in seconds."""
    stretches, start = [], 0
    for n in range(1, len(pictures) + 1):
        if n == len(pictures) or difference(pictures[start], pictures[n]) >= NOTICEABLE / 4:
            if (n - start) / rate >= STILL:
                stretches.append((start / rate, n / rate))
            start = n
    return stretches


def shots(path: Path, chosen: list[int], rate: float) -> list[bytes]:
    """The chosen pictures, large enough to read."""
    wanted = "+".join(f"eq(n\\,{n})" for n in chosen)
    with tempfile.TemporaryDirectory() as folder:
        media.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-an", "-vf",
                   f"fps={rate},select='{wanted}',scale=800:-2:flags=lanczos", "-fps_mode", "passthrough",
                   f"{folder}/%03d.png"])
        return [file.read_bytes() for file in sorted(Path(folder).iterdir())]


def files(project: Path) -> list[Path]:
    folder = project / "inputs"
    found = [f for f in sorted(folder.rglob("*")) if f.is_file() and not f.name.startswith(".")]
    if not found:
        raise YolinError(f"There's nothing in {folder} yet")
    return found


def closely(project: Path, name: str, times: list[float]) -> list[Path]:
    """Save full-size pictures of a clip at chosen times."""
    path = media.find(project, name)
    if path.suffix.lower() not in media.VIDEOS:
        raise YolinError(f"'{name}' isn't a clip, so it has no moments to choose")
    length = media.probe(path)["duration"]
    saved = []
    for t in times:
        if not 0 <= t < length:
            raise YolinError(f"'{name}' is {length:.1f} seconds long, so it has nothing at {t:g}")
        out = place(project, path).with_name(f"{path.stem}_{t:g}s.png")
        # GIFs can't be opened partway through.
        seek = [["-ss", f"{t}"], ["-i", str(path)]]
        order = reversed(seek) if path.suffix.lower() == ".gif" else seek
        media.run(["ffmpeg", "-y", "-loglevel", "error", *(part for pair in order for part in pair),
                   "-frames:v", "1", str(out)])
        if not out.exists():
            raise YolinError(f"'{name}' has no picture at {t:g} seconds")
        saved.append(out)
    return saved


def place(project: Path, path: Path) -> Path:
    """Where pictures of an input go, keeping any folders it's in."""
    out = project / "out" / "inspect" / path.relative_to(project / "inputs")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def describe(project: Path, path: Path) -> list[str]:
    """Lines about one input. For a clip, also save a sheet of its main moments."""
    name, kind = path.relative_to(project), path.suffix.lower()
    if kind in media.SOUNDS:
        try:
            about = media.about_sound(path)
        except YolinError as error:
            return [f"{name}: can't be read. {str(error).splitlines()[-1]}"]
        return [f"{name}: sound, {clock(about.pop('duration'))} long", *(f"  {key}: {value}" for key, value in about.items())]
    if kind not in media.IMAGES | media.VIDEOS:
        try:
            return [f"{name}: text, {len(path.read_text().split())} words"]
        except UnicodeDecodeError:
            return [f"{name}: Yolin can't show this kind of file"]
    try:
        size = media.probe(path)
    except YolinError as error:
        return [f"{name}: can't be read. {str(error).splitlines()[-1]}"]
    line = f"{name}: {size['width']}x{size['height']}"
    if kind in media.IMAGES:
        return [line + (", which may look soft in the video" if size["width"] < 900 else "")]
    pictures, rate = look(path, size)
    chosen = choose(pictures)
    out = sheet(place(project, path).parent, path.name, shots(path, chosen, rate), 3 if size["width"] > size["height"] else 6)
    lines = [f"{line}, {clock(size['duration'])} long" + (", with sound (clips play without it)" if size["sound"] else "")]
    lines += [f"  {i}. {clock(n / rate)}" for i, n in enumerate(chosen, 1)]
    lines += [f"  Nothing changes from {clock(a)} to {clock(b)}" for a, b in still(pictures, rate)]
    return [*lines, f"  Saved {out}"]
