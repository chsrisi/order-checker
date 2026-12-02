# Localization delta

Decisions on [V2_LOCALIZATION_SPEC.md](V2_LOCALIZATION_SPEC.md), one round per maintainer reply.
Later rounds win. Precedence: **this delta > IMPLEMENTATION_PLAN step 10 > the spec**.

## Round 1 (2026-12-01)

| Ref | Decision | Status |
|---|---|---|
| LQ1 | Indonesian is the default, English the second language (V2_DELTA Delta 16). | ✅ |
| LQ2 | The language is chosen **in the app**: hidden settings on Android (per device), account menu in the console (per browser). Default Indonesian; the system language is ignored. | ✅ |
| LQ3 | **Not per worker**, for now. | ✅ |
| LQ4 | v2 error bodies gain a stable **`code`** next to `detail` (additive); the apps translate it and fall back to `detail`. | ✅ |
| LQ5 | Console: an **in-house `t()`** with typed dictionaries; no `vue-i18n`. | ✅ |
| LQ6 | Glossary: see below. | ✅ |
| LQ7 | CSV export headers **stay English**. | ✅ |
| LQ8 | The maintainer reviews the Indonesian text (as the UX acceptance of each task). | ✅ |
| LQ9 | A language-only change ships as a **normal OTA build** (version bump, release). | ✅ |

### Glossary (LQ6)

The maintainer's own wording for the order statuses; the rest takes the spec's Indonesian
proposal, except the terms kept below. UI text is sentence case ("Perlu diproses").

| English | Indonesian | Note |
|---|---|---|
| READY_TO_SHIP | **Perlu diproses** | maintainer |
| PROCESSED | **Telah diproses** | maintainer |
| SHIPPED | **Dikirim** | maintainer |
| COMPLETED | **Selesai** | maintainer |
| CANCELLED | **Pembatalan** | maintainer |
| Order | Pesanan | |
| Picking / Pick | Ambil barang | |
| Outbound | Pengiriman | Spec offered "Pengiriman / Keluar"; *Keluar* is taken by Log out (P-33) |
| Stockkeeping | Stok | |
| Receive / Count / Move | Terima / Hitung / Pindah | |
| Finder | Cari barang | |
| Task | Tugas | |
| Location / Bin | Lokasi / Rak | Spec offered "Lokasi / Rak" for both; split by meaning (P-34) |
| Log out | Keluar | |
| Worker | Pekerja | Spec offered "Pekerja / Operator"; the first (P-35) |
| **Kept:** SKU, SN, BOM | SKU, SN, BOM | codes |
| **Kept:** Scan | Scan | |
| **Close** (button and text, incl. the period close) | **Tutup** | maintainer: one word everywhere |

### Consequences

- The plan can be written: every "before planning" question is answered. Step 10 in
  IMPLEMENTATION_PLAN (T10.1–T10.6), Android first.
- Error codes are additive on v2 only: `client_v2.json` grows, `client_v1.json` stays
  byte-identical. `detail` stays English.
- No new runtime dependency on either side (no AppCompat, no `vue-i18n`).
- "Tutup" is used for both the period close and closing a dialog; where both appear on one
  screen the context (title, confirmation) tells them apart.

### Open questions

| Ref | Question | Working default | When | Status |
|---|---|---|---|---|
| LQ10 | Labels for the statuses not in the list: UNPAID, RETRY_SHIP, TO_CONFIRM_RECEIVE, IN_CANCEL, TO_RETURN | *Belum bayar*, *Kirim ulang*, *Menunggu diterima*, *Dalam pembatalan*, *Pengembalian* (P-36) | before T10.2 | ❓ |
| LQ11 | Outbound = *Pengiriman*, Worker = *Pekerja*, Bin = *Rak* (P-33–P-35)? | As in the table | before T10.2 | ❓ |
| LQ12 | Operator floor test: do the operators read the new words without trouble? | Watch the first operating day after the Android build | after T10.2 ships | 📌 |

