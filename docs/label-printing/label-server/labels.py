"""Mock shipping label: one layout, two renderers (ZPL for the Zebra, PDF for anything else).

The layout is described once in millimetres. render_zpl() turns it into ZPL at
203 dpi (8 dots/mm); render_pdf() turns it into a one-page PDF using only the
standard library (Helvetica, vector Code 128). Both outputs show the same thing,
which makes it easy to compare the raw-ZPL path against the driver path.
"""

from __future__ import annotations

import datetime as _dt
import re

LABEL_W_MM = 100.0
LABEL_H_MM = 150.0
DOTS_PER_MM = 8  # ZD230 = 203 dpi
STORE_NAME = "Bakingholic"
WIB = _dt.timezone(_dt.timedelta(hours=7), "WIB")

# --------------------------------------------------------------------------
# Mock data (taken from the project's mock-orders.json)
# --------------------------------------------------------------------------

SAMPLES = [
    {
        "order_sn": "2611234DHRD2DR",
        "carrier": "GrabExpress Instant",
        "tracking": "GRB59083016613",
        "pickup_code": "B664",
        "ship_by": "2026-11-24T12:30:00Z",
        "recipient_name": "Joko E.",
        "recipient_city": "KOTA SURABAYA",
        "note": "",
        "items": [
            {"sku": "TEA-INF-01", "name": "Tea infuser", "qty": 1},
            {"sku": "MUG-WHT-350", "name": "Ceramic mug white 350 ml", "qty": 3},
        ],
    },
    {
        "order_sn": "261123UJ4U3Z1R",
        "carrier": "SPX Express",
        "tracking": "SPXID034236671276",
        "pickup_code": "",
        "ship_by": "2026-11-26T11:45:00Z",
        "recipient_name": "Mega L.",
        "recipient_city": "KOTA JAKARTA SELATAN",
        "note": "Tolong bubble wrap tebal",
        "items": [
            {"sku": "BOT-GLS-1L", "name": "Glass bottle 1 L", "qty": 2},
            {"sku": "TEA-INF-01", "name": "Tea infuser", "qty": 1},
            {"sku": "BRS-STR", "name": "Straw cleaning brush", "qty": 1},
            {"sku": "MUG-WHT-350", "name": "Ceramic mug white 350 ml", "qty": 3},
        ],
    },
    {
        "order_sn": "261123FRGR7PYQ",
        "carrier": "JNE Reguler",
        "tracking": "JNE00474395755",
        "pickup_code": "",
        "ship_by": "2026-11-25T06:15:00Z",
        "recipient_name": "Teguh Z.",
        "recipient_city": "KOTA BOGOR",
        "note": "",
        "items": [
            {"sku": "SPN-BMB", "name": "Bamboo spoon", "qty": 1},
            {"sku": "LID-TUM-500", "name": "Tumbler lid 500 ml", "qty": 3},
        ],
    },
    {
        "order_sn": "261122WFT0MZR9",
        "carrier": "J&T Express",
        "tracking": "JX14402426462",
        "pickup_code": "",
        "ship_by": "2026-11-25T12:00:00Z",
        "recipient_name": "Hendra G.",
        "recipient_city": "KOTA BOGOR",
        "note": "",
        "items": [
            {"sku": "TUM-SS-500", "name": "Steel tumbler 500 ml", "qty": 3},
            {"sku": "CST-CRK-4", "name": "Cork coaster set (4)", "qty": 1},
            {"sku": "MUG-WHT-350", "name": "Ceramic mug white 350 ml", "qty": 1},
            {"sku": "LID-TUM-500", "name": "Tumbler lid 500 ml", "qty": 3},
            {"sku": "", "name": "Custom engraving card", "qty": 1},
            {"sku": "BOX-GIFT-M", "name": "Gift box medium", "qty": 2},
            {"sku": "STR-SIL-02", "name": "Silicone straw pair", "qty": 4},
        ],
    },
]

# --------------------------------------------------------------------------
# Input cleaning
# --------------------------------------------------------------------------

_LIMITS = {
    "order_sn": 24, "carrier": 28, "tracking": 24, "pickup_code": 8,
    "ship_by": 32, "recipient_name": 32, "recipient_city": 32, "note": 80,
}
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _clean(value, limit: int) -> str:
    # ^ and ~ start ZPL commands, so they must never reach the printer as data.
    text = _CTRL.sub(" ", str(value or "")).replace("^", " ").replace("~", " ")
    return " ".join(text.split())[:limit]


def normalize(label: dict) -> dict:
    """Validate and trim a label dict coming from the browser."""
    out = {k: _clean(label.get(k), n) for k, n in _LIMITS.items()}
    if not out["tracking"]:
        raise ValueError("tracking is required (it becomes the barcode)")
    if not all(32 <= ord(c) < 127 for c in out["tracking"]):
        raise ValueError("tracking must be plain ASCII for Code 128")
    items = []
    for it in (label.get("items") or [])[:20]:
        try:
            qty = max(1, min(999, int(it.get("qty", 1))))
        except (TypeError, ValueError):
            qty = 1
        items.append({"sku": _clean(it.get("sku"), 16), "name": _clean(it.get("name"), 40), "qty": qty})
    out["items"] = items
    return out


