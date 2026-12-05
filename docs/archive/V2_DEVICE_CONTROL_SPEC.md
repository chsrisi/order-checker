# v2 spec: the rest of step 8 (device token, QR enrollment, device commands, device config)

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

Status: **decided 2026-12-04** (V2_DEVICE_CONTROL_DELTA round 1; DC9 waits for device day 2). No code changes. Checked against `dev` at `6a21190` (PR #25
merged, Android 2.4.0 / versionCode 8). Covers IMPLEMENTATION_PLAN "Later in step 8": T8.2,
T8.3, T8.4b, T8.5. Background: V2_SPEC §4A, V2_DELTA Q5 and Q9, V2_WORKER_SWITCH_SPEC/DELTA (W3,
W5, W7), V2_SERVER_ADDRESS §4.2 and §7. Precedence once decided: delta > plan > this spec.

Runs in parallel with the warehouse map (T6.25, T6.26, another session). The shared files and
the release rule are in §5.

## 1. What exists today (verified in the code)

| Area | State at `6a21190` | Where |
|---|---|---|
| Device registry | `auth.devices` with `status` pending/active/revoked, `public_key` (P-256), **`token_hash` already present and never written** | `models.py` `Device`; migration `e5b8f3a1c2d4` |
| Registration | `POST /v2/device/register` needs an operator access token, signs the token's `sid`, binds the session; a revoked device gets 403 and loses the session (W9) | `routers/device.py`, `services/device_service.py` |
| Device proof | ECDSA over `oc-device:state:<device_id>:<nonce>`, nonce once in Redis, max 1 poll per 2 s | `device_assignment_service.py:283` |
| Device state poll | `POST /v2/device/state`, **only from the login screen, every 5 s, in the foreground** (W5). Returns an assignment and the last logout reason | `DeviceStatePoller.kt` |
| Update endpoints | `GET /v2/client/latest`, `GET /v2/client/apk/{version_code}`: **public**, not gated, no token | `routers/client_release.py` |
| Updater | WorkManager check every 15 min plus a button in hidden settings; tries **every** profile address; sends `X-Client-Version` and the `CF-Access-*` headers; installs through a `PackageInstaller` session, which **asks the user to confirm** (not a device owner) | `updater/*.kt` |
| Server profile | `ServerProfile(primary, fallback, accessClientId, accessClientSecret)` in DataStore; `AddressSelector` (switch on connection failure, probe the primary); "LAN" chip; editable only in hidden settings behind the build-time PIN (P-13) | `net/ServerProfile.kt`, `net/AddressSelector.kt`, `ui/SettingsScreen.kt` |
| Scanner | Keyboard wedge (`ScanInput.kt`, Enter or Tab suffix). The app has **no camera permission**. Operators already scan the QR tracking code on Shopee labels at Outbound (V2_ORDERS_SPEC rule 4), so the MT67 engine probably reads QR codes. The MT67 **also has a camera** (maintainer, 2026-12-04) | `scan/`, `AndroidManifest.xml` |
| Audit | `auth.audit_log` and `queries.record_audit` exist since T11.3. Device actions still log only (L2, R1.2) | `services/account_service.py` |
| v1 | The Flutter client never calls `/v2/client/*` (`client_v1.json` has no such route). Nothing here touches contract v1 | |

**Consequences for the plan:**
- T8.2 probably needs **no migration**: the column is there. One is needed only if we also
  want `token_issued_at` (DC1).
- The stage-2 **client** prerequisites of V2_SERVER_ADDRESS §7 (profile, address switch,
  service-token headers) are **already built**. T8.3 and T8.5 only add ways for a profile to
  *reach* the device. The backend prerequisites (`--proxy-headers`, `CF-Connecting-IP`) are not
  part of step 8.
- The state poll does not run while a worker is logged in, so it cannot carry `update_now` to a
  device in use (DC6).
- `update_now` cannot install silently: Android asks the person holding the device (DC7).
- **Coming after step 8 (maintainer, 2026-12-04):** ordinary operations **phones** as devices,
  scanning with the **camera** through an image barcode-reader library (a new dependency, its own
  spec; §5 backlog of the plan). Step 8 must not assume a keyboard wedge: the device config gets
  the scan input (DC8), and enrollment must work on a phone (DC5, DC12).

## 2. Per task

### T8.2 Device token on the update endpoints

**Why:** the APK and the release metadata are reachable by anyone who can reach the server.
That is harmless on the LAN but matters once `api.<domain>` exists (stage 2). The token also
lets the server see which device downloaded which build.

**Proposed shape:**
- Approving a device (or enrolling it, T8.3) makes it **eligible**. The device **collects** a
  random token once, at its next `register` (every login) or `state` poll. The server keeps only
  `token_hash`. The token is never logged.
