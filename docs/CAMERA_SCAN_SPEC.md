# Camera scanning and phone layout: spec

**For:** Claude Code and the maintainer. **Status:** spec (planning flow step 1): what the app
does today, what a phone needs, the choices with a recommendation each, and questions. No code
changes. Decisions go to `CAMERA_SCAN_DELTA.md` (created with the first reply), which then wins
over this file.
**Checked against:** `dev` at `5097241` (v2.0.0 released; Android app 3.1.0 / versionCode 12).
Every claim below about current behaviour was checked in that code. Updated 2026-12-19: the
shipping label codes (S5), the mobile tray rule from `fix/mobile-trays` (F3, F5), versions.

The request (2026-12-13): start the spec for barcode scanning from the camera. These devices
(operations phones) get a slightly different layout: their screen is much longer and slightly
wider, input is the soft keyboard, and they have no scanner.

Already decided or recorded:

- **DC12** (archive/V2_DEVICE_CONTROL_DELTA): every scan goes through **one scan-input
  interface**; the camera reader plugs into it in its own step, enrollment included.
- **DC14** (📌, recorded for this spec): **CameraX + the `zxing-cpp` Android wrapper**
  (maintained, all common symbologies, no Google Play Services). Alternative: ML Kit barcode
  scanning with the bundled model (≈2.4 MB). Avoid `zxing-android-embedded` (maintenance mode).
- **TODO.md §7** backlog item "Operations phones as devices, camera scanning": own spec, phone
  layouts, a phone on mobile data uses the domain (live since 2026-12-06).
- **KNOWN_LIMITATIONS #8:** contract v2 only grows.

---

## 1. Summary

The app is built for the Newland MT67: a keyboard-wedge scanner types each barcode followed by
Enter or Tab into a field that never opens the soft keyboard (S1). The server can already push a
per-device `scan_input`, but its only value is `wedge` (S3). A phone has none of that: no wedge,
a soft keyboard that takes half the screen when open, and about 1.7× the MT67's height.

Recommended shape, in one paragraph: add a **camera** scan input next to the wedge, chosen per
device (pushed from the console or set in the hidden settings). On a camera device every scan
field shows a **viewfinder strip** at the top of the screen, using the extra height, that reads
continuously while the screen is open and feeds the same `onScan` the wedge does. Only a code
**under the aiming line** counts, so a shipping label with several codes gives the one aimed at.
The rest of the "phone layout" is small: the soft keyboard is the normal way to type, the
viewfinder folds away while it is open, and the primary action stays above the keyboard. No
screen gets a second design; the same screens adapt by input kind and available height.

## 2. How it works today (system map)

### S1. Scanning: `ScanField`

`ui/scan/ScanField.kt` is the input every scanning screen uses (UX.md §1.2):

- **Read-only while scanning:** characters come from key events (`typedText`), so the soft
  keyboard never opens by itself (`showKeyboardOnFocus = false`). A tap on the field or the
  **Type** button switches it to an editable field and opens the keyboard (`state.typing`).
- **Submits** on the configured suffix key (`suffixEnding`), on a suffix put into the text by a
  scanner in "fill text" mode (`splitInline`), or on the keyboard's **Done** (`ScanEnding.IME`).
- **`ScanGate`** trims, drops blanks, drops the same value again within 300 ms (a wedge firing
  twice), and refuses a scan while the screen is saving ("Still saving. Scan … again.").
- **Focus rules:** the field takes the focus back after every submit, dialog and resume;
  nothing else on a scanning screen can take key focus (`noKeyFocus`), so the wedge's Enter
  can't press Back.

Users of `ScanField` (8): Picking order scan, Picking SKU (item mode, followed by a plain
quantity field and Submit), Picking list search (`keepText`), Outbound, Stockkeeping (every
step), Tasks (count and pick task), Finder, and the scanner test in the hidden settings.

**Not a `ScanField`:** enrollment (`ui/EnrollSection.kt`) is a plain text field with Done and a
button; its comment says "the camera reader plugs in here later". Login and the quantity fields
are plain fields too.

### S2. Scan settings on the device