def _ship_by_text(value: str) -> str:
    try:
        t = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t.astimezone(WIB).strftime("%d %b %Y %H:%M WIB")
    except ValueError:
        return value


# --------------------------------------------------------------------------
# Code 128 (subset B) — used by the PDF renderer; ZPL has ^BC built in
# --------------------------------------------------------------------------

CODE128_PATTERNS = (
    "212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 "
    "221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 "
    "221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 "
    "212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 "
    "231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 "
    "231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 "
    "314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 "
    "112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 "
    "111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 "
    "214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 "
    "114131 311141 411131 211412 211214 211232 2331112"
).split()
START_B, STOP = 104, 106


def code128_modules(data: str) -> list[int]:
    """Return alternating bar/space widths (in modules), starting with a bar."""
    values = [START_B] + [ord(c) - 32 for c in data]
    check = (START_B + sum(i * v for i, v in enumerate(values[1:], start=1))) % 103
    widths: list[int] = []
    for v in values + [check, STOP]:
        widths.extend(int(ch) for ch in CODE128_PATTERNS[v])
    return widths


def code128_width_modules(data: str) -> int:
    return 11 * len(data) + 35  # start + data + check (11 each) + stop (13)


# --------------------------------------------------------------------------
# Layout (millimetres, origin top-left of the label)
# --------------------------------------------------------------------------
# ("text", x, y, height, text, bold, box_w or None, align)
# ("box", x, y, w, h, thickness)
# ("barcode", x, y, module_mm, height_mm, data)


def build_layout(label: dict) -> list[tuple]:
    L = normalize(label)
    W = LABEL_W_MM
    ops: list[tuple] = []
    T = lambda x, y, h, s, bold=False, w=None, align="L": ops.append(("text", x, y, h, s, bold, w, align))  # noqa: E731
    B = lambda x, y, w, h, t=0.5: ops.append(("box", x, y, w, h, t))  # noqa: E731

    B(2.5, 2.5, W - 5, LABEL_H_MM - 5, 0.5)                      # outer border
    T(5, 5.5, 7, L["carrier"] or "Courier", bold=True)
    T(5, 13.5, 3.2, "MOCK LABEL - TEST PRINT ONLY, NOT FOR SHIPPING")
    B(2.5, 18.5, W - 5, 0.5, 0.5)

    module_dots = 3 if code128_width_modules(L["tracking"]) * 3 <= (W - 12) * DOTS_PER_MM else 2
    module_mm = module_dots / DOTS_PER_MM
    bc_w = code128_width_modules(L["tracking"]) * module_mm
    ops.append(("barcode", round((W - bc_w) / 2, 3), 22.5, module_mm, 19, L["tracking"]))
    T(5, 43, 4.2, L["tracking"], bold=True, w=W - 10, align="C")
    B(2.5, 50, W - 5, 0.5, 0.5)

    T(5, 52.5, 3.4, "Kepada / To")
    T(5, 57, 6, L["recipient_name"] or "-", bold=True)
    T(5, 64.5, 4.5, L["recipient_city"])
    T(5, 71, 3.4, f"Dari / From: {STORE_NAME}")
    B(2.5, 77, W - 5, 0.5, 0.5)

    T(5, 80, 4, f"Order {L['order_sn']}", bold=True)
    T(5, 85.5, 3.6, f"Ship by {_ship_by_text(L['ship_by'])}" if L["ship_by"] else "Ship by -")
    if L["pickup_code"]:
        B(70, 79, 25, 14, 0.4)
        T(70, 80.5, 3, "PICKUP", w=25, align="C")
        T(70, 84.5, 6.5, L["pickup_code"], bold=True, w=25, align="C")
    B(2.5, 95, W - 5, 0.5, 0.5)

    items = L["items"]
    T(5, 97.5, 3.6, f"Items ({sum(i['qty'] for i in items)} pcs)", bold=True)
    max_lines = 6
    shown = items if len(items) <= max_lines else items[: max_lines - 1]
    y = 102.5
    for it in shown:
        T(5, y, 3.4, f"{it['qty']:>3} x")
        T(15, y, 3.4, it["name"][:28])
        T(75, y, 3.0, it["sku"][:14])
        y += 4.6
    if len(items) > len(shown):
        T(15, y, 3.4, f"+ {len(items) - len(shown)} more item(s)")
    if L["note"]:
        T(5, 131, 3.6, f"Note: {L['note'][:46]}", bold=True)
        if len(L["note"]) > 46:
            T(5, 135.5, 3.6, L["note"][46:92])
    stamp = _dt.datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    T(5, 141.5, 2.6, f"Printed {stamp}")
    return ops


