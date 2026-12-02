# Localization spec: Indonesian (default) and English

> **Status: answered (2026-12-01); decisions in [V2_LOCALIZATION_DELTA.md](V2_LOCALIZATION_DELTA.md)
> round 1, plan in IMPLEMENTATION_PLAN step 10. The delta wins where they differ.** Checked against `dev` @
> `b8a6f3c`. No code changes. Scope from V2_DELTA Delta 13 (Q86: both apps, Android first) and
> Delta 16 (**Indonesian is the default**). Origin: V2_ORDERS_SPEC §12 ("every string, dates,
> Shopee status names and plurals"). Next per the planning flow: V2_LOCALIZATION_DELTA → a plan
> step.

## 1. Summary

Neither v2 app has any localization layer today: every user-visible string is an English
literal in Kotlin or in Vue/TypeScript, and the backend's error `detail` text reaches operators
verbatim. The work is mostly **extraction** (about 250 Android strings, about 400 console strings),
plus three design points that need a decision before planning:

1. **Server messages:** the Android app shows the API's `detail` text as is. Recommendation:
   an additive, stable `code` next to `detail` on v2 errors, translated in the apps (§4.3).
2. **Choosing the language:** an app setting that defaults to Indonesian, not the device
   locale (§4.1, §4.2).
3. **Glossary:** which warehouse terms stay English on the floor (§5).

v1 (Flutter client and admin) is out of scope: it is being sunset (Delta 15).

## 2. System map: where user-visible text lives

| Area | Today | Count (rough) |
|---|---|---|
| Android UI | Literals in Compose (`Text("…")`) under `ui/` and `ui/ops/` | ~105 `Text("…")`, ~200 literals in all |
| Android messages | `OpsController.say("…")`, `failed(r, "…")`, `failureText`; login errors in `AppViewModel` (`"Too many attempts. Wait 15 minutes."`) | ~25 calls, plus fallbacks |
| Android resources | `res/values/strings.xml` holds only `app_name` | 1 |
| Android dates | Almost none: the login-request countdown `"%d:%02d left"` (`LoginScreen.kt`) | 1 |
| Android dependencies | `core-ktx`, `activity-compose`, Compose BOM, Material 3; **no AppCompat** | – |
| Console UI | Literals in 37 `.vue` files and 33 `.ts` files; Naive UI under `NConfigProvider` with no `locale` / `date-locale` (English built-ins: date pickers, empty states, pagination) | ~100 template texts, ~40 TS literals, plus attributes, dialogs, `message.success(…)` |
| Console dates | `lib/time.ts`: hand-rolled `months` array (`"24 Nov 09:05"`), `timeAgo` (`"5 min ago"`), `formatDay`; `lib/devices.ts` `formatLeft` | 4 helpers, tested |
| Console plurals | Inline ternaries (`scan{{ n === 1 ? '' : 's' }}`, `OrderHistory.vue`, `PairedBoard.vue`, `CloseDialog.vue`, `AppShell.vue`) | ~10 |
| Status names | Console `statusLabel()` title-cases the raw Shopee status (`READY_TO_SHIP` → "Ready To Ship") | 1 function |
| `index.html` | `lang="en"` | 1 |
| Backend | `DomainException(status, detail)` → `{"detail": "…"}`; ~80 `detail=` strings in routers and services, English; no locale handling | ~80 |
| CSV exports | Built server-side (`queries/csv_export.py`): English headers | 1 module |

## 3. Findings

- **L1. Server text leaks into the Android UI.** `ActionResult.Failed.detail` is the API's
  `detail`, shown by `failureText`. Translating only the apps leaves those messages English.
- **L2. Messages are built outside Compose.** `OpsController` and `AppViewModel` produce strings
  with no `Context`, so `stringResource` can't be called there. They need to return a message id
  with arguments (a small `UiText` type), resolved in the UI.
- **L3. Android 11 has no per-app language API** (that is Android 13+, or AppCompat's
  backport, which would be a new dependency). Applying a chosen locale with
  `createConfigurationContext` in the activity works on API 30 without one.
- **L4. Indonesian simplifies plurals:** nouns don't inflect ("1 pesanan", "3 pesanan"), so most
  of today's ternaries become one string. English keeps its plural forms (Android `<plurals>`,
  a small plural helper in the console).
- **L5. Dates are hand-rolled and easy to localize:** a month table per language
  (Jan, Feb, Mar, Apr, **Mei**, Jun, Jul, **Agu**, Sep, **Okt**, Nov, **Des**) keeps the output
  deterministic and the existing tests simple. `Intl.DateTimeFormat('id-ID')` is the
  alternative, but its output differs between browsers.
- **L6. Naive UI ships Indonesian** (`idID`, `dateIdID`), set once on `NConfigProvider`.
- **L7. Status names need a table, not title-casing.** Shopee's statuses (and later TikTok's,
  MARKETPLACE_SANDBOX_SPEC §5.3) need real translated labels; the raw value stays the key.
