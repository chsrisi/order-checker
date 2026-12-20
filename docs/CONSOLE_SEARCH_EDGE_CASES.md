# Console search: edge cases and the field dropdown

> **Status (2026-12-11, later the same day):** the maintainer chose a small fix instead of a
> spec. Built in Stock & finder only: a name is found by its words in any order, and matches the
> filters hide are counted (§6.3 rule 3). No dropdown, and no field chips for now. What is left
> is in `TODO.md` §7, *Console search*. The text below is the state before that fix.

Date: 2026-12-11. Checked against `dev` at `21513df`. Input for a search spec, not a plan. Scope: item-name matching in the console
(Stock & finder most of all) and `/items/find`, which the scanner app also calls.

Examples are illustrative. Real item names are still needed to settle the cases marked 📊.

## 1. How search matches today

| Box | Where it matches | Fields | Rule |
| --- | --- | --- | --- |
| Stock & finder | browser, `lib/stock.ts` `filterStock` | SKU, name, location, cluster label | the whole query as one substring, any field |
| ↳ barcode fallback | server, `/items/find` | supplier barcode, SKU, name | only when the table shows nothing and the query has 4+ characters; only a single result is shown |
| Item picker (new tasks) | server, `/items/find` | supplier barcode, SKU, name | exact barcode/SKU first, else substring, 50 rows, no order |
| Orders → Ongoing | browser, `lib/orders.ts` `matchesFilter` | SN, pickup code, worker, buyer, tracking, SKUs, item names | one substring, any field |
| Orders → History | server `queries/history.py`, repeated in `lib/history.ts` | SN, pickup code, worker, courier, buyer, tracking, scans, tags | one substring, any field |
| Scanner app: Finder | server, `/v2/items/find` | as the item picker | one result opens its tray straight away |
| Scanner app: **Stockkeeping** | server, `/v2/items/find` | as the item picker | **one result becomes the item whose stock is changed** |

The weakness that started this: the query must appear in one field *exactly as typed*. `biru
segitiga`, a double space or one wrong letter finds nothing.

## 2. Where it bites the most

| Rank | Place | Why | Cases |
| --- | --- | --- | --- |
| 1 | **`/items/find` behind Stockkeeping** | `OpsController.resolveItem` takes a single result as the scanned item. Looser matching turns "not found" into "found the wrong item" on a path that changes stock. The next step shows the item's name, which is the only safeguard. | P1, T12 |
| 2 | **Stock & finder** | Names, SKUs, bins and cluster labels share one search, so short and numeric tokens match nearly everything. Active filters also hide matches. | T1–T3, N6, N8, P3, P9 |
| 3 | **Finder and item picker** | Barcode shortcut reads the first word only; 50 rows unranked. | T11, T13, P4 |
| 4 | **Orders → Ongoing** | Mostly identifiers: the danger is losing partial SN, tracking and code matches. | T5, N8 |
| 5 | **Orders → History** | Matched on both sides, with highlighting; identifiers only, so little to gain. Leave out. | P7, P8 |

## 3. Normalization

| # | Case | Example | What goes wrong |
| --- | --- | --- | --- |
| N1 | Pasted whitespace: NBSP, tab, newline, zero-width space | a name pasted from Excel or WhatsApp | JS and Python both treat NBSP as whitespace, but not U+200B: the words stay glued together |
| N2 | Accents, composed and decomposed forms | `Nestlé`, `Crème` | unaccented typing misses; NFC against NFD never matches |
| N3 | Look-alike characters | `20×20` for `20x20`, fullwidth digits, the `·` in `L2 Cluster 1 · 203` | stays a glued or different token |
| N4 | Lowercasing differs in JS, Python and SQL | `ß`, Turkish `İ` | browser and server disagree; rare |
| N5 | Hyphen | `choco-chips`, `choco chips`, `chocochips` | as a space it fixes the first pair only, and breaks barcodes like `ABC-123-XYZ` |
| N6 | Underscore | `Z90_001` | as a separator, `001` matches many SKUs |
| N7 | Decimal comma, thousands dot 📊 | `1,5 kg`, `1.5kg`, `1.000 gr` | split into `1` + `5` or `1` + `000`; merging makes `1.000` and `1.5` conflict |
| N8 | Splitting digits from letters | `1kg` and `1 kg` | needed for sizes in names; turns `Z90` or a tracking number into junk tokens |
| N9 | Other punctuation | `Hershey's`, `(Isi 12)`, `70%`, `1/2` | an apostrophe as a space leaves a lone `s` that matches everything |
| N10 | Units and synonyms 📊 | `gr` / `g` / `gram`, `isi 12` / `12 pcs` | needs a synonym list; nothing else solves it |
| N11 | Spelling variants 📊 | `coklat` / `cokelat`, `keju` / `cheese` | one-letter tolerance covers the first pair, synonyms the second |
| N12 | Nothing left after normalizing | `---`, `*` | show everything or nothing? An empty query shows everything today |
| N13 | Scanner input | `Z90_001*3`, `PFX:ABC-123:SFX`, trailing Tab or Enter | must reach the barcode path *before* normalizing |
| N14 | Long input | a pasted label | over 200 characters, `/items/find` answers 422 |
| N15 | Emoji in buyer names | Shopee buyers | shifts highlight positions (P8) |

