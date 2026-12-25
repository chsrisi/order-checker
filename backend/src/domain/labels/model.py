"""Label configuration (P-305, P-306): stocks, layouts and label types, as pydantic models so
the files, the API and the console's edited copies are checked the same way."""

from __future__ import annotations

import string
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

LabelKind = Literal["item", "carton", "location"]

# The values a label can show, per label type (LABEL_PRINTING_DELTA D4, D9, D13, D18).
ITEM_FIELDS = (
    "sku",
    "desc",
    "name",
    "qty",
    "uom",
    "category",
    "note",
    "qty_per_box",
    "qty_per_pack",
    "packs_per_carton",
    "whole_uom",
    "whole_deno",
    "location",
    "location_name",
    "location_label",
    "date",
    "batch",
    "carton_no",
    "carton_total",
)
FIELDS: dict[str, tuple[str, ...]] = {
    "item": ITEM_FIELDS,
    "carton": ITEM_FIELDS,
    "location": ("location", "cluster", "date", "note"),
}

_ID = r"^[a-z][a-z0-9_]{0,39}$"
LINE_HEIGHT = 1.15  # line pitch, in font sizes
ASCENT = 0.78  # baseline below the top of a line, in font sizes (Helvetica cap height 0.72)
MM = Annotated[float, Field(ge=0, le=300)]
SIZE = Annotated[float, Field(gt=0, le=100)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def format_fields(fmt: str) -> list[str]:
    """The field names a format string refers to; raises ``ValueError`` on a bad format."""
    names = []
    for _, name, spec, conv in string.Formatter().parse(fmt):
        if name is None:
            continue
        if not name or spec or conv:
            raise ValueError(f"only plain {{field}} placeholders are allowed: {fmt!r}")
        names.append(name)
    return names


class LabelStock(_Strict):
    """A label roll on one printer (P-306)."""

    id: str = Field(pattern=_ID)
    name: str = Field(max_length=60)
    label_w: Annotated[float, Field(gt=0, le=120)]
    label_h: Annotated[float, Field(gt=0, le=300)]
    columns: int = Field(1, ge=1, le=4)
    column_gap: MM = 0
    left_offset: MM = 0
    media: Literal["thermal_transfer", "direct_thermal"]
    darkness: int | None = Field(None, ge=0, le=30)
    speed: int | None = Field(None, ge=1, le=6)
    queue: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")

    @property
    def row_w(self) -> float:
        return self.left_offset + self.columns * self.label_w + (self.columns - 1) * self.column_gap

    @model_validator(mode="after")
    def _fits_the_roll(self) -> LabelStock:
        if self.row_w > 120:
            raise ValueError("the labels across are wider than 120 mm")
        return self


class _Element(_Strict):
    id: str = Field(pattern=_ID)
    enabled: bool = True
    x: MM
    y: MM
    requires: list[str] = Field(default_factory=list, max_length=8)
    """Hide the element when any of these fields is empty (captions of optional values)."""
    unless: list[str] = Field(default_factory=list, max_length=8)
    """Hide the element when any of these fields has a value (a stand-in for a missing one)."""


class TextElement(_Element):
    kind: Literal["text"] = "text"
    w: Annotated[float, Field(gt=0, le=120)]
    size: SIZE
    h: Annotated[float, Field(gt=0, le=150)] | None = None
    """Fill a box of this height: the largest text from ``size`` down, on one line or several.
    Without it the text stays on one line for as long as ``min_size`` allows. With ``below``,
    an element that moves up keeps its bottom edge (``y + h``), so its box grows."""
    min_size: SIZE | None = None
    max_lines: int = Field(1, ge=1, le=6)
    bold: bool = False
    align: Literal["left", "center", "right"] = "left"
    format: str = Field(max_length=120)
    below: str | None = Field(None, pattern=_ID)
    """Move up to ``gap`` mm under this earlier text element when it takes fewer lines (or is
    hidden); ``y`` is the lowest place, used when it takes all of its lines."""
    gap: Annotated[float, Field(ge=0, le=20)] = 0.5
    size_of: str | None = Field(None, pattern=_ID)
    """At most the size this earlier text element was printed at (``size`` when it is hidden)."""
    left_of: str | None = Field(None, pattern=_ID)
    """End 1 mm before the text of this earlier text element, however long that is."""

    @property
    def smallest(self) -> float:
        return min(self.min_size or self.size, self.size)

    def height(self) -> float:
        return self.h or self.size * LINE_HEIGHT * self.max_lines


class QrElement(_Element):
    kind: Literal["qr"] = "qr"
    size: Annotated[float, Field(gt=0, le=120)]


class Code128Element(_Element):
    kind: Literal["code128"] = "code128"
    w: Annotated[float, Field(gt=0, le=120)]
    h: Annotated[float, Field(gt=0, le=150)]
    align: Literal["left", "center", "right"] = "left"
    max_module: int = Field(3, ge=2, le=6)
    """Widest bar module in dots; the widest that fits ``w`` is used (bigger reads from further)."""


class RuleElement(_Element):
    kind: Literal["rule"] = "rule"
    w: Annotated[float, Field(gt=0, le=120)]
    h: Annotated[float, Field(gt=0, le=300)]


Element = Annotated[
    Union[TextElement, QrElement, Code128Element, RuleElement], Field(discriminator="kind")
]


class LabelLayout(_Strict):
    """Where each element goes on one label of one stock (P-305)."""

    id: str = Field(pattern=_ID)
    name: str = Field(max_length=60)
    kind: LabelKind
    stock: str = Field(pattern=_ID)
    elements: list[Element] = Field(max_length=40)

    def check(self, stock: LabelStock) -> None:
        """Raise ``ValueError`` when an element leaves the label or names an unknown field."""
        if stock.id != self.stock:
            raise ValueError(f"layout {self.id} is for stock {self.stock}, not {stock.id}")
        allowed = set(FIELDS[self.kind])
        ids: set[str] = set()
        for el in self.elements:
            if el.id in ids:
                raise ValueError(f"layout {self.id}: element id {el.id} twice")
            if isinstance(el, TextElement):
                for key in ("below", "size_of", "left_of"):
                    name = getattr(el, key)
                    ref = next((e for e in self.elements if e.id == name), None)
                    if name is not None and (not isinstance(ref, TextElement) or name not in ids):
                        raise ValueError(
                            f"layout {self.id}, {el.id}: {key} names no earlier text element"
                        )
            ids.add(el.id)
            names = [*el.requires, *el.unless]
            if isinstance(el, TextElement):
                names += format_fields(el.format)
            unknown = sorted(set(names) - allowed)
            if unknown:
                raise ValueError(
                    f"layout {self.id}, {el.id}: unknown field(s) {', '.join(unknown)}"
                )
            w = el.size if isinstance(el, QrElement) else el.w
            h = (
                el.size
                if isinstance(el, QrElement)
                else (el.height() if isinstance(el, TextElement) else el.h)
            )
            if el.x + w > stock.label_w + 1e-6 or el.y + h > stock.label_h + 1e-6:
                raise ValueError(
                    f"layout {self.id}, {el.id}: outside the {stock.label_w} x {stock.label_h} mm label"
                )


class LabelType(_Strict):
    """A label type: its code payload (P-307) and how a row is filled."""

    kind: LabelKind
    name: str = Field(max_length=60)
    payload: str = Field(max_length=80)
    presets: dict[str, str] = Field(default_factory=dict)
    odd: Literal["blank", "copy"] = "blank"
    """The last row's empty places on a stock with several labels across."""

    @model_validator(mode="after")
    def _known_fields(self) -> LabelType:
        allowed = set(FIELDS[self.kind])
        for fmt in [self.payload, *self.presets.values()]:
            names = format_fields(fmt)
            if not names:
                raise ValueError(f"payload {fmt!r} names no field")
            unknown = sorted(set(names) - allowed)
            if unknown:
                raise ValueError(f"payload {fmt!r}: unknown field(s) {', '.join(unknown)}")
        return self


class LabelTemplates(_Strict):
    version: Literal[1]
    types: list[LabelType]
    layouts: list[LabelLayout]


class LabelStocks(_Strict):
    version: Literal[1]
    stocks: list[LabelStock]
