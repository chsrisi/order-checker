# Label printing findings: headless shipping labels

> **Proof of concept completed** (the maintainer, 2026-11-29 to 2026-12-06). Operational use
> was parked; **revisited 2026-12-21** in [SHIPPING_LABELS_SPEC.md](SHIPPING_LABELS_SPEC.md),
> whose sandbox tests (§4) fill §1 rows 5–6, §2 and Q1–Q2 below. Moved off the device-day checklist
> ([archive/V2_DEVICE_DAY_TODO.md](archive/V2_DEVICE_DAY_TODO.md) F). Feeds
> [MARKETPLACE_SANDBOX_SPEC.md](archive/MARKETPLACE_SANDBOX_SPEC.md) §5.4 (barcode facts for the
> barcode rules) and, if it works, a spec of its own.
>
> **Never paste buyer data.** No names, phones, addresses, tokens or real label images. Quote
> shapes: an id with digits masked (`2512••••••••XY`), lengths, symbologies.

**Question:** can a shipping label be printed without opening the seller dashboard (Shopee
first, later Tokopedia / TikTok Shop), and what does the printer need for it?

**Answer so far:** the printer half is proven. A headless Fedora server prints to both printers
from other devices and from a small web app, with no desktop session. The marketplace half
(getting the label document from the API instead of the dashboard) was **not tried** in this
proof of concept; see §5.

- **Date(s):** 2026-11-29 (setup and label server), 2026-12-06 (Fedora setup and testing)
- **Who:** the maintainer
- **Printer:**
  - Zebra ZD230 (203 dpi), USB. ZPL sent raw, and PDF through the CUPS Zebra ZPL driver.
    Label 100 x 150 mm.
  - Epson L120 (A4 inkjet), USB. PDF through the Gutenprint driver. Label printed on A4 with
    cut lines, as a fallback.
  - Server: Fedora, CUPS, no monitor, managed over SSH.
- **Marketplaces tried:** none. Labels used mock orders (`mock-orders.json`), no real orders.
- **Testing depth:** spot checks across both scenarios, not the full test plan; Zebra prints
  were kept to a minimum to save label stock. Everything tested worked as intended.

## 1. What was tried

| # | Marketplace | Way (API document call, dashboard export, other) | Result | Notes |
|---|---|---|---|---|
| 1 | none (mock) | Other devices print PDFs to shared CUPS queues over IPP (port 631) | Works (spot-checked) | Queues `epson` and `zebra` shared; `zebra_zpl` kept local |
| 2 | none (mock) | Label server builds ZPL and sends it to the raw queue `zebra_zpl` | Works (spot-checked) | About 1 KB per label; sharpest output |
| 3 | none (mock) | Label server builds a 100 x 150 mm PDF and sends it to the `zebra` driver queue | Works (spot-checked) | Same path a marketplace PDF would take |
| 4 | none (mock) | Label server builds an A4 PDF (label + cut lines) and sends it to `epson` | Works (spot-checked) | Fallback when the Zebra is out of stock or down |
| 5 | Shopee | API shipping document call | Not tried | Next step, see Q1 |
| 6 | Tokopedia / TikTok Shop | any | Not tried | Later milestone |

## 2. The label (per marketplace)

No real marketplace label was examined. The only label printed was the self-made mock:

| Marketplace | Code | Symbology | Encodes (order id, tracking number, package id, other) | Length, characters |
|---|---|---|---|---|
| none (mock label) | Main barcode | Code 128, subset B (ZPL `^BC`; vector bars in the PDF) | Tracking number | 13 to 17 characters, `A-Z 0-9` (mock values, e.g. `SPXID•••••••••••76`) |

Real Shopee / Tokopedia / TikTok Shop codes are still to be recorded here (Q2).

## 3. What the printer needs

**Zebra ZD230**

- Two CUPS queues on the same USB device:
  - `zebra_zpl`, a raw queue (`lpadmin ... -m raw`; `lp -o raw`), for ZPL.
  - `zebra`, a driver queue using the CUPS built-in `drv:///sample.drv/zebra.ppd`, for PDFs and
    images. Defaults: `PageSize=w288h432` (4 x 6 in, about 100 x 150 mm), `Resolution=203dpi`.
    Jobs are sent with `fit-to-page`.
- ZPL for a 100 x 150 mm label: `^PW800 ^LL1200` (8 dots/mm), `^CI28` for UTF-8 text.
- Run gap calibration once per media roll (`~JC`). `~WC` prints the configuration label, which
  confirms the USB link without using a real label layout.
