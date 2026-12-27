"""Scenes written for one video: small scripts in the project's scenes folder."""

import re
from pathlib import Path

from yolin import YolinError, media

# The preview and the recorder show moments in any order, and in several browsers at once,
# so a scene has to depend only on the time it's given.
REFUSED = (
    (r"\bMath\.random\b", "Math.random gives each browser something different. Use random(seed) from parts.js"),
    (r"\bnew Date\b|\bDate\.now\b|\bperformance\.now\b", "the clock isn't the time in the video. Use the t given to onFrame"),
    (r"\b(setTimeout|setInterval|requestAnimationFrame)\b", "timers don't follow the video. Use onFrame or tween"),
    (r"\.animate\(|\bstyle\.(transition|animation)|@keyframes|<animate",
     "browser animations don't follow the video. Use onFrame or tween"),
    (r"https?://(?!www\.w3\.org/)", "scenes can't load anything from the web. Put files in inputs"),
)


def without_comments(script: str) -> str:
    script = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), script, flags=re.S)
    return re.sub(r"^\s*//.*$", "", script, flags=re.M)


def check(project: Path) -> None:
    """Refuse anything that would make the saved video differ from the preview."""
    for path in sorted((project / "scenes").rglob("*.js")):
        script = without_comments(path.read_text(encoding="utf-8"))
        for pattern, reason in REFUSED:
            if found := re.search(pattern, script):
                line = script.count("\n", 0, found.start()) + 1
                raise YolinError(f"{path.relative_to(project)}, line {line}: {reason}.")


def find(project: Path, name: str) -> Path:
    path = (project / name).resolve()
    if not path.is_relative_to(project / "scenes") or path.suffix != ".js":
        raise YolinError(f"'{name}' must be a .js file inside the project's scenes folder")
    if not path.is_file():
        raise YolinError(f"Can't find '{name}' in {project}")
    return path


def prepare(project: Path, props: dict, blur: dict) -> dict:
    path = find(project, props["file"])
    check(project)
    return {"src": f"/project/{path.relative_to(project)}", "data": props["data"],
            "media": {key: media.prepare(project, name, blur) for key, name in props["media"].items()}}


def check_cues(project: Path, name: str, cues: set[str]) -> None:
    """A cue the script never mentions is probably a typo. item-1, item-2... come from a helper."""
    script = without_comments(find(project, name).read_text(encoding="utf-8"))
    for cue in sorted(cues):
        if not re.fullmatch(r"item-\d+", cue) and not re.search(rf"""["'`]{re.escape(cue)}["'`]""", script):
            raise YolinError(f"{name} never uses the cue '{cue}'")
