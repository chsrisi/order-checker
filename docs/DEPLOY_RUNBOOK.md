# Deploy runbook

How a backend + console release is deployed on the server, how to roll it back, and the extra
steps each release needed. The checklist that leads up to a deploy (release PR, version, tag,
Android app) is [RELEASE.md](RELEASE.md).

## 1. When to deploy

**Outside operating hours.** Nobody is working, so nothing needs announcing, no picks or scans
are interrupted, and there is time to roll back before the next shift. A release that logs
everyone out (the release notes say so) only means operators log in at the start of their next
shift.

**During operating hours only for an urgent fix.** Then:

- tell the operators first, and ask them to finish their open picks and scans;
- keep the window short: back up, deploy, smoke test, nothing optional;
- leave anything that can wait (a migration that rewrites tables under a lock, closing public
  update access, an app rollout) for the next quiet time.

Two things about the quiet hours:

- The background Shopee sync rests during `SHOPEE_AUTO_SYNC_PAUSE` (default `21:00-06:00`,
  OPERATIONS). A deploy at night is inside that rest, so use **Sync Shopee** in the console to
  test the sync instead of waiting for it.
- Never combine two rollouts in one window: for example a server release and closing public
  update access (OPERATIONS "Closing public update access"), or the warehouse map rollout.

## 2. The window

1. **Before you start:** check the release's own steps in §4 (secrets, `.env` changes, scripts
   to run). If the release logs everyone out, tell the operators they'll log in at the start of
   their next shift.
2. **Back up** (keep for at most 90 days, ideally 30; see OPERATIONS "Data Retention"):

   ```bash
   cd backend
   docker compose exec -T db pg_dump -U postgres -Fc bakingholic > backup-$(date +%F).dump
   docker compose exec -T redis sh -c 'REDISCLI_AUTH="$(cat /run/secrets/redis_password 2>/dev/null)" redis-cli SAVE'
   tar czf keys-$(date +%F).tgz data/keys
   ```

   (Before v0.4.0, Redis has no password, so the `REDISCLI_AUTH` part is empty and still works.)
3. **Deploy:**

   ```bash
   git fetch --tags && git checkout vX.Y.Z
   docker compose -f compose.yaml -f compose.prod.yaml up -d --build
   docker compose -f compose.yaml -f compose.prod.yaml logs -f server   # migrations + "startup_config_accepted"
   ```

   If startup is refused, the log lists every configuration problem (OPERATIONS
   "Environment Profiles"). Fix them and run `up -d` again.

   If the console answers **502** while `:8000` works, the console's nginx still has the old
   address of a recreated `server`. Images up to v2.1.0 look `server` up only when nginx starts;
   later images look it up again on every request. Recreate only the console's container:
   `docker compose -f compose.yaml -f compose.prod.yaml [-f compose.tunnel.yaml] up -d
   --force-recreate --no-deps admin-web`. The same holds after a rollback (§3) to v2.1.0 or older.
4. **Smoke test:**
   - console (`/`; `/console/` before 2.0.0): log in; Workers, Orders, Devices and Stock &
     finder load; **Sync Shopee** finishes
   - `curl -s http://192.168.1.50:8000/v2/meta` shows the new `server_version`
   - the operator app on one scanner (a test operator): log in, claim an order, add a pick and
     remove it (the stock comes back), scan a test label
   - close the test label in the console (or use a synthetic one)
5. **Before the next shift:** if the release notes ask operators for something (log in again,
   update the app), make sure they know.

## 3. Rollback

1. `git checkout <previous tag>`
2. If the new release added migrations, run `docker compose exec server alembic downgrade <previous head revision>` **before** switching code. Each release section in §4 names the revision.
3. `docker compose ... up -d --build`
4. If the token identity (`APP_ENV`, `JWT_AUDIENCE`, `JWT_ISSUER`) or the keys differ between the two versions, operators log in again.
5. If data must be restored: `pg_restore -U postgres -d bakingholic --clean backup-<date>.dump`, then restore `data/keys` (a database restore without the keys forces a relogin) and the Redis volume (it holds the Shopee tokens).

## 4. Release-specific steps

Newest first. Each release adds its section here before its release PR (RELEASE.md §1). Past
sections are the record of what was run.

### v2.2.0: the new warehouse layout and codes, label printing on (one migration, no relogin)

Backend 2.2.0, console 0.6.0; no app release (the scanners fetch the new map by themselves,
within about 10 minutes). On `dev` since 2.1.0: #108 (backend 2.1.1) and #110
(LABEL_PRINTING_DELTA rounds 10–14, T22.8). Deploy it **with the warehouse clean-up**: stock still
stored under an old code (`203`) keeps working, but shows without a name and as not on the map
until it is moved to a new one.

What changes:

- **New floor plan and codes:** 33 locations, floor digit + letter (`1A`, `3H`). They are data files,
  copied by hand in step 3: until then the server keeps the old map.
- **Labels:** the A4 map can be downloaded and printed on the Epson; the location list includes map
  locations without stock; the item, carton and location labels are redrawn; an item can have a
  saved default label note (`label_note`), which the workbook import never touches.
- **Printing is switched on in this release** (step 5), after the host's printers are set up.
- **The console's nginx looks the backend up per request** (#108), so the 502 after the v2.1.0
  deploy doesn't come back.
- Contract v2 is unchanged. `.env`: only `LABEL_PRINT=cups` (step 5).

**Migration:** `f1c6d8b2a4e7` (down `e7b3c9d1a5f8`) adds `warehouse.items.label_note` (nullable
text; additive, quick). Rollback revision: **`e7b3c9d1a5f8`** (v2.1.0's head).

Steps (from `backend/`):

1. Keep the old map for a rollback: `cp -r data/warehouse data/warehouse-old`.
2. Window as in §2 (back up first), with `LABEL_PRINT` still unset.
3. Copy the new map (OPERATIONS "Warehouse layout"); no restart:
   `cp ../tools/warehouse-layout/{warehouse-layout.json,cluster-locations.json,denah-gudang-a4.pdf} data/warehouse/`
4. Smoke test, in addition to §2:
   - `curl -s http://192.168.1.50:8000/v2/meta` shows `"server_version":"2.2.0"`;
   - console → Stock & finder shows the new map; Labels → Location downloads the A4 map and lists
     the new codes; an item label preview shows the bold SKU under the QR;
   - a scanner's Finder tray shows the new map after about 10 minutes.
5. Printers (can be later the same day): set them up on the host with their test prints
   (OPERATIONS "Label printers", once), then set `LABEL_PRINT=cups` in `.env` and restart the server.
   Print one item, one carton and one location label and scan each on the MT67 and a phone **before**
   printing in bulk (T22.7).
6. Console → Labels → Location: print the map (both walls), then *All locations*. The list also holds
   the old codes while they have stock; remove those lines first.
7. Which stock is still on old codes:
   ```bash
   docker compose -f compose.yaml -f compose.prod.yaml exec db psql -U postgres -d bakingholic \
     -c "SELECT location, count(*), sum(stock) FROM warehouse.stocks WHERE location !~ '^[1-4][A-Z]$' GROUP BY 1 ORDER BY 1"
   ```

**Rollback:** set `LABEL_PRINT` back to unset, then §3 with `alembic downgrade e7b3c9d1a5f8` (drops
the saved label notes) and the v2.1.0 tag; recreate the console's container after it (§2 step 3: the
v2.1.0 image keeps the old backend address). Copy the two JSON files back from `data/warehouse-old`.
Stock already moved to a new code keeps it, and shows without a name on the old map.