- **L8. Contract safety.** Adding a field to v2 error bodies is additive (client_v2); v1 is
  untouched. `client_v1.json` stays unchanged.

## 4. Proposal

### 4.1 Android (first)

- `res/values/strings.xml` = **Indonesian** (the default, used when nothing else matches);
  `res/values-en/strings.xml` = English. Every literal moves there, `<plurals>` where English
  needs them.
- `UiText` (resource id + args) returned by controllers and view models; resolved with
  `stringResource` in Compose.
- Language: **hidden settings → Language (Indonesia / English)**, default Indonesian, stored
  per device next to the scan suffix; applied in `MainActivity.attachBaseContext` and on change
  by recreating the activity. Independent of the device's system language.
- A unit test that `values/` and `values-en/` have the same keys, and a lint check
  (`HardcodedText`-style) that fails on new literals in `Text(…)`.

### 4.2 Console (second)

- A small in-house `t()` with typed dictionaries (`src/i18n/id.ts`, `en.ts`; keys checked by
  TypeScript so a missing English key fails the build), **or** `vue-i18n` (a new runtime
  dependency, needs your approval). Recommendation: in-house; the console has two languages
  and few plurals.
- Language: account menu → Language, next to Theme (Delta 13 toggle), remembered per browser,
  default Indonesian. Naive UI `locale` and `date-locale` follow it; `index.html` `lang` too.
- `lib/time.ts` and `formatLeft` take the language; their tests run in both.

### 4.3 Backend messages

- v2 error bodies gain `code` (stable, snake_case, e.g. `order_claimed_by_other`) next to
  `detail`; `DomainException` takes an optional code. The apps translate `code` and fall back to
  `detail` when they don't know it (older server, new error).
- Only the errors an operator or admin can actually see get codes first (claim, pick, outbound,
  stock, login, tasks); the rest keep `detail` only.
- `detail` stays English (logs, API users, v1).
- CSV exports: headers stay English for now (they are read by spreadsheets and scripts);
  revisit if the owner wants Indonesian headers.

### 4.4 Order of work (Android first)

1. Android: resources, `UiText`, language setting, Indonesian strings (with the glossary).
2. Backend: `code` on the operator-facing v2 errors; Android maps them.
3. Console: `t()`, dictionaries, language menu, Naive UI locale, dates, status labels.
4. Console maps the admin-facing codes.

## 5. Glossary (draft, for the maintainer)

Terms the floor uses. Each needs a decision: translate, or keep the English/loan word.

| English (today) | Proposal | Note |
|---|---|---|
| Order | Pesanan | |
| Picking / Pick | Picking (keep)? or Ambil barang | Floor jargon; ask the operators |
| Outbound | Outbound (keep)? or Pengiriman / Keluar | |
| Stockkeeping | Stok | |
| Receive / Count / Move | Terima / Hitung / Pindah | |
| Finder | Cari barang | |
| Task | Tugas | |
| Bin / location | Lokasi / Rak | |
| SKU, SN, BOM | keep | Codes, not words |
| Close (period close) | Tutup buku? / Penutupan | Console |
| Scan | Scan (keep) / Pindai | "Scan" is common on the floor |
| Log out | Keluar | |
| Worker | Pekerja / Operator | |
| Ready to ship / Processed / Shipped / Completed / Cancelled | Siap dikirim / Diproses / Dikirim / Selesai / Dibatalkan | Shopee Indonesia's own seller-centre terms are the safest reference |

## 6. Questions (with recommendations)

"When" says by when an answer is needed.

| Ref | Question | Recommendation | When |
|---|---|---|---|
| LQ1 | Default language Indonesian, English as the second? | ✅ Decided (Delta 16). | – |
| LQ2 | Language chosen in the app (per device / per browser), not from the system language? | Yes: scanners may run an English system; one switch in hidden settings and in the account menu. | before planning |
| LQ3 | Per worker instead of per device? | No for now: per device. A worker preference needs a schema change and a login round trip. | before planning |
| LQ4 | Error `code` on v2 errors (§4.3)? | Yes, additive, operator-facing errors first. | before planning |
| LQ5 | Console: in-house `t()` or `vue-i18n` (new dependency)? | In-house. | before planning (console step) |
| LQ6 | Glossary (§5): who decides the floor terms? | You, with one operator; keep "Picking", "Outbound", "Scan", "SKU" in English unless they say otherwise. | before the Indonesian strings are written |
| LQ7 | CSV headers translated? | No, keep English for now. | later |
| LQ8 | Who reviews the Indonesian text? | You, on the emulator and the dev console, as the UX acceptance of each step. | before planning |
| LQ9 | OTA: does a language-only build need a version bump and release like any other? | Yes, normal OTA build. | later |
