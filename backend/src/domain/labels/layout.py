"""From a layout and a label's values to drawing operations in millimetres (P-305, P-308).

Every decision that could differ between renderers is made here: which elements show, the
lines and size of each text, the QR matrix, the Code 128 module width. The renderers only
draw what they get.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Union

import segno

from . import code128
from .fit import fit
from .metrics import text_width
from .model import (
    ASCENT,
    LINE_HEIGHT,
    Code128Element,
    LabelLayout,
    LabelType,
    QrElement,
    RuleElement,
    LabelStock,
    TextElement,
    format_fields,
)
from .data import payload as make_payload

DOTS_PER_MM = 8  # 203 dpi, both ZD230s
MIN_MODULE_DOTS = 2
MAX_MODULE_DOTS = 10
BESIDE_GAP = 1.0  # mm kept free before the text an element is `left_of`


def dots(mm: float) -> int:
    return int(round(mm * DOTS_PER_MM))


@dataclass(frozen=True)
class TextLine:
    x: float  # left edge of this line, after alignment (mm)
    y: float  # top of the line (mm)
    text: str


@dataclass(frozen=True)
class TextOp:
    id: str
    x: float
    y: float
    w: float
    size: float
    bold: bool
    align: str
    lines: tuple[TextLine, ...]

    @property
    def h(self) -> float:
        return max(1, len(self.lines)) * self.size * LINE_HEIGHT


@dataclass(frozen=True)
class RuleOp:
    id: str
    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class QrOp:
    id: str
    x: float
    y: float
    module_dots: int
    data: str
    matrix: tuple[tuple[bool, ...], ...]

    @property
    def size(self) -> float:
        return len(self.matrix) * self.module_dots / DOTS_PER_MM


@dataclass(frozen=True)
class BarcodeOp:
    id: str
    x: float
    y: float
    h: float
    module_dots: int
    data: str

    @property
    def w(self) -> float:
        return code128.width_modules(self.data) * self.module_dots / DOTS_PER_MM


Op = Union[TextOp, RuleOp, QrOp, BarcodeOp]


@dataclass
class Label:
    """One label, ready to draw."""

    ops: list[Op] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    key: str = ""  # identical labels share it (ZPL folds identical rows into one with ^PQ)


Row = tuple[Union[Label, None], ...]


def _hidden(el, fields: Mapping[str, str]) -> bool:
    if not el.enabled:
        return True
    names = list(el.requires)
    if isinstance(el, TextElement):
        names += format_fields(el.format)
    return any(not fields.get(n) for n in names) or any(fields.get(n) for n in el.unless)


def _text(el: TextElement, fields: Mapping[str, str], label: Label, y: float) -> float:
    """Draw ``el`` from ``y``; returns the bottom of its last line (``y`` when nothing shows)."""
    text = el.format.format_map({n: fields.get(n, "") for n in format_fields(el.format)})
    drawn = {op.id: op for op in label.ops if isinstance(op, TextOp)}
    size, w = el.size, el.w
    if el.size_of in drawn:
        size = min(size, drawn[el.size_of].size)
    if el.left_of in drawn:
        left = min(line.x for line in drawn[el.left_of].lines)
        w = max(1.0, min(w, left - BESIDE_GAP - el.x))
    h = el.y + el.height() - y  # an element that moved up keeps its bottom edge
    fitted = fit(text, w, size, min(el.smallest, size), el.max_lines, el.bold, h)
    if not fitted.lines:
        return y
    if fitted.cut:
        label.warnings.append(f"{el.id}: text cut to fit ({text!r})")
    lines = []
    for i, line in enumerate(fitted.lines):
        width = text_width(line, fitted.size, el.bold)
        x = el.x
        if el.align == "center":
            x = el.x + max(0.0, (w - width) / 2)
        elif el.align == "right":
            x = el.x + max(0.0, w - width)
        lines.append(TextLine(round(x, 3), round(y + i * fitted.size * LINE_HEIGHT, 3), line))
    label.ops.append(TextOp(el.id, el.x, y, w, fitted.size, el.bold, el.align, tuple(lines)))
    return y + len(lines) * fitted.size * LINE_HEIGHT


def _qr(el: QrElement, data: str, label: Label) -> None:
    qr = segno.make(data, error="m", boost_error=False, micro=False)
    matrix = tuple(tuple(bool(v) for v in row) for row in qr.matrix)
    module = min(MAX_MODULE_DOTS, dots(el.size) // len(matrix))
    if module < MIN_MODULE_DOTS:
        label.errors.append(f"{el.id}: the QR code doesn't fit {el.size} mm")
        return
    label.ops.append(QrOp(el.id, el.x, el.y, module, data, matrix))


def _code128(el: Code128Element, data: str, label: Label) -> None:
    modules = code128.width_modules(data)
    module = 0
    for candidate in range(el.max_module, MIN_MODULE_DOTS - 1, -1):
        if modules * candidate <= dots(el.w):
            module = candidate
            break
    if not module:
        need = modules * MIN_MODULE_DOTS / DOTS_PER_MM
        label.errors.append(f"{el.id}: the Code 128 is {need:.1f} mm wide, the space {el.w} mm")
        return
    width = modules * module / DOTS_PER_MM
    x = el.x
    if el.align == "center":
        x = el.x + (el.w - width) / 2
    elif el.align == "right":
        x = el.x + el.w - width
    label.ops.append(BarcodeOp(el.id, round(x, 3), el.y, el.h, module, data))


def build(
    layout: LabelLayout,
    label_type: LabelType,
    fields: Mapping[str, str],
    payload_format: str | None = None,
) -> Label:
    """One label from ``layout`` and its values."""
    label = Label()
    code_elements = [
        el
        for el in layout.elements
        if isinstance(el, (QrElement, Code128Element)) and not _hidden(el, fields)
    ]
    data = ""
    if code_elements:
        data, error = make_payload(payload_format or label_type.payload, fields)
        if error:
            label.errors.append(error)
    bottoms: dict[str, float] = {}  # text elements' bottoms, for `below`
    for el in layout.elements:
        y = el.y
        if isinstance(el, TextElement) and el.below in bottoms:
            y = min(el.y, bottoms[el.below] + el.gap)
        if _hidden(el, fields):
            if isinstance(el, TextElement):
                bottoms[el.id] = y  # a hidden element gives its place to the next
            continue
        if isinstance(el, TextElement):
            bottoms[el.id] = _text(el, fields, label, y)
        elif isinstance(el, RuleElement):
            label.ops.append(RuleOp(el.id, el.x, el.y, el.w, el.h))
        elif data and isinstance(el, QrElement):
            _qr(el, data, label)
        elif data and isinstance(el, Code128Element):
            _code128(el, data, label)
    label.key = repr((layout.id, sorted(fields.items()), data))
    return label


def rows(labels: list[Label], stock: LabelStock, odd: str) -> list[Row]:
    """Labels in rows of ``stock.columns``; the last row's gaps blank or a copy of its last."""
    out: list[Row] = []
    for start in range(0, len(labels), stock.columns):
        row: list[Label | None] = list(labels[start : start + stock.columns])
        while len(row) < stock.columns:
            row.append(row[-1] if odd == "copy" else None)
        out.append(tuple(row))
    return out


def column_x(stock: LabelStock, column: int) -> float:
    """Left edge of a column on the roll (mm)."""
    return stock.left_offset + column * (stock.label_w + stock.column_gap)


__all__ = [
    "ASCENT",
    "LINE_HEIGHT",
    "DOTS_PER_MM",
    "Label",
    "Row",
    "build",
    "rows",
    "column_x",
    "dots",
]
