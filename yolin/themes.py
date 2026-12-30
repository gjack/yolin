"""The looks a video can have: the ones that come with Yolin, and the user's own."""

import re
from pathlib import Path
from typing import Annotated

import numpy as np
from pydantic import AfterValidator

from yolin import RUNTIME, YolinError

BUILT_IN = ("midnight", "daylight", "paper", "mono", "aurora", "slate", "starry-night")
FOLDER = Path.home() / ".config" / "yolin" / "themes"  # the user's own, for all their videos

# What has to be readable on what, and the least contrast it needs. Large text and shapes need less.
READABLE = (
    ("text", "background", 7), ("muted", "background", 4.5), ("accent", "background", 3),
    ("text", "surface", 7), ("muted", "surface", 4.5),
    ("highlight-text", "highlight", 4.5), ("caption-text", "caption-background", 7), ("text", "marker", 4.5),
    ("on-chart-1", "chart-1", 3), ("on-chart", "chart-2", 3), ("on-chart", "chart-3", 3), ("on-chart", "chart-4", 3),
    *((f"chart-{n}", "background", 2) for n in range(1, 5)),
    ("on-good", "good", 3), ("on-bad", "bad", 3), ("text", "code-background", 7),
    *((f"code-{part}", "code-background", 4) for part in ("keyword", "string", "number", "comment", "function", "type")),
)
# How different two chart colors have to look, on a scale where black and white are 100 apart.
# Neighbors matter most, since charts use the colors in order.
APART, FAR_APART = 8, 3
# How colors look without red or green cones (Machado and others, 2009), for linear RGB
BLIND = {
    "usually": np.eye(3),
    "to people who don't see red": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]),
    "to people who don't see green": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]),
}


def own() -> list[str]:
    return sorted(f.stem for f in FOLDER.glob("*.css") if f.stem not in BUILT_IN)


def names() -> list[str]:
    return [*BUILT_IN, *own()]


def path(name: str) -> Path:
    return (RUNTIME / "themes" if name in BUILT_IN else FOLDER) / f"{name}.css"


def known(name: str) -> str:
    if name not in names():
        raise ValueError(f"there's no theme called '{name}' (there's {', '.join(names())})")
    if name not in BUILT_IN:
        check_css(path(name).read_text(encoding="utf-8"), path(name).name)
    return name


Theme = Annotated[str, AfterValidator(known)]


def css(name: str) -> str:
    """The styles of one of the user's own. Anything it leaves out comes from midnight."""
    return path("midnight").read_text(encoding="utf-8") + path(name).read_text(encoding="utf-8")


def check_css(text: str, file: str) -> None:
    """Refuse styles that can't be recorded."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    if re.search(r"(?<![\w-])(animation|transition)[\w-]*\s*:|@keyframes", text):
        raise YolinError(
            f"{file} can't use CSS animations or transitions, because they wouldn't match "
            "between the preview and the saved video. Use cues in the storyboard instead."
        )
    if re.search(r"@import|url\(\s*['\"]?\s*(https?:)?//", text, re.I):
        raise YolinError(f"{file} can't load anything from the web. Put files in inputs instead.")


def variables(text: str) -> dict[str, str]:
    return dict(re.findall(r"--([\w-]+)\s*:\s*([^;}]+)", re.sub(r"/\*.*?\*/", "", text, flags=re.S)))


def start(name: str, base: str) -> Path:
    """Make a theme to change, as a copy of another."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise YolinError("A theme's name can only have lowercase letters, numbers and dashes")
    if name in names():
        raise YolinError(f"There's already a theme called '{name}'")
    if base not in names():
        raise YolinError(f"There's no theme called '{base}' (there's {', '.join(names())})")
    FOLDER.mkdir(parents=True, exist_ok=True)
    path(name).write_text(path(base).read_text(encoding="utf-8"), encoding="utf-8")
    return path(name)


def remove(name: str) -> None:
    from yolin import presets

    if name in BUILT_IN:
        raise YolinError(f"'{name}' comes with Yolin, so it can't be removed")
    if name not in own():
        raise YolinError(f"There's no theme called '{name}'")
    if used := [preset for preset, choices in presets.own().items() if choices.theme == name]:
        raise YolinError(f"The preset '{used[0]}' uses '{name}', so remove or change the preset first")
    path(name).unlink()


# --- Whether it can be read ---------------------------------------------------------------


def linear(color: np.ndarray) -> np.ndarray:
    color = np.asarray(color, float) / 255
    return np.where(color <= 0.04045, color / 12.92, ((color + 0.055) / 1.055) ** 2.4)