`scan/ScanPrefs.kt` (DataStore): `scan_suffix` (Enter/Tab), `scan_input` (`ScanInputKind`, only
`WEDGE`; an unknown value parses to `WEDGE`) and `warehouse_map`. `scan_input` is stored but
**nothing reads it yet**: no screen behaves differently by input kind.

### S3. Scan settings from the server

`DeviceConfigSettings.scan_input` and `DeviceConfigResponse.scan_input` are
`Optional[Literal["wedge"]]` (`backend/src/models.py`), set in the console's device settings
dialog (`DeviceSettingsDialog.vue`, a radio group *Default / Wedge*) and applied by
`device/DeviceConfigSync.kt`. Because the app parses an unknown value to `WEDGE`, **a new value
`camera` is safe for installed apps**: 3.1.0 would keep using the wedge. The contract snapshot
(`tests/contracts/client_v2.json`) does not list the enum's values.

### S4. Layout

- The app targets 480×800 at 240 dpi (**320×533 dp**, UX.md §1.2). A typical operations phone is
  about **360–412 × 780–915 dp**: up to 1.3× wider and 1.5–1.7× taller.
- Home's buttons share the screen height between 48 and 72 dp (`menuButtonHeight`, `Shell.kt`):
  on a tall phone they stop at 72 dp and leave the lower half empty.
- `MainActivity` uses `windowSoftInputMode="adjustResize"`: an open keyboard shrinks the window.
  On the MT67 that only happens on **Type**; on a phone it is the normal way to type.
- KNOWN_LIMITATIONS #4: whole-card scrolling, no frozen headers over nested lists. Still right
  on a phone.

### S5. What the camera will read

**Marketplace shipping labels use only QR and Code 128** (maintainer, 2026-12-19):

| Label | Codes | What they hold |
|---|---|---|
| Shopee instant / same day | QR + Code 128 | both the order SN |
| Shopee regular | QR + **two** Code 128 | one Code 128 the order SN; the other Code 128 and the QR the courier's tracking number |
| TikTok Shop / Tokopedia regular | QR + Code 128 | both the **courier's tracking number**; no order SN anywhere |
| TikTok Shop / Tokopedia instant / same day | unknown | to be checked on a real label |

Until 2026-12-19 a TikTok/Tokopedia regular label could not be claimed by a scan at all: the app
sends only values that start with six digits (`ORDER_SN_PATTERN`), and the server claims by order
number only. Fixed on `fix/claim-by-tracking` (T18.11; backend 2.1.0, app 3.1.2): a claim
also finds the stored order whose package carries the scanned tracking number, so on every label **any** code on it claims the order;
F4's aiming line then only decides which of equal answers is read first.

| Where | What | Symbology |
|---|---|---|
| Picking order scan | a shipping label (above) | QR, Code 128 |
| Outbound | the same label; operators scan the QR (V2_DEVICE_CONTROL_SPEC §1) | QR, Code 128 |
| Picking SKU, Stockkeeping item, Tasks, Finder | SKU (our item labels, step 22) or a supplier barcode on the product | QR, Code 128; EAN-13 / UPC-A on supplier barcodes |
| Stockkeeping location | location code (step 22's location labels) | QR, Code 128 |
| Item and carton labels (step 22) | `{sku}`, or the preset `access` `{sku}*{qty}*{uom}***`; characters `[A-Za-z0-9 _\-./:#+,()&]` | QR, Code 128 |
| Enrollment | `oc-enroll:1:<address>:<code>` from the console's **screen** | QR |

So the reader needs **QR and Code 128** for everything we and the marketplaces print, and
**EAN-13/8, UPC-A/E** only for supplier barcodes on products (Q11). Fewer formats make the
decoder faster and cut false reads.

### S6. Distribution and network

Phones install the same APK as the MT67 (OTA, `REQUEST_INSTALL_PACKAGES`), enroll by QR and get
the server profile pushed, Cloudflare Access service token included; a phone on mobile data uses
the domain, which has been live since 2026-12-06. Nothing new there, except that **enrollment
needs the camera before the server can push `scan_input`** (F6).

---

## 3. Findings and design

### F1. Library (DC14)

| | CameraX + `zxing-cpp` | CameraX + ML Kit (bundled) |
|---|---|---|
| Play Services | not needed | not needed (bundled model) |
| Licence | Apache-2.0 | Google ML Kit terms |
| Size | native library, about 1–1.5 MB per ABI | ≈2.4 MB per ABI |
| Reading damaged or angled codes | good; a bit weaker on tiny or blurred 1D | best in class |
| Multiple codes in a frame, with positions | yes | yes |

**Recommendation: keep DC14, CameraX + `zxing-cpp`.** Both are **new runtime dependencies**
(`androidx.camera:camera-camera2`, `camera-lifecycle`, `camera-view`, and the decoder), so they
need the maintainer's yes (Q2). Build the APK for `arm64-v8a` (and `armeabi-v7a` only if a
device needs it) so the native decoder doesn't add every ABI. Exact versions are pinned when
planning. If device tests on the real phone show poor 1D reads (small EAN on curved packaging),
swapping the decoder is one class behind the interface in F2.

