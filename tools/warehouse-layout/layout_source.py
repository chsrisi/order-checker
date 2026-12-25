"""The warehouse floor plan: the outlines in Layout.xlsx and what each region is (README).

Layout.xlsx is the owner's drawing (2026-12-25): one sheet, the terrace and floors 1-4 below each
other, lines as cell borders. AREAS names every region by one cell inside it. Both the app's
layout (layout_to_json.py) and the printed map (denah_cetak.py) are made from here.
"""

from __future__ import annotations

from collections import Counter, deque
from pathlib import Path

import openpyxl

SOURCE = Path(__file__).resolve().parent / "Layout.xlsx"
FLOORS = {1: (18, 32), 2: (34, 48), 3: (51, 65), 4: (67, 81)}  # rows in Layout.xlsx
TERRACE = (2, 16)  # the front of floor 1, drawn above it
FIRST_COL, LAST_COL = 2, 61

# (cell inside the region in Layout.xlsx, kind, code, name). Codes: floor digit + letter, from the
# front to the back: left wall, middle, right wall. E, I, L and O are never used: "3E01" turns
# into a number in Excel, I and O read as 1 and 0, and "3L" reads as "L3".
AREAS = [
    ("H10", "area", "1A", "Teras"),
    ("O19", "area", "1B", "Area Kiri Depan"),
    ("AD19", "area", "1C", "Area Kiri Tengah"),
    ("AU20", "area", "1D", "Area Lift"),
    ("S28", "area", "1F", "Area Samping Admin"),
    ("Z28", "area", "1G", "Area Tengah"),
    ("AG31", "rak", "1H", "Rak Bawah Tangga"),
    ("R36", "rak", "2A", "Rak Kantor 1"),
    ("R41", "rak", "2B", "Rak Kantor 2"),
    ("V37", "rak", "2C", "Rak Tengah"),
    ("X42", "area", "2D", "Area Tengah"),
    ("AL36", "area", "2F", "Area Kiri"),
    ("AZ36", "area", "2G", "Area Lift"),
    ("W48", "area", "2H", "Area Kanan"),
    ("AH42", "rak", "2J", "Rak Samping Tangga"),
    ("BC45", "area", "2K", "Area Belakang"),
    ("B58", "rak", "3A", "Rak Depan"),
    ("N52", "area", "3B", "Area Kiri Depan"),
    ("AK53", "area", "3C", "Area Kiri Tengah"),
    ("AZ53", "area", "3D", "Area Lift"),
    ("I57", "rak", "3F", "Rak Tengah 1"),
    ("P57", "rak", "3G", "Rak Tengah 2"),
    (
        "W57",
        "area",
        "3H",
        "Area Tengah",
    ),  # no text in Layout.xlsx; a cluster (maintainer, 2026-12-25)
    ("N63", "area", "3J", "Area Kanan"),
    ("AH60", "rak", "3K", "Rak Samping Tangga"),
    ("BB62", "area", "3M", "Area Belakang"),
    ("O68", "area", "4A", "Area Kiri Depan"),
    ("AL69", "area", "4B", "Area Kiri Tengah"),
    ("BA70", "area", "4C", "Area Lift"),
    ("O73", "area", "4D", "Area Tengah"),
    ("O80", "area", "4F", "Area Kanan"),
    ("AJ76", "area", "4G", "Area Samping Tangga"),
    ("BC80", "area", "4H", "Area Belakang"),
    ("J30", "fasilitas", "", "Admin"),
    ("BB29", "fasilitas", "", "Pantry"),
    ("H40", "fasilitas", "", "Kantor"),
    ("D74", "fasilitas", "", "Balkon"),
    ("B53", "tembok", "", "Tembok"),
    ("B64", "tembok", "", "Tembok"),
    *((c, "fasilitas", "", "Lift") for c in ("BG20", "BG36", "BG53", "BG69")),
    *((c, "fasilitas", "", "Toilet") for c in ("AT29", "AT45", "AT62")),
    ("AO29", "tangga", "", "Naik\nke Lt. 2"),
    ("AO45", "tangga", "", "Naik\nke Lt. 3"),
    ("AO62", "tangga", "", "Naik\nke Lt. 4"),
    ("AG47", "tangga", "", "Turun ke Lt. 1"),
    ("AG64", "tangga", "", "Turun ke Lt. 2"),
    ("AJ80", "tangga", "", "Turun ke Lt. 3"),
]
# Where the text goes in a region that is not a rectangle (first row, first col, last row, last
# col). A merged box takes its first cell's borders, so a line must run along a whole side or
# not touch it.
TEXT_BOX = {
    "H10": (8, 2, 16, 13),
    "X42": (34, 24, 40, 26),
    "J30": (27, 7, 32, 15),
    "AJ76": (75, 30, 77, 43),
}


def read_plan(path: Path = SOURCE):
    """The outline (lines above and left of a cell) and the cells of each area."""
    ws = openpyxl.load_workbook(path).active
    above, left = set(), set()
    for row in ws.iter_rows():
        for cell in row:
            r, c, b = cell.row, cell.column, cell.border
            for side, lines, at in (
                (b.top, above, (r, c)),
                (b.bottom, above, (r + 1, c)),
                (b.left, left, (r, c)),
                (b.right, left, (r, c + 1)),
            ):
                if side and side.style:
                    lines.add(at)
    regions, owner = {}, {}
    for ref, *_ in AREAS:
        start = (ws[ref].row, ws[ref].column)
        cells, queue = {start}, deque([start])
        while queue:
            r, c = queue.popleft()
            for step, wall in (
                ((r - 1, c), (r, c) in above),
                ((r + 1, c), (r + 1, c) in above),
                ((r, c - 1), (r, c) in left),
                ((r, c + 1), (r, c + 1) in left),
            ):
                if not wall and step not in cells:
                    if not (1 < step[0] < 82 and FIRST_COL <= step[1] <= LAST_COL):
                        raise SystemExit(f"{ref}: the region is not closed")
                    cells.add(step)
                    queue.append(step)
        for cell in cells:
            if cell in owner:
                raise SystemExit(f"{ref} and {owner[cell]} are the same region")
            owner[cell] = ref
        regions[ref] = cells
    codes = [code for _, _, code, _ in AREAS if code]
    if len(set(codes)) != len(codes):
        raise SystemExit("a code is used twice")
    return above, left, regions


def turn(r: int, c: int) -> tuple[int, int]:
    """The cell's place when its floor is turned 180 degrees."""
    top, bottom = next(b for b in (TERRACE, *FLOORS.values()) if b[0] <= r <= b[1])
    return top + bottom - r, FIRST_COL + LAST_COL - c


def labels() -> dict[str, str]:
    """Code -> readable name. Typing a name stands for its code (V2_STOCK_DELTA MQ11c), so a name
    used on several floors gets its floor: "Area Lift Lt. 2"."""
    used = Counter(name for _, _, code, name in AREAS if code)
    return {
        code: f"{name} Lt. {code[0]}" if used[name] > 1 else name
        for _, _, code, name in AREAS
        if code
    }
