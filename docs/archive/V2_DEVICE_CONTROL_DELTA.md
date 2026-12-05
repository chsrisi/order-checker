# v2 device control: decisions

> **Archived 2026-12-05**: v2 is closed ([V2_DELTA](V2_DELTA.md) Delta 18). A historical record,
> not maintained: what's built is in [SYSTEM_REFERENCE.md](../SYSTEM_REFERENCE.md), and what
> is still open is carried in [TODO.md](../../TODO.md).

Decision delta for [V2_DEVICE_CONTROL_SPEC.md](V2_DEVICE_CONTROL_SPEC.md) (SPEC below). Where they
disagree, this file wins, and later rounds win over earlier ones. Code checked at `6a21190`.

Status key: ✅ decided · ⚠️ revisit · ❓ open (working default stated) · 📌 kept for later.

## Round 1 (2026-12-04)

The maintainer accepted every recommendation of SPEC §3 except DC9, which waits for the device.

### R1.1 Decisions

| Ref | Decision | Status |
|---|---|---|
| DC1 | The update endpoints take the **device token** of V2_DELTA Q9 (hash in `auth.devices.token_hash`, checked in PostgreSQL only). The token goes on `/v2/client/*` and `/v2/device/config`. The state poll keeps its signatures (W3). No new column, so T8.2 has no migration. | ✅ |
| DC2 | Public access closes through a **server setting**, default off, flipped by the maintainer once the console shows a token on both devices. No app release is tied to it. | ✅ |
| DC3 | The enrollment QR carries **only the address and a one-time code**. The profile and the service token come from the server. | ✅ |
| DC4 | QR enrollment makes the device **`active`** at once. Bootstrap enrollment (`pending` + approve) stays. | ✅ |
| DC5 | The device enrolls from **hidden settings** (PIN) → "Enroll by QR", through its scan input, with **typing the code** as the fallback. | ✅ |
| DC6 | Commands reach a logged-in device over **its user socket**, a logged-out one through **the state poll**. No device-level socket. | ✅ |
| DC7 | `update_now` **downloads now and shows the install prompt** when the screen is idle. No silent install. | ✅ |
| DC8 | The device config starts with **server profile, scan input (`wedge` now, `camera` later), scanner suffix, device label**. The map switch joins if the map work wants it per device. | ✅ |
| DC9 | MT67: a QR read from a screen, and AES-GCM in its Keystore. | ❓ device day 2; working default: both work, typing the code covers the first |
| DC10 | Order **T8.2 → T8.5 → T8.4b → T8.3**. Device-day-2 acceptance in one session with the map trial. | ✅ |
| DC11 | Device actions are written to **`auth.audit_log`** from T8.4b on (approve, revoke, logout, switch, commands, enrollment, config edits). | ✅ |
| DC12 | Enrollment goes through **one scan-input interface** (wedge now, typed code as fallback). The camera reader is a later step and plugs into that interface; step 8 adds no dependency. | ✅ |

### R1.2 Consequences and corrections to the SPEC

- **Plan written:** IMPLEMENTATION_PLAN step 8, "Device control" (T8.2, T8.5, T8.4b, T8.3),
  planning defaults P-69–P-78.
- **Releases:** the DC2 setting means no Android build *needs* the token on the update path, so
  the rule "never in the same release as the map" holds by construction. Android work may ship
  in one release or two (T8.2 + T8.5, then T8.4b + T8.3); the maintainer chooses at release time.
- **Audit (DC11) changes W-delta R1.2 / L2** for device actions only: they were log-only and are
  now also rows in `auth.audit_log`. Login requests stay log-only.
- **Phones and camera scanning** are a backlog item after step 8 (IMPLEMENTATION_PLAN §5). Step 8
  carries only the `scan_input` key and the scan-input interface.

### R1.3 Open questions

| # | Question | Working default | Needed by | Status |
|---|---|---|---|---|
| DC9 | MT67 reads a QR from a screen; MT67 Keystore does AES-GCM | Both work; the typed code covers a failed screen read; if AES-GCM fails, keep the token in app-private storage and record it in KNOWN_LIMITATIONS | Device day 2 | ❓ |
| – | One Android release or two for step 8 | Decide at release time (R1.2) | Release | ❓ |
| – | Map switch in the device config | Only if the map work asks for it | T8.5, or later as an additive key | 📌 |

## Round 2 (2026-12-04)

### R2.1 Decisions

| Ref | Decision | Status |
|---|---|---|
| DC13 | **`bwip-js`** is the console's barcode library (runtime dependency of `frontend/admin-web`, approved). It draws the enrollment QR in T8.3 and is added with T8.3, not before. Chosen over Naive UI's built-in `NQrCode` because label printing (Code 128, EAN-13, QR, DataMatrix) will need it later; one barcode library from the start. Import only the symbologies used. | ✅ |
| DC14 | **Camera reading, recorded for the phone step:** CameraX + the `zxing-cpp` Android wrapper (maintained, all common symbologies, no Google Play Services). Alternative: ML Kit barcode scanning, bundled model (≈2.4 MB). Avoid `zxing-android-embedded` (maintenance mode). Decided in the phone spec, not in step 8. | 📌 |

### R2.2 Consequences

- IMPLEMENTATION_PLAN T8.3 and P-78 name `bwip-js`; the "no new dependency" condition is gone.
- The backlog item "Operations phones as devices" carries DC14 as its starting recommendation.