### F2. One input, two sources (DC12)

The camera is a second producer of `Scan`s; the screens don't change:

- `ScanInputKind` gains **`CAMERA`**; `ScanEnding` gains **`CAMERA`** (shown in the scanner
  test).
- `ScanField` takes the device's input kind. With `CAMERA` it shows the viewfinder (F3) and calls
  the same `submit(raw, ScanEnding.CAMERA)`, so `ScanGate`, busy refusal, feedback lines, queues,
  `keepText` and refocus all behave as now.
- A camera read gets its own **repeat rule** (the camera sees the same code in every frame): a
  value is not read again while it stays in view, and not within **2 s** after it left (a wedge
  rescan after 300 ms stays as is). Outbound's *already scanned* and Picking's queue keep their
  own rules on top.
- The wedge keeps working on a camera device (a Bluetooth scanner in keyboard mode is just a
  wedge), so the key handling stays.

The decoding sits behind a small interface (`BarcodeDecoder`: frame in, list of codes with
format, text and position out), with the choice of code in plain Kotlin (F4) so it is unit
tested without a camera.

### F3. Where the camera shows: viewfinder strip vs a scan sheet

| | **A. Viewfinder strip** (recommended) | B. Camera button → full-screen sheet |
|---|---|---|
| Looks | a strip at the top of each scanning screen, about 30 % of the height, with an aiming line, torch and pause buttons | a camera icon in the field; a tap opens the camera full screen, one read closes it |
| Many scans in a row (Outbound, Picking SKUs, Stockkeeping) | point and read, the result line below updates | tap, aim, read, back, for every code |
| Screen space | uses the phone's extra height; the MT67-sized content stays below | none until opened |
| Battery, heat | camera on while a scanning screen is open; pauses after 60 s without a read (tap to resume) | camera on only while the sheet is open |

**Recommendation: A**, with the idle pause. It matches how the wedge works (always ready, no
extra tap), and the phone's extra height is exactly the room it needs. The strip:

- shows only on screens with a scan field, and only for camera devices;
- **folds away while the soft keyboard is open** (typing a quantity or a search) and comes back
  when it closes;
- stops the camera when the app goes to the background, the screen locks, or a dialog or a
  tray covers it. Since 2026-12-19 a tray fills the view **below the shell's top bar** (mobile
  tray rule, revised the same day; a shared `TrayPanel(title, onClose, modifier) { content }` in the app's
  `ui/ops/TrayPanel.kt`, last inside a full-size Box over the screen's content, and `Tray.vue` in
  the console; on `feat/history-shipped-orders`, not on `dev` yet). The
  screen's scan field stays composed and focused underneath, so a wedge scan still replaces the
  tray and Back closes it; the strip pauses while a tray is open (`OpsController.tray != null`
  for the Finder). A camera device closes the tray (✕ or Back) to scan again;
- a read flashes the strip's frame green and gives the existing haptic tick plus a short beep
  (setting; Q6); a refused read (busy, wrong shape) flashes orange with the line under the field
  as now.

### F4. Several codes on one label