- Android keeps the token encrypted with an AES key in the Keystore (the existing EC key signs
  and cannot encrypt). It is sent as `X-Device-Token` on `/v2/client/*` only.
- Revoking clears `token_hash` (W7: revoked is final).
- **Two switches, not one release.** The backend accepts the token from day one and stays public.
  Closing public access is a **server setting** (`CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN`, default
  false). The maintainer flips it after the console shows a token on both devices. No app release
  is tied to it, so it can't coincide with the map release (§5). Flipping back is an `.env`
  change.
- With the setting on: missing or unknown token → 401, revoked → 403. A `Required` update
  (`min_supported_version_code`) still needs the token. A device that lost its token gets a new
  one at its next login.

**Risk:** the updater is how every fix reaches the devices. A bug in sending the token, with the
setting on, leaves a device unable to update without a USB install. Hence the setting, the
default, and the console's "token: yes/no" column before anyone flips it.

### T8.3 QR enrollment

**Why:** a new or replacement device (W7: a reinstall is a new device) needs the server
address, in stage 2 also the service token, and an approval. Today that means typing in hidden
settings and an approve click.

**Proposed shape:**
- The console (Devices) creates a one-time **enrollment code**: random, valid 10 minutes, kept in
  Redis, at most one live per admin. It is shown as a QR.
- **The QR holds no secret beyond the code:** `oc-enroll:1:<address>:<code>`, where `<address>` is
  the address the device can reach first (stage 1 and 2: the LAN address). Plain ASCII, no
  separators a wedge might mangle.
- On the device: hidden settings (PIN) → "Enroll by QR" → the device's scan input: the wedge
  on the MT67 now; the camera once the camera reader exists (DC12). The code can also be **typed**
  (short, e.g. 8 characters without look-alike letters, shown under the QR), so a device with
  neither still enrolls. The app posts
  `POST /v2/device/enroll` (no user token) with the code, the public key, model, Android version
  and app version, signed with the device key over `oc-device:enroll:<code>`.
- The server checks and consumes the code. It creates or updates the device as **`active`**
  (V2_SPEC §4A.2: an admin started it) and returns the device id, the device token (T8.2) and the
  device config (T8.5), which includes the server profile with the service token. A revoked key
  stays revoked.
- The console's QR dialog shows "enrolled: <model>" live (the existing `devices_update`) and
  closes.

**Why not put the profile in the QR:** the Cloudflare service token would then be on a screen,
in photos, and typed out by a keyboard wedge into whatever field had focus.

### T8.4b Remaining device commands (`update_now`, `refresh_config`)

**Proposed shape:**
- A command is stored in Redis per device (latest wins per kind, TTL 24 h, like the W4
  assignment), and audited in `auth.audit_log` (admin, device, command).
- **Delivery (DC6):** to a logged-in device, a WS message `device_command` on that device's
  user socket (sessions are already bound to the device). To a logged-out device, the state poll
  carries it. A closed app gets it on its next start (the poll or the socket after login). The
  device acks with `POST /v2/device/ack` (signed) and the console shows "done" or "waiting".
- `update_now` = check and download now, then show the install prompt (DC7). It does not
  interrupt a scan in progress: the prompt waits for the screen to be idle, like the
  existing optional-update banner.
- `refresh_config` = fetch T8.5's config again. **Needs T8.5**, so T8.5 is built first.

### T8.5 Per-device config

**Proposed shape:**
- `GET /v2/device/config` (signed, or the device token, DC1) returns
  `{version, server_profile, settings}`. The app applies it at start, after enrollment, on
  `refresh_config`, and when `version` in the state poll or `register` answer differs from the
  one it holds.
- Stored as `auth.devices.config` JSONB (**a migration**) over global defaults from the server
  settings. The console edits it per device.
- **Server profile pushes:** a pushed profile is applied only after the new primary answers
  `GET /meta` (otherwise keep the old one and report it). Applying never logs the worker out
  (tokens do not depend on the host, V2_SERVER_ADDRESS §4.2).
- **What goes in `settings`** is the open question (DC8). Candidates seen in the code: scanner
  suffix and accept-any (`ScanPrefs`, now local), the device label, and the map switch the map
  work adds to hidden settings. **New:** the **scan input**, `wedge` | `camera` (only `wedge` is
  valid until the camera reader is built; the key is there so phones need no schema change),
  and possibly a **device kind** (`handheld` | `phone`) if layouts differ.

## 3. Questions (each with a recommendation)

