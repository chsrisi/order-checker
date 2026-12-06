# Android connection banner: spec (T6.15f)

> **Archived 2026-12-06**: built and merged (PR #63, T6.15f). A historical record, not
> maintained: what the banner does now is in
> [client-android/README.md](../../frontend/client-android/README.md) and [UX.md](../UX.md).
> Not checked when it closed: the banner stacked with the update banner on the MT67.

Status: **decided 2026-12-06** (§8); implementation waits for a go-ahead. Checked against `dev` at `9982d88`. No code
changes. Planning flow step 1 (CLAUDE.md); if the answers below are taken as recommended, no
delta round is needed and this becomes one task in the step list.

## 1. Verdict: a small change

One Compose component, two strings, one pure visibility rule, tests. No server change, no
contract change (operator contract v1 and v2 snapshots untouched), no migration, no new
dependency. It does not need a spec of its own beyond this page. The only real design work is
*when* to show it (§4) and *where* (§5).

## 2. Current behaviour (verified in the code)

- `WsClient` (`ws/WsClient.kt`) exposes `state: StateFlow<State>` with `DISCONNECTED`,
  `CONNECTING`, `CONNECTED`. It loops forever with `Backoff` (1 s doubling to 30 s, ±20 %), asks
  for a fresh ticket per attempt, and `kick()` skips the remaining wait (called from the
  `ConnectivityManager` default-network callback, `AppGraph.kt:224`).
- During one outage the state cycles `CONNECTING → DISCONNECTED (backoff wait) → CONNECTING …`.
  A banner bound straight to the state would flicker on every attempt.
- The state ends in `DISCONNECTED` and the loop returns (no retry) only on `NotLoggedIn`,
  `UpgradeRequired` and the `UPDATE_REQUIRED` close; those screens already take over.
- The only user-visible trace today is the "Live updates" row in Device info
  (`MainActivity.kt:152`, strings `ws_connected` / `ws_connecting` / `ws_offline`: *connected /
  connecting… / offline*). `wsState` is already in `AppViewModel` (line 105).
- On every `CONNECTED`, `OpsRepository` asks for fresh snapshots (orders, items, stocks) and
  refreshes tasks, so recovery needs nothing from the banner.
- While the socket is down the lists on screen stay as they were (stale), and nothing says so.
  Scans and picks still go over HTTP; a failed one already shows `err_offline` on its own
  line (`OpsController.kt:140, 222`). So **WS state is not the same as HTTP reachability**.
- Layout: `App()` in `MainActivity.kt` is a `Column` with `UpdateBanner` (a padded `Card`,
  takes layout space, hidden in Settings) above the content `Box`, and a `VersionLabel` strip
  below. A banner in the same column pushes content down; it never overlays it.
- v1 (Flutter, `frontend/client`) had "WebSocket Connection Lost" with a *retry* button after
  5 attempts (archive/V2_UX.md C15). v2 never gives up, so nothing needs a manual retry to
  *work*; DEPLOY_RUNBOOK §3 and KNOWN_LIMITATIONS #8 describe v1 and stay true for it.

## 3. What the banner is for

An operator on the MT67 must know, without opening Device info, that the orders and stock on
screen may be out of date because the live link is down, and that the app is retrying by
itself. It is not an error and must not alarm or block (scanning keeps working).

## 4. When it shows

A pure function `connectionBannerVisible(state, sinceMillis, now)` (unit-testable, no Compose):

- hidden when `CONNECTED`;
- shown when not connected for more than a grace period (proposal **5 s**), counted from the
  last time the state was `CONNECTED`, not from each `CONNECTING`, so attempts do not reset it;
- never shown at app start before the first connect has had its grace period;
- only on the logged-in `Home` screen (not Login, Settings, update screens).

## 5. Look and placement

- A slim one-line strip (not a Card with 8 dp margins) in the `Column` above the content,
  below the update banner; amber/neutral, not error red. Height about 40 dp; text may wrap to
  two lines at 320 dp wide, so use `heightIn`, not a fixed height.
- Wording (Indonesian default, English in `values-en`; no "WebSocket"):
  - id: *Tidak terhubung. Data mungkin belum terbaru. Mencoba lagi…*
  - en: *Not connected. Data may be out of date. Reconnecting…*
- Optional action: **Try now** (`ws.kick()`), a text button on the right. It only skips a
  backoff wait; during `CONNECTING` it does nothing visible (see Q2).
- A test tag `connection_banner` (the update banner uses `update_banner`).

## 6. Tests and checks

- Unit: the visibility function (grace, no flicker across CONNECTING/DISCONNECTED cycles,
  hidden on connect, not shown before first grace). Fails without the fix by construction.
- Compose/UI test with the tag, if the project already has an instrumented harness; otherwise
  the unit test plus the manual check.
- `StringResourcesTest` and `HardcodedTextTest` already guard both strings files.
- **MT67 check (480×800 at 240 dpi, `hw.mainKeys=no`):** stop the backend, wait the grace
  period, see the banner on Home; confirm it does not cover the scan field or the order list,
  wraps cleanly with the update banner also showing, and disappears after the server returns.
- Docs: android README "Sessions and live updates", `docs/UX.md` (line 269 mention), SYSTEM_REFERENCE
  if it lists client behaviour; close T6.15f in `TODO.md` §2.1 and the §7 backlog line in the
  same change, and update the IMPLEMENTATION_PLAN tracker row. T6.15's other leftovers (the old
  "Client v2" list) are a separate decision.

## 7. Questions (each with a recommendation)

| # | Question | Recommendation |
|---|----------|----------------|
| Q1 | Small change or full spec flow? | Small change: this page is the brief, one task, no delta. |
| Q2 | Include a *Try now* button? | No for the first cut. Reconnection is automatic and network changes already kick it; a button that does nothing during `CONNECTING` invites repeated taps. Add it only if device use shows operators waiting. |
| Q3 | Grace period before showing? | 5 s. Covers a backend restart blip and app start; long enough that a normal reconnect is silent. |
| Q4 | Should the banner also reflect failed HTTP calls (server reachable or not)? | No. Keep it to live updates; HTTP failures already show per scan line. One honest meaning is better than a merged guess. |
| Q5 | Wording says "data may be out of date"; is that the right promise? | Yes. After reconnect the snapshots are re-requested, so the claim is exactly what is at stake. |
| Q6 | Show on Settings and Login too? | No: Login has no live data, Settings is a PIN-gated admin screen. Home only. |
| Q7 | Update the v1 wording in DEPLOY_RUNBOOK §3 / KL #8? | Leave until v1 retires with v3 (TODO §6); they are correct for v1. |

## 8. Decisions (maintainer, 2026-12-06)

Q1 accepted: small change, no delta. **Q2: no** *Try now* button (§5's optional action is dropped).
Q3 to Q7 accepted as recommended (5 s grace, no HTTP failures in the banner, wording as in §5,
Home only, v1 notes left alone). Open: none.

## 9. MT67 check (2026-12-06)

AVD `MT67` (API 30 `google_apis_playstore`, 480×800 at 240 dpi, `hw.mainKeys=no`), debug build
against a throwaway local backend, logged in as a test worker. Connected: no banner. Backend
stopped: after about 5 s the amber strip shows on Home and on *Ambil barang*, wraps to two
lines, pushes the content down and leaves the scan field fully visible. Backend restarted: the
strip is gone after the reconnect. Not checked: the banner together with the update banner.