def contrast(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """From 1, for the same color, to 21, for black on white (WCAG)."""
    a, b = (linear(c) @ [0.2126, 0.7152, 0.0722] + 0.05 for c in (first, second))
    return np.maximum(a, b) / np.minimum(a, b)


def difference(first: np.ndarray, second: np.ndarray, sight: np.ndarray) -> float:
    """How different two colors look (their distance in OKLab, times 100)."""
    def lab(color):
        r, g, b = np.clip(sight @ linear(color), 0, 1)
        lms = np.cbrt([0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
                       0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
                       0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b])
        return np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                         [1.9779984951, -2.4285922050, 0.4505937099],
                         [0.0259040371, 0.7827717662, -0.8086757660]]) @ lms
    return float(np.linalg.norm(lab(first) - lab(second)) * 100)


def measure(text: str) -> tuple[dict[str, np.ndarray], np.ndarray, list[str]]:
    """Every color as the browser shows it, the colors in the background, and fonts that aren't on this Mac."""
    from playwright.sync_api import sync_playwright

    from yolin.frames import pixels

    colors = sorted({name for pair in READABLE for name in pair[:2]} - {"background"})
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 960, "height": 540})
        page.set_content(f"<style>{text}\nhtml {{ height: 100%; background: var(--background) }} body {{ margin: 0 }}</style><i></i>")
        behind = pixels(page.screenshot(type="png")).astype(float)
        found, missing = page.evaluate("""names => {
            const el = document.querySelector("i"), pen = document.createElement("canvas").getContext("2d");
            const colors = names.map((name) => {
                el.style.color = "";
                el.style.color = `var(--${name})`;
                pen.clearRect(0, 0, 1, 1);
                pen.fillStyle = getComputedStyle(el).color;
                pen.fillRect(0, 0, 1, 1);
                return [...pen.getImageData(0, 0, 1, 1).data];
            });
            const width = (font) => { pen.font = `72px ${font}`; return pen.measureText("Mamma mia, 0123 fijl?").width; };
            const generic = /^(serif|sans-serif|monospace|system-ui|ui-[a-z-]+|-apple-system|BlinkMacSystemFont)$/;
            const missing = ["font", "heading-font", "code-font"].map((name) => {
                el.style.fontFamily = `var(--${name})`;
                return getComputedStyle(el).fontFamily.split(",")[0].trim();
            }).filter((font) => !generic.test(font) && ["serif", "monospace"].every((other) => width(`${font}, ${other}`) === width(other)));
            return [colors, [...new Set(missing)]];
        }""", colors)
        browser.close()
    middle = behind.mean(axis=0)
    # What's see-through is mixed with the background.
    mixed = {name: np.array(c[:3]) * c[3] / 255 + middle * (1 - c[3] / 255) for name, c in zip(colors, found)}
    return mixed, behind, missing


def check(name: str) -> list[str]:
    """What may be hard to read or tell apart in a theme."""
    if name not in names():
        raise YolinError(f"There's no theme called '{name}' (there's {', '.join(names())})")
    text = path(name).read_text(encoding="utf-8")
    check_css(text, path(name).name)
    notes = []
    if left_out := [v for v in variables(path("midnight").read_text()) if v not in variables(text)]:
        notes.append(f"Taken from midnight, because it's left out: {', '.join(f'--{v}' for v in left_out)}")
    colors, behind, missing = measure(text if name in BUILT_IN else css(name))
    for front, back, least in READABLE:
        if back == "background":  # nearly the worst place, since it can be a gradient
            found = float(np.percentile(contrast(colors[front], behind), 2))
        else:
            found = float(contrast(colors[front], colors[back]))
        if found < least:
            notes.append(f"--{front} is hard to see on --{back}: the contrast is {found:.1f}, and it needs {least}")
    for a in range(1, 5):
        for b in range(a + 1, 5):
            apart = {who: difference(colors[f"chart-{a}"], colors[f"chart-{b}"], sight) for who, sight in BLIND.items()}
            who = min(apart, key=apart.get)
            if apart[who] < (APART if b == a + 1 else FAR_APART):
                notes.append(f"--chart-{a} and --chart-{b} look alike" + (f" {who}" if who != "usually" else ""))
    notes += [f"The font {font} isn't on this computer, so another one shows instead" for font in missing]
    return notes


def describe() -> list[str]:
    return [*BUILT_IN, *(f"{name} (yours): {path(name)}" for name in own())]
