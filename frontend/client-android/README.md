# Order Checker operator app v2 (Android)

Kotlin + Jetpack Compose app for the warehouse scanners (Newland MT67, Android 11). It speaks
operator-client **contract v2** (`/v2`, see `docs/API.md`) and updates itself over the air
from the backend. (The v1 Flutter app it replaced was removed in backend 2.0.0.)

## Build

Requirements: JDK 17+ (Android Studio's `jbr` works) and the Android SDK with platform
`android-37.2` and build-tools 37.

```bash
./gradlew lint testDebugUnitTest assembleDebug          # debug: com.bakingholic.orderchecker.debug
./gradlew assembleRelease                                # signed release (needs the key, below)
./gradlew assembleRelease -Poc.unsignedRelease=true      # unsigned, as CI builds it
```

Debug builds use the `.debug` application id and a `-debug` version suffix, so they install
next to the release app and can never update it. Debug builds also allow plain HTTP to the
emulator host `10.0.2.2`; release builds allow plain HTTP only to `192.168.1.50`.

### Emulator rehearsal build

`assembleRehearsal` is the release build (R8, release signing, production application id)
that also allows plain HTTP to the emulator host `10.0.2.2`. It exists only to rehearse OTA on
the emulator against a local backend (IMPLEMENTATION_PLAN T6.14); never publish it to devices.
Sign it with a throwaway key through the `OC_*` variables, never with the production key.

## Versions

`gradle.properties`: `oc.versionCode` (integer, sent as `X-Client-Version`) and
`oc.versionName`. Raise `oc.versionCode` by 1 for every APK you publish and never reuse one:
the backend refuses a lower or equal code, and Android refuses downgrades.

## Release signing

The key is generated and kept by the maintainer (`docs/archive/V2_SPEC.md` §12). Create
`keystore.properties` in this directory (git-ignored):

```properties
storeFile=/home/<you>/keys/orderchecker/orderchecker-release.p12
storePassword=<password>
keyAlias=orderchecker
keyPassword=<same password>
```

or set `OC_KEYSTORE_PATH`, `OC_KEYSTORE_PASSWORD`, `OC_KEY_ALIAS`, `OC_KEY_PASSWORD`. Without
either, `assembleRelease` fails on purpose. Verify before publishing:

```bash
$ANDROID_HOME/build-tools/37.0.0/apksigner verify --print-certs app/build/outputs/apk/release/app-release.apk
```

Then publish it with the backend script (`docs/OPERATIONS.md` "Publishing a client release").

## Server profile and hidden settings

The app talks to the backend through a **server profile**: `primary`, optional `fallback`,
optional Cloudflare Access service token (`docs/SYSTEM_REFERENCE.md` §12.4). A release
build defaults to the production LAN server `http://192.168.1.50:8000`. Debug and rehearsal
builds default to `http://10.0.2.2:8000` (a local backend on the emulator's host) and must never
point at production; override either with `-Poc.defaultServer=...` (for example
`http://10.0.2.2:8010` for a mock on another port). `DevelopmentServerTest` checks the debug
default. A connection failure (DNS, TCP, TLS, timeout, Cloudflare 52x, Access block page)
moves to the other address; any HTTP answer, even 4xx, does not. On the fallback, a "LAN" chip
shows and the primary is probed every 3 minutes.

**Hidden settings:** hold the version label at the bottom for 5 seconds, then enter the PIN.
The PIN is build configuration and never committed: put `oc.settingsPin=<digits>` in
`~/.gradle/gradle.properties`, pass `-Poc.settingsPin=...`, or set `OC_SETTINGS_PIN`. A build
without a PIN cannot open the settings. There you can edit the profile (no relogin needed),
see the app version and the device registration, and remove names from the login picker's
list of the 20 most recent workers (one by one, or all after a confirmation). The list is
device-local; a removed name comes back on that worker's next login.

## Language (Indonesian default)

The language belongs to the **worker** (`docs/archive/V2_LOCALIZATION_DELTA.md` rounds 4-5, T10.8).
The device's system language is ignored.

- The server puts it in the access token's `lang` claim (`AccessClaims.language`; missing or
  unknown = Indonesian). `SessionManager` keeps **the language on screen**
  (`core/languageAfter`, P-41): a session start (password login, approved login request, the
  admin's direct switch, all through `accept`) and an app restart (`restore()`, from the stored
  token, so offline too) show the claim; a refresh keeps the language on screen (a change made
  elsewhere waits for the next session start, LQ19). After a successful save the app refreshes
  once, so the stored token carries the new claim and a restart keeps it. Logout, a
  revoked device, a session the server ended and no session at start show **Indonesian**
  (LQ16). With no worker (login, update and hidden-settings screens) it is Indonesian.
- It is stored in plain `SharedPreferences` (`ui_prefs`/`worker_language`, P-37) before the
  flow changes and read in `MainActivity.attachBaseContext`. When `AppViewModel.language`
  differs from the activity's, `MainActivity` covers the screen and recreates, so Home never
  shows in the previous worker's language; the view model and the open screen survive. The
  pre-T10.8 hidden-settings key (`language`) is dropped on start (LQ20).
- The worker changes it on **Device info** (Language, above Log out): `PUT /v2/me/language`,
  shown only once saved; a failure shows the error and keeps the language (P-42). The row
  needs `/v2/meta` `features.worker_language` (P-43; Device info fetches `/v2/meta` again if it
  is missing, e.g. after an offline start).

- `res/values/strings.xml` is Indonesian (the default, `tools:locale="id"`);
  `res/values-en/strings.xml` is English. Never add `values-in/` or `values-id/`.
- **Adding a string:** add the key to **both** files, with the same numbered arguments
  (`%1$s`, `%2$d`). `StringResourcesTest` fails on a missing key or a different argument.
- In Compose, use `stringResource(R.string.…)`. Text built outside Compose (controllers, view
  models, `StockFlow`, the updater) is a `UiText` (`UiText.res(R.string.…, args)`,
  `UiText.join(…)`), resolved in the UI with `asString()`; `UiText.Raw` is for a server `detail`
  or a name. Unit tests read it in English with `.en` (`core/English.kt`).
- `HardcodedTextTest` fails on a literal with letters passed to `Text(…)`, a `label`/`title`/
  `contentDescription`, `say(…)` or `ScanFeedback`; interpolations and symbols are fine.
- Words: the glossary in `docs/archive/V2_LOCALIZATION_DELTA.md` (rounds 1-2). A **"Close" button** is
  `R.string.action_close`, "Close" in both languages.
- Server errors (T10.4): `net/ServerError.kt` maps the error `code` the backend sends on /v2
  (docs/API.md "Error codes") to a `code_*` resource, filling `params` in order;
  `ActionResult.Failed.message` and `ApiException.error.text()` use it. An unknown code, no code
  (an older server) or a missing param shows the English `detail`. A new code the worker can
  meet: add it to `MESSAGES` and both strings files; `ServerErrorTest` checks the arguments and
  that API.md lists it.
- Not translated on purpose: the `detail` of a code the app does not know, SKUs, order SNs, the scan suffix key names (*Enter*, *Tab*), the stock mode value, an installer
  message from Android itself. A *Can't finish* quick reason is sent to the admin in the
  worker's language.

## Sessions and live updates

- Every request carries `X-Client-Version: <versionCode>`. A 426 (or WS close 4426) shows the
  update screen.
- Tokens are encrypted with an Android Keystore AES-GCM key and kept in DataStore; backups and
  device transfers exclude them. The app reads only `sub`, `sid` and `exp` from its token (no
  local verification), and refreshes a minute before expiry.
- A 401 triggers one refresh, shared by all requests in flight, and one retry; if the refresh
  is rejected the app logs out (this is how "log out everywhere" reaches a device).
- `/v2/ws` reconnects forever with backoff (1 s doubling to 30 s, ±20 %) and at once when the
  network comes back. Close 4401 or 1008 → one fresh ticket, then a session check.
- **Connection banner** (`ui/ConnectionBanner.kt`): on Home, once live updates have been down
  for 5 s (timer keyed on "not connected", so retry cycles do not restart it), a slim amber
  strip says the data may be out of date and the app is reconnecting. It reflects live updates
  only, not HTTP failures (a failed scan shows its own message), has no button, and is not
  shown on Login, Settings or the update screens.

## Over-the-air updates

The updater (`updater/`) does not depend on the login state. It checks `GET
/v2/client/latest` on **every** address of the profile:

- at app start, before the login screen;
- on resume (at most once a minute);
- every 15 minutes in the background (WorkManager);
- on "Check for update now" in the hidden settings.

Every check and download sends `X-Device-Token` when the app has an **update token** (T8.2).
The app asks for one (`needs_token`) at register and in the login-screen poll while it holds
none; an approved device gets it in the answer. It is kept AES-GCM encrypted with its own
Keystore key (`device/UpdateTokenStore.kt`, alias `oc_update_token`) and cleared when the server
says the device is revoked. The server only requires it once the maintainer closes public
access (OPERATIONS "Closing public update access").

A release below `min_supported_version_code` (or any 426) shows a blocking "Update required"
screen. A newer optional release shows a banner with **Update** / **Later**. Before
installing, the app checks the SHA-256 against `latest.json`, and that the package name and
signing certificate match the installed app and the versionCode is higher. Then it installs
through a PackageInstaller session.

What an operator sees on Android 11 (checked on the API 30 emulator):

1. The first update asks for **Install unknown apps** for Order Checker. Android restarts the
   app after it is granted; tap **Update** again.
2. The Android prompt "Do you want to install an update…?" → **Install** (every update, one
   tap; Android 11 cannot skip it).
3. On devices with Google Play Protect, **every** update may show "App scan recommended"
   (Play Protect has not seen the new APK): **More details → Install without scanning** (do
   not send the app to Google). The MT67 may not have Play services; check on the device day.
4. The app closes; reopen it and the version label shows the new build.

## Device identity

On first use the app creates an EC P-256 key pair in the Android Keystore (`oc_device`,
non-exportable, signing only). After every login it calls `POST /v2/device/register` with the
public key, model, Android version and versionCode, signing the access token's `sid`. New
devices are `pending` in `GET /admin/devices`; the console approves or revokes them (T8.1).
When the server answers 403 "Device revoked" (it also ends the session), the app stops retrying,
logs out locally and shows "This device was revoked by the admin." on the login screen. Revoked
is final: a recovered scanner is reinstalled.

The login screen polls `POST /v2/device/state` every 5 s while it is idle and the app is in the
foreground (`DeviceStatePoller`, T8.7), signed with the device key over
`oc-device:state:<device_id>:<nonce>`; the nonce starts with the device's Unix time, so the
device clock must be within 5 minutes of the server's. A direct switch by the admin stores the
handed-over session and goes home; a preselection opens that worker's password step; the reason
for an admin logout shows under "Session ended". Tokens that arrive after the poll was
cancelled are given back. Registration retries with backoff when offline (it is idempotent on the server), and the
hidden settings show the device id and status. Uninstalling the app (or clearing its data)
deletes the key: the device then registers as a new `pending` device.

## Layout

- `core/`: app identity (`AppInfo`: versionCode, contract).
- `net/`: server profile, address switching, HTTP client.
- `auth/`: tokens (encrypted store, claims), `SessionManager` (login, refresh, logout).
- `ws/`: `/v2/ws` client, frame parser, backoff, close-code rules.
- `settings/`: profile store, PIN gate. `meta/`: `/v2/meta`. `ui/`: Compose screens.
- `api/model/` (generated, `build/generated/openapi`): models from `backend/openapi/v2.json`.
  Regenerated on every build; never edit or commit them.
- `updater/`: update policy, APK verification, download, PackageInstaller, periodic worker.
- `device/`: Keystore device key, registration with retry, the update token store, and
  `DeviceConfigSync` (T8.5): settings pushed from the console, fetched with the update token at
  start and whenever a register or poll answer carries a new `config_version`. Scan suffix and
  scan input apply at once; a pushed server profile only after `net/probeProfile` reached one of
  its addresses (otherwise the old profile stays), and never logs anyone out. A service token
  the server doesn't send keeps the one typed in hidden settings. `DeviceCommandRunner` (T8.4b)
  runs *Update now* and *Reload settings* from the console: from a `device_command` socket
  frame or the login-screen poll, each id once; an update waits until no scan is queued or
  sending (`AppViewModel` sets `busy`), is acknowledged (signed `/v2/device/ack`) and then
  shows Android's install prompt. `DeviceEnroller` (T8.3): hidden settings → *Enroll by QR*
  (`ui/EnrollSection.kt`) takes the wedge scan of the console's QR (`oc-enroll:1:<address>:<code>`)
  or a typed 8-character code, posts `/v2/device/enroll` to that address, stores the update
  token and the registration, and applies the config. The camera reader plugs in there later
  (DC12).
- `scan/` + `ui/scan/`: the wedge scan input (T6.15a): `ScanField`, suffix setting, scanner test.
- `ops/` + `ui/ops/`: the logged-in app (V2_UX §2.2): `OpsRepository` (orders, picks, outbound
  history and stock from `/v2/ws` snapshots, requested on every connect; actions over `/v2`),
  `OrderLogic` (progress, search, over-quantity), `OpsController` (actions with v1's messages;
  holds the selected order), `MainShell` (home with Orders / Stockkeeping / Finder, username →
  Device info with Log out) and the scaffold screens copied from v1.
- Finder (T13.4, V2_UX §3.2): `ops/FinderLogic.kt` (pure: an item's locations and quantities
  from the stock snapshot, the parts of an assembled item, bin lookup) and
  `ui/ops/FinderScreen.kt` (results, the tray drawn on `ui/ops/TrayPanel.kt` over the screen
  under the shell's top bar, never taking the scan field's focus; Back closes it), *Catat lokasi* as a `GuidedStockFlow`
  Count with `StockLock(task = false)`). The tray state lives in `OpsController.tray`; an
  assembled item's parts come from `OpsRepository.itemParts` (`GET /v2/items/{sku}/parts`).