# --------------------------------------------------------------------------
# ZPL renderer
# --------------------------------------------------------------------------

def render_zpl(label: dict, copies: int = 1) -> bytes:
    d = lambda mm: int(round(mm * DOTS_PER_MM))  # noqa: E731
    out = ["^XA", "^CI28", f"^PW{d(LABEL_W_MM)}", f"^LL{d(LABEL_H_MM)}", "^LH0,0"]
    for op in build_layout(label):
        kind = op[0]
        if kind == "box":
            _, x, y, w, h, t = op
            th = max(1, d(t))
            out.append(f"^FO{d(x)},{d(y)}^GB{max(d(w), th)},{max(d(h), th)},{th}^FS")
        elif kind == "text":
            _, x, y, h, s, bold, w, align = op
            hd = d(h)
            fb = f"^FB{d(w)},1,0,{align},0" if w else ""
            # Font 0 is the scalable font; "bold" = slightly wider glyphs.
            wd = int(hd * (1.0 if bold else 0.85))
            out.append(f"^FO{d(x)},{d(y)}{fb}^A0N,{hd},{wd}^FD{s}^FS")
        elif kind == "barcode":
            _, x, y, module_mm, h, data = op
            out.append(f"^FO{d(x)},{d(y)}^BY{int(round(module_mm * DOTS_PER_MM))},3,{d(h)}"
                       f"^BCN,{d(h)},N,N,N^FD{data}^FS")
    copies = max(1, min(int(copies), 50))
    out += [f"^PQ{copies}", "^XZ"]
    return ("\n".join(out) + "\n").encode("utf-8")


# --------------------------------------------------------------------------
# PDF renderer (stdlib only)
# --------------------------------------------------------------------------

PT_PER_MM = 72 / 25.4
A4_MM = (210.0, 297.0)


def _pdf_str(s: str) -> str:
    raw = s.encode("cp1252", "replace").decode("latin-1")
    return raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _approx_width_mm(s: str, h_mm: float, bold: bool) -> float:
    return len(s) * h_mm * (0.60 if bold else 0.55)


def render_pdf(label: dict, page: str = "label") -> bytes:
    """page="label" -> 100x150 mm page (for the Zebra driver queue);
    page="a4" -> label at the top-left of an A4 sheet with dashed cut lines (Epson)."""
    if page == "a4":
        page_w, page_h = A4_MM
        ox, oy = 10.0, 10.0
    else:
        page_w, page_h = LABEL_W_MM, LABEL_H_MM
        ox, oy = 0.0, 0.0

    P = lambda mm: mm * PT_PER_MM  # noqa: E731
    Y = lambda y_mm: P(page_h - oy - y_mm)  # noqa: E731
    X = lambda x_mm: P(ox + x_mm)  # noqa: E731
    cs: list[str] = ["0 g 0 G"]

    if page == "a4":
        cs.append(f"q 0.3 w [4 3] 0 d {X(0):.2f} {Y(LABEL_H_MM):.2f} {P(LABEL_W_MM):.2f} {P(LABEL_H_MM):.2f} re S Q")
        cs.append(f"BT /F1 8 Tf {X(0):.2f} {Y(LABEL_H_MM + 5):.2f} Td (Cut along the dashed line - 100 x 150 mm) Tj ET")

    for op in build_layout(label):
        kind = op[0]
        if kind == "box":
            _, x, y, w, h, t = op
            if h <= t or w <= t:  # thin rule -> filled rect
                cs.append(f"{X(x):.2f} {Y(y + h):.2f} {P(w):.2f} {P(h):.2f} re f")
            else:
                cs.append(f"{P(t):.2f} w {X(x + t / 2):.2f} {Y(y + h - t / 2):.2f} {P(w - t):.2f} {P(h - t):.2f} re S")
        elif kind == "text":
            _, x, y, h, s, bold, w, align = op
            size = P(h) * 0.95  # ZPL font height ~ cap + descender
            tx = x
            if w and align == "C":
                tx = x + max(0.0, (w - _approx_width_mm(s, h * 0.95, bold)) / 2)
            font = "/F2" if bold else "/F1"
            cs.append(f"BT {font} {size:.2f} Tf {X(tx):.2f} {Y(y + h * 0.78):.2f} Td ({_pdf_str(s)}) Tj ET")
        elif kind == "barcode":
            _, x, y, module_mm, h, data = op
            cx = x
            for i, wmod in enumerate(code128_modules(data)):
                wmm = wmod * module_mm
                if i % 2 == 0:
                    cs.append(f"{X(cx):.3f} {Y(y + h):.3f} {P(wmm):.3f} {P(h):.3f} re f")
                cx += wmm

    stream = "\n".join(cs).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {P(page_w):.2f} {P(page_h):.2f}] "
         f"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 4 0 R >>").encode(),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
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
