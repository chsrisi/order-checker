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