## 4. Splitting into tokens

| # | Case | Example | What goes wrong |
| --- | --- | --- | --- |
| T1 | One-letter tokens | the `x` in `2 x 500gr` | matches almost everything as a substring |
| T2 | Numeric tokens | `1`, `12`, `203` | `1` hits `10`, `1kg`, `Z90_001`, `Cluster 10` |
| T3 | Tokens spread over fields by accident | `cluster 1` | `cluster` from the label, `1` from any SKU: every item in any cluster. Far narrower today |
| T4 | Tokens spread over fields on purpose | `dewi coklat` (worker + item) | the gain of token search, but the tokens can come from two different items of one order |
| T5 | Word-prefix instead of substring | `001`, the middle of a tracking number | cleaner for names, **loses** matches on codes that work today |
| T6 | Joined words 📊 | `chocochip` and `choco chip` | tokens can't join or split words |
| T7 | Word order | `biru segitiga` | should match, ranked below an in-order match |
| T8 | Repeated tokens | `1 kg 1` | the repeat is ignored |
| T9 | Word still being typed | `teri` on the way to `terigu` | the last token must match as a prefix |
| T10 | Identifier typed with spaces 📊 | a tracking number as printed | should be compared with the spaces removed |
| T11 | Barcode shortcut reads the first word | `Z90_001 tepung` | finds `Z90_001` and ignores the rest; `tepung Z90_001` finds nothing |
| T12 | Typo tolerance on identifiers | `Z90_001` and `Z90_002` | one letter away is *another item*: never fuzzy on SKU, barcode, code or number |
| T13 | Hyphenated text read as a supplier barcode | `ABC-203` | the prefix is stripped and `203` looked up: an item with that barcode is returned **alone**, hiding every name match |

## 5. Implementation

