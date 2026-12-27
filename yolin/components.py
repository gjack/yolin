"""What each kind of scene accepts: its props, and the cues it responds to."""

from typing import NamedTuple

from pydantic import BaseModel, ConfigDict, Field


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")  # catch typos in field names


class Numbers(Model):
    """How a scene's numbers are written. Decimals default to what the data has."""

    prefix: str = ""
    suffix: str = ""
    decimals: int | None = Field(None, ge=0, le=4)


class TitleProps(Model):
    heading: str
    subheading: str | None = None
    media: str | None = None


class StatProps(Numbers):
    to: float
    from_: float = Field(0, alias="from")
    label: str
    note: str | None = None


class Zoom(Model):
    """Where to zoom, as fractions of the picture (0.5, 0.5 is the center)."""

    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    scale: float = Field(1.8, ge=1, le=5)


class MediaProps(Model):
    media: str
    heading: str | None = None
    zoom: Zoom | None = None


class Component(NamedTuple):
    props: type[Model]
    cues: set[str] = set()
    items: str | None = None  # the list whose entries have cues: item-1, item-2, ...

    def cues_for(self, props: Model) -> set[str]:
        count = len(getattr(props, self.items)) if self.items else 0
        return self.cues | {f"item-{n}" for n in range(1, count + 1)}


COMPONENTS: dict[str, Component] = {
    "title": Component(TitleProps, {"subheading", "media"}),
    "stat": Component(StatProps, {"count-up", "note"}),
    "media": Component(MediaProps, {"zoom", "zoom-out"}),
}
