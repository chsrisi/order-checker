# Label printing findings: headless shipping labels

> **Ongoing** (the maintainer, from 2026-12-06). Moved off the device-day checklist
> ([archive/V2_DEVICE_DAY_TODO.md](archive/V2_DEVICE_DAY_TODO.md) F). Feeds
> [MARKETPLACE_SANDBOX_SPEC.md](MARKETPLACE_SANDBOX_SPEC.md) §5.4 (barcode facts for the
> barcode rules) and, if it works, a spec of its own.
>
> **Never paste buyer data.** No names, phones, addresses, tokens or real label images. Quote
> shapes: an id with digits masked (`2512••••••••XY`), lengths, symbologies.

**Question:** can a shipping label be printed without opening the seller dashboard (Shopee
first, later Tokopedia / TikTok Shop), and what does the printer need for it?

- **Date(s):**
- **Who:**
- **Printer:** model, connection (USB, network, Bluetooth), language (ZPL, TSPL, ESC/POS, PDF
  driver), label size
- **Marketplaces tried:**

## 1. What was tried

| # | Marketplace | Way (API document call, dashboard export, other) | Result | Notes |
|---|---|---|---|---|
| | | | | |

## 2. The label (per marketplace)

For each barcode and QR on the label (MARKETPLACE_SANDBOX_SPEC §5.4):

| Marketplace | Code | Symbology | Encodes (order id, tracking number, package id, other) | Length, characters |
|---|---|---|---|---|
| | | | | |

## 3. What the printer needs

Format the document arrives in, conversion needed, print quality and size, anything that had to
be set on the printer.

## 4. Findings

| Ref | Finding | Consequence for the design |
|---|---|---|
| LP1 | | |

## 5. Questions for later

| Ref | Question | Recommendation |
|---|---|---|
| | | |