A wedge reads what it is aimed at. A camera sees a whole shipping label: two or three codes
(S5), and on Shopee regular they hold different values (the SN and the courier's tracking
number). Once a claim also accepts the tracking number (S5), every code on a label leads to the
same order, so the choice matters less for claiming; it still matters for Outbound's record and
for our item labels lying side by side on a shelf. Options:

1. **Aiming line** (recommended): only a code that crosses the line in the middle of the strip
   counts; if two do, the one nearest the centre. Operators already aim a wedge, so it is the
   same gesture.
2. Per-screen preference: the screen says which shapes it wants (Picking: the order SN shape;
   Outbound: the tracking code) and the reader picks a matching code anywhere in view.
3. Show all codes found and let the operator tap one.

**Recommendation: 1 now.** 2 is a useful later addition once the TikTok/Tokopedia instant
labels are known (S5); it belongs with the "barcode rules as configuration" backlog item. 3 is
slow for the floor.

### F5. Phone layout ("slightly different", not a second app)

The screens stay the same; these rules change on a camera device or a tall screen:

| Area | MT67 (today) | Phone |
|---|---|---|
| Top of scanning screens | scan field first | viewfinder strip (F3), then the scan field |
| Scan field | read-only, **Type** opens the keyboard | the same field; **Type** stays, a tap still types. The keyboard opens only when asked, so the camera isn't covered by default |
| Keyboard | rare | normal: quantity fields use the number keyboard and **Done** submits, as today; the strip folds while it is open |
| Primary action (Submit, Confirm, *Count 36*) | in the flow | kept above the keyboard (`imePadding`), never hidden behind it |
| Focus rules (`noKeyFocus`, refocus) | needed for the wedge | kept: harmless, and a Bluetooth wedge may be paired |
| Home | buttons fill the height, 48–72 dp | buttons stop at 72 dp; a tall phone shows them in the **lower** part, within thumb reach (Q5) |
| Finder tray | the view below the top bar with ✕ since 3.1.1 (mobile tray rule) | the same; the strip pauses while it is open |
| Text size | as is | as is (Android's font scale applies) |

What decides the layout: **the device's scan input** (`camera` → strip and keyboard rules), not
the screen size. Height alone only drives what already adapts (Home, tray). That keeps one
switch per device and lets a tall scanner model stay a scanner. (Q3)

**Check size:** a phone AVD at the real phone's size, beside the MT67 AVD (UX.md §1.2 gains a
second target size; TESTING.md the AVD). Until the model is known (Q1): 1080×2400 at 420 dpi
(411×914 dp) with gesture navigation.

### F6. Choosing camera input on a device

- **Console:** the device settings radio gains *Camera* (`scan_input: camera`; backend
  `Literal["wedge", "camera"]` in both models). The Devices list shows the input kind beside the
  device (Q4).
- **On the device:** hidden settings gain *Scan input: Scanner / Camera*, like the *Peta gudang*
  switch: needed because a phone has to scan the **enrollment QR** before the server can push
  anything. The enrollment section shows its own camera button on any device with a camera
  (one read, then the code is submitted), so a brand-new phone can enroll without typing.
- **Default** when nothing is set: `wedge`, as today. Not auto-detected from the model (Q3).

### F7. Camera permission

- `CAMERA` in the manifest, with `<uses-feature android:name="android.hardware.camera"
  android:required="false"/>` so a device without a camera can still install it. (The MT67
  also has a camera, maintainer 2026-12-04; it stays on `wedge`.)
- Asked the first time a camera strip or the enrollment camera opens, with one line saying why.
  Denied: the strip shows *Camera not allowed* and a button to Android's app settings; typing
  still works.

### F8. Server, console and contract

- **Backend:** `scan_input` accepts `camera` in `DeviceConfigSettings` and `DeviceConfigResponse`.
  On the operator side that is a new enum value in a response, which old apps read as `wedge`
  (S3): additive in effect, the contract snapshot grows only if it records the values. No
  migration: the settings are kept as JSON in the device's `config` column and validated through
  the model (`device_config_service.settings_of`).
