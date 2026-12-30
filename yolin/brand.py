"""The user's own name, logo and links, for their closing screens. They stay on this computer."""

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from yolin import YolinError, media, themes
from yolin.music import MOODS

FOLDER = Path.home() / ".config" / "yolin" / "brand"  # never in the plugin, or in a video's own files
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
    voice: str | None = Field(None, pattern=r"^[a-z]{2}_[a-z]+$")
    music: Literal[tuple(MOODS)] | None = None
    corner: Literal[CORNERS] | None = None


def file() -> Path:
    return FOLDER / "brand.json"


def explain(error: Exception) -> str:
    if isinstance(error, ValidationError):
        first = error.errors()[0]
        return f"{'.'.join(map(str, first['loc']))}: {first['msg'].removeprefix('Value error, ')}"
    return str(error)


def load() -> Brand | None:
    try:
        return Brand.model_validate(json.loads(file().read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None
    except ValueError as error:
        raise YolinError(f"{file()} needs fixing: {explain(error)}") from None


def needed(what: str) -> Brand:
    if not (brand := load()):
        raise YolinError(f"{what} needs your name or logo. Set them up with: yolin brand --name NAME --logo FILE")
    return brand


def save(changes: dict) -> Brand:
    """Change some details and keep the rest. An empty text takes one away."""
    now = load()
    changes = {key: value or None if isinstance(value, str) else value for key, value in changes.items()}
    logo = changes.pop("logo") if changes.get("logo") else None
    try:
        brand = Brand.model_validate({**(now.model_dump() if now else {}), **changes})
        if changes.get("theme"):
            themes.known(changes["theme"])
    except ValueError as error:
        raise YolinError("Your brand needs a name first: yolin brand --name NAME" if not now and not changes.get("name")
                         else explain(error)) from None
    if logo:
        source = Path(logo).expanduser()
        if not source.is_file():
            raise YolinError(f"Can't find '{logo}'")
        if source.suffix.lower() not in media.IMAGES:
            raise YolinError(f"A logo has to be a picture ({', '.join(sorted(media.IMAGES))})")
        media.probe(source)
        brand.logo = f"logo{source.suffix.lower()}"
        FOLDER.mkdir(parents=True, exist_ok=True)
        if source.resolve() != (FOLDER / brand.logo).resolve():
            shutil.copyfile(source, FOLDER / brand.logo)
    FOLDER.mkdir(parents=True, exist_ok=True)
    part = file().with_suffix(".part")
    part.write_text(json.dumps(brand.model_dump(exclude_defaults=True), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(part, file())
    return brand


def files() -> list[Path]:
    """What a preview has to watch."""
    return sorted(FOLDER.glob("*"))


def logo(project: Path, brand: Brand) -> dict | None:
    """Where the page can load the logo from. It gets a copy, since it can only see the video's own files."""
    if not brand.logo:
        return None
    source = FOLDER / brand.logo
    if not source.is_file():
        raise YolinError(f"Your logo is missing from {FOLDER}. Add it again with: yolin brand --logo FILE")
    data = source.read_bytes()
    copy = project / "cache" / "media" / f"logo-{hashlib.sha256(data).hexdigest()[:20]}{source.suffix}"
    if not copy.exists():
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)
    size = media.probe(copy)
    return {"src": f"/project/{copy.relative_to(project)}", "width": size["width"], "height": size["height"], "ring": brand.ring}


def closing(project: Path, props: dict, blur: dict) -> dict:
    """Fill in a closing scene. One with a name of its own takes nothing from the user's brand."""
    if props["name"]:
        shown = media.prepare(project, props["logo"], blur) if props["logo"] else None
        if shown and shown["kind"] != "image":
            raise YolinError("A closing scene's logo has to be a picture")
        return {**props, "logo": shown and {**shown, "ring": False}}
    brand = needed("A closing scene without a name")
    return {"name": brand.name, "logo": logo(project, brand), "links": brand.links if props["links"] is None else props["links"],
            "message": brand.message if props["message"] is None else props["message"]}


def corner(project: Path, place: str) -> dict:
    shown = logo(project, needed("A logo in the corner"))
    if not shown:
        raise YolinError("There's no logo to put in the corner. Add one with: yolin brand --logo FILE")
    return {**shown, "place": place}


def describe() -> list[str]:
    if not (brand := load()):
        return ["You have no brand yet. Set one up with: yolin brand --name NAME --logo FILE --links ADDRESS"]
    facts = {"Name": brand.name, "Logo": brand.logo and f"{FOLDER / brand.logo}{' (with a ring)' if brand.ring else ''}",
             "Message": brand.message, "Links": ", ".join(brand.links), "Theme": brand.theme, "Voice": brand.voice,
             "Music": brand.music, "Logo in the corner": brand.corner}
    return [f"{key}: {value}" for key, value in facts.items() if value] + [f"Kept in {FOLDER}, only on this computer"]
