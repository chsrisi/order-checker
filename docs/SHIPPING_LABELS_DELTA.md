# Shipping labels, order views and item images: decision delta

> Decisions on [SHIPPING_LABELS_SPEC.md](SHIPPING_LABELS_SPEC.md). One dated round per
> maintainer reply; earlier rounds are never rewritten, later rounds win.
> Precedence: **delta > plan > spec**.

## Round 1 (2026-12-21)

### Decisions

| # | About | Decision | Consequence |
|---|---|---|---|
| D1 | S4, S6: where the images show | **Console only, on ready-to-ship order cards.** The Android app stays as it is. | No image loader in the app (S6 dropped); no Android task. Processed cards show no image, so the BOM edge case (spec §3.3: a part reached from several listings) doesn't come up in this step. The sold lines with their images can be a console-only field (admin order responses); the operator contract stays unchanged. |
| D2 | S1: the endpoints, TikTok | **The TikTok Shop docs are the ones in `docs/external/tiktok-shop/`**; Shopee's are still being collected. | Those pages cover reading orders and packages only. Ship Package and Get Package Shipping Document, the two calls the label check needs (spec §3.1, §4.2), aren't among them yet; Get Package Detail's `package_sub_status` (`RTS_success`: "seller can print label") is the state to look for. The harness waits for those two pages. |

### Open questions

| # | Question | Status | Working default | Needed |
|---|---|---|---|---|
| S1 | The TikTok Ship Package and Get Package Shipping Document pages; Shopee's logistics / shipping-document pages | ❓ | Save them to `docs/external/` like the others | Before the harness |
| S3 | Ready-to-ship cards show the sold lines (with images): do the components stay one tap away, and is picking still allowed? | ❓ | Yes to both; no backend rule change | Before planning |
| S5 | Processed cards: components grouped under their sold line, or flat as today? | ⚠️ | Flat as today (no images there after D1) | Before planning |
| S7 | Ready to ship vs processed at a glance (spec §5): hatched edge band, status word, group headers with counts and filter chips; in the console only, after D1? | ❓ | As spec §5, console only | Before the UI task |
| S8 | Arrange shipment from Order Checker | 📌 | Not in this step; after the findings | After the findings |
