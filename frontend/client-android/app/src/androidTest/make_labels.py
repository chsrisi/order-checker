"""Synthetic shipping/item labels for DecoderImagesTest (made-up values, no real orders).

Regenerate: uv run --no-project --with qrcode --with python-barcode --with pillow \
  python -I app/src/androidTest/make_labels.py app/src/androidTest/assets/labels
then drop shopee_regular's top Code 128 line from expected.tsv (see its header)."""
import sys, pathlib
import qrcode, barcode
from barcode.writer import ImageWriter
from PIL import Image, ImageDraw

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)

def c128(text, h=18.0):
    return barcode.get("code128", text, writer=ImageWriter()).render({"module_height": h, "module_width": 0.35, "quiet_zone": 4, "font_size": 8, "text_distance": 4, "dpi": 200})

def qr(text, box=8):
    q = qrcode.QRCode(border=4, box_size=box); q.add_data(text); q.make()
    return q.make_image().convert("RGB")

def label(name, parts, size=(1000, 1400)):
    img = Image.new("RGB", size, "white")
    for im, (cx, cy) in parts:
        img.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)))
    ImageDraw.Draw(img).rectangle([5, 5, size[0] - 6, size[1] - 6], outline="black", width=3)
    img.save(out / f"{name}.png")

SN, TRACK = "251219ABCDEF12", "SPXID0123456789"
lines = []
# Shopee regular: tracking Code 128 at the top, the SN Code 128 in the middle, a tracking QR below.
label("shopee_regular", [(c128(TRACK), (500, 220)), (c128(SN), (500, 700)), (qr(TRACK), (500, 1130))])
lines += [f"shopee_regular\tCODE_128\t{TRACK}", f"shopee_regular\tCODE_128\t{SN}", f"shopee_regular\tQR\t{TRACK}"]
# TikTok Shop / Tokopedia regular: QR and Code 128, both the courier's tracking number.
T2 = "JX1234567890"
label("tiktok_regular", [(qr(T2), (500, 400)), (c128(T2), (500, 1000))])
lines += [f"tiktok_regular\tQR\t{T2}", f"tiktok_regular\tCODE_128\t{T2}"]
# Our item label (step 22's access preset) and its SKU in Code 128.
label("item_label", [(qr("BH-CHOC-250*12*PCS***", 10), (500, 450)), (c128("BH-CHOC-250"), (500, 1050))])
lines += ["item_label\tQR\tBH-CHOC-250*12*PCS***", "item_label\tCODE_128\tBH-CHOC-250"]
# Enrollment QR as the console shows it (made-up code).
label("enroll_qr", [(qr("oc-enroll:1:https://api.example.com:ABCD-1234", 10), (500, 700))])
lines += ["enroll_qr\tQR\toc-enroll:1:https://api.example.com:ABCD-1234"]
(out / "expected.tsv").write_text("# file\tformat\ttext: every code in the image (synthetic; real photos join this set)\n" + "\n".join(lines) + "\n")