- Warehouse map and labels (T13.8): `ops/WarehouseLayout.kt` (the `/v2/layout` model,
  `LocationIndex`: exact/prefix matching, `displayLocation`, `fromInput`; `regionAt`,
  `mapPlan`), `ops/LayoutStore.kt` (fetched at most every 10 minutes, cached in
  `filesDir/warehouse-layout.json` for offline, with its ETag in `warehouse-layout.json.etag`
  sent as `If-None-Match`, so an unchanged layout is a 304), `ui/ops/FloorMap.kt` (Canvas
  drawing, zoom and pan, tap). Shown when `features.warehouse_map` and the *Peta gudang* switch
  (`ScanPrefs.mapOnDevice`) are on (`mapShown`); the console can push the switch per device
  (`warehouse_map` in `DeviceConfigSync`, T8.5). Trial events go through `OpsController.event`, fire-and-forget.
- Stockkeeping (T6.15e, V2_UX §2.10): `ops/StockFlow.kt` is the guided flow as a pure state
  machine (location → item → quantity → destination → confirm; the single-mode "recorded at
  another location" choice; before → after; the large-change rule), unit-tested in both stock
  location modes. `ui/ops/StockScreen.kt` renders it. `GuidedStockFlow` takes a `StockLock` and
  a `submit` override, for the count task (T9.4). The screen waits for `/v2/meta`'s
  `stock_location_mode` before it starts: in `single` mode a location that differs from the
  record would merge the item's stock into it.
- Tasks (T9.4, V2_UX §2.9): Home's first button, "Tasks (n)". `OpsRepository.tasks` loads
  `GET /v2/tasks` on every connect (there is no WS command for tasks) and then follows
  `tasks_update`. `ops/TaskLogic.kt` merges manual tasks (oldest first) with claimed orders not
  yet *Picked* (by ship-by, derived with `OrderLogic.progress`) and counts the open ones (blocked
  tasks wait for the admin). `ui/ops/TasksScreen.kt`: the list; an order-task opens Picking with
  that order; a count task is `GuidedStockFlow` with a blind `StockLock` (no location in `single`
  mode, P-29) and `submit` → `POST /v2/tasks/{id}/count`; a pick task is the Picking pattern
  (SKU, Qty, Submit Scan, lines with Remove). *Can't finish* sits in each task's ⋯ menu.

## Scanning (keyboard wedge)

Every scanning screen uses `ui/scan/ScanField`. While scanning, the field is **read-only**: it
opens no input session, so the soft keyboard stays closed, and the characters are taken from the
key events. The configured suffix (Enter by default, or Tab) submits; the field clears itself and
keeps focus (a screen can move on instead, e.g. SKU → quantity, with `refocusAfterScan`; it
comes back after a pop-up closes). The same value twice within 300 ms (a double fire) is dropped. To type by hand, tap
the field or press **Type**; the keyboard opens and closes again after the submit.

**Scan queue (T12.2).** On the Picking order scan and Outbound, a scan never waits for the
previous one: `ops/ScanQueue` sends them one at a time in the order scanned and shows a line
under the field for each (`ui/ops/ScanQueueLines`, newest first, five shown and the rest
counted). Orange while queued or sending ("… queued"; a claim not found says it is refreshing),
removed on success, red "… failed, please rescan" with the reason until the same value succeeds
or the worker taps ×. An outbound label already scanned shows grey for 5 s (it is recorded).
The same value already waiting is not queued twice. Queues live in `OpsController` (in memory):
leaving the screen keeps them sending; logging out with scans waiting asks first; a killed app
loses them. Other scanning screens still refuse a scan while saving ("Still saving").

The suffix is set per device in the hidden settings → **Scanner**. The scanner test there
accepts both suffixes and shows each value, its length and the key that ended it, and warns
when the scanner sends a different suffix from the setting.
