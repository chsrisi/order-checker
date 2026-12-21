# UX guide: the scanner app and the console

Maintained. Header checked **2026-12-13** at `dev` `c746bc2` (Android 3.1.0 / versionCode 12,
console 0.4.0 at `/` in backend 2.0.0). How the screens behave and the rules every screen follows. The code wins; this
guide follows it.

The design history is in [archive/V2_UX.md](archive/V2_UX.md): the v1 problem list (C1–C16,
A1–A11), one brief per screen with its rounds, and the questions answered on the way (Q31–Q38,
K1–K4, F1–F8, UX-T1–T7). Code comments cite it by section ("V2_UX §2.10"); those sections are
still there. Implementation detail is in [SYSTEM_REFERENCE.md](SYSTEM_REFERENCE.md) §12; the
picking rules in [archive/V2_PICKING_DELTA.md](archive/V2_PICKING_DELTA.md).

**Changing a screen:** a new screen or a real redesign starts with a brief in its feature's spec
(as CONSOLE_UX_SPEC did for step 15), with a wireframe and the questions; the maintainer accepts
it before it is built. When it is built, update this guide in the same change.

Contents: [1. Rules](#1-rules) · [2. Scanner app](#2-scanner-app-frontendclient-android) ·
[3. Console](#3-console-frontendadmin-web) · [4. Open](#4-open)

---

## 1. Rules

### 1.1 Both apps

- **Indonesian by default**, English per account. A worker's or admin's language is saved on the
  account (not the device or browser) and applies from the first screen after a login; the login
  screen and everything after logout are Indonesian. Every visible string comes from the
  resources (Android `values/` and `values-en/`, console `src/i18n/`). Glossary and word choices:
  [archive/V2_LOCALIZATION_DELTA.md](archive/V2_LOCALIZATION_DELTA.md).
- **Never colour alone.** A state also has a word: *Picking 2/5*, *Blocked*, "large change",
  *Late*.
- **Feedback stays out of the way.** Results and errors are inline lines or toasts. A modal is
  only for a question that needs an answer (a confirm, a choice).
- **Destructive or final actions ask first**, saying what they do (delete, revoke, release,
  cancel with picks, close a period). Actions that are easy to undo act at once with a toast
  (approve a device, log one out).
- **One way to refresh: live data.** Lists follow the WebSocket events; no refresh buttons except
  where the server work is explicit (Sync orders).
- **One look per role** (2026-12-19): the same role (a heading, a secondary line, a tray
  title, a done or partly picked state) has the same size, weight and colour on every page,
  tab, tray and screen, in both apps. The roles and their tokens are in
  [CODE_RULES.md](CODE_RULES.md) §2.4; tests in each app fail on a literal size or colour.
- **Mobile trays** (2026-12-19): on a phone (console below 768 px, the scanner app always) a
  tray (an item, a location, an order or a task opened from a list) covers the view **under the app's
  top bar**, which stays visible: no strip of the page, its toolbar or its search shows. Its
  title row has the close button (✕); no larger/smaller switch. One component draws every tray
  and the view draws inside it: `components/TrayPanel.vue` in the console (a right-hand drawer
  on a desktop), `ui/ops/TrayPanel.kt` in the scanner app. In the scanner app it stays
  non-modal: a scan still goes to the field underneath and replaces it; Back closes it.

### 1.2 Scanner app

- **Target device: the Newland MT67**, 480×800 at 240 dpi (320×533 dp). Every screen is checked
  at that size before it is done (an AVD with `hw.mainKeys=no`; [TESTING.md](TESTING.md)).
  Small_Phone and taller AVDs hide cut-offs.
- **Second target: the operations phone** (itel A6611L, 720×1612 at 320 dpi, 360×806 dp; the
  `oc_phone` AVD). It scans with the camera and types on the soft keyboard. The screens are the
  same; what changes follows the device's scan input, not the screen size (CAMERA_SCAN_SPEC F5):
  scanning screens start with the camera strip or a camera button (below), quantity fields use
  the number keyboard, the strip folds while the keyboard is open, and the primary action
  (Submit, Confirm, *Count N*) stays above the keyboard (the app frame pads for it). Home is
  unchanged: the buttons stay centred and stop at 72 dp. A camera screen is checked on both
  AVDs, the MT67 one on the scanner input (no visible change there).
- **Scanning** goes through `ui/scan/ScanField`: read-only while scanning (no soft keyboard;
  characters come from the key events, so the scanner must be in keystroke mode), submits on
  the device's suffix (Enter by default, Tab per device), clears and takes the focus back after
  every submit and dialog, ignores blank input and a double-fire within 300 ms. A tap or **Type**
  opens the keyboard for typing by hand. The hidden settings have a scanner test.
- **Camera input** (step 23, a device whose scan input is `camera`): the same `ScanField` also
  reads from the back camera, in one of two ways chosen per screen. A **strip** sits above the
  field, 30 % of the screen high (at least 160 dp), with a red aiming line, a torch and a pause
  button. Only a code under the line counts, and a label is read once while it stays in view.
  The camera zooms 2×, so a label is held a little away, not up close: too close it can't focus
  (the distance is checked on the phone, T23.6). A tap on the picture focuses on the line again.
  After 20 s without a read the camera stops and the strip shows its last frame with *Tap to
  scan*. It folds away while the keyboard is open and comes back when it closes (closing the keyboard
  ends typing on a camera device). It stops under a tray, a dialog, or when the
  app leaves the screen. A **sheet** is a camera button in the field. It opens the camera full
  screen; the first code under the line closes it and is submitted, and ✕ or Back closes it
  without a read. Per screen: the **strip** on Outbound, Stockkeeping (every step), Tasks (count
  and pick; on the pick task it spans the SKU and quantity row) and the scanner test; the
  **sheet** on Picking (order scan, SKU, list search) and the Finder. A read flashes the frame green, gives a haptic tick and a short beep (hidden
  setting *Bunyi saat kamera membaca*). A read the screen refuses flashes it orange, with the usual line
  under the field. The camera permission is asked when a camera view first opens. If it is
  refused, the view says *Camera not allowed* with a button to Android's settings. Type and a
  Bluetooth scanner keep working either way.
- **The scan field keeps the focus.** The top bar, menus and the task ⋯ never take key focus, so
  a scanner's Enter can't press Back. A field is never disabled while saving: a scan in that
  moment is refused with "Still saving. Scan … again." (Stockkeeping, Tasks, Finder) or queued
  (Picking order scan, Outbound).
- **Big targets:** at least 48 dp; Home buttons share the screen height (72 dp down to 48 dp)
  and the menu scrolls below that.
- **Errors are lines under the field**, red until the same value succeeds or × dismisses it; a
  scan never waits for a dialog.
- **No relogin for settings:** server address, suffix and map switch change from the hidden
  settings, the enrollment QR or the console's device settings.

### 1.3 Console

- **Every page works on desktop and phone.** Below 768 px (`useIsMobile`) tables become cards
  (or scroll sideways when they are a secondary detail table) and filters stack full width.
  A page is checked at 390 px and at desktop width before it is done.
- **Size** (T19.4; CONSOLE_COMPACT_DELTA rounds 1 and 3): everything (text, controls, menu,
  top bar, padding) is drawn at one factor, chosen per browser in the account menu like the theme:
  **Small** (80 %, the default on a desktop), **Medium** (90 %, the default on a phone: below
  768 px when the console loads) or **Large** (100 %, the console's size before). A size chosen
  in the menu is kept per browser and wins over either default.
  Built from `lib/tokens.ts`: Naive UI's sizes scaled through `themeOverrides`, ours as CSS
  variables (`--oc-bar-h`, `--oc-pad`, `--oc-font`, `--oc-font-note`, `--oc-figure`, `--oc-display`, …; the
  roles that use them: CODE_RULES.md §2.4). A page sets no fixed
  pixel sizes of its own: it uses the variables, or `calc(13px * var(--oc-scale, 1))`; media
  query breakpoints stay plain px (no `var()` there: the build rejects it; `cssRules.test.ts`). A list
  page's tab bar (`frozen-tabs`) is slim: 6 px around the tab text, and below it on the desktop.
- **Frozen lists** (2026-12-12; first on the Stock tab, CONSOLE_FINDER_TRAY_DELTA round 4): on
  every page or tab with a list, the page's header (title, toolbar, filters, alerts), its footer
  (pagination, *Load more*, *Show revoked*, *Close…*) and the table's header row stay in place;
  only the rows scroll. Intro notes scroll with the rows. **Desktop:** the page ends at the bottom
  of the window and never scrolls as a whole; a banner above it (Shopee IP, the attention block)
  shortens the list instead of pushing the footer off screen. **Phone:** the page scrolls, the
  header sticks under the app bar and the footer to the bottom of the screen. Built with
  `components/FrozenPage.vue` (how to use it is in its header comment); a new list page uses it.
  Not lists: Dashboard (a grid of cards), Import (a dry-run report), Settings, Dev → Marketplaces.
- **Navigation:** a left sidebar on desktop, the same menu in a ☰ drawer on phones (one menu
  definition, `src/nav.ts`; pages a role can't use are hidden). The menu ends with the
  console's version (*Console 0.2.0* / *Konsol 0.2.0*); the Server page shows it beside the
  server's.
- **A page's main action** (New worker, New task, Enroll a device, New admin) is a solid
  `type="primary"` button; `secondary` tints are for row actions and toggles.
- **Admins look at stock, they don't change it.** Stock changes come from the scanners.
- **Worker colours:** each worker has a colour from their username (12, light and dark sets),
  shown as a dot before the name everywhere and as the left line of a claimed order card.
- **Deep links:** `/orders?find=<order or label>` opens History with that search;
  `/orders?sn=<order>` lands on the order in Ongoing; `/tasks?task=N` opens a task.

---

## 2. Scanner app (`frontend/client-android`)

### 2.1 Login

- **Worker** dropdown (the 20 latest usernames on this device, kept across logout; removable in
  the hidden settings), *Log in*, *Manual input*. Choosing *Log in* shows the password and *Ask
  admin to approve*. Back returns to the start.
- **Ask admin to approve:** a waiting view with a 2-digit code, countdown and Cancel; the console
  shows the request on its header and Dashboard.
- **Switched by the console:** while idle in the foreground, the login screen polls every 5 s.
  A direct switch logs in by itself ("Logged in by the admin as *eko*"); a preselect opens the
  password step for that worker. The reason for a logout is shown under "Session ended".
  A revoked device says so and stops polling.

### 2.2 Shell, Home and Device info

- **Top bar:** title (Back arrow off Home), a **LAN** chip when on the fallback address, the
  username on the right, which opens Device info.
- **Home:** **Tasks (n)**, Picking, Outbound, Stockkeeping, Finder, in that order; the count is
  open tasks plus claimed orders not yet *Picked*, blocked tasks not counted.
- **Device info:** worker, device and status, app version, server facts, stock mode, live
  updates, network (main or LAN fallback), **Language** (*Indonesia* / *English*, saved to the
  account; the screen switches once the server took it) and **Log out** (asks first when scans
  are still queued).
- **Hidden settings** (hold the version label 5 s, PIN): server profile (addresses and Access
  token), check for an update, enroll by QR (with a camera button on a device that has a camera,
  T23.5: only the console's QR is taken), scanner test with the suffix, the scan input
  (*Scanner* / *Kamera*) and, on the camera, *Bunyi saat kamera membaca*, a *Zoom* choice and a
  line about each analysed frame (device tuning), *Peta gudang* switch,
  known workers.
- **Updates:** a banner for an optional update, a blocking screen for a required one; the
  console's *Update now* shows Android's install prompt once no scan is queued.

### 2.3 Picking

- Two tabs: **Input** and **List** (*Daftar*).
- **Input, Order mode:** only the scan box; scanning an order label claims it: any code on the
  label, the order number or the courier's tracking number (TikTok Shop and Tokopedia regular
  labels hold only that; 3.1.1). Every scan goes to the server, which names the order it claimed;
  a scan that names no order is red *Order not found* after one sync. **Item mode** (after a claim): SKU, quantity, Submit and the selected order's
  card. Over-quantity is warned after the pick, on the SKU the server stored.
- **Scan queue** (order scans): each scan gets a line, orange *… queued* while waiting or sending
  (*Order not found; refreshing…* while it syncs), gone when saved, red *… failed, please rescan*
  with the reason until rescanned or dismissed. An order held by another worker names them and
  offers **Ambil alih** (take over, with a confirm: the order and its picks move to you, stock
  unchanged); the old holder sees that the order left.
- **List:** every claimed order, expanded, the selected one highlighted; *Picked · n* collapsed
  at the bottom. A search bar on top takes typing and scans (SN, pickup code, tracking number,
  SKU, name) and never picks. A tap on any line selects its order; a line with picks offers
  **Remove** → unassign, which returns the stock at once.
- **Marketplace** (T18.10): every order card here and every order row in Tasks names where the
  buyer ordered (*Shopee*, *Tokopedia*, *TikTok Shop*, outlined in its colour as in the console;
  an unfamiliar one in grey as it came) after the progress line, dropping below it when the line
  is full: an 18-digit TikTok id needs the title's whole width on the MT67. An older server
  that doesn't send `platform` shows *Shopee*.

### 2.4 Outbound

- One scan field and the worker's own **open** label scans (until a period close), newest on top
  (the list returns to the top on each scan), with a tag filter. Scans are queued like Picking's: a label already scanned is
  grey *… already scanned* for 5 s.

### 2.5 Tasks

- **List:** manual tasks first (oldest first), then claimed orders by ship-by; *Blocked* shown in
  words. An order row opens Picking with that order; it leaves the list once *Picked*.
- **Count task:** Stockkeeping's Count locked to the task's location and item, **blind** (the
  recorded quantity is never shown); a wrong shelf or item is refused. Save → back to the list.
- **Pick task:** the task's lines under the scan fields (required and picked), the over-pick
  warning, Remove on a tapped line; done when every line is exact.
- **Can't finish** (⋯): a reason (*Not enough stock*, *Item not found*, *Damaged* or free text);
  the task waits as *Blocked* for an admin.

### 2.6 Stockkeeping

- Three actions with one line each: **Receive** (add), **Count** (set), **Move** (transfer).
- Every action is the same steps with a step bar: **Location › Item › Quantity › Confirm** (Move
  adds a destination). The item step takes a SKU, a supplier barcode or anything the server's
  lookup finds once, and shows the recorded quantity there. Confirm shows before → after per
  location and a button naming the action ("Count 36"). A Count that changes more than half the
  recorded quantity says "large change".
- After confirming: a result line, then the next item **at the same location**; *Done* leaves.
  No undo.
- **`single` mode:** an item recorded elsewhere asks *Use 201* or *Move it to 203 first* (never a
  silent move); Move moves everything.
- Locations compare case-insensitively and keep the spelling on record. With a warehouse layout,
  locations show their labels (*L2 Cluster 5 · 210*) and a typed label counts as its id.

### 2.7 Finder

- One scan/search field. Results show each item's locations. A search with **one result**, or a
  tap, opens the **tray**: the screen under the top bar, with ✕ (the mobile tray rule, §1.1;
  3.1.1, before: half the screen with *Perbesar*), not a modal, so a new scan goes to the field
  and replaces it; Back closes it. The tray survives leaving the Finder.
- **Tray content** (live): each location with its quantity, most first; stock without a location;
  the total. No stock: *Stok belum dicatat* and **Catat lokasi** (a Count locked to the item,
  inside the Finder). An assembled item without stock lists its parts (*Dirakit dari*), each
  with its locations or its own *Catat lokasi*.
- **Bin lookup:** a search that is a location on record adds *📍 Lokasi 203 · barang: n* on top,
  opening the items kept there.
- **Map** (server `WAREHOUSE_MAP` and the device's *Peta gudang* both on): the floor of the
  item's location above its lines; the item's cluster filled, outlined and labelled; floor chips
  when it is on several floors; *tidak ada di denah* for a location on no cluster; tapping a
  cluster opens its location tray. Pinch to zoom, drag to pan. No full-map screen yet.

---

## 3. Console (`frontend/admin-web`)

Groups and pages (`src/nav.ts`): **Dashboard** · **Administration**: Overview, Workers, Devices,
Settings · **Operations**: Overview, Orders, Tasks · **Warehouse**: Overview, Stock & finder,
Import, Labels · **CRM**: Overview (CRM is parked, no release planned) · **Dev** (dev account): Accounts,
Marketplaces, Logs, Audit log. Indonesian names: Ringkasan, Administrasi (Pekerja, Perangkat,
Pengaturan), Operasional (Pesanan, Tugas), Gudang (Stok & cari barang, Impor, Label); Dashboard stays English.
**Overview** (step 20, CONSOLE_ONBOARDING_DELTA round 1; `/overview/oc|wms|crm|admin`, first in
each group, where the app's tile leads): one frame (`OverviewPage`) for every app: *Needs you now*
(alerts with *Open*, or "Nothing needs you right now."), *Numbers* (each opens its page, filtered
where it can: *Instant / same day* sets the Orders filter, *Parts to record* opens Stock's *To
record* tab via `?tab=unrecorded`), the app's own block, and *Pages* (the group's other pages
with one line each). Order Checker: connection warnings, blocked tasks, orders needing attention,
late orders; ongoing, due today, late, instant / same day, after the cutoff, being picked, packed
and not closed. WMS: parts selling without a location (the first five listed); sales with a
location, parts to record, items in stock. Admin (Administration only; Dev has no overview): the
login requests to approve, Shopee refusing the IP, devices waiting; devices online, workers; the
device grid. CRM: the parked note. *Late* = ship-by passed and not packed; *due today* = ship-by
later today (P-297). **Dashboard**: the login requests, every app's *Needs you now* (most urgent
first), then one card per app (its tile, name, two or three numbers, *Open overview*; CRM's says
parked).
The account menu has Theme, Size and Language, and **Open routers** first when `GET /auth/handoff`
says `available` (T24.5: a routers permission and `ROUTERS_CONSOLE_URL` set; desktop and phone
alike). It opens a blank tab at once (pop-up blockers), cuts the tab's link back to the console,
asks for a one-time code and sends the tab to routers' `/sso#code=…`; on an error the tab closes
and a message says why (`lib/routersHandoff.ts`). **Top bar** (T19.7, `docs/prototypes/title-bar`):
every group belongs to an app: Order Checker (Operations), WMS (Warehouse), CRM, Admin
(Administration, Dev); the Dashboard and Server to all. On the desktop the left shows the four
apps as tiles: the page's app lit with its name, the others grey tiles, all lit on the Dashboard;
a tile opens its app's overview. A strip in the app's colour runs under the bar (none on the
Dashboard), and the page title sits in the middle (hidden on the Dashboard below 1000 px). On a
phone: *Orders ( [tile] OC )*, the page alone on the Dashboard. The app names are the only text
in Lora; pages have no title row of their own. The browser tab reads *Bakingholic Console* on the
Dashboard and *Orders · Order Checker* elsewhere, with *(dev)* on a non-production server. The Shopee IP banner is one line (title, IP, *Copy*, *Details* for the explanation, ✕).

### 3.1 Dashboard

- Device cards (label or model, status line, worker, app, last seen; revoked hidden), login
  requests waiting for approval, *Blocked tasks (n)* linking to Tasks, shortcuts to the groups.

### 3.2 Workers

- Search and **New worker** (username rule checked inline). Desktop table / phone cards with
  *devices now*, Language, and a ⋯ menu: reset password (says it signs out everywhere), log out
  everywhere, delete (the dialog lists everything it removes and suggests a reset instead).

### 3.3 Devices

- Table / cards with a **status line**: *● Online · dina*, *◐ Logged out, reachable*, *○
  Offline*, or a running switch or command. *Show revoked (n)*.
- Actions by status: pending → **Approve**; active → **Switch worker…**; ⋯: Rename…, Device
  settings…, Update now, Reload settings (active only), Log out this device, Revoke… (asks;
  final). A revoked device has no actions.
- **Switch worker…:** search, *Log in directly (no password)* or *Select on the scanner*, a
  summary line saying exactly what happens; then the card shows waiting, done, expired (*Try
  again*), replaced or dropped.
- **Device settings…:** server address and fallback, scan input (*Device decides*, *Scanner
  (keyboard)*, *Camera*: a note says camera needs app 3.2.0+), suffix, map; empty means the
  device keeps its own. The device moves only after the new address answers.
- A pushed scan input shows as a small tag beside the device's name (table and cards): *Camera*
  or *Scanner (keyboard)*; none when the device decides (step 23, camera delta Q4).
- **Enroll a device:** a one-time QR with the code in large type, its validity and address;
  "Enrolled: <name>" when the scanner uses it.

### 3.4 Orders

- **Needs attention** (T18.8), above the tabs at every width: devs first get red alerts about the
  marketplace connections; then, for every console account while something blocks an order, one
  amber one-line banner (`oc-strip`: one text line high, like the Shopee IP banner; *Orders need attention: n orders can't go ahead as they are · sync
  problems · lines that match no item*) with *Show*. The list is cards in a wrapping grid (one column on a
  phone): order number, marketplace, what is wrong, since when; for a line, its listing name,
  quantity, SKU and listing id, and a hint on how to fix it.
- **Marketplace** (T18.9): every order card, paired row and history row carries a small outlined
  mark in the marketplace's colour (Shopee orange, Tokopedia green, TikTok Shop black, white in
  the dark theme (T19.1); an unfamiliar one in grey, as it came). The marketplace filter appears beside the courier filter once the ongoing orders come
  from two marketplaces (History has none since it shows only days).
  An instant or same-day order shows an *Instant / same day* tag: the delivery option says so
  (Tokopedia's "Instant", "Same day economy", "Same-day delivery", "Same Day 8 hours"), or the
  courier name does (Shopee's "SPX Instant", "Anteraja Sameday"); hyphens count as spaces. The
  card shows the delivery option after the courier.

- **Desktop, Ongoing:** paired rows: each ongoing order beside the open scans that pack it; scans
  that match no order first (*⚠ Scans with no ongoing order*); empty slots say why. Inline filter
  chips; a footer with the counts. The head is two rows per column (T19.5): *Ongoing orders*,
  search, type chips, *Sync orders* ⋯ / couriers, marketplace, *Hide packed & ticked*, the count
  line at the right; *Outbound scans*, tag chips, *Export CSV* / select all, *n shown of m*. At
  1600×750 and Small size the stack above the rows (top bar, tabs, head) is 141 px without a
  banner. The old *two lists* layout and its switch are gone (removed 2026-12-06). The board ends at the bottom of the window under the attention block (§1.3; it
  was a fixed `100vh − 140 px`, which a banner pushed off screen).
- **Phone:** tabs *Pesanan · Pengiriman keluar (n) · Riwayat*; a card lists its scans. The
  heads have no title row (the tab names the list): search, chips and *Sync orders* first, then
  couriers, the toggle and the counts.
- **Order card:** two head lines (T19.3, maintainer 2026-12-12): *SN · Created 14:05 · ship by
  13 Dec 08:00 (8 hours)* with the pickup code at the right; then the marketplace mark, *Instant
  / same day*, the state, packed or ticked, *Came in after 17:00*, the worker and the courier.
  *Created* (*Masuk*) is when the order became processable, else when we first saw it, the date
  too when not today, nothing for an older order until its next sync. What is left before
  ship-by counts whole days, else hours, else minutes (*Late* once passed). *Came in after
  17:00* (*Masuk setelah 17:00*, `ORDER_DAY_CUTOFF`) marks an order that became processable
  after the cut-off, only on that day: from the next day it is that day's work and the chip goes.
  On a phone the times take their own row under the number. Then the state in words (*Not started*, *Picking n/m*, *Picked*,
  *partly packed · 1/2 packages*, counted over live packages only (a superseded, invalid or cancelled package is not a parcel, T16.4), *Late*), worker with colour, ship-by, courier; packed and
  hand-ticked cards start collapsed and sink under *Packed · n*. A claimed card has *Berikan ke…*
  + **Pindahkan** (reassign with its picks) and **Lepas** (release; disabled while it has picks).
  Hand-ticks live in this browser only.
- **Close:** the button names its scope (*Close all N scans…*, *… "tag"…*, *Close N selected…*);
  the review is frozen when it opens and lists scans per tag and the orders that become done.
- **History:** *By day* only (the *Orders* and *Closed scans* views went in 2.1.0), one
  server-side search (from 2 characters, `/` focuses, Esc clears), a date range, *Load more*; an
  exact SN, tracking number or label answers "did it leave?". A day lists every order that left
  (shipped, to confirm, completed, to return) and every order a close completed, next to that
  day's scans. Operations scan every order, so an order with no scan is tagged *Not scanned* and
  the day header counts them (*⚠ N not scanned*); one that left unscanned sits on its ship-by
  day. An order row opens its tray (side panel on desktop, under the app bar on a phone, §1.1):
  marketplace, status, SKU progress, worker, courier, buyer, times, each item with *picked /
  ordered* (the line tags of the order card), its packages and notes.
- *Sync orders* on demand (`POST /admin/orders/sync`, T19.1): TikTok Shop / Tokopedia (unless its
  sync is off, running, or ran less than 30 s ago), then Shopee with a refresh. The message says
  what each did, e.g. *Shopee synced · TikTok Shop / Tokopedia synced less than 30 seconds ago*: green when
  all went well, amber when only TikTok Shop / Tokopedia failed, red when Shopee failed (with why).
  Before T19.1 the button reached neither TikTok nor, within two minutes of a sync, Shopee. The
  server also syncs every `SHOPEE_AUTO_SYNC_SECONDS`, resting 21:00–06:00.

### 3.5 Tasks

- Filters (worker, type, status; default Open + Blocked, *Recently closed* folded) and **New
  task** (*Count* · *Pick*). The list is grouped by worker (unassigned first, highlighted), each
  worker followed by their claimed orders as read-only rows linking to the order. Desktop: the
  worker's heading and the table's header row stick to the top of the list while its rows
  scroll. Phone: cards, also for a filtered list.
- **New count:** item search; a bin in `multi` mode, the item's location shown in `single` mode;
  says the count is blind. **New pick:** lines (a bundle shows "picked as: …"), reference,
  worker.
- **Detail** (side panel / page): lines, stock log rows, the count result ("Counted 17 ·
  recorded 20 · −3"); Reassign, Cancel (asks whether to return picked stock), Close as picked
  for a blocked pick task.

### 3.6 Stock & finder

- Tabs **Stock** (live table / cards; search over SKU, name, location or barcode; chips *Zero or
  less*, *No location*, a location picker; CSV; a name is found by its words in any order, and
  matches the location or chips hide are counted beside the result, *4 more outside the filters ·
  Show all*, on a phone in the sticky toolbar), **Changes** (every stock change, newest first,
  last 7 days by default, filters; reasons in words with links to the order or task) and
  **To record** (*Belum dicatat*: parts sold in 90 days with no location, with the coverage line;
  CSV).
- **Item card** (side panel on desktop / the tray on a phone, §1.1): name, SKU, barcode, each location with its
  quantity and the total, open orders needing it, its last changes.
- Locations show their labels when a layout is loaded.
- **Finder tray** (Stock tab; built, T17.1–T17.5; spec and decisions in
  [CONSOLE_FINDER_TRAY_SPEC](CONSOLE_FINDER_TRAY_SPEC.md) and its delta). One selection drives
  the table row, the sidebar and the map:
  - **Selecting** an item (row, barcode hit), a location (a *📍 Lokasi 203 · n barang* row under
    the search when the search is a location on record) or a cluster (a tap on the map)
    selects it. The sidebar shows the item card, or *items at this location*; each line opens
    its item.
  - **Map** (server `WAREHOUSE_MAP` on and a layout with a drawing): a head bar *Peta ▸* under
    the table. Closed by default; selecting expands it on the floor with the most stock of the
    item, its clusters filled, outlined and labelled (never colour alone), floor chips when it
    is on several floors, *… tidak ada di denah* for a location on no cluster. The head
    collapses it (then it shows *Peta · L2 Cluster 1*); a manual collapse sticks for the
    session, opening it by hand re-arms the default. ＋ − (or two-finger pinch, or the wheel once zoomed
    in or with Ctrl) zoom 1–5×; zoomed in, a drag pans; at 1× the page scrolls over the map
    (CONSOLE_FINDER_TRAY_DELTA round 3). Clusters are keyboard buttons. Flag off or no layout: no head, the page as before.
  - **Desktop:** the page fills the window and never scrolls as a whole, on every tab (To record
    and Changes freeze their own toolbar and *Load more*, §1.3). On the Stock tab the tabs, the
    toolbar and the table header stay put, only the table body scrolls, its pagination pinned
    below it; the map below that, 30 % of the window height when open (head and floor chips
    included; a *not on the map* note shares the chips' line); the sidebar on the right scrolls
    on its own (CONSOLE_FINDER_TRAY_DELTA rounds 4 and 6).
  - **Location selection = location filter** (delta round 5): a cluster click, the bin row
    (which clears the search) and the multi-select location dropdown set both the sidebar's
    location list and the table's filter. The sidebar ✕, the same cluster again or the filter's
    × clear both; an item opened from the filtered table keeps the filter, and its ✕ goes back
    to the location list. Clearing a selection keeps the map on the floor it showed.
  - **Phone (below 768 px):** with no tray open, the toolbar and the map (head, and the drawing
    when open, at most a third of the screen) stick under the app bar while the cards scroll.
    A selection opens the tray under the app bar (§1.1, mobile trays), on every tab: the item
    (SKU, name and ✕ in the tray's title row) with the map right under its location lines, or a
    location's items with the map under them. No size switch.
  - No *Catat lokasi*, no parts of assembled items (TODO.md §7), no trial events.

### 3.7 Settings, Import, Labels and Dev

- **Settings:** the server IP Shopee last refused, with copy.
- **Warehouse → Import** (admins and dev): upload an Excel file, always a dry run first, then
  apply; seeding outside development needs a typed confirmation.
- **Warehouse → Labels** (`/warehouse/labels`, `labels.print`: admins and dev; step 22):
  item, carton and location labels. Header: the kind as tabs (*Item*, *Carton*, *Location*). Top, within
  reach: the preview, drawn by the server at true size (each row an image as wide as the roll, in
  mm; a long job scrolls inside it), *Outlines* off by default, errors and warnings per line (a
  refused code, cut text); beside it *Output* with the printing state beside its title (*Printing off*, *Test printing*,
  *Printers ready*): *Print* with copies (off while `LABEL_PRINT` is
  off or the preview has an error), *Download PDF*, *Show ZPL* and the queues' state. Below:
  *Add* (item search as everywhere; locations one by one, a whole cluster or all; carton
  numbering, *carton n of m*), then the job's lines in a full-width table (label count, the
  values typed for them, empty = the item's own; *Edit item*, also on Stock's item card, with
  `warehouse.import`: the eight label fields, a saved field marked *console's* and can be handed
  back to the import), then a closed *Label settings* section, rarely needed by operations: the layout, the code
  content (default, a preset such as the Access format, or an own format), and a copy of the
  layout and stock for this page only (*Download JSON* to commit it). Phone: one column in the same
  order, lines as cards, the preview fits the width. Checked at both widths and accepted (2026-12-19, mock
  backend with test data).
- **Dev → Accounts** (admin accounts), **Marketplaces** (was *Shopee*, `/dev/shopee` still
  leads there; one password unlock for both connections, a window that keeps edits when it
  ends). Every marketplace is one card in the same layout (`MarketplaceConnectionCard`), top to
  bottom: title and state tag, what is connected (label/value rows, never a token), problems,
  how to connect, *Authorize on …*, the address the marketplace sent you to (pasted; a bare
  code works too), the shop ID, *Connect*. *TikTok Shop / Tokopedia* shows the shop and the
  authorization's and access token's time left, and adds *Development Shop*. *Shopee* shows the
  shop, the authorization's, the refresh token's and the access token's time left (tag
  *Authorize again* and a warning when Shopee refused the refresh token), and keeps the tokens
  by hand in a closed *Tokens by hand* section below its form. Time left reads the same
  everywhere: days, then hours, then minutes, or *expired*. A redirect back to the page fills the
  right card (TikTok's carries our `state`, Shopee's `shop_id`) and leaves the address bar;
  pasting is the tested way. **Logs** (a card opens the full JSON line), **Audit log**.

---

## 4. Open

UX items not built or not decided; each is tracked in [TODO.md](../TODO.md):

- A "not on the map" warning in Stockkeeping (§7).
- Finder extras: order labels and SNs, live and recent searches; a full-map screen (§7).
- Count screen: skipping the location scan (UX-T6), task screens iterated after use (UX-T7)
  (§4).
