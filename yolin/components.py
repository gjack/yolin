"""What each kind of scene accepts: its props, and the cues it responds to."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, model_validator

from yolin import code, custom, diagram, media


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


class Figure(Numbers):
    to: float
    from_: float = Field(0, alias="from")
    label: str


class StatsProps(Model):
    heading: str | None = None
    items: list[Figure] = Field(min_length=2, max_length=3)
    note: str | None = None


class Point(Model):
    text: str
    note: str | None = None


class SummaryProps(Model):
    heading: str | None = None
    items: list[Point] = Field(min_length=1, max_length=5)
    next: str | None = None  # a link or what to do next, shown last


class Zoom(Model):
    """Where to zoom, as fractions of the picture (0.5, 0.5 is the center)."""

    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    scale: float = Field(1.8, ge=1, le=5)


class MediaProps(Model):
    media: str
    heading: str | None = None
    zoom: Zoom | None = None


class ClosingProps(Model):
    """Without a name, it's one of the user's brands. The storyboard fills it in, since it knows which."""

    name: str | None = Field(None, max_length=60)
    logo: str | None = None
    message: str | None = Field(None, max_length=120)
    links: list[str] | None = Field(None, max_length=3)

    @model_validator(mode="after")
    def check_logo(self):
        if self.logo and not self.name:
            raise ValueError("a logo here goes with a name. Leave out both to use your brand")
        return self


class Component(NamedTuple):
    props: type[Model]
    cues: set[str] = set()
    items: str | None = None  # the list whose entries have cues: item-1, item-2, ...
    arrows: str | None = None  # the same, for arrow-1, arrow-2, ...
    # Turns the props into what the page needs, given the project and what to blur in its files
    prepare: Callable[[Path, dict, dict], dict] | None = None
    own_cues: bool = False  # the scene's script decides its cues

    def cues_for(self, props: Model) -> set[str]:
        cues = set(self.cues)
        for name, field in (("item", self.items), ("arrow", self.arrows)):
            if field:
                cues |= {f"{name}-{n}" for n in range(1, len(getattr(props, field)) + 1)}
        return cues


def with_media(project: Path, props: dict, blur: dict) -> dict:
    return {**props, "media": media.prepare(project, props["media"], blur)} if props["media"] else props


COMPONENTS: dict[str, Component] = {
    "title": Component(TitleProps, {"subheading", "media"}, prepare=with_media),
    "stat": Component(StatProps, {"count-up", "note"}),
    "stats": Component(StatsProps, {"count-up", "note"}, "items"),
    "summary": Component(SummaryProps, {"next"}, "items"),
    "closing": Component(ClosingProps, {"links"}),
    "media": Component(MediaProps, {"zoom", "zoom-out"}, prepare=with_media),
}


Color = Literal[1, 2, 3, 4]  # the theme's chart colors


class Marker(Model):
    at: float
    label: str
    color: Color = 1


class Range(Model):
    from_: float = Field(alias="from")
    to: float
    label: str | None = None


class NumberLineProps(Numbers):
    heading: str | None = None
    min: float = 0
    max: float
    markers: list[Marker] = Field(min_length=1, max_length=5)
    range: Range | None = None

    @model_validator(mode="after")
    def check_values(self):
        if self.min >= self.max:
            raise ValueError("min must be less than max")
        values = [marker.at for marker in self.markers]
        if self.range:
            values += [self.range.from_, self.range.to]
            if self.range.from_ >= self.range.to:
                raise ValueError("the range must go from a lower to a higher number")
        if not all(self.min <= value <= self.max for value in values):
            raise ValueError(f"markers and ranges must be between {self.min:g} and {self.max:g}")
        return self


COMPONENTS["number-line"] = Component(NumberLineProps, {"draw"}, "markers")


class Event(Model):
    when: str
    label: str


class TimelineProps(Model):
    heading: str | None = None
    events: list[Event] = Field(min_length=2, max_length=6)


COMPONENTS["timeline"] = Component(TimelineProps, items="events")


class Bar(Model):
    label: str
    value: float = Field(ge=0)
    highlight: bool = False


class BarsProps(Numbers):
    heading: str | None = None
    items: list[Bar] = Field(min_length=2, max_length=8)
    max: float | None = Field(None, gt=0)  # the full width; the largest value if not given

    @model_validator(mode="after")
    def check_max(self):
        if self.max is not None and any(item.value > self.max for item in self.items):
            raise ValueError("no value can be larger than max")
        return self


COMPONENTS["bars"] = Component(BarsProps, {"draw"}, "items")


class ProgressItem(Model):
    label: str
    value: float = Field(ge=0)
    note: str | None = None


class ProgressProps(Numbers):
    heading: str | None = None
    items: list[ProgressItem] = Field(min_length=1, max_length=4)
    max: float = Field(100, gt=0)
    suffix: str = "%"

    @model_validator(mode="after")
    def check_max(self):
        if any(item.value > self.max for item in self.items):
            raise ValueError(f"no value can be larger than max ({self.max:g})")
        return self


COMPONENTS["progress"] = Component(ProgressProps, {"fill"}, "items")


class Stack(Model):
    label: str
    values: list[Annotated[float, Field(ge=0)]]


class StackedBarsProps(Numbers):
    heading: str | None = None
    parts: list[str] = Field(min_length=2, max_length=4)
    rows: list[Stack] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def check_values(self):
        for row in self.rows:
            if len(row.values) != len(self.parts):
                raise ValueError(f"'{row.label}' needs one value for each of the {len(self.parts)} parts")
        if not any(sum(row.values) for row in self.rows):
            raise ValueError("at least one value must be above zero")
        return self


COMPONENTS["stacked-bars"] = Component(StackedBarsProps, {"draw"}, "rows")


class Side(Model):
    label: str
    value: float = Field(ge=0)


class CompareProps(Numbers):
    heading: str | None = None
    before: Side
    after: Side
    note: str | None = None

    @model_validator(mode="after")
    def check_values(self):
        if not self.before.value and not self.after.value:
            raise ValueError("before and after can't both be zero")
        return self


COMPONENTS["compare"] = Component(CompareProps, {"before", "after", "note"})


class Series(Model):
    name: str
    values: list[float] = Field(min_length=2)


class LineChartProps(Numbers):
    heading: str | None = None
    labels: list[str] = Field(min_length=2)
    series: list[Series] = Field(min_length=1, max_length=4)
    min: float = 0  # where the vertical axis starts
    note: str | None = None

    @model_validator(mode="after")
    def check_values(self):
        for series in self.series:
            if len(series.values) != len(self.labels):
                raise ValueError(f"'{series.name}' needs one value for each of the {len(self.labels)} labels")
        values = [value for series in self.series for value in series.values]
        if min(values) < self.min:
            raise ValueError(f"min must be {min(values):g} or less, to fit every value")
        if max(values) <= self.min:
            raise ValueError("at least one value must be above min")
        return self


COMPONENTS["line-chart"] = Component(LineChartProps, {"draw", "note"})


class StatusItem(Model):
    text: str
    status: Literal["done", "doing", "todo", "blocked"]
    note: str | None = None


class StatusProps(Model):
    heading: str | None = None
    items: list[StatusItem] = Field(min_length=1, max_length=6)


COMPONENTS["status"] = Component(StatusProps, items="items")


class CheckItem(Model):
    text: str
    ok: bool = True  # false shows a cross instead of a tick


class ChecklistProps(Model):
    heading: str | None = None
    items: list[CheckItem] = Field(min_length=1, max_length=7)


COMPONENTS["checklist"] = Component(ChecklistProps, items="items")


class CodeStep(Model):
    lines: str  # such as "4" or "4-9", counted as in the file
    note: str | None = None


class CodeProps(Model):
    heading: str | None = None
    code: str | None = None
    file: str | None = None  # a text file in inputs, instead of code
    lines: str | None = None  # the part to show, such as "10-40"
    language: str | None = None  # worked out from the file name if not given
    title: str | None = None  # shown above the code; the file's name if not given
    typing: bool = False
    steps: list[CodeStep] = Field([], max_length=12)

    @model_validator(mode="after")
    def check_values(self):
        if (self.code is None) == (self.file is None):
            raise ValueError("give either code or file")
        for lines in [self.lines, *(step.lines for step in self.steps)]:
            if lines is not None:
                code.line_range(lines)
        return self


COMPONENTS["code"] = Component(CodeProps, {"type"}, "steps", prepare=code.prepare)


class Box(Model):
    id: str
    label: str = Field(min_length=1)
    note: str | None = None
    color: Color | None = None


class Arrow(Model):
    from_: str = Field(alias="from")
    to: str
    label: str | None = Field(None, max_length=24)
    both: bool = False  # an arrowhead at each end


class DiagramProps(Model):
    heading: str | None = None
    boxes: list[Box] = Field(min_length=2, max_length=12)
    arrows: list[Arrow] = Field(min_length=1, max_length=16)
    direction: Literal["right", "down"] | None = None  # whichever fits best if not given

    @model_validator(mode="after")
    def check_values(self):
        ids = [box.id for box in self.boxes]
        if len(set(ids)) < len(ids):
            raise ValueError("each box needs its own id")
        ends = [(arrow.from_, arrow.to) for arrow in self.arrows]
        for box in {box for pair in ends for box in pair}:
            if box not in ids:
                raise ValueError(f"an arrow mentions '{box}', which isn't a box")
        if any(start == end for start, end in ends):
            raise ValueError("an arrow can't lead back to its own box")
        if len(set(ends)) < len(ends):
            raise ValueError("two arrows go the same way between the same boxes")
        lay_out(None, self.model_dump(by_alias=True), {})  # explains if it can't fit
        return self


def lay_out(_project: Path | None, props: dict, _blur: dict) -> dict:
    return {"heading": props["heading"],
            "layouts": diagram.layouts(props["boxes"], props["arrows"], props["direction"])}


COMPONENTS["diagram"] = Component(DiagramProps, items="boxes", arrows="arrows", prepare=lay_out)


class CustomProps(Model):
    file: str  # a script in the project's scenes folder
    data: dict = {}  # anything the script wants to know
    media: dict[str, str] = {}  # names for files in inputs


COMPONENTS["custom"] = Component(CustomProps, prepare=custom.prepare, own_cues=True)
