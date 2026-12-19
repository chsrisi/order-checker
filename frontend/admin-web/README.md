# Order Checker Console (Vue admin, v2)

The admin app, served at **`/`** (since backend 2.0.0, T21.2; at `/console/` before, beside the
Flutter admin it replaced, V2_DELTA D1). Screens are rebuilt one at a time for better
UX, not ported (V2_DELTA Delta 5). How the screens behave and the rules they follow: `docs/UX.md`
(a new screen starts with a brief in its feature's spec; the history is `docs/archive/V2_UX.md`).

Stack (V2_DELTA Q13): Vue 3, Vite, Vue Router, Pinia, Naive UI, `bwip-js` (barcodes and QR
codes, V2_DEVICE_CONTROL_DELTA DC13; import per symbology, e.g. `qrcode` + `drawingSVG` from
`bwip-js/browser`, see `src/lib/qr.ts`); API types from
`backend/openapi/admin.json` via `openapi-typescript`. Dev only: TypeScript 5, `vue-tsc`, Vitest,
jsdom.

## Develop

```bash
npm ci
npm run dev                    # http://localhost:5173/, API proxied to 127.0.0.1:8000
OC_BACKEND=http://host:8000 npm run dev   # another backend
npm run lint && npm run typecheck && npm test && npm run build
```

ESLint (`eslint.config.js`, T14.4) runs the recommended rules of `@eslint/js`,
`typescript-eslint` and `eslint-plugin-vue`, without the plugin's template layout rules: formatting
is not linted. Suppress a finding only on its line, with the reason
(`<!-- eslint-disable-line <rule> -- why -->` in a template).

The dev server proxies the same paths as nginx (`/auth`, `/admin`, …, `/ws`), so the app is
same-origin in development and production.

## API types

`src/api/schema.d.ts` is generated and **committed** (the Docker build has no access to
`backend/`). After an admin API change, regenerate the export (`backend`: see TESTING "Client
contracts and OpenAPI exports"), then run `npm run gen:api`. CI runs `npm run check:api`, which
fails when the committed file is stale.

## Sessions (T7.2, P-20)

- Login: `POST /auth/admin`. The access token lives only in memory, and the refresh token in
  `sessionStorage`: a reload keeps the session, closing the tab ends it.
- A 401 triggers one refresh (shared by concurrent requests) and one retry. A failed refresh
  logs out with "Session ended".
- Live updates: the v1-framed `/ws` with a one-use ticket from `POST /auth/ws-token`, with
  endless backoff (1 s to 30 s). A revoked session is closed by the server; the reconnect's
  ticket request then fails, and the console returns to the login screen.

## Layout

- Location labels (T13.7, MQ11): `lib/locations.ts` (`displayLocation` → *L2 Cluster 1 · 203*,
  `displayLocations` for joined strings, `labelOf`, `locationFromInput`: id first, then
  label, else as typed) and `stores/layout.ts` (`GET /v2/layout` once, then revalidated with
  its ETag at most every 5 minutes; none installed → ids only). Used by Stock & finder (table,
  location picker, search by label, item card, changes), Orders (pick lines) and Tasks (detail,
  count dialog). The stock CSV gets its `Location Label` column from the server.
- `src/api/`: `http.ts` (fetch + refresh-once), `ws.ts` + `backoff.ts`, `schema.d.ts`
  (generated), `index.ts` (app-wide client).
- `src/stores/`: `session.ts` (tokens, login/logout/refresh), `live.ts` (WS state and frames;
  `snapshot(command)` re-requests a list on every reconnect), `workers.ts`, `orders.ts`
  (ongoing orders, picks and open scans from live frames; hand-ticks in `localStorage`;
  `release`/`reassign` of a claimed order, T12.4, shown by `components/orders/ClaimActions.vue`
  in an expanded claimed card).
- `src/lib/`: tested pure helpers (`orders.ts` progress/packed/filters, `workers.ts`,
  `time.ts`) and composables (`usePaged.ts` for `X-Total-Count` history pages, `usePolling.ts`,
  `theme.ts`: account menu → Theme → System / Light / Dark, kept in `localStorage`
  `oc.console.theme`; it also sets `data-theme` and `color-scheme` on `<html>`). Custom CSS
  colours that differ per theme come from Naive's `useThemeVars()`, not
  `prefers-color-scheme`, so they follow the toggle.
- `src/nav.ts`: the one menu definition (Dashboard; Administration, Orders, Warehouse groups) for
  the desktop sidebar and the mobile drawer (below 768 px); a page without a view routes to
  `PlaceholderView`.
- `src/components/AppShell.vue` (header, sidebar/drawer), `src/views/` (one per screen),
  `src/router/` (routes generated from `nav.ts`), `src/stores/devices.ts` (live from the admin
  frame `devices_update`, reloaded over HTTP on every socket reconnect, polled every 30 s as a
  fallback).
- Device actions and the worker switch (T8.6, V2_UX §2.12): the rules (status line, actions per
  status, switch state, the dialog's worker list and summary) are pure functions in
  `src/lib/devices.ts` with tests; `src/lib/useDeviceActions.ts` runs them (Revoke asks first,
  Approve and Log out act at once); `SwitchWorkerDialog.vue` and `RenameDeviceDialog.vue` are
  rendered by the Dashboard and the Devices page; `DeviceCard.vue` is shared by both. Each
  device not revoked shows "Update token: yes / no" (`updateTokenText`, T8.2), the check before
  the maintainer closes public update access. *Device settings…* (`DeviceSettingsDialog.vue`,
  T8.5) edits what is pushed to the device; the form rules are `configForm` / `configBody` in
  `src/lib/devices.ts`. *Update now* / *Reload settings* send a command (T8.4b); the status line
  comes from `commandStates`. *Enroll a device* (`EnrollDeviceDialog.vue`, T8.3) shows the
  one-time QR and code and notices the enrolled device in the live list.
  Built pages: Dashboard, Workers, Devices, Settings (the server IP as Shopee last saw it),
  Dev → Shopee (`views/DevShopeeView.vue`, T11.4: the tokens behind the unlock, config token in
  memory only; "Authorize on Shopee" opens `GET /admin/dev/shopee/auth-link` in the same tab,
  Shopee comes back with `?code=&shop_id=`, which fill the form and are removed from the
  address bar; Exchange posts `/admin/shopee-config/exchange`), Orders (`src/components/orders/`), Warehouse → Tasks (`src/components/tasks/`).
- Permissions (T11.2): `stores/account.ts` loads `GET /admin/me` at every session start
  (`main.ts`); `account.can(perm)` decides pages (`nav.ts` `perm`, filtered by `visibleGroups`,
  enforced in the router guard once loaded) and actions (Settings → Shopee shows the tokens only
  with `shopee.credentials`). No code compares role names; `/admin/users` and `users_update`
  already list workers only.
- Dev (T11.3): the Dev group (`nav.ts`) holds Accounts (`views/AccountsView.vue`,
  `admins.manage`: create, reset, remove admin accounts; actions only on `admin` rows other than
  yourself, the server enforces the same) and Audit log (`views/AuditView.vue`, `audit.read`,
  paged back by `before`). `stores/devAccounts.ts`. `PasswordDialog` takes `minLength` (12 for
  console accounts). Layout accepted 2026-12-05 (DQ14): tables on desktop, cards on a phone.
- Logs (T11.5): Dev → Logs (`views/LogsView.vue`, `logs.read`; `stores/devLogs.ts`): filters,
  a row expands to its whole (server-masked) JSON line, "Older lines" pages by the server's
  cursor, auto-refresh every 10 s while switched on.
- Import (T11.6): Warehouse → Import (`views/ImportView.vue`, `warehouse.import`, admins and
  devs since DQ19;
  `stores/devImport.ts`): upload = dry run, Apply posts that upload's `import_id`; a seed in
  production asks for the target's name. `http.ts` sends a `FormData` body as multipart.
- Shopee IP (T11.1): `stores/shopeeIp.ts` loads `GET /admin/shopee-config/ip` at start and on
  every reconnect and follows `shopee_ip_update` frames; `ShopeeIpBanner.vue` in the shell warns
  while Shopee refuses the server IP. Dismiss is `sessionStorage` `oc.console.shopeeIpDismissed`
  (the `undeclared_since` it was dismissed for), so a new refusal shows again.
- Tasks (T9.3, V2_UX §2.12): `stores/tasks.ts` keeps the default list from `tasks_update` frames
  (filtered by worker and type in `lib/tasks.ts`); a status filter loads `/admin/tasks?status=…`
  and reloads on each frame. Claimed orders (`/admin/order-tasks`) reload 300 ms after an order or
  pick event. The stock location mode comes from `/meta` (the count form asks for a bin only in
  `multi` mode). The Dashboard shows a "Blocked tasks" banner linking to `?status=blocked`.

## Language (T10.5, T10.9)

The console is in Indonesian by default. Once logged in it shows **the account's language**: the
session store reads the access token's `lang` claim (`tokenLanguage()`; missing or unknown =
Indonesian, P-40) on login and on `restore()`, which runs before mount, so a reload shows the
right language without a flash. A token refresh mid-session keeps the language on screen, so a
change made in another browser applies at the next login or reload (LQ19). The login page and
everything after logout (or an ended session) are Indonesian (LQ16). Nothing is kept per browser:
the old `localStorage` key `oc.console.language` is neither read nor written (LQ20). Naive UI's
own texts and date pickers follow the language (`idID` / `enUS` on `NConfigProvider`), and so
does `<html lang>`.

- Account menu → Bahasa / Language saves to the account (`saveMyLanguage()` in
  `lib/language.ts`, `PUT /admin/me/language`) and switches only when the server took it; a
  failure shows `errorText(e)` and keeps the current language (P-42).
- Workers: a Language column (a card row on mobile) sets a worker's language with
  `PUT /admin/users/{username}/language` (`useWorkers().setLanguage`); the row shows the answer,
  and the page notes that it applies at the worker's next login (LQ18, LQ19).

- Every text the admin sees comes from `t('key', { name: value })` in `src/i18n/`. `id.ts`
  holds the keys (Indonesian, the default); `en.ts` is typed against it, so a missing or extra
  key fails `vue-tsc`. Placeholders are `{name}`; an entry English needs a plural for is
  `{ one, other }` in `en.ts` (pass `count`), and one form in Indonesian.
- Adding a string: add the key to both files (group by the key's first part), then call `t()`.
  In a template, `t` must not be shadowed: name loop and callback variables `task`, `tag`, not
  `t`. Text built in a store or a lib function is translated when it is built; table columns and
  dropdown options are `computed` (or functions), so they follow a language change.
- Words: the glossary in `docs/archive/V2_LOCALIZATION_DELTA.md`. A **button labelled just "Close"**
  stays "Close" in both languages (`common.close`); a longer label or a sentence says *Tutup*
  ("Tutup semua 12 scan…"). Dashboard, Approve and Revoke stay English (round 3, LQ14). Shopee statuses come from
  `statusLabel()` (the agreed table; an unknown status is title-cased as it came).
- Server errors (T10.6): `ApiError` keeps the body's `code` and `params`; show any caught error
  with `errorText(e)` from `lib/errors.ts`. Each code in docs/API.md "Error codes" has an
  `error.<code>` entry; status and task-type params are shown with the console's labels. An
  unknown code, no code (an older server) or a missing param shows `status: detail` as before.
  A new code: add `error.<code>` to both files; `lib/errors.test.ts` fails until every API.md
  code has words and each placeholder is a param the table lists.
- Not translated on purpose: CSV export headers (LQ7), the `detail` of an unknown code,
  SKUs, SNs, couriers, tags and names from the data, "Order Checker Console".
- `lib/time.ts` (`timeAgo`, `formatShort`, `formatDay`) takes the language (default: the current
  one) and has Indonesian month names. Tests run in English (`src/test-setup.ts`);
  `i18n/i18n.test.ts` and `time.test.ts` check Indonesian, key and placeholder parity and
  plurals; `stores/session.test.ts`, `lib/language.test.ts` and `stores/workers.test.ts` the
  per-account language.

## Hosting

Built in the admin image (`frontend/admin/Dockerfile`, `console` stage) from the named build
context `admin-web`, and served at `/` by its nginx (`nginx.conf.template`). No page path may
start with a proxied API prefix (`backend/tests/test_nginx_proxy.py`). See OPERATIONS "Console
Web Hosting & Deployment".

The favicon (`public/favicon.svg`) is the Android launcher icon (`client-android`
`drawable/ic_launcher.xml`, same `#335C92` tile); change both together. The browser title gets
a `(dev)` suffix when `/meta` reports an `app_env` other than `production`
(`lib/pageTitle.ts`), so a staging or local tab is easy to tell apart.
