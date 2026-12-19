"""SVG of one row of labels, at true size in millimetres, for the console's preview (T22.1).

Outlines are always drawn with ``stroke="none"``; the console shows them through CSS on the
classes ``oc-label-outline`` and ``oc-element-outline``.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from .layout import ASCENT, DOTS_PER_MM, BarcodeOp, QrOp, Row, RuleOp, TextOp, column_x
from . import code128
from .model import LabelStock

FONT = "Helvetica, Arial, 'Liberation Sans', 'Nimbus Sans', sans-serif"


def _n(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


def _ops(ops, dx: float) -> list[str]:
    out: list[str] = []
    for op in ops:
        if isinstance(op, TextOp):
            weight = ' font-weight="bold"' if op.bold else ""
            for line in op.lines:
                out.append(
                    f'<text x="{_n(dx + line.x)}" y="{_n(line.y + op.size * ASCENT)}" font-size="{_n(op.size)}"'
                    f'{weight} xml:space="preserve">{escape(line.text)}</text>'
                )
            out.append(_outline(dx + op.x, op.y, op.w, op.h))
        elif isinstance(op, RuleOp):
            out.append(
                f'<rect x="{_n(dx + op.x)}" y="{_n(op.y)}" width="{_n(op.w)}" height="{_n(op.h)}"/>'
            )
        elif isinstance(op, QrOp):
            m = op.module_dots / DOTS_PER_MM
            path = []
            for r, row in enumerate(op.matrix):
                c = 0
                while c < len(row):
                    if row[c]:
                        start = c
                        while c < len(row) and row[c]:
                            c += 1
                        path.append(
                            f"M{_n(dx + op.x + start * m)} {_n(op.y + r * m)}h{_n((c - start) * m)}v{_n(m)}h{_n(-(c - start) * m)}z"
                        )
                    else:
                        c += 1
            out.append(f'<path d="{"".join(path)}"/>')
            out.append(_outline(dx + op.x, op.y, op.size, op.size))
        elif isinstance(op, BarcodeOp):
            m = op.module_dots / DOTS_PER_MM
            path = "".join(
                f"M{_n(dx + op.x + s * m)} {_n(op.y)}h{_n(w * m)}v{_n(op.h)}h{_n(-w * m)}z"
                for s, w in code128.bars(op.data)
            )
            out.append(f'<path d="{path}"/>')
            out.append(_outline(dx + op.x, op.y, op.w, op.h))
    return out


def _outline(x: float, y: float, w: float, h: float) -> str:
    return (
        f'<rect class="oc-element-outline" x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" '
        'fill="none" stroke="none" stroke-width="0.2"/>'
    )


def render_row(row: Row, stock: LabelStock) -> str:
    w, h = stock.row_w, stock.label_h
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(w)}mm" height="{_n(h)}mm" viewBox="0 0 {_n(w)} {_n(h)}">',
        f'<rect width="{_n(w)}" height="{_n(h)}" fill="#fff"/>',
        f'<g fill="#000" font-family="{FONT}">',
    ]
    for col, label in enumerate(row):
        x = column_x(stock, col)
        parts.append(
            f'<rect class="oc-label-outline" x="{_n(x)}" y="0" width="{_n(stock.label_w)}" height="{_n(h)}" '
            'fill="none" stroke="none" stroke-width="0.3" stroke-dasharray="1 1"/>'
        )
        if label is not None:
            parts.extend(_ops(label.ops, x))
    parts.append("</g></svg>")
    return "\n".join(parts)