- **Console:** the radio, the device list column, i18n (`en`, `id`).
- **Versions:** app 3.2.0 (versionCode 15; 3.1.1 / 13 is the mobile tray patch and 3.1.2 / 14 the
  tracking-number claim, neither on `dev` yet), backend and console a minor each, unless they ride a release that already bumped
  them.

### F9. Testing

- **Compose UI (JVM):** Robolectric + `ui-test-junit4` run in `testDebugUnitTest` (added on
  `feat/history-shipped-orders`; `@Config(sdk = [30], application = android.app.Application::class)`,
  example `TrayPanelTest.kt`): the strip folding with the keyboard, pausing under a `TrayPanel`,
  the permission-denied state. No new test dependency needed for that.
- **Unit (JVM):** the code choice under the aiming line, the 2 s repeat rule, `ScanInputKind`
  parsing with `camera`, the config sync applying it, `ScanField` with `ScanEnding.CAMERA`
  through the same gate and busy rules.
- **Decoder:** instrumented test over a folder of real label and product images (masked, as in
  LABEL_PRINTING_FINDINGS) so a library swap is measured on the same set.
- **Emulator:** the AVD's virtual scene camera with an image (a QR and a Code 128 label) for the
  strip, permission flow and folding with the keyboard, at the phone size and the MT67 size
  (MT67 with input `wedge`: no change on screen).
- **Device day:** the real phone, in the warehouse light: labels, small EANs on curved packs,
  QR from the console's screen for enrollment, a shift of Outbound for heat and battery.
- **Backend:** the settings model accepts `camera`; the contract test passes.

### F10. Not in scope

- Reading several codes at once (batch Outbound) and the per-screen preference (F4 option 2).
- OCR of text on labels.
- A separate phone UI or tablet layouts.
- Play Store distribution (still OTA, Q21 in TODO.md is separate).

---

## 4. Questions

Each with a recommendation; "when" says when the answer is needed.

| # | Question | Recommendation | When |
|---|---|---|---|
| Q1 | Which phone model(s), and which Android version? Does it have Google Play Services? | Tell us the model; we plan for Android 11+ (the app's `minSdk` 30) without Play Services. The model gives the AVD size and the device-day checks | before planning |
| Q2 | New runtime dependencies: CameraX and a decoder. Which decoder? | **Yes to CameraX + `zxing-cpp`** (DC14); ML Kit bundled only if the device day shows weak 1D reads | before planning |
| Q3 | What makes a device a "phone": its scan input, its screen size, or a separate device type? | **Its scan input** (`camera`): one switch, pushed from the console or set in the hidden settings; screen size only drives what already adapts | before planning |
| Q4 | Console: only the radio, or also show the input on the Devices list? | Both: the list shows *Camera* beside the device, so a camera device is visible at a glance | planning |
| Q5 | Home on a tall phone: buttons at the top (as now) or at the bottom, within thumb reach? | **Bottom**, capped at 72 dp | planning |
| Q6 | A beep on each camera read, or only the haptic tick? | **Beep + haptic**, beep switchable in the hidden settings (a phone has no scanner beep) | planning |
| Q7 | Viewfinder strip (A) or a full-screen scan sheet (B)? | **A**, pausing after 60 s without a read | before planning |
| Q8 | Several codes in view: aiming line only (F4.1)? | **Yes**; per-screen preference later with the barcode rules | before planning |
| Q9 | Do phones run every screen, or only some (for example Finder and Stockkeeping, not Picking/Outbound)? | **Every screen**: the role decides what a worker sees, not the device | before planning |
| Q11 | Beyond QR and Code 128: read EAN-13/8 and UPC-A/E (supplier barcodes on products)? Anything else (Code 39, Data Matrix)? | **QR, Code 128, EAN, UPC**; nothing else unless a product turns up with it | planning |
| Q10 | Release: its own app release (3.2.0) with a small backend/console change, or wait for the next server release? | Ship the backend/console part with the next server release (the value is harmless before an app uses it), then the app | planning |

**Before planning:** Q1–Q3, Q7–Q9. The rest can be answered with the plan's P-* defaults.
