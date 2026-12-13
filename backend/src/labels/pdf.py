"""PDF of a label job, one page per row of labels (T22.1). Standard library only: Helvetica
base fonts and vector shapes, as in the proof of concept's renderer."""

from __future__ import annotations

from .layout import ASCENT, DOTS_PER_MM, BarcodeOp, QrOp, Row, RuleOp, TextOp, column_x
from . import code128
from .model import LabelStock

PT_PER_MM = 72 / 25.4


def _str(s: str) -> str:
    raw = s.encode("cp1252", "replace").decode("latin-1")
    return raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _page(row: Row, stock: LabelStock) -> bytes:
    h_page = stock.label_h

    def P(mm: float) -> float:
        return mm * PT_PER_MM

    def rect(x: float, y: float, w: float, h: float) -> str:
        return f"{P(x):.3f} {P(h_page - y - h):.3f} {P(w):.3f} {P(h):.3f} re f"

    cs = ["0 g"]
    for col, label in enumerate(row):
        if label is None:
            continue
        dx = column_x(stock, col)
        for op in label.ops:
            if isinstance(op, TextOp):
                font = "/F2" if op.bold else "/F1"
                for line in op.lines:
                    base = h_page - (line.y + op.size * ASCENT)
                    cs.append(
                        f"BT {font} {P(op.size):.3f} Tf {P(dx + line.x):.3f} {P(base):.3f} Td ({_str(line.text)}) Tj ET"
                    )
            elif isinstance(op, RuleOp):
                cs.append(rect(dx + op.x, op.y, op.w, op.h))
            elif isinstance(op, QrOp):
                m = op.module_dots / DOTS_PER_MM
                for r, mrow in enumerate(op.matrix):
                    for c, dark in enumerate(mrow):
                        if dark:
                            cs.append(rect(dx + op.x + c * m, op.y + r * m, m, m))
            elif isinstance(op, BarcodeOp):
                m = op.module_dots / DOTS_PER_MM
                for start, w in code128.bars(op.data):
                    cs.append(rect(dx + op.x + start * m, op.y, w * m, op.h))
    return "\n".join(cs).encode("latin-1")


def render(rows: list[Row], stock: LabelStock) -> bytes:
    w, h = stock.row_w * PT_PER_MM, stock.label_h * PT_PER_MM
    streams = [_page(row, stock) for row in rows] or [b""]
    n = len(streams)
    # Objects: 1 catalog, 2 pages, 3 and 4 fonts, then a page and its contents per row.
    objs: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
    kids = []
    for i, stream in enumerate(streams):
        page_id, content_id = 5 + 2 * i, 6 + 2 * i
        kids.append(f"{page_id} 0 R")
        objs.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w:.2f} {h:.2f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode()
        )
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {n} >>".encode()
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        pdf += b"%010d 00000 n \n" % off
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(pdf)