| # | Case | What goes wrong |
| --- | --- | --- |
| P1 | One endpoint serves "search" and "identify this scan" | looser matching or typo tolerance in `/items/find` reaches Stockkeeping, and the released apps, unasked. It should be opt-in (an additive query parameter) or stay in the console |
| P2 | Clients act on a *single* result: Stockkeeping selects it, the Finder opens it, Stock shows it as "barcode match" | a lone fuzzy hit looks like a certain one |
| P3 | The Stock barcode fallback runs only on zero matches | looser local matching more often half-matches, so a scanned barcode never reaches the server |
| P4 | 50 rows with no order | with wider matching the right item can be cut off; rank first |
| P5 | Wildcards `%` `_` `\` | escaped today; every per-token pattern must keep that |
| P6 | Joining fields in SQL | a NULL name makes the joined text NULL and drops the item; needs `coalesce` (no problem today, the fields are compared separately) |
| P7 | History is matched on server and in browser | both must change together |
| P8 | Highlighting (`segments()`) | positions in normalized text don't line up with the original |
| P9 | Filters apply together with the search | see §6.2 |
| P10 | JS and Python `\w` differ (ASCII / Unicode) | the Stock box and the Finder answer differently; share one set of test cases |
| P11 | Speed 📊 | normalizing in SQL can't use the plain index. Fine for a few thousand items; `pg_trgm` beyond that is a database extension and needs approval |

## 6. A dropdown to choose the search field

The Shopee Seller Centre pattern: a dropdown (*No. Pesanan*, *Nama Pembeli*, *Produk*, *No.
Resi* …) beside the box; the query is matched against the chosen field only.

### 6.1 What it solves and what it costs

| Solves | Doesn't solve |
| --- | --- |
| T3: no accidental matches across fields | Word order, typos, spacing: *Produk* is still a substring unless the matcher changes too |
| T12: name search can be fuzzy without touching SKUs | N7–N11, T6, T13 (if *Barcode* keeps the pipeline) |
| Shows which fields can be searched | P1: that is about the endpoint |
| Cheaper queries, if every search went to the server | |

| Cost | Detail |
| --- | --- |
| **Wrong field, no result** | The visible failure. Search, notice, open the dropdown, choose, search again |
| **Wrong field, some results** | The invisible one, and worse: `dewi` under *Worker* lists that worker's orders, and nothing says a *buyer* Dewi has one. It looks like an answer |
| **A zero that gets believed** | "Not in stock", "that order isn't ours". The person acts on it; a one-box search can't be wrong this way |
| **The setting outlives the search** | Remembered, the next search starts in the wrong field; reset, every SKU search costs two clicks |
| **Scanning** | A scan has no field. A barcode scanned under *Name* finds nothing, with both hands on the scanner |
| **You must know what you hold** | A number on a label may be an SN, a tracking number or a pickup code. One box doesn't ask |
| **Phone** | About 110 px of a 390 px row, plus two taps |
| **No cross-field search** | `dewi coklat` (T4) becomes impossible |

Shopee needs it: millions of orders, one indexed query per field. This console filters a few
hundred orders or a few thousand items in the browser, so it pays the cost for little gain.

### 6.2 The same trap already exists

On Stock & finder the location filter and the *No location* chip apply together with the search
(`filterStock`), and a click on a map cluster now sets that filter. Search `tepung` with a
cluster still selected and the table can read "No items match" although tepung is on another
shelf. Ongoing does the same with courier, category and *Hide done*. History
already handles it, with its count of matches outside the dates (`history.outside`).

### 6.3 Options

| | Option | Wrong-field risk | Verdict |
| --- | --- | --- | --- |
| A | Dropdown, one field always chosen | high, often invisible | no |
| B | Dropdown starting at *All*, narrowing on request | low until someone narrows it, then as A | only with the safeguards below |
| **C** | **One box over all fields; field chips with counts appear after the search**: `All 14 · Name 9 · SKU 3 · Location 2` | none: the counts show where the matches are before anyone narrows | **recommended** for Stock & finder; Ongoing later if it proves useful |
| D | Typed prefixes (`sku:Z90`) | low | no: nobody will remember them |

With C, or B if a dropdown is preferred:

1. Always start at *All*; clearing the query resets it. Never remembered.
2. Nothing to choose blind: a field with no matches isn't offered.
3. **Say what is hidden.** When another field or an active filter holds matches, one line under
   the box says so with a button: "No matches at L2 Cluster 1. 4 elsewhere · *Show all*". It
   also appears when there are *some* results, since that case is the invisible one.
4. A scan (an exact SKU or barcode) ignores the chosen field.
5. The scanner app gets no field choice.

Rule 3 fixes §6.2 and is worth doing whatever is decided about the dropdown.

## 7. Suggested matching rules

1. **Exact first, on the raw input**: the barcode/SKU path, before normalizing.
2. **Two kinds of field.** *Names*: normalized, split into tokens, every token must match, typo
   tolerance last. *Identifiers* (SKU, barcode, SN, tracking, pickup code, bin): lowercased,
   spaces removed, substring; never split, never fuzzy.
3. A token matches the start of a name word, or part of an identifier.
4. Numbers and single letters match whole words only in names.
5. Separators: whitespace including zero-width, `·` `-` `/` `(` `)` `&` `+` `×`. Apostrophes are
   dropped; `.` and `,` stay between two digits.
6. Rank before any limit: exact identifier, identifier prefix, name in order, name out of order,
   typo. Typo matches are marked as such.
7. `/items/find` stays as it is for released apps; looser matching is opt-in (P1).

## 8. Open questions

| # | Question | Recommendation | Status |
| --- | --- | --- | --- |
| SQ1 | 20–30 real item names, and searches that failed | needed for the 📊 cases | ❓ |
| SQ2 | How many items does production have? | decides P11 | ❓ |
| SQ3 | Typo tolerance in the first version? | tokens first, typos once real misses are seen | ❓ |
| SQ4 | Scope | Stock & finder, item picker and Finder; Ongoing later, History out | ❓ |
| SQ5 | Dropdown, or one box with chips (§6.3)? | C | ❓ |
| SQ6 | Looser matching for Stockkeeping scans? | no: exact only | ❓ |
