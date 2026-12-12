"""Small, fixed-size layout primitives for calendar images."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PIL import Image, ImageDraw

type Paint = Callable[[Image.Image, int, int], None]


@dataclass(frozen=True, slots=True)
class Placed:
    box: Box
    x: int = 0
    y: int = 0


@dataclass(frozen=True, slots=True)
class Box:
    width: int
    height: int
    children: tuple[Placed, ...] = ()
    background: str | None = None
    radius: int = 0
    border: str | None = None
    border_width: float = 1
    paint: Paint | None = None

    def draw(self, image: Image.Image, x: int = 0, y: int = 0) -> None:
        if self.background is not None or self.border is not None:
            ImageDraw.Draw(image).rounded_rectangle(
                (x, y, x + self.width - 1, y + self.height - 1),
                radius=self.radius,
                fill=self.background,
                outline=self.border,
                width=max(1, round(self.border_width)),
            )
        if self.paint is not None:
            self.paint(image, x, y)
        for child in self.children:
            child.box.draw(image, x + child.x, y + child.y)


def row(children: Sequence[Box], gap: int = 0) -> Box:
    """Place fixed-size children from left to right."""
    x = 0
    placed = []
    for child in children:
        placed.append(Placed(child, x, 0))
        x += child.width + gap
    return Box(
        max(0, x - gap), max((c.height for c in children), default=0), tuple(placed)
    )


def column(children: Sequence[Box], gap: int = 0) -> Box:
    """Place fixed-size children from top to bottom."""
    y = 0
    placed = []
    for child in children:
        placed.append(Placed(child, 0, y))
        y += child.height + gap
    return Box(
        max((c.width for c in children), default=0), max(0, y - gap), tuple(placed)
    )
