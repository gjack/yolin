"""The user's own names, logos and links, for their closing screens. They stay on this computer."""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from yolin import YolinError, media, themes
from yolin.music import MOODS

FOLDER = Path.home() / ".config" / "yolin" / "brands"  # never in the plugin, or in a video's own files
CORNERS = ("top-left", "top-right")  # captions and an app's buttons go at the bottom


class Brand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    logo: str | None = None  # a file next to brand.json
    ring: bool = False  # a thin ring in the theme's color, for a round logo
    message: str | None = Field(None, max_length=120)
    links: list[str] = Field([], max_length=3)
    # The usual choices for a new video. A storyboard says what it uses, so these never change an old one.
    theme: str | None = None
    voice: str | None = Field(None, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    music: Literal[tuple(MOODS)] | None = None
    corner: Literal[CORNERS] | None = None


def names() -> list[str]:
    return sorted(f.parent.name for f in FOLDER.glob("*/brand.json"))


def usual() -> str | None:
    """The one for videos that don't say. With no choice, it's the first."""
    every = names()
    try:
        chosen = (FOLDER / "usual.txt").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        chosen = None
    return chosen if chosen in every else next(iter(every), None)


def make_usual(which: str) -> None:
    known(which)
    write(FOLDER / "usual.txt", which + "\n")


def known(which: str) -> str:
    if which not in names():
        raise YolinError(f"There's no brand called '{which}' ({'there is ' + ', '.join(names()) if names() else 'there are none yet'})")
    return which


def file(which: str) -> Path:
    return FOLDER / which / "brand.json"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(text, encoding="utf-8")
    os.replace(part, path)


def explain(error: Exception) -> str:
    if isinstance(error, ValidationError):
        first = error.errors()[0]
        return f"{'.'.join(map(str, first['loc']))}: {first['msg'].removeprefix('Value error, ')}"
    return str(error)


def load(which: str) -> Brand:
    known(which)
    try:
        return Brand.model_validate(json.loads(file(which).read_text(encoding="utf-8")))
    except ValueError as error:
        raise YolinError(f"{file(which)} needs fixing: {explain(error)}") from None


def needed(what: str, which: str | None) -> str:
    """The brand a video asks for, or the usual one."""
    if not (which := which or usual()):
        raise YolinError(f"{what} needs your name or logo. Create a brand in the preview, or with: yolin brands --name NAME --logo FILE")
    return known(which)


def save(which: str | None, changes: dict) -> str:
    """Make a brand, or change some of its details and keep the rest. An empty text takes one away."""
    changes = {key: value or None if isinstance(value, str) else value for key, value in changes.items()}
    which = which or usual() or re.sub(r"[^a-z0-9]+", "-", (changes.get("name") or "").lower()).strip("-") or "mine"
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", which):
        raise YolinError("What you call a brand can only have lowercase letters, numbers and dashes")
    now = load(which) if which in names() else None
    if not now and not changes.get("name"):
        raise YolinError(f"There's no brand called '{which}' yet. To make it, add --name and the name to show")
    logo = changes.pop("logo") if changes.get("logo") else None
    try:
        brand = Brand.model_validate({**(now.model_dump() if now else {}), **changes})
        if changes.get("theme"):
            themes.known(changes["theme"])
    except ValueError as error:
        raise YolinError(explain(error)) from None
    if logo:
        source = Path(logo).expanduser()
        if not source.is_file():
            raise YolinError(f"Can't find '{logo}'")
        if source.suffix.lower() not in media.IMAGES:
            raise YolinError(f"A logo has to be a picture ({', '.join(sorted(media.IMAGES))})")
        media.probe(source)
        brand.logo = f"logo{source.suffix.lower()}"
        copy = FOLDER / which / brand.logo
        copy.parent.mkdir(parents=True, exist_ok=True)
        if source.resolve() != copy.resolve():
            shutil.copyfile(source, copy)
    first = usual()
    write(file(which), json.dumps(brand.model_dump(exclude_defaults=True), indent=2, ensure_ascii=False) + "\n")
    make_usual(first or which)  # a new one doesn't take over
    return which


def remove(which: str) -> None:
    known(which)
    for path in (file(which), *(FOLDER / which).glob("logo.*")):
        path.unlink()
    if not any((FOLDER / which).iterdir()):  # leave anything else that was put there
        (FOLDER / which).rmdir()


def files() -> list[Path]:
    """What a preview has to watch."""
    return sorted(FOLDER.rglob("*"))


def logo(project: Path, which: str) -> dict | None:
    """Where the page can load the logo from. It gets a copy, since it can only see the video's own files."""
    brand = load(which)
    if not brand.logo:
        return None
    source = FOLDER / which / brand.logo
    if not source.is_file():
        raise YolinError(f"The logo is missing from {source.parent}. Add it again with: yolin brands {which} --logo FILE")
    data = source.read_bytes()
    copy = project / "cache" / "media" / f"logo-{hashlib.sha256(data).hexdigest()[:20]}{source.suffix}"
    if not copy.exists():
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)
    size = media.probe(copy)
    return {"src": f"/project/{copy.relative_to(project)}", "width": size["width"], "height": size["height"], "ring": brand.ring}


def closing(project: Path, props: dict, blur: dict, which: str | None) -> dict:
    """Fill in a closing scene. One with a name of its own takes nothing from the user's brands."""
    if props["name"]:
        shown = media.prepare(project, props["logo"], blur) if props["logo"] else None
        if shown and shown["kind"] != "image":
            raise YolinError("A closing scene's logo has to be a picture")
        return {**props, "logo": shown and {**shown, "ring": False}}
    which = needed("A closing scene without a name", which)
    brand = load(which)
    return {"name": brand.name, "logo": logo(project, which), "links": brand.links if props["links"] is None else props["links"],
            "message": brand.message if props["message"] is None else props["message"]}


def corner(project: Path, place: str, which: str | None) -> dict:
    which = needed("A logo in the corner", which)
    shown = logo(project, which)
    if not shown:
        raise YolinError(f"There's no logo to put in the corner. Add one with: yolin brands {which} --logo FILE")
    return {**shown, "place": place}


def describe() -> list[str]:
    every = names()
    if not every:
        return ["You have no brand yet. Set one up with: yolin brands --name NAME --logo FILE --links ADDRESS"]
    lines = []
    for which in every:
        brand = load(which)
        facts = {"Name": brand.name, "Logo": brand.logo and f"{FOLDER / which / brand.logo}{' (with a ring)' if brand.ring else ''}",
                 "Message": brand.message, "Links": ", ".join(brand.links), "Theme": brand.theme, "Voice": brand.voice,
                 "Music": brand.music, "Logo in the corner": brand.corner}
        lines += [which + (" (the usual one)" if len(every) > 1 and which == usual() else "")]
        lines += [f"  {key}: {value}" for key, value in facts.items() if value]
    return [*lines, f"Kept in {FOLDER}, only on this computer"]
