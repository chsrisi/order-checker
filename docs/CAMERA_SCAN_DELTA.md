# Camera scanning and phone layout: decision delta

Decisions on [CAMERA_SCAN_SPEC.md](CAMERA_SCAN_SPEC.md) (checked against `dev` @ `5097241`).
One dated round per maintainer reply; later rounds win; this file wins over the spec.

## Round 1 (2026-12-19)

| # | Decision | Status |
|---|---|---|
| Q1 | The phone is the **itel A6611L, Android 15** | ✅ (screen size ❓, see below) |
| Q2 | Yes to the new runtime dependencies: **CameraX + `zxing-cpp`** (DC14) | ✅ |
| Q3 | A device is a "phone" by its **scan input** (`camera`), pushed from the console or set in the hidden settings | ✅ |
| Q4 | The console shows the input kind on the Devices list as well as the radio | ✅ |
| Q5 | Home keeps its buttons **at the top** (as now), capped at 72 dp on a tall screen | ✅ (replaces the spec's "bottom") |
| Q6 | Beep + haptic on a camera read; the beep can be switched off in the hidden settings | ✅ |
| Q7 | **Try both:** Picking uses the **full-screen scan sheet** (spec F3 B); Outbound uses the **viewfinder strip** (F3 A); the strip pauses after **20 s** without a read | ✅ (other screens ❓, see below) |
| Q8 | Several codes in view: **aiming line only** (F4 option 1) | ✅ |
| Q9 | Phones run **every screen**; the role decides what a worker sees | ✅ |
| Q10 | The backend/console part ships with the next server release; the app (3.2.0) after it | ✅ |
| Q11 | Symbologies beyond QR and Code 128 | ❓ not answered; working default below |

### Consequences of Q1 (itel A6611L)

- Not found in a public spec sheet. Its siblings (itel A90 = A6610L, A300X = A6613L) have a
  6.6" 720×1612 screen on a low-end Unisoc chip (T7100 / S562). **Working default:** 720×1612
  at 320 dpi (360×806 dp): narrower in pixels than a typical phone, but still "much longer and
  slightly wider" than the MT67's 320×533 dp. The phone AVD in TESTING.md and UX.md §1.2 uses
  this until the real values are known: on the phone, `adb shell wm size` and
  `adb shell wm density` give them (or Settings → About phone).
- Android 15 is above `minSdk` 30 and below `targetSdk` 37: no SDK change. Edge-to-edge is
  already handled for the target.
- Play Services is no longer a question: `zxing-cpp` doesn't need it.
- A low-end chip: the image analysis runs on a reduced frame (about 1280×720, latest frame
  only, `STRATEGY_KEEP_ONLY_LATEST`) so decoding keeps up; the device day measures reads per
  second, heat and battery over an Outbound shift (spec F9).

### Consequences of Q7 (sheet for Picking, strip for Outbound)

- `ScanField` gets a **camera presentation** per screen: `STRIP` or `SHEET`. Both feed the same
  `submit(raw, ScanEnding.CAMERA)` (spec F2), so `ScanGate`, busy refusal, feedback lines and
  queues behave the same; only how the camera is shown differs.
- **Sheet (Picking):** the field shows a camera button; a tap opens the camera full screen with
  the aiming line, torch and ✕. **One read closes it** and submits; Back or ✕ closes it without
  a read. It covers all three Picking fields (order scan, SKU, list search). The camera runs only
  while the sheet is open, so the 20 s idle pause doesn't apply to it.
- **Strip (Outbound):** as spec F3 A, with the idle pause at **20 s** (was 60 s): the strip
  freezes on its last frame with *Tap to scan*; a tap resumes. It folds while the keyboard is
  open and pauses under a dialog or a `TrayPanel`.
- "Try" means both are built and judged on the device day; the presentation per screen is one
  value in code, so moving a screen from one to the other later is a small change, not a
  redesign. The device day records, per screen, which one the operators prefer.

### Q7: the other screens (working default, veto open)

The answer names Picking and Outbound only. Until decided:

| Screen | Presentation | Why |
|---|---|---|
| Outbound | strip | decided |
| Picking (order, SKU, list search) | sheet | decided |
| Stockkeeping (every step) | strip | many scans in a row (location, then items), like Outbound |
| Tasks (count and pick task) | strip | repeated SKU scans |
| Finder | sheet | one lookup at a time, and the tray covers the view after each result anyway |
| Scanner test (hidden settings) | strip | shows continuous reads, which is what it tests |
| Enrollment | its own one-read camera button (spec F6) | unchanged |

### Q11: working default (until answered)

Read **QR, Code 128, EAN-13/8 and UPC-A/E** (supplier barcodes on products, spec S5); nothing
else unless a product turns up with it. The decoder's format list is one setting in code. Needed
before the decoder task is built, not before planning.

### Open questions

| # | Question | Status | Needed |
|---|---|---|---|
| Q1a | The A6611L's real screen size and density (`adb shell wm size`, `adb shell wm density`) | ❓ default 720×1612 at 320 dpi | before the layout check (AVD), not before planning |
| Q7a | Presentation for Stockkeeping, Tasks, Finder, scanner test | ❓ default in the table above | before those screens are built |
| Q11 | Symbologies beyond QR and Code 128 | ❓ default QR, Code 128, EAN, UPC | before the decoder task |
| Q5 | Home buttons at the top | ✅ | — |

All the "before planning" questions (Q1–Q3, Q7–Q9) are answered: the plan step can be written.

## Round 2 (2026-12-19)

| # | Decision | Status |
|---|---|---|
| Q11 | Only **QR and Code 128** have been seen (labels and products); no EAN or UPC. The decoder reads **QR and Code 128 only** | ✅ (⚠️ revisit if a product turns up with another code) |
| Q1a | The A6611L's screen size and density: pinned, no access to the device yet | 📌 |
| Q7a | The other screens as in round 1's table: strip for Stockkeeping, Tasks, scanner test; sheet for Finder | ✅ |

### Consequences of Q11

- Adding a format later is cheap: `zxing-cpp` ships every format in the same native library, so
  the app doesn't grow; the reader's format set (`BarcodeReader.formats`) is one line in the
  decoder, plus a test image. It needs an app release to reach the phones.
- Keeping the set small is still worth it: each extra format costs decode time on every frame
  (the library's own advice is to enable only what is needed, which matters on the low-end
  chip, round 1), and 1D formats raise the chance of a misread from a partly visible Code 128.
- The spec's S5 table rows "EAN-13 / UPC-A on supplier barcodes" no longer apply.

### Q1a: working default while pinned

Planning and building go on with the round 1 default (720×1612 at 320 dpi, 360×806 dp) for
the phone AVD. Layout checks on that AVD are provisional; the real size is checked on the
device day, and the AVD is corrected then if it differs.

### Open questions

| # | Question | Status | Needed |
|---|---|---|---|
| Q1a | The A6611L's real screen size and density | 📌 default 720×1612 at 320 dpi | at the device day |
| Q7a | Presentation for the other screens | ✅ | — |
| Q11 | Symbologies | ✅ QR and Code 128 | — |

## Round 3 (2026-12-19): Home layout

| # | Decision | Status |
|---|---|---|
| Q5 | **Keep Home's current layout:** the buttons stay centred vertically, capped at 72 dp. Round 1's "at the top" came from the spec's wrong claim that they are at the top today; the code centres them (`Arrangement.spacedBy(…, Alignment.CenterVertically)` in `Shell.kt`'s `HomeMenu`) | ✅ (replaces round 1's Q5) |

Consequence: no Home change in step 23 (plan P-327); a tall phone shows the buttons in the
middle of the screen.

## Round 4 (2026-12-19): the phone's screen

| # | Decision | Status |
|---|---|---|
| Q1a | The itel A6611L reports **720×1612 at 320 dpi** (`adb shell wm size`, `adb shell wm density`): the round 1 working default | ✅ (closes round 2's 📌) |

Consequence: the `oc_phone` AVD already matches the phone (plan P-326); layout checks on it are
no longer provisional. T23.6 no longer waits for the screen size, only for T23.3–T23.5 and a
device day.

### Open questions

| # | Question | Status | Needed |
|---|---|---|---|
| Q1a | The A6611L's screen size and density | ✅ 720×1612 at 320 dpi | — |

## Round 5 (2026-12-21): real label photos

| # | Decision | Status |
|---|---|---|
| Q12 | **The real label photos are done and stay out of the repository.** The maintainer took two 12 MP photos, on purpose not held the way you scan (a Shopee SPX label and an SKU label sheet). They are kept only on the maintainer's machine (`docs/label-printing/samples/`, excluded from git) and are **never committed**. They were checked locally with zxing-cpp: every code reads at full size. The SKU label's QR at about 0.45 mm per module (the old payload) needs about 110–280 px across. The Shopee SN Code 128 needs about 280–380 px across, and the SPXID tracking Code 128 about 340 px sharp or 870 px blurred. The decoder options did not help. That led to the larger item QR (#101) and the 1920×1080 analysis with 2× zoom (P-317 revised). `DecoderImagesTest` keeps only synthetic labels | ✅ (replaces the "masked photos join the image set" of P-328 and spec F9) |

Consequence: T23.2's acceptance no longer waits for photos (plan tracker). Tuning the zoom
and the analysis size on the phone is pinned in TODO.md §5 for T23.6.

### Open questions

| # | Question | Status | Needed |
|---|---|---|---|
| Q12 | Real label photos for the decoder test | ✅ checked locally, not committed | — |
