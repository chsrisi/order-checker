"""Build the printable warehouse map (Indonesian, A4) from the floor plan.

Usage (from this directory; needs LibreOffice for the PDF):

    uv run --project ../../backend python denah_cetak.py

Reads the plan through layout_source.py (outlines, codes, names) and writes
denah-gudang.xlsx (sheets "Dinding Kiri", "Dinding Kanan", "Daftar Lokasi") and
denah-gudang-a4.pdf (the two maps, one A4 page each).

The left wall is the plan as drawn. On the right wall the reader faces the other way, so each
floor is turned 180 degrees while its text stays upright.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import openpyxl
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from layout_source import AREAS, FIRST_COL, FLOORS, LAST_COL, TERRACE, TEXT_BOX, read_plan, turn

HERE = Path(__file__).resolve().parent
FILL = {
    "area": "DCEBF7",
    "rak": "FCE4C8",
    "tangga": "DDEFD9",
    "fasilitas": "EDEDED",
    "tembok": "BFBFBF",
}


def text(code: str, name: str, height: int, width: int):
    """Code and name sized for a box of height x width cells (about 3.9 x 3.1 mm each)."""
    if not code:
        return CellRichText(TextBlock(InlineFont(rFont="Arial", sz=7 if width > 2 else 6), name))
    if width <= 3:  # turned 90 degrees
        if width == 3:
            big, small, sep = 15, 7.5, "\n"
        else:
            big, small, sep = (9.5, 5.5, "\n") if height < 7 else (12, 7.5, "  ")
    elif height <= 2:
        big, small, sep = (14, 9, "   ") if width > 8 else (13, 8, "  ")
    elif height < 5:
        big, small, sep = 16 if height == 3 else 18, 8 if width > 5 else 6.5, "\n"
    else:
        big, small, sep = 22, 8 if width < 9 else 9, "\n"
    return CellRichText(
        TextBlock(InlineFont(rFont="Arial", sz=big, b=True), code),
        TextBlock(InlineFont(rFont="Arial", sz=small), sep + name),
    )


def put(ws, box, value, *, size=9, bold=False, align="center", rotate=0, color="000000", fill=None):
    r0, c0, r1, c1 = box
    if (r0, c0) != (r1, c1):
        ws.merge_cells(start_row=r0, start_column=c0, end_row=r1, end_column=c1)
    cell = ws.cell(r0, c0, value)
    cell.font = Font(name="Arial", size=size, bold=bold, color=color)
    cell.alignment = Alignment(
        horizontal=align, vertical="center", wrap_text=True, textRotation=rotate
    )
    if fill:
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                ws.cell(r, c).fill = PatternFill("solid", fgColor=fill)


def draw(ws, base, turned: bool) -> None:
    above, left, regions = base
    place = turn if turned else (lambda r, c: (r, c))
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 3.4
    for c in range(FIRST_COL, LAST_COL + 1):
        ws.column_dimensions[get_column_letter(c)].width = 1.7
    for r in range(1, 83):
        ws.row_dimensions[r].height = 11

    for ref, kind, code, name in AREAS:
        for cell in regions[ref]:
            ws.cell(*place(*cell)).fill = PatternFill("solid", fgColor=FILL[kind])
        rows = [r for r, _ in regions[ref]]
        cols = [c for _, c in regions[ref]]
        r0, c0, r1, c1 = TEXT_BOX.get(ref, (min(rows), min(cols), max(rows), max(cols)))
        (ra, ca), (rb, cb) = place(r0, c0), place(r1, c1)
        box = (min(ra, rb), min(ca, cb), max(ra, rb), max(ca, cb))
        height, width = r1 - r0 + 1, c1 - c0 + 1
        put(ws, box, text(code, name, height, width), rotate=90 if width <= 3 else 0)

    # Each line as seen from the cell it bounds, then the cell is placed (and turned).
    line = Side(style="medium", color="000000")
    sides: dict[tuple[int, int], set[str]] = {}
    flip = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
    for top, bottom in (TERRACE, *FLOORS.values()):
        for r in range(top, bottom + 1):
            for c in range(FIRST_COL, LAST_COL + 1):
                found = {
                    "top": (r, c) in above,
                    "bottom": (r + 1, c) in above,
                    "left": (r, c) in left,
                    "right": (r, c + 1) in left,
                }
                for side, drawn in found.items():
                    if drawn:
                        sides.setdefault(place(r, c), set()).add(flip[side] if turned else side)
    for at, names in sides.items():
        ws.cell(*at).border = Border(**dict.fromkeys(names, line))

    for floor, (top, bottom) in FLOORS.items():
        put(ws, (top, 1, bottom, 1), f"LANTAI {floor}", size=12, bold=True, rotate=90)

    # Title and key, beside the terrace.
    x = FIRST_COL if turned else 16
    wall = "KANAN" if turned else "KIRI"
    put(ws, (2, x, 5, x + 45), "DENAH GUDANG", size=26, bold=True, align="left")
    put(
        ws,
        (6, x, 7, x + 45),
        f"Untuk dinding {wall} (dilihat dari pintu depan ke arah belakang)",
        size=10,
        align="left",
    )
    for i, (kind, label) in enumerate(
        (("area", "Area"), ("rak", "Rak"), ("tangga", "Tangga"), ("fasilitas", "Fasilitas"))
    ):
        at = x + i * 11
        put(ws, (9, at, 10, at + 1), None, fill=FILL[kind])
        put(ws, (9, at + 2, 10, at + 9), " " + label, size=9, align="left")
    put(
        ws,
        (12, x, 13, x + 45),
        "Kode lokasi = nomor lantai + huruf. Contoh: 2F = Lantai 2, area F.",
        size=9,
        align="left",
    )
    ends = ("◄ BELAKANG", "DEPAN ►") if turned else ("◄ DEPAN", "BELAKANG ►")
    put(ws, (15, x, 16, x + 22), ends[0], size=12, bold=True, align="left")
    put(ws, (15, x + 23, 16, x + 45), ends[1], size=12, bold=True, align="right")

    ws.print_area = f"A1:{get_column_letter(LAST_COL)}82"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "portrait"
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(
        fitToPage=True
    )
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1
    ws.print_options.horizontalCentered = ws.print_options.verticalCentered = True
    m = ws.page_margins
    m.left = m.right = m.top = m.bottom = 0.32
    m.header = m.footer = 0


def list_sheet(ws) -> None:
    ws.append(["Kode", "Nama", "Lantai", "Jenis"])
    for _, kind, code, name in AREAS:
        if code:
            ws.append([code, name, int(code[0]), kind.capitalize()])
    for row in ws.iter_rows():
        for cell in row:
            cell.font = Font(name="Arial", size=11, bold=cell.row == 1 or cell.column == 1)
            cell.alignment = Alignment(horizontal="left")
            if cell.row == 1:
                cell.fill = PatternFill("solid", fgColor=FILL["fasilitas"])
    for col, width in zip("ABCD", (9, 26, 9, 10), strict=True):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.page_setup.paperSize = ws.PAPERSIZE_A4


def main() -> None:
    base = read_plan()
    wb = openpyxl.Workbook()
    draw(wb.active, base, turned=False)
    wb.active.title = "Dinding Kiri"
    draw(wb.create_sheet("Dinding Kanan"), base, turned=True)
    with tempfile.TemporaryDirectory() as tmp:  # the PDF has the two maps only
        maps = Path(tmp) / "denah-gudang-a4.xlsx"
        wb.save(maps)
        subprocess.run(
            ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(HERE), str(maps)],
            check=True,
            capture_output=True,
        )
    list_sheet(wb.create_sheet("Daftar Lokasi"))
    wb.save(HERE / "denah-gudang.xlsx")


if __name__ == "__main__":
    main()
