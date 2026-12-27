"""The shapes a video can have, in the units that scenes are laid out in."""

from typing import NamedTuple


class Shape(NamedTuple):
    width: int
    height: int
    # Space to keep clear around the scene. The captions go at the bottom.
    top: int
    side: int
    bottom: int

    @property
    def room(self) -> tuple[int, int]:
        """The width and height left for a scene."""
        return self.width - 2 * self.side, self.height - self.top - self.bottom


SHAPES = {
    "wide": Shape(1920, 1080, 60, 120, 210),
    # Apps for vertical videos put buttons and text over the top and the bottom.
    "vertical": Shape(1080, 1920, 220, 70, 620),
    "square": Shape(1080, 1080, 50, 70, 220),
}