## Round 2 (2026-12-01)

| Ref | Decision | Status |
|---|---|---|
| LQ6 | ⚠️ Revised: **Close**. A **button** labelled Close stays **"Close"** (English, in both languages): the dialog button and the period-close button. Everywhere else (sentences, confirmation dialogs, titles, history text) it is **"tutup"** (sentence case where it starts the text: "Tutup periode ini?"). Replaces round 1's "Tutup everywhere". | ✅ |
| LQ10 | Accepted: UNPAID *Belum bayar*, RETRY_SHIP *Kirim ulang*, TO_CONFIRM_RECEIVE *Menunggu diterima*, IN_CANCEL *Dalam pembatalan*, TO_RETURN *Pengembalian* (P-36). | ✅ |
| LQ11 | Outbound = **"Pengiriman keluar"** (replaces P-33's *Pengiriman*). Worker = *Pekerja* (P-35). Location / bin: **split by meaning, chosen by context**: *Lokasi* for where something is (a room, a location code, "No location"), *Rak* for the physical shelf the operator scans or walks to (P-34). | ✅ |

### Consequences

- "Pengiriman keluar" (17 characters) is the longest navigation label. It appears in the
  Android Orders tabs (next to *Ambil barang*), the Android Picking/Outbound headings and status
  lines, and the console's Operations views. T10.2 and T10.5 check it in acceptance (LQ13).
- Strings for "Close" buttons are one shared resource / key with the same value in both
  languages, so a later change is one edit.
- Where the code says "location" for a shelf (e.g. the Finder's "📍 location", Stockkeeping's
  "scan the shelf"), the string author picks *Lokasi* or *Rak* by what the operator sees; the
  code names stay unchanged.

### Open questions

| Ref | Question | Working default | When | Status |
|---|---|---|---|---|
| LQ12 | Operator floor test: do the operators read the new words without trouble? | Watch the first operating day after the Android build | after T10.2 ships | 📌 |
| LQ13 | Does "Pengiriman keluar" fit? Android tab at MT67 width (two tabs share the row: ~180 dp each; at the tab text size it is ~130 dp, so it should fit on one line, else it wraps to two); console nav and headings at phone width. | Keep the full label; if it wraps or truncates on the device, the maintainer chooses at acceptance between a two-line tab and a shorter tab label (*Kirim*, for example; *Keluar* is taken by Log out) with the full term in the screen heading. | T10.2 / T10.5 acceptance | ❓ |

## Round 3 (2026-12-02, after the T10.5 console review)

| Ref | Decision | Status |
|---|---|---|
| LQ6 | "Close" refined: a button whose whole label is **Close** stays "Close"; when Close is part of a longer label it is *Tutup* ("Tutup semua 12 scan…", "Tutup 2 scan", "Tutup sebagai sudah diambil"). | ✅ |
| LQ14 | Kept in English in the console: **Dashboard**, **Approve**, **Revoke** (device approval and revocation are maintainer work, not the operations admin's). Sentences use the loanword (*di-approve*, *di-revoke*, *menunggu approve*); the login-request button is "Approve" too. The operator app's "dicabut oleh admin" messages stay Indonesian. | ✅ |
| – | The localized Android app (T10.1–T10.4, Indonesian by default, translated server errors, the Shopee sync error codes) ships as **build 6 (2.2.0)**. | ✅ |
| LQ13 | Console: *Pengiriman keluar (n)* fits the phone Orders tabs at 390 px and the desktop heading (T10.5). Android fit was checked on the emulator in T10.2; confirm on the MT67 on the device day. | 📌 |

### Open questions

| Ref | Question | Working default | When | Status |
|---|---|---|---|---|
| LQ12 | Operator floor test: do the operators read the new words without trouble? | Watch the first operating day after the Android build | after T10.2 ships | 📌 |
| LQ13 | "Pengiriman keluar" on the MT67 screen | Keep the full label | device day | 📌 |