| # | Question | Recommendation | Needed by |
|---|---|---|---|
| DC1 | Device credential on the update endpoints: the **device token** of Q9, or a **signature** with the existing key? | **Token.** Q9 decided it; checking it needs only PostgreSQL. A signed request needs a nonce in Redis, and Redis being down must never block an update. Token on `/v2/client/*` and `/v2/device/config` only; the state poll keeps its signatures (W3). No `token_issued_at` column: no migration for T8.2 | planning |
| DC2 | How does public access close? | **A server setting**, default off, flipped by the maintainer once both devices show a token in the console. Never in the same release as the map (§5) | planning |
| DC3 | What does the enrollment QR carry? | **Address + one-time code only**; the profile and the service token come from the server | planning |
| DC4 | Does QR enrollment approve the device (`active`) at once? | **Yes**: the admin generated the code. Bootstrap (`pending` + approve) stays for OTA installs | planning |
| DC5 | Where does the device scan it? | **Hidden settings** (PIN) → "Enroll by QR", through the device's scan input, with **typing the code** as the fallback. A login-screen button would let anyone holding the device start it, though the code still gates it. The build-time PIN works on a phone too | planning |
| DC6 | How do commands reach a logged-in device? | **The user socket** while logged in, **the state poll** while logged out. No device-level socket (V2_SPEC §4A.4's idea) unless this proves too slow | planning |
| DC7 | What does `update_now` do, given Android asks before installing? | **Download now, then the install prompt** when the screen is idle. Silent install would need device-owner provisioning, a separate project | planning |
| DC8 | Which settings go in the device config besides the server profile? | Start with **server profile, scan input (`wedge` now, `camera` later), scanner suffix, device label**. Add the map switch if the map work wants it per device. Anything else: name it | planning (list); details can follow |
| DC9 | Device checks: can the MT67 scan engine read a QR from a **screen** (not paper) into the wedge? Does its Keystore do AES-GCM? | **Check on device day 2.** If the screen QR fails: type the code (DC5) until the camera reader exists; the MT67's camera then covers it | device day 2 |
| DC12 | Does T8.3 wait for the camera reader, or bring it in? | **Neither: T8.3 goes through one scan-input interface** (wedge now, typed code as the fallback). The camera reader plugs into the same interface in its own step, and enrollment gains it without changes. Keeps the new dependency out of step 8 | planning |
| DC10 | Order and releases | **T8.2 → T8.5 → T8.4b → T8.3** (T8.3 uses T8.2's token and T8.5's config). One Android release for all four, or two (T8.2+T8.5, then T8.4b+T8.3). Device-day-2 acceptance in one session with the map trial | planning |
| DC11 | Should device actions (approve, revoke, logout, switch) move into `auth.audit_log` now that it exists? | **Yes, with T8.4b**: one audit place for every device action. Changes R1.2/L2 (log only) | planning |

**Before planning:** DC1–DC8, DC10–DC12. **On device day 2:** DC9.

**Note for phones (later):** a phone may sit on mobile data, not the warehouse Wi-Fi. It then
reaches only `api.<domain>` (stage 2), so the enrollment QR's `<address>` must be one the
device can reach (the console could offer LAN or domain). Not needed while only MT67s on the
warehouse Wi-Fi enroll.

## 4. Contracts and migrations

- `client_v1.json`: unchanged (v1 calls none of these).
- v2 snapshot (`client_v2.json`, `openapi/v2.json`): grows. New `/v2/device/enroll`,
  `/v2/device/config`, `/v2/device/ack`; an optional `X-Device-Token` header on `/v2/client/*`;
  optional fields in the register and state answers (token once, config version, commands).
  Additive while the DC2 setting is off. Flipping it is the one breaking change, and older builds
  are protected by the "token on both devices" rule.
- `route_roles.json`: the console routes (enrollment code, commands, config) are admin.
  Regenerate.
- Migrations: **none for T8.2** (DC1). **One for T8.5** (`auth.devices.config` JSONB, additive).

## 5. Running in parallel with the warehouse map

- **Release rule:** no build that needs the device token on the update path ships together with
  the map. With DC2 the token never *needs* to be there until the maintainer flips the setting,
  so this holds by construction.
- **Shared files (append-only, regenerated by whoever merges second):** `/v2/meta` features,
  `main.py` router includes, `openapi/v2.json`, `client_v2.json`, `route_roles.json`, console
  `schema.d.ts`, `API.md`, the §7 tracker; Android hidden settings (map switch vs "Enroll by QR"),
  `strings.xml` (both languages, own comment block), `AppGraph`, generated models.
- **versionCode** is bumped only at release, not in a feature branch.
- **Mine alone:** `device/`, `updater/`, `DeviceStatePoller`, `routers/device.py`,
  `routers/client_release.py`, the console device pages.