### v2.1.0: labels (printing off), camera scanning setting, unified login for routers, History of orders that left, the old v3 names removed (two migrations, no relogin)

Backend 2.1.0, console 0.5.0. Scanner app 3.2.0 (versionCode 15) is published **after** the
server has settled (RELEASE.md §5); 3.0.0 and later keep working with 2.1.0. IMPLEMENTATION_PLAN
steps 22 (labels), 23 (camera scanning) and 24 (unified login), and on `dev` since 2.0.0: the
History of orders that left and the code-rules refactor (#87), T21.5 (#97), T18.11 (#98), the
console stock search (#94), the 13.5 mm item QR (#101), the database bootstrap (#95) and
dependency updates.

What changes:

- **The old v3 "shopee" operator routes are gone** (T21.5, the one deliberate shrink of contract
  v2): `/v2/shopee/orders`, its acquire, picks, unassign and takeover, and the
  `shopee_orders_update` frame. Every scanner ran 3.0.0 or later on 2026-12-19; **check the
  console's Devices page before the window** (an app below 3.0.0 would lose its order list).
- `API_VERSION` is no longer read (`SERVER_VERSION`, development only). Remove it from `.env` if
  it is still there; harmless if left.
- **Labels** (step 22): the console's Labels page previews and downloads item, carton and
  location labels; item label fields can be edited in the console.
  - **Printing starts off** (`LABEL_PRINT` unset = `off`) and **stays off in this release**: it
    waits for T22.7 (the host's CUPS, OPERATIONS "Label printers"; the queues stay shared on the
    LAN, LABEL_PRINTING_DELTA D33) and for the marketplace shipping-label check
    (SHIPPING_LABELS_SPEC, the next release; D34).
  - The image now installs `cups-client` (the build needs the Debian mirrors), and the server
    service gains `extra_hosts: host.docker.internal:host-gateway`.
  - Item editing (T22.4): label fields saved in the console are kept by the workbook import
    (warning `console_owned_kept` in its report).
- **Camera scanning** (step 23): a device's scan input can be set to *Camera* in the console
  (Devices → settings); it takes effect on scanner app 3.2.0, published after the window.
- **Claim by tracking number** (T18.11): scanning a TikTok Shop or Tokopedia regular label claims
  its order once the sync stored the tracking number. App 3.2.0 selects the claimed order.
- Console: History lists orders that left (shipped, completed, returned); Stock search (#94).
- **Database bootstrap** (#95): `init.sql` now creates only the role, and Alembic creates the
  schemas. The server's database already ran the initial migration, so **nothing changes on
  it**; this only matters for a new database.
- `.env.example` gains `LABEL_*`, `ROUTERS_*`, `HANDOFF_CODE_TTL_SECONDS` and
  `SERVICE_AUTH_*`; all have defaults, nothing to set for this release.

**Migrations:** `d5e8a1c3f7b2` (down `c4a7e2f9d1b6`) adds `warehouse.items.console_fields` (an
empty array for every item; additive, quick). `e7b3c9d1a5f8` (down `d5e8a1c3f7b2`) adds
`auth.service_keys` (a new table; additive, quick). Rollback revision: **`c4a7e2f9d1b6`**
(v2.0.0's head); the downgrade drops the column (edited values stay in their columns) and the
table (every service key ends; create routers' key again after a roll forward).

Steps:

1. Before the window: the console's Devices page shows no scanner below app 3.0.0.
2. Window as in §2 (back up first). Leave `LABEL_PRINT` unset.
3. Smoke test, in addition to §2:
   - `curl -s http://192.168.1.50:8000/v2/meta` shows `"server_version":"2.1.0"`;
   - `curl -s -o /dev/null -w '%{http_code}\n' http://192.168.1.50:8000/v2/shopee/orders` prints
     `404`;
   - console: Labels page previews an item label and downloads its PDF and shows printing as
     off; History lists a shipped order; a device's settings offer *Camera*.
4. After the server has settled: publish scanner app 3.2.0 (build 15) as usual (OPERATIONS
   "Publishing a client release"), one device first.
5. Step 24 is off until set up; when the maintainer sets up routers, follow the block below (it
   can be a later window).

**Unified login for routers (step 24, released with step 23).** Off until set up; nothing changes
for the console or the scanners until then. Order (OPERATIONS "Sister services (routers)"):

1. Once per server: `docker network create --internal sister-internal` (routers' runbook has the
   same step: whoever runs first creates it, the second sees "already exists").
2. Set `ROUTERS_CONSOLE_URL` (routers' console address) in `.env`; leave `ROUTERS_AUDIENCE` at
   its default unless routers was told otherwise.
3. Deploy with the fourth file: `docker compose -f compose.yaml -f compose.prod.yaml
   -f compose.tunnel.yaml -f compose.sister.yaml up -d --build`. Check: `docker compose ps`
   shows `oc-internal` healthy with **no** published port; `docker compose exec server python -c "import
   urllib.request as u; u.urlopen('http://localhost:8000/internal/auth/introspect')"` fails with
   `HTTP Error 404` (the main app has no internal routes; the image has no curl).
4. Create routers' key (`scripts.create_service_key --name routers --scope auth.handoff.redeem
   --scope auth.introspect`), put it in routers' secret file, then deploy routers.
5. Acceptance (T24.6): an admin opens routers from the console's account menu without a second
   login; logging out in order-checker ends the routers session within about a minute; with
   `oc-internal` stopped, routers' own login still works; `https://api.<domain>/internal/auth/introspect`
   and `http://<LAN>:8000/internal/auth/introspect` answer 404.

Deployed 2026-12-22: the console answered 502 after the deploy while the smoke tests on `:8000`
passed. Its nginx still had the old address of the recreated `server`; `up -d --force-recreate
--no-deps admin-web` fixed it (§2 step 3; the image after v2.1.0 resolves `server` per request).

Rollback: §3 with `alembic downgrade c4a7e2f9d1b6`, then the v2.0.0 tag. Publish app 3.2.0
only once 2.1.0 has settled, so a rollback never meets it.

### v2.0.0: the console's new shell and overviews, order times, v1 removed (two migrations, no relogin)

Backend 2.0.0, console 0.4.0 (shown at the foot of its menu), scanner app 3.1.0 (versionCode 12,
published after the server has settled; 3.0.0 keeps working with 2.0.0). Steps 19, 20 and 21
(IMPLEMENTATION_PLAN; step 21 = `V1_CLEANUP_DELTA.md`).

What changes:

- **The console moves from `/console/` to `/`** (T21.2). `/console/...` answers 301 to the same
  page at the root for this release, so bookmarks keep working. The Flutter admin that was at `/`
  is gone (it no longer works with this backend: no root `/orders`, no JWKS).
- **Contract v1 is gone** (T21.1): the root operator routes, registration and the public JWKS
  endpoint answer 404. The scanner app (3.0.0) uses `/v2` only and is unaffected. `/ws` takes
  console accounts only. `/meta` reports `client_contract` `{min: 2, max: 2}`.
- Steps 19–20 (#83): the console's compact sizes, title bar with the app switcher, overview
  pages per app and the new Dashboard; order times ("Our order created", *After 17:00*); Dev →
  Marketplaces with the Shopee connection card.
- v1's pool of picks without an order is gone, with `scripts.release_unassigned_picks`
  (T21.3).
- `ALLOW_REGISTRATION` is no longer read (remove it from `.env` if present; harmless if left).
  `API_VERSION` is now `SERVER_VERSION` (development only; the old name still works this release).
- Scanner app 3.1.0: the Home info row shows `server_version` (T21.4). Publish it as usual
  (OPERATIONS "Publishing a client release") once the server runs 2.0.0.

**Migrations:** `bf4a8c6d0e35` (order times), `c4a7e2f9d1b6` (the picks table's v2 shape, T21.3:
every pick has an order or a task line, one line per order and SKU). The second **stops with the
rows named and changes nothing** if a v1 pool pick is left (counted 0 on 2026-12-13) or an order
line was picked twice by two owners; duplicates of one owner are merged. If it stops: keep 1.0.0
running (downgrade not needed, nothing changed), send the log line, and wait. The rollback
revision is **`ae3f7b5c9d24`** (v1.0.0's head).

Steps:

1. Window as in §2 (back up first).
2. After `up -d --build`: the console opens at `https://<console host>/`; open an old bookmark
   `…/console/orders` once and check it lands on `…/orders`.
3. **TikTok Partner Center:** change the app's **Redirect URL** from
   `https://<console host>/console/dev/marketplaces` to `https://<console host>/dev/marketplaces`
   (the redirect covers the old one only for this release). The Shopee link is built by the console
   each time, nothing to change there.
4. Smoke test, in addition to §2: `curl -s http://192.168.1.50:8000/v2/meta` shows
   `"server_version":"2.0.0"` and `"client_contract":{"min":2,"max":2}`;
   `curl -s -o /dev/null -w '%{http_code}\n' -X POST http://192.168.1.50:8000/auth/login` prints
   `404`.

Rollback: §3 with `alembic downgrade ae3f7b5c9d24`, then the v1.0.0 tag; the console is at
`/console/` again.

### v1.0.0 (v3): Tokopedia and TikTok Shop orders (three migrations, no relogin, scanner app afterwards)

Backend 1.0.0, console 0.2.0 (shown at the foot of its menu), scanner app 3.0.0 (versionCode 11).

What changes: the server reads Tokopedia and TikTok Shop orders through one TikTok Shop
connection (IMPLEMENTATION_PLAN step 18), alongside Shopee's. The order tables leave the `shopee`
schema, marketplace ids become text, and `warehouse.shopee_items` (unused) is dropped. Orders
the server can't handle and order lines that match no item are listed above the console's Orders
page. Orders carry their marketplace (console and scanner marks, filters), and Tokopedia's
instant and same-day orders are tagged as urgent. The workbook import takes a `MarketPlace`
column. Old route, command and frame names keep working beside the new ones (P-283), so the
installed scanner app keeps working. Nobody logs in again.

Also in this release, from #74 (found on v0.11.1 and in the review after it): the console's
Stock & finder fills the window on desktop (only the table body scrolls, the open map is a 30 vh
strip below it) and its toolbar sticks on a phone; a location picked on the map, in the bin row
or in the now multi-select location dropdown is also the table's filter; the map scrolls the
page at 1×, pinch zooms, the wheel zooms only once zoomed in (or with Ctrl), and a live stock
update no longer resets the floor. The Shopee sync takes an advisory lock, so
`scripts.reconcile_packages` can't race it. The tunnel addresses are below (stage 1).

**Migrations:** `8c1f5d3e7a92` (schema, text ids), `9d2e6f4a8b13` (`source`, `platform`,
`marketplace_status`, `delivery_option`), `ae3f7b5c9d24` (`marketplace.order_issues`). The
rollback revision is **`a8c2e4f6b1d3`**. The old version can't run on the new schema, so a
rollback always downgrades first (§3).

It goes live in stages, each on the maintainer's go-ahead, over several days. Every stage can be
undone as described at its end.

#### Stage 0: before the window

- **Fill in the missing SKUs in Seller Center** (at most 34 TikTok listings, step 18 findings).
  Their lines would otherwise match no item.
- **Dry-run the workbook import** on the server (OPERATIONS "Importing warehouse data": *Upload and check*, or the script without `--apply`), with the
  TikTok listings in the `MarketPlace` column. Fix what it reports.
- Create **`backend/.secrets/tiktok_app_secret`**, empty for now, with the same owner and mode as
  the other secrets. `compose.prod.yaml` names it, so the server won't start without the file.
- In `.env`: `TIKTOK_APP_KEY` and `TIKTOK_SERVICE_ID` from Partner Center, and **`TIKTOK_SYNC=off`**.
  `TIKTOK_APP_SECRET` stays out of `.env` in production.

#### Stage 1: deploy with the sync off (one window)

§2, with the tunnel override as usual, but **`down` before `up -d`**: this release also pins
`server` (`.2`) and `admin-web` (`.3`) on the `tunnel` network next to cloudflared (`.6`), and the
running containers hold `.2`/`.3` in either order:

```bash
docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml down
docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml up -d --build
docker network inspect backend_tunnel   # server .2, admin-web .3, cloudflared .6
```

(A brief reconnect for the scanners.) The log shows the three migrations, then
`startup_config_accepted`. Nothing calls TikTok yet.

**Smoke test,** in addition to §2:

- `curl -s http://192.168.1.50:8000/v2/meta` shows `"server_version":"1.0.0"`; the console's
  menu ends with *Console 0.2.0*.
- Console, Orders: Shopee orders as before, each with a *Shopee* mark. History → Orders done
  loads, and its marketplace filter keeps only Shopee orders.
- The installed scanner app claims, picks and unassigns as before.
- Console, Stock & finder (#74): on desktop only the table body scrolls; pick a cluster on the
  map and the table filters to it; on a phone, a swipe over the map scrolls the page.
- Apply the workbook import (*Apply*, or the script with `--apply`). Order lines that match no item now show in
  *Orders need attention* (Shopee ones too, for example the 6 Shopee listings without a SKU).

Rollback: `alembic downgrade a8c2e4f6b1d3`, then check out `v0.11.1` and rebuild (§3).
`warehouse.shopee_items` comes back empty. TikTok listing BOMs the import added stay, tagged
`v3:tiktok`: the old version ignores them, and the next upgrade takes them back.

#### Stage 2: connect

1. Put the app secret from Partner Center in `.secrets/tiktok_app_secret` (one line). The server
   reads it at each call, so no restart is needed.
2. Run `python -m scripts.tiktok_connect` in the server container and approve in Seller Center
   (OPERATIONS "TikTok Shop connection").
3. `python -m scripts.tiktok_connect --status` shows the shop and about 90 days left.

Nothing is read yet while `TIKTOK_SYNC=off`. Undo: cancel the app's access in Seller Center.

#### Stage 3: shadow, at least one day

Set `TIKTOK_SYNC=shadow` in `.env`, then `docker compose -f compose.yaml -f compose.prod.yaml
up -d` (it recreates `server` with the new setting). Every 5 minutes the server reads and maps
orders and stores nothing. Each run logs one line:

```bash
docker compose -f compose.yaml -f compose.prod.yaml logs --since 1h server | grep '"tiktok.sync.done"'
```

- The **first** run reads the last 2 days. Its `statuses` count TikTok's own statuses:
  `AWAITING_SHIPMENT` should match Seller Center's *To ship* (orders unchanged for more than 2
  days are left out), and `platforms` splits Tokopedia from TikTok Shop. Later runs count only
  the orders that changed since.
- `issues` should be empty, or each reason understood. Any `unknown_status` or `bundle` is
  reported before going on; it names no buyer.
- No `tiktok.sync.failed` lines. Logged in as dev, the console's Orders page shows no red
  TikTok alert.
- `tiktok.tokopedia.first` appears once Tokopedia orders arrive.

Undo: `TIKTOK_SYNC=off`, then `up -d`. Nothing was stored.

#### Stage 4: tell the operators

Before going live, tell the operators:

- From now on, Tokopedia and TikTok Shop orders appear in their list with a marketplace mark,
  and they're picked like Shopee's.
- **Stop picking these orders loose:** the order's picks deduct the stock (P-282).
- Claim by scanning the label. Until device day settles what a Tokopedia label carries (MQ8),
  if a scan doesn't claim, type the 18-digit order id instead (*Ketik*).

#### Stage 5: on

Set `TIKTOK_SYNC=on`, then `up -d`. The first run reads the last 2 days again, with its own
cursor; an older open order is fetched when its id is scanned.

- The `tiktok.sync.done` line shows `inserted`; Console Orders shows them with *Tokopedia* /
  *TikTok Shop* marks, and the same-day ones tagged *Instant / same day*.
- *Orders need attention*: give each unmatched TikTok line a listing BOM or a SKU (workbook).
- A test claim with one real order. Then unassign it, or pick it and pack it as usual.

**From here on, rollback is no longer a downgrade:** the downgrade refuses while TikTok orders
are stored. To stop, set `TIKTOK_SYNC=off` and `up -d`. New orders stop coming; orders already
stored stay, but no longer change by themselves, so check the open ones against Seller Center.
A server fix goes forward as a new release.

#### Stage 6: the scanner app, once the server has settled

After some days on `on` with no rollback, publish the scanner app **3.0.0 (versionCode 11)** (RELEASE.md §5; `--min-supported` unchanged: older apps keep working on v3). It
calls the new route names, which an older server doesn't have, and Android can't go back to an
earlier version. So it waits until the server is no longer going to roll back.

**Release notes:** Tokopedia and TikTok Shop orders arrive by themselves and are picked like
Shopee's, each with a marketplace mark. In the console, a marketplace filter, an urgent tag on
instant and same-day orders, and *Orders need attention* above Orders. The Sync button now says
*Sync orders*. Operators stop picking these orders loose. Stock & finder keeps its toolbar and
table header in place, a location picked on the map filters the table, and the map scrolls the
page until it is zoomed in.

### v0.11.1: console Finder tray map and tunnel address fixes (no migration, no relogin)

What changes: v0.11.0 shipped two defects. The console's Finder tray never showed its map,
because the admin image's nginx did not proxy `/v2` and `GET /v2/layout` returned the Flutter
admin's `index.html` (#70). The `ip_range` on the `tunnel` network failed on the server with
"no available IPv4 addresses on this network's address pools"; `cloudflared` is now fixed at
`10.254.254.6` with no `ip_range`, and `TUNNEL_IP_RANGE` is gone (#71).

Contracts v1 and v2 unchanged. **Migration: none** (head stays `a8c2e4f6b1d3`). Secrets: none.
Nobody logs in again. No Android release.

**Before the window, on the server:** remove any `TUNNEL_IP_RANGE` line from `.env`. Keep
`TUNNEL_CLOUDFLARED_IP=10.254.254.6` or drop it (`.6` is the default).

**In the window:** §2, with the tunnel override, rebuilding the console image:
`docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml up -d --build`.
If `up -d` fails with "no available IPv4 addresses" for `backend_tunnel`, the network still has
the old `ip_range`: `docker compose ... down`, `docker network rm backend_tunnel` if it is left,
then `up -d` again (brief reconnect).

**Smoke test,** in addition to §2:

- `curl -s http://192.168.1.50:8000/v2/meta` shows `"server_version":"0.11.1"`.
- `curl -s -o /dev/null -w '%{content_type}' http://192.168.1.50:3000/v2/layout` is not
  `text/html` (JSON error without a token).
- `docker compose ps` shows `cloudflared` up; its logs have no "Address already in use". The
  domain `curl` checks pass (OPERATIONS "Domain access").
- Console, Stock & finder: tap an item that has a bin; the tray shows the map with the cluster
  highlighted. Check at desktop width **and** below 768 px (a phone); that is the pending UX
  acceptance of step 17 (TODO.md §5). The map needs `WAREHOUSE_MAP=true`, which is already set
  on the server (it also drives the console map; OPERATIONS).

Rollback: no schema change, so check out `v0.11.0` and rebuild (DEPLOY_RUNBOOK §3). v0.11.0's
`compose.tunnel.yaml` applies its `ip_range` even with `TUNNEL_IP_RANGE` unset (it has a
default), and that range does not start on the server. So keep v0.11.1's file:
`git checkout v0.11.0 && git checkout v0.11.1 -- backend/compose.tunnel.yaml` (only the tunnel
network differs), with `.6` for cloudflared. (Corrected 2026-12-07: this said to leave
`TUNNEL_IP_RANGE` unset, which does not remove the range.)

Release notes: the Finder tray in Stock & finder now shows the warehouse map. Nothing else
changes for operators.

Deployed (after v0.10.0 and v0.11.0 on 2026-12-07). The console map defects found on it (gestures,
the floor reset by a live update, the Stock & finder layout) are fixed in #74 and ship in
v1.0.0. (Noted 2026-12-12.)

### v0.11.0: console Finder tray with the warehouse map, tunnel address fix (no migration, no relogin)

What changes: Stock & finder in the console gets the Finder tray (step 17): picking an item, a
bin or a cluster shows where it is, with the floor map (`WAREHOUSE_MAP=true`, same layout files
as the app) and the items stored there; on a phone the tray is a bottom panel. The Android app
shows a connection banner while the server is unreachable (T6.15f, app 2.6.0). `compose.tunnel.yaml`
gets `TUNNEL_IP_RANGE` so `cloudflared` can no longer lose its fixed address to `server` or
`admin-web`.

Contracts v1 and v2 unchanged. **Migration: none** (head stays `a8c2e4f6b1d3`, the rollback
point is the same). `.env` and secrets: **none required**. Nobody logs in again. Android: 2.6.0
(versionCode 10) is a separate over-the-air release (RELEASE.md §5), published **after** this
deploy and not in the same window.

**Before the window, on the server:** nothing is mandatory. If the v0.10.0 workaround
`TUNNEL_CLOUDFLARED_IP=10.254.254.6` is still in `.env`, it may stay or go: with `TUNNEL_IP_RANGE`
(default `10.254.254.4/30`) the fixed address `10.254.254.2` is outside Docker's dynamic pool.
If you drop it, the `tunnel` network is recreated (it changes `ip_range`), so expect a brief
reconnect. On a subnet clash set `TUNNEL_SUBNET`, `TUNNEL_CLOUDFLARED_IP` and `TUNNEL_IP_RANGE`
together (OPERATIONS).

**In the window:** §2, with the tunnel override:
`docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml up -d --build`.

**Smoke test,** in addition to §2:

- `curl -s http://192.168.1.50:8000/v2/meta` shows `"server_version":"0.11.0"`.
- `docker compose ps` shows **`cloudflared` up** (not restarting); `docker compose logs cloudflared`
  has no "Address already in use". The domain `curl` checks pass (OPERATIONS "Domain access").
- Console, Stock & finder: tap an item that has a bin, the tray shows its bins and (with
  `WAREHOUSE_MAP=true`) the map expands with the cluster highlighted; collapsing the head bar
  keeps it collapsed. Check at desktop width and below 768 px.

**Not tested:** the `ip_range` fix has only been checked by the compose-override tests and a
config render, never on a real Docker daemon. If `cloudflared` is down after the window, put the
`.env` workaround back (`TUNNEL_CLOUDFLARED_IP=10.254.254.6`) and run `up -d` again.

**Found in the window (recorded 2026-12-07):** the `ip_range` failed on the server with "no
available IPv4 addresses on this network's address pools" (`backend_tunnel`); the tunnel runs
with cloudflared at `10.254.254.6`. Fixed in v0.11.1 (fixed `.6`, no `ip_range`, #71). Note: the
`v0.11.0` tag still carries the `ip_range` and the `.2` default; see the v0.11.1 rollback for
running v0.11.0 with v0.11.1's `compose.tunnel.yaml`. (Between
2026-12-07 and this note, this section described the v0.11.1 fix as if v0.11.0 had shipped it.)

Rollback: no schema change, so check out `v0.10.0` and rebuild (DEPLOY_RUNBOOK §3).

Release notes: Stock & finder has a Finder tray: select an item, a bin or a cluster to see where
it is and what else is stored there, with the warehouse map when it is turned on. It works on
phones too. The scanner app (2.6.0, rolled out separately) shows a banner when the connection
drops. Nothing else changes for operators.

### v0.10.0: Shopee package reconciliation, Access secret as a file, tunnel network (one migration, no relogin, no client change)

What changes: orders whose shipment Shopee re-arranged no longer look split (step 16): the sync
marks packages Shopee stops returning as superseded, the console counts only live packages, and
the logistics status enum matches Shopee. The Cloudflare Access service-token secret moves from
`.env` to a file secret, and `compose.tunnel.yaml` pins a `tunnel` network so the logs show real
client IPs. Backend libraries: certifi, brotlicffi, Mako and jose (Dependabot alerts). The UX
guide replaces V2_UX (docs only). The console's old *two lists* layout on Orders and its
switch are removed (#60, T7.3–T7.9); desktop Orders is paired rows only.

Contracts v1 and v2 unchanged (`info` entries gain an additive `live` flag; `client_v1.json`
unchanged). **Migration:** `a8c2e4f6b1d3` (`shopee.order_info.superseded_at`, unique
`(order_sn, package_number)`), down revision `d7e9a1c3b5f2`, which is the rollback revision. It
stops with a message if a duplicate `(order_sn, package_number)` exists; the maintainer's check
on 2026-12-06 found none. `.env` and secrets: **yes**, see below. Nobody logs in again. No
Android release: 2.5.0 (versionCode 9) keeps working.

**Before the window, on the server:**

- Create `backend/.secrets/device_access_client_secret` (one line, the service token's Client
  Secret; same owner and mode as the other server secrets), then **remove
  `DEVICE_ACCESS_CLIENT_SECRET` from `.env`**. `DEVICE_ACCESS_CLIENT_ID` stays in `.env`.
- `ip route` shows nothing in `10.254.254.0/29`. On a clash set `TUNNEL_SUBNET` and
  `TUNNEL_CLOUDFLARED_IP` in `.env`.

**In the window:** §2, with the tunnel override:
`docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml up -d --build`. The
log shows the migration to `a8c2e4f6b1d3`, then `startup_config_accepted`. Then run
`python -m scripts.reconcile_packages` (it only counts), and once the count looks right
`python -m scripts.reconcile_packages --confirm` (OPERATIONS).

**Smoke test,** in addition to §2:

- `curl -s http://192.168.1.50:8000/v2/meta` shows `"server_version":"0.10.0"`.
- A scanner fetches its config without a change in the console (same Access token, so the config
  version stays the same); the domain `curl` checks pass (OPERATIONS "Domain access", Checks);
  the request log shows visitors' real IPs for `api.<domain>`.
- Console, Orders: the two orders `261118KK30D48K` and `261116EXJ78SWM` (re-arranged, not split)
  show one parcel and are not "partly packed"; an order with two live packages still needs both.

**Known issue found in the window (2026-12-06):** `cloudflared` failed with "Address already in
use": Docker gave `server` or `admin-web` the address `10.254.254.2`, which is cloudflared's
fixed one. Workaround used: `TUNNEL_CLOUDFLARED_IP=10.254.254.6` in `.env`, then `up -d` again.
The next release adds `TUNNEL_IP_RANGE` to `compose.tunnel.yaml` so it cannot happen.
(Recorded later: that `ip_range` failed on the server in the v0.11.0 window; v0.11.1 fixes
cloudflared at `.6` with no `ip_range`.)

Rollback: `alembic downgrade d7e9a1c3b5f2` drops both additions, then check out `v0.9.0` and
rebuild (DEPLOY_RUNBOOK §3). Without the downgrade the old code runs fine on the new schema, but
a duplicate package insert would then fail on the unique constraint.

Release notes: in the console, the *Two lists* switch on Orders is gone (paired rows only on
desktop; the phone is unchanged). An order whose parcel Shopee re-arranged shows one parcel and
can be closed normally; only a real split shows several. The server's logs show real client IPs
and the device access secret is kept in a file. Nothing changes on the scanners.

### v0.9.0: console worker colours and order jump, library updates (no relogin, no client change)

What changes: the console (worker colours T15.1, jump from Tasks to the order T15.2, the
favicon and the `(dev)` title outside production, the Dev pages on a phone) and the backend's
libraries (Dependabot #37, #41, #42): FastAPI 0.139 → 0.165, SQLAlchemy 2.0 → 2.1, Alembic
1.18 → 1.20, pycryptodome 3.23 → 4.6, python-dotenv 1.2.4; FastAPI now pulls in
`opentelemetry-api` (accepted 2026-12-05; nothing uses or exports it) and SQLAlchemy 2.1 drops
`greenlet`. Backend code: type-only fixes (step 14, T14.3), no behaviour change. CI hardening
(step 14) changes nothing on the server.

Contracts v1 and v2 unchanged. Migrations: none (head stays `d7e9a1c3b5f2`). `.env` and
secrets: none. Scripts: none. Nobody logs in again. The JWT signing keys on disk stay valid:
pycryptodome 4 reads and writes unencrypted PEM keys as before (PKCS#1), and the next rotation
makes its key with the new version (checked by the manual integration job on #42). No Android
release: 2.5.0 (versionCode 9) keeps working.

**In the window:** §2, an image rebuild (`up -d --build`, backend and admin web image). The
log shows no migration, then `startup_config_accepted`.

**Smoke test,** in addition to §2:

- `curl -s http://192.168.1.50:8000/v2/meta` shows `"server_version":"0.9.0"`.
- A scanner logged in before the deploy keeps working without logging in again (tokens checked
  by the new libraries).
- A Shopee sync from the console succeeds (FastAPI, SQLAlchemy 2.1 on the order tables).
- Console: the browser tab says *Order Checker Console* **without** `(dev)` and shows the new
  icon (reload with Ctrl+Shift+R if the old icon is cached); on Orders → Ongoing, a claimed
  order has a thin colour line on its left for its worker; on Tasks, an order number opens
  that order on Ongoing.

Rollback: check out `v0.8.1` and rebuild; no database step.

Release notes: in the console, each worker has a colour, shown as a thin line on the left of the
orders they hold; an order number on Tasks opens that order on Ongoing; the browser tab has the
app's icon; the Dev pages work on a phone. Server libraries updated. Nothing changes on the
scanners.

### v0.8.1: security updates of backend dependencies (no relogin, no client change)

Only `backend/pyproject.toml` and `uv.lock` change (CI hardening CQ1, #30): aiohttp 3.14.5,
pyjwt 2.15.1, cryptography 50.0.2, anyio 4.16.0, brotli 1.2.1, multidict 6.9.1, yarl 1.25.1.
Contracts v1 and v2 unchanged. Migrations: none (head stays `d7e9a1c3b5f2`). `.env` and
secrets: none. Scripts: none. Nobody logs in again; access tokens issued by v0.8.0 stay valid
(the token format is ours and unchanged; the tests cover issuing and checking).

**In the window:** §2, an image rebuild (`up -d --build`). The log shows no migration, then
`startup_config_accepted`.

**Smoke test,** in addition to §2: `curl -s http://192.168.1.50:8000/v2/meta` shows
`"server_version":"0.8.1"`; a worker who was logged in before the deploy keeps working on the
scanner without logging in again (token check with the new pyjwt); a Shopee sync from the
console succeeds (aiohttp).

Rollback: check out `v0.8.0` and rebuild; no database step.

Release notes: security updates of the server's libraries. Nothing changes for operators or
admins.

### v0.8.0: device control, per-worker language, dev account and imports, order claims, Finder tray and warehouse map (no relogin)

Contract v1 is unchanged (`client_v1.json` identical to v0.7.0); contract v2 only grows (new
routes, and an optional `X-Device-Token` header on the update endpoints). Nobody logs in again:
access tokens gain a `lang` claim, and permissions are read from the account, not the token.

Migrations, in order, all additive for v1:

- `b8e2d4f6a1c3` (down revision `a7d1c3e5f2b4`): `auth.users.language`, nullable, CHECK
  `'id'` or `'en'` (NULL = Indonesian).
- `c3f5a7b9d1e2` (down revision `b8e2d4f6a1c3`): CHECK on `auth.users.scope` (`client`,
  `admin`, `dev`) and the table `auth.audit_log`. **It fails if any account has another role**:
  check first (step 1).
- `d7e9a1c3b5f2` (down revision `c3f5a7b9d1e2`): `auth.devices.config` JSONB, nullable.

Rollback: delete a `dev` account first if one was created (on v0.7.0 it would be a role with no
permissions), then `alembic downgrade a7d1c3e5f2b4` and check out `v0.7.0`. Lost on the way
down: the workers' languages, the audit log and the settings pushed to devices. Android builds
from 7 (2.3.0) on call routes that arrive with this release (`/v2/me`, the takeover, the device
config, the layout); after a rollback they lose those features, so publish 2.5.0 only once this
deploy has held.

**Before the window** (on the server, nothing restarts):

1. Roles: `docker compose -f compose.yaml -f compose.prod.yaml exec db psql -U postgres -d bakingholic -c "SELECT scope, count(*) FROM auth.users GROUP BY 1"`.
   Only `client` and `admin` may appear. Anything else: stop and ask.
2. The image build now installs with uv: it pulls `ghcr.io/astral-sh/uv:0.13.10` and reads
   `pyproject.toml` + `uv.lock` (no `requirements.txt` any more). The server needs to reach
   `ghcr.io` during `up --build`.
3. Warehouse layout (T13.5, T13.6): after checking out the tag, `mkdir -p data/warehouse` next
   to `data/keys` and copy `../tools/warehouse-layout/warehouse-layout.json` and
   `cluster-locations.json` into it. It is mounted read-only (`WAREHOUSE_VOLUME`). Without the
   files, `/v2/layout` answers 404 `layout_missing` and no labels show; nothing else changes.
4. `.env`, all optional with safe defaults (OPERATIONS): leave `WAREHOUSE_MAP=false` (the map
   trial comes later) and `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN=false` (closing update access is
   its own later window). Set `DEVICE_ENROLL_ADDRESS=http://192.168.1.50:8000` if enrollment
   by QR should work on device day 2.

**In the window:** §2. The log shows the three migrations, then `startup_config_accepted`.
`up -d --build` also rebuilds the admin web image (console changes).

**After the deploy** (same window, or another quiet time):

5. Empty stock rows (T13.1, MQ17): `docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.stock_drop_empty`
   counts them (expect 931); the same command with `--confirm` removes them, logged
   `drop_empty`. Rows with stock or a location are never touched.
6. Dev account (T11.3), if wanted now: `docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.create_account <username> --role dev`
   (asks the password twice).
7. Smoke test, in addition to §2:
   - `curl -s http://192.168.1.50:8000/v2/meta`: `"server_version":"0.8.0"`, and
     `features.warehouse_map` false
   - console: Warehouse → Stock & finder shows labels such as *L2 Cluster 1 · 203* (with the layout
     files) and the *Belum dicatat* tab (T13.2: 30 / 355 before any recording); Warehouse →
     Import loads; Devices shows "Update token" per device
   - the account menu's language switch saves (per worker now)
8. Then publish Android 2.5.0 (versionCode 9) as RELEASE.md §5, without raising
   `--min-supported`.

Release notes: workers choose their own language (Indonesian by default), on the scanner and in
the console; admins see who holds an order and can release or reassign it, and workers can take
one over; a scanned order unknown to the server is fetched from Shopee on claim; scans queue on
the scanner instead of blocking; the console gets Warehouse → Import, a dev account with the log
viewer and Shopee tools, the Shopee IP warning, location labels and the list of sold parts with
no location; devices get per-device settings, *Update now* and QR enrollment from the console;
the scanner's Finder shows each location with its quantity, an assembled item's parts, and a
*Catat lokasi* shortcut (the map stays off until its trial). Nothing changes for the v1 app.

### v0.7.0: v2 parity, tasks, worker switch, time-zone aware timestamps (no relogin, no client change)

Contract v1 is unchanged (`client_v1.json` identical to v0.6.0); contract v2 only gains
operations and fields. Token identity and sessions are unchanged, so nobody logs in again.

Migrations, in order:

- `f6c9a4b2d3e5` (down revision `e5b8f3a1c2d4`) turns the timestamps into `timestamptz`.
  It rewrites each table once under a lock, so run it inside the window (§2).
- `a7d1c3e5f2b4` (down revision `f6c9a4b2d3e5`) adds `orders.tasks`, `orders.task_lines` and a
  nullable `pick_item_entries.task_line_id`; `owner_user` becomes nullable behind the CHECK
  `ck_pick_item_entries_owner`. Additive for v1 and order picks.

Rollback: `alembic downgrade e5b8f3a1c2d4`, then check out `v0.6.0`. Downgrading past
`a7d1c3e5f2b4` **deletes task picks without returning their stock** (the goods left with the
task); count afterwards if task picks existed.

1. **Before deploying, export the scans CSV** (admin). The first Shopee sync closes every open scan
   whose order already left on Shopee; it cannot be undone (V2_ORDERS_DELTA Q56).
2. Check that the server database runs in UTC: `SHOW timezone` prints `UTC` or `Etc/UTC`. Stored
   values are taken as UTC. If it prints anything else, stop and ask before migrating.
3. Optional in `.env`: `BUSINESS_UTC_OFFSET` and `SHOPEE_AUTO_SYNC_PAUSE` (OPERATIONS).
4. After the first sync, compare the log's `outbound.auto_closed` counts with History.
5. Optional in `.env`, all with safe defaults (OPERATIONS): `SHOPEE_AUTO_SYNC_SECONDS` (300),
   `STOCK_STRICT` (0: picks behave as in v0.6.0), `DEVICE_ASSIGNMENT_TTL_SECONDS` (600).
6. `up -d --build` rebuilds the admin web image, which also serves the Vue console at
   `/console/` (OPERATIONS "Vue console at `/`" since 2.0.0).
7. Smoke test, in addition to §2: `curl -s http://192.168.1.50:8000/v2/meta` shows
   `"server_version":"0.7.0"` (and the deprecated `api_version` with the same value); the console
   opens at `/console/`, Operations → Tasks and Warehouse → Stock & finder load; v1 on one
   device: sync, claim, pick, delete the pick (stock comes back).

Release notes: Shopee sync runs in the background and closes scans of shipped orders; History
by day in the business time zone; the Vue console at `/console/` (Workers, Devices, Settings,
Orders, Tasks, Stock & finder; the Flutter admin stays at `/`); the backend side of the v2
operator app (guided Stockkeeping, tasks, worker switch from the console). Nothing changes for
the v1 app.

### v0.6.0: dual-contract backend, sessions, OTA (IMPLEMENTATION_PLAN step 6)

Migrations `d4a7e2c9b1f0` (sessions; deletes refresh tokens) and `e5b8f3a1c2d4` (devices,
additive). Rollback: `alembic downgrade c3f8a2d5e6b1`, then check out `v0.5.0`. Tokens issued
by v0.6.0 keep working on v0.5.0 (it ignores `sid`), so a rollback needs no second relogin.

**One relogin for everyone.** `auth.sessions` replaces the old refresh tokens and tokens
without the `sid` claim are rejected (V2_DELTA Q24). Each v1 device gets 401, fails its refresh
and shows the login screen; operators log in once. The admin web logs in again too.

1. Announce the window and the one-time relogin (§2 step 1).
2. Back up (§2 step 2).
3. Create the releases directory on the host, next to `data/keys`:
   `mkdir -p backend/data/releases/client` (mounted read-only into the container as
   `RELEASES_VOLUME`; OPERATIONS "Publishing a client release").
4. Deploy (§2 step 3). The log shows both migrations, then `startup_config_accepted`.
5. Publish the first v2 APK when it exists (step 6 device day, T6.16), from `backend/`:
   `uv run python -m scripts.publish_client_release <apk> --version-code 1 --version-name
   2.0.0 --dir data/releases/client --confirm`. Until then `GET /v2/client/latest` answers 404,
   which is expected.
6. Smoke test v1 on one device: log in (expect the relogin), sync, claim an order, add a pick,
   delete it (stock comes back), scan a test label.
7. Smoke test v2 from a laptop on the LAN:

   ```bash
   curl -s http://192.168.1.50:8000/v2/meta          # client_contract {"min":1,"max":2}
   curl -si http://192.168.1.50:8000/v2/client/latest | head -1   # 404 until step 5, then 200
   curl -si http://192.168.1.50:8000/v2/items/find?query=x | head -1   # 400: no X-Client-Version
   ```

8. Admin: *log out everywhere* on a test operator (`POST /admin/users/{username}/logout`), check
   that its device returns to the login screen within one request.

Release notes: one-time relogin; logout, password reset and the new "log out everywhere" take
effect immediately; the backend serves the v2 operator app (`/v2`, OTA updates, device
registration) next to the unchanged v1 app.

### v0.5.0: pre-release fixes (no relogin, no client change)

Migration `c3f8a2d5e6b1` (down revision `b7c4e1a9d2f3`) drops the never-used table
`orders.pick_item_entries_log`. v0.4.0 code never touches it, so a code rollback works without
the downgrade; `alembic downgrade b7c4e1a9d2f3` recreates the table empty.

1. Deploy as in §2. `up -d --build` rebuilds **both** the backend and the admin web image.
   When only the admin changed, see OPERATIONS "Rebuilding the console after a code change".
2. **Admin browsers, once:** v0.4.0 and earlier served `main.dart.js` and the other `.js`
   files as `immutable` for a year. Do a hard reload (Ctrl+Shift+R) or clear the site data in
   every browser that has opened the admin app. Without it, the browser keeps the old bundle.
3. Smoke test, in addition to §2:
   - admin → Inventory → *Export CSV* and Orders → scan export download a `.csv` file
   - delete a test operator that has a pick entry; its stock comes back (`pick_restore` in
     `warehouse.stocks_log`, actor = the admin)
   - `GET /stocks` answers 200 (it returned 500 without `?join_warehouse=true` before)

Release notes: admin CSV exports work on the web; deleting an operator restores the stock of
its open picks; `GET /stocks` fixed; the admin web is no longer stuck on a cached build.

### v0.4.0: first production-rules release (IMPLEMENTATION_PLAN T3.6)

This window **logs every device out once**. The token identity changes from
`*:v0.3a` to `*:production` (T3.1), and production moves to the override file with Redis
auth. No schema migrations are added. Do the steps in this order.

**Before the window** (prepare on the server, nothing restarts yet):

1. Create the secret files in `backend/.secrets/` (`chmod 600`), as listed at the top of
   `compose.prod.yaml`:
   - `redis_password`: a new long random value
   - `redis_url`: `redis://:<redis_password>@redis:6379/0`
   - `admin_password`: a long random value. **It must not be `admin`** or startup refuses.
     For an existing admin account it is applied with `scripts.set_admin_password` (see below).
   - `database_url` and `partner_key`: move them out of `.env`
2. Edit `backend/.env`, using `.env.production.example` as the reference:
   - add `APP_ENV=production`
   - **remove** `JWT_VERSION`, `JWT_AUDIENCE`, `JWT_ISSUER` and `API_VERSION`. Left in place,
     they pin the old identity or are ignored with a warning.
   - set `CORS_ORIGINS=` (empty) and remove `CORS_ORIGIN_REGEX`
   - replace `SINGLE_LOCATION_STOCK_BYPASS=…` with `STOCK_LOCATION_MODE=multi|single`
   - make sure `MOCK_ORDER_BYPASS=0`, and that `ALLOW_REGISTRATION` is unset or `0`
   - remove `DATABASE_URL`, `PARTNER_KEY` and `ADMIN_PASSWORD` (now file secrets)
3. Check that `docker compose version` reports v2.24.4 or later.

**In the window:** follow §2. The deploy command is
`docker compose -f compose.yaml -f compose.prod.yaml up -d --build`. Redis restarts with
a password on the same data volume, so the Shopee tokens survive. Then:

- Every operator logs in again (this is expected).
- New operator accounts are created in the admin app (**Users → New operator**). Self-registration
  now returns 403.
- PostgreSQL and Redis ports are no longer published. Use `docker compose exec db psql …`
  for maintenance.

**Admin password.** `seed_admin_user` creates the admin only if it is missing, and the
startup guard checks only the *configured* value. An admin created long ago therefore keeps
its old password until you apply the new one. **Run this once in the window, right after
deploy:**

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.set_admin_password
```

It writes `.secrets/admin_password` to the existing admin, refuses placeholder values,
and revokes the admin's sessions.

### Step 4 (inventory integrity, T4.3/T4.4): shipped in v0.4.0

Done 2026-11-21: steps 4 and 5 shipped together with v0.4.0 (tag `v0.4.0` = `2081206`), and
the commands below were run then. Kept as the record of that window. This window shipped the allocation table and the structured stock log (migration
`b7c4e1a9d2f3`, down revision `d862d86e8707`). Per delta D5 / Q4:

1. Operators finish their open picks before the window.
2. Back up and deploy as in §2. The migration adds the new table and columns. It folds duplicate
   `(sku, location)` stock rows into one, logged `migration_merge`, before the unique index is
   created. A downgrade keeps the folded rows.
3. Run the cutover command. It deletes the remaining open pick entries **without restoring
   stock** and writes one `cutover_clear` log row:

   ```bash
   docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.clear_open_pick_entries            # count only
   docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.clear_open_pick_entries --confirm
   ```

   If this step is missed, a legacy entry has no allocations, and deleting it restores nothing.
   Nothing is guessed.
4. If production runs `STOCK_LOCATION_MODE=single`, also run
   `python -m scripts.stock_merge_single --confirm` (OPERATIONS "Stock Location Mode").
5. Smoke test: pick 1 of an item, delete the entry, and check that the stock is back.