- CUPS warns that raw queues are deprecated; on current CUPS 2.x they still work. If a future
  CUPS drops them, write ZPL to `/dev/usb/lp0` instead.

**Epson L120**

- No driverless/IPP-over-USB support, so it needs a driver on the server. On Fedora:
  Gutenprint (`gutenprint-cups`, model `escp2-l120`). Fedora's `epson-inkjet-printer-escpr`
  package is not available on current releases (last listed for Fedora 41).
- Prints the label at 100 x 150 mm on A4 (`media=A4`), to be cut out by hand.

**Server (Fedora)**

- Packages: `cups cups-filters cups-ipptool avahi nss-mdns gutenprint-cups`.
- No `lpadmin` group on Fedora; CUPS admins are `sys`, `root`, `wheel` (or add a dedicated group
  to `SystemGroup` in `/etc/cups/cups-files.conf`).
- firewalld: `ipp` (631/tcp), `mdns` (5353/udp), `8080/tcp` for the label server.
- `cupsctl --share-printers` makes CUPS listen on the LAN; by default it is local only.

## 4. Findings

| Ref | Finding | Consequence for the design |
|---|---|---|
| LP1 | A headless Fedora server with CUPS can drive both printers; clients need no printer driver. | The print host can be a small always-on box next to the printers; operators print from any device. |
| LP2 | The Zebra needs two queues: raw for ZPL, driver for PDF. A PDF sent to the raw queue prints garbage. | The app must choose the queue by document type: self-made labels → ZPL/raw, marketplace PDFs → driver queue. Never expose the raw queue on the LAN. |
| LP3 | Self-made ZPL is about 1 KB per label and prints sharper and faster than a rasterised PDF. | Prefer ZPL for anything we lay out ourselves (pick lists, internal package labels). |
| LP4 | The same layout rendered as ZPL and PDF looks the same, so the PDF path can be checked without wasting thermal labels. | Keep one layout source with two renderers; preview and test with PDF, print with ZPL. |
| LP5 | Printing is one call (`lp`) from the app; CUPS handles queuing, retries, job ids and logs. | No custom print queue in Order Checker; return the CUPS job id to the operator. |
| LP6 | Text placed in ZPL fields must have `^` and `~` stripped, or it can inject printer commands. | Any buyer- or marketplace-supplied text going into ZPL is sanitised at one place. |
| LP7 | The proof-of-concept label server has no login. | Before real use it needs auth (or to live inside Order Checker's existing auth) and LAN-only binding. |
| LP8 | The Epson works as a fallback, but A4 + cutting is slow and uses ink. | Fallback only; the Zebra stays the primary label printer. |
| LP9 | Fedora differs from Debian-based guides (driver package, admin group, firewall). | The setup guide targets Fedora; Debian notes kept as side remarks. |
| LP10 | Raw CUPS queues are deprecated upstream. | Keep the `/dev/usb/lp0` (or network port 9100) fallback in mind if CUPS is upgraded. |

## 5. Questions for later

| Ref | Question | Recommendation |
|---|---|---|
| Q1 | Can the Shopee API return the shipping label document directly, and in what format (PDF size, thermal vs A4)? | Next step for this topic: try the Open Platform shipping-document calls in the sandbox (MARKETPLACE_SANDBOX_SPEC), save one document, and send it through the `zebra` driver queue. Record the format in §3. |
| Q2 | Which barcodes and QR codes are on real Shopee labels, what do they encode, and what length? | Fill §2 from a sandbox label, masked; feeds §5.4 barcode rules. |
| Q3 | Does a marketplace PDF scale correctly onto 100 x 150 mm with `fit-to-page`, and does its barcode still scan at 203 dpi? | Test with one real document; adjust `PageSize`/darkness on the `zebra` queue if needed. |
| Q4 | Same questions for Tokopedia and TikTok Shop. | Repeat Q1 to Q3 when that integration milestone starts. |
| Q5 | Where should printing live: the standalone label server, or inside Order Checker? | Fold it into Order Checker (shared auth, order data already there); keep the label server only as a test tool. |
| Q6 | USB or network for the Zebra in production? | USB is proven. Decide when the printer's final location is known; a networked ZD230 would use port 9100 instead of USB. |
| Q7 | The full test plan was not run. | Run the remaining cases (copies, burst, printer offline, reboot) before operational use, when it is unparked. |
