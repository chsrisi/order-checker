"""ZPL for the Zebra ZD230s at 203 dpi (T22.1, P-306, P-308).

One ``^XA … ^XZ`` block per row of labels: the printer sees the whole roll width as one
format, the right-hand labels shifted by label width plus gap. Consecutive identical rows fold
into one block with ``^PQ``. Text lines come from the layout step: each line is placed on its
own, and ``^FB`` is used only to align a single line, never to wrap.
"""

from __future__ import annotations

from .layout import DOTS_PER_MM, BarcodeOp, QrOp, Row, RuleOp, TextOp, column_x, dots
from .model import LabelStock

MEDIA = {"thermal_transfer": "^MTT", "direct_thermal": "^MTD"}
JUSTIFY = {"left": "L", "center": "C", "right": "R"}
MAX_COPIES = 500


def _ops(ops, dx: float) -> list[str]:
    out: list[str] = []
    for op in ops:
        if isinstance(op, TextOp):
            h = dots(op.size)
            w = int(h * (1.0 if op.bold else 0.85))
            for line in op.lines:
                if op.align == "left":
                    out.append(
                        f"^FO{dots(dx + line.x)},{dots(line.y)}^A0N,{h},{w}^FD{line.text}^FS"
                    )
                else:
                    out.append(
                        f"^FO{dots(dx + op.x)},{dots(line.y)}^A0N,{h},{w}^FB{dots(op.w)},1,0,{JUSTIFY[op.align]},0"
                        f"^FD{line.text}^FS"
                    )
        elif isinstance(op, RuleOp):
            w, h = max(1, dots(op.w)), max(1, dots(op.h))
            out.append(f"^FO{dots(dx + op.x)},{dots(op.y)}^GB{w},{h},{min(w, h)}^FS")
        elif isinstance(op, QrOp):
            out.append(
                f"^FO{dots(dx + op.x)},{dots(op.y)}^BQN,2,{op.module_dots}^FDMA,{op.data}^FS"
            )
        elif isinstance(op, BarcodeOp):
            h = dots(op.h)
            out.append(
                f"^FO{dots(dx + op.x)},{dots(op.y)}^BY{op.module_dots},3,{h}^BCN,{h},N,N,N^FD{op.data}^FS"
            )
    return out


def _header(stock: LabelStock) -> list[str]:
    out = [
        "^XA",
        "^CI28",
        MEDIA[stock.media],
        "^MNY",
        f"^PW{dots(stock.row_w)}",
        f"^LL{dots(stock.label_h)}",
        "^LH0,0",
    ]
    if stock.darkness is not None:
        out.append(f"~SD{stock.darkness:02d}")
    if stock.speed is not None:
        out.append(f"^PR{stock.speed}")
    return out


def _body(row: Row, stock: LabelStock) -> list[str]:
    out: list[str] = []
    for col, label in enumerate(row):
        if label is not None:
            out.extend(_ops(label.ops, column_x(stock, col)))
    return out


def render(rows: list[Row], stock: LabelStock, copies: int = 1) -> bytes:
    """The whole job; ``copies`` repeats it."""
    copies = max(1, min(int(copies), MAX_COPIES))
    blocks: list[tuple[list[str], int]] = []
    for row in rows:
        body = _body(row, stock)
        if blocks and blocks[-1][0] == body:
            blocks[-1] = (body, blocks[-1][1] + 1)
        else:
            blocks.append((body, 1))
    if not blocks:
        return b""
    out: list[str] = []
    for _ in range(copies if len(blocks) > 1 else 1):
        for body, count in blocks:
            qty = count * (copies if len(blocks) == 1 else 1)
            out += _header(stock) + body + [f"^PQ{qty}", "^XZ"]
    return ("\n".join(out) + "\n").encode("utf-8")


__all__ = ["render", "DOTS_PER_MM"]
