# Operations

## Configuration

The backend distinguishes between **non-sensitive operational configurations** (passed via environment files such as `.env` or `--env-file`) and **sensitive secrets** (injected securely as Docker Secrets or secret files).

Configuration lookup order (`backend/src/config.py: get_config_value`); the first non-empty value wins:
1. Secret files named `<lowercase_name>`, in this order: `$SECRETS_DIR/` (only if `SECRETS_DIR` is set),
   `/run/secrets/` (Docker Secrets), `backend/.secrets/`, `./.secrets/` (current directory)
2. Environment variables (loaded via `--env-file .env`, a `.env` found by `python-dotenv`, or the system environment)
3. Application default values

`SECRETS_DIR` is optional and only adds a directory in front of the list. Inside Docker, a
`DATABASE_URL` host of `localhost`, `127.0.0.1`, `db`, `postgres-1` or `postgres_container` is
rewritten to `DB_HOST` (default `backend-postgres-1`).

> [!CAUTION]
> Never commit `.env`, `.secrets/`, private RSA keys (`data/keys`), or active Shopee tokens to version control. Both `.env` and `.secrets/` are listed in `.gitignore`.

---

## Environment Profiles

`APP_ENV` selects the startup rules. Allowed values are `development`, `staging` and `production`.

| Profile | Startup rules | Shopee host | Registration default | API docs default |
|---|---|---|---|---|
| `development` | local defaults allowed | sandbox (live needs an explicit override) | on | on |
| `staging` | production rules | sandbox (live needs an explicit override) | off | off |
| `production` | production rules | live allowed | off | off |

**Fail closed.** If `APP_ENV` is unset or unknown, production rules apply. Local setups set
`APP_ENV=development` explicitly (`.env.example`, `compose.test.yaml`). The base
`compose.yaml` does not set it, so production deployments use the
`compose.prod.yaml` override (see Deployment).

Under production rules the server **refuses to start**, listing every problem at once, if any of these hold:

- `ADMIN_PASSWORD` is empty, `admin`, or the `.env.example` placeholder
- `CORS_ORIGINS` contains `*`, or `CORS_ORIGIN_REGEX` is set. Leave CORS empty: the admin
  web app is served same-origin through nginx and the operator client is native, so neither
  needs CORS. If you must allow an origin, list it exactly.
- `MOCK_ORDER_BYPASS` is on
- `DATABASE_URL` is missing or SQLite (no silent SQLite fallback)
- `REDIS_URL` has no password
- `RECIPIENT_RETENTION_DAYS` is above 90 (Shopee DPP maximum)

`STOCK_LOCATION_MODE` is deliberately **not** checked: both modes are valid in production.

**Live Shopee outside production.** In `development` and `staging`, startup refuses a live
Shopee host (any Shopee host other than the sandbox) unless `ALLOW_LIVE_SHOPEE_IN_NONPROD=1`
is set. Non-production work uses the sandbox and synthetic data (delta A-10: Shopee ToS and
DPP). Set the override only deliberately and temporarily.

## Secret Management: File-Backed vs. Environment-Backed

Docker Compose supports supplying secrets either as **Environment-Backed Secrets** (`environment: <VAR>`) or **File-Backed Secrets** (`file: <PATH>`). 

### Secret Classification & Sensitivity Tiers

| Secret / Config Key | Sensitivity | Recommended Source | `compose.yaml` (dev) | `compose.prod.yaml` | Rationale |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `postgres_password` | **Super Sensitive** | **File-backed** (`.secrets/postgres_password`) | `file: ./.secrets/postgres_password` | same | Master superuser password for the PostgreSQL container. |
| `app_password` | **Super Sensitive** | **File-backed** (`.secrets/app_password`) | `file: ./.secrets/app_password` | same | Application role (`bh_backend`) database password; `init.sql` creates the role with it on the database's first start and stops without it. |
| `database_url` | **Super Sensitive** | **File-backed** (`.secrets/database_url`) | `environment: DATABASE_URL` | `file: ./.secrets/database_url` | Full connection URI containing credentials, database name, and port. |
| `partner_key` | **Super Sensitive** | **File-backed** (`.secrets/partner_key`) | `environment: PARTNER_KEY` | `file: ./.secrets/partner_key` | Shopee OpenAPI HMAC cryptographic signing secret key. |
| `tiktok_app_secret` | **Super Sensitive** | **File-backed** (`.secrets/tiktok_app_secret`) | `environment: TIKTOK_APP_SECRET` | `file: ./.secrets/tiktok_app_secret` | TikTok Shop app secret: signs every call and, with a refresh token, mints new tokens. The file must exist in production even before TikTok is connected (empty is fine). |
| `admin_password` | **Super Sensitive** | **File-backed** (`.secrets/admin_password`) | `environment: ADMIN_PASSWORD` | `file: ./.secrets/admin_password` | Initial admin password seeded into the database on first startup. |
| `device_access_client_secret` | **Super Sensitive** | **File-backed** (`.secrets/device_access_client_secret`) | not used | `compose.tunnel.yaml`: `file: ./.secrets/device_access_client_secret` | Cloudflare Access service-token secret pushed to devices (T8.5, stage 2); with it anyone reaches the device API through Access. Its Client ID (`DEVICE_ACCESS_CLIENT_ID`) stays in `.env`. |
| RSA Key Pairs (`.key`) | **Super Sensitive** | **Volume Mount** (`KEYS_VOLUME`) | Mounted `./data/keys` -> `/app/data/keys` | same | Asymmetric RS256 private keys generated/rotated by `KeyManager`. |
| `partner_id` | Medium | Env-backed / Secret | `environment: PARTNER_ID` | same | Shopee partner account identifier. |
| `shop_id` | Medium | Env-backed / Secret | `environment: SHOP_ID` | same | Shopee shop identifier. |
| `shopee_url` | Low | Env-backed (`.env`) | `environment: SHOPEE_URL` | same | Shopee Open Platform endpoint URL. |
| `admin_username` | Low | Env-backed (`.env`) | `environment: ADMIN_USERNAME` | same | Initial seeded administrator username. |
| `redis_url` | **Sensitive** (contains the Redis password in production) | Env-backed (dev) / **File-backed** (prod) | `environment: REDIS_URL` (no password) | `file: ./.secrets/redis_url` (with password) | Internal container network address for Redis cache. |
| Operational Knobs (`PORT`, `LOG_*`, TTLs, CORS) | Non-sensitive | Env-backed (`.env`) | `env_file: .env` / `environment:` | same; `APP_ENV=production`, `CORS_ORIGINS=` forced | Operational tuning, port mapping, and log levels. |

---

### Why Use File-Backed Secrets for Super-Sensitive Secrets?

In production and hardened deployments, **file-backed secrets (`file: ./.secrets/<name>`) should always be used for super-sensitive secrets** rather than environment variables or environment-backed secrets:

1. **Immunity to Process Inspection (`docker inspect`)**: Environment variables passed to containers can be read in plain text by any user with Docker daemon access via `docker inspect <container>`. Docker Secrets mounted at `/run/secrets/` are never shown in `docker inspect`.
2. **Immunity to Environment Dumps & Leakage**: Environment variables are exposed via `/proc/<pid>/environ`, inherited by spawned subprocesses, and frequently captured in crash logs, APM diagnostics, or Sentry error traces.
3. **Least Privilege & Memory-Only Storage**: Docker Secrets are mounted as in-memory `tmpfs` files with read-only permissions (`mode: 444`), readable only by the non-root application user (`appuser`, UID 10001).
4. **Clean Decoupling**: Configuration files (`.env`) can safely be shared across operations teams for non-sensitive tweaks without exposing database or third-party API master keys.

---

### Setting Up File-Backed Secrets

To configure file-backed secrets for all super-sensitive credentials:

1. Create the local secrets directory:
   ```bash
   mkdir -p backend/.secrets
   ```
2. Populate secret files with trimmed plaintext values (one secret per file, no trailing newlines):
   ```bash
   echo "super_secret_pg_pass" > backend/.secrets/postgres_password
   echo "super_secret_app_pass" > backend/.secrets/app_password
   echo "postgresql+psycopg://bh_backend:super_secret_app_pass@backend-postgres-1:5432/bakingholic" > backend/.secrets/database_url
   echo "shopee_live_partner_secret_key" > backend/.secrets/partner_key
   echo "strong_initial_admin_password" > backend/.secrets/admin_password
   ```
3. Update the `secrets` section in `backend/compose.yaml`:
   ```yaml
   secrets:
     postgres_password:
       file: ./.secrets/postgres_password
     app_password:
       file: ./.secrets/app_password
     database_url:
       file: ./.secrets/database_url
     partner_key:
       file: ./.secrets/partner_key
     admin_password:
       file: ./.secrets/admin_password
   ```
4. The application's `get_config_value(key)` automatically checks `/run/secrets/<key>` first and seamlessly consumes the file content.


---

### 1. Deployment & Compose Customization

| Name | Type | Default | Required | Notes |
| --- | --- | --- | --- | --- |
| `PORT` | int | `8000` | No | Host port mapped to the FastAPI application (`${PORT:-8000}:8000`). |
| `DB_PORT` | int | `5432` | No | Host port mapped to the PostgreSQL service (`${DB_PORT:-5432}:5432`). |
| `REDIS_PORT` | int | `6379` | No | Host port mapped to the Redis service (`${REDIS_PORT:-6379}:6379`). |
| `WEB_PORT` | int | `3000` | No | Host port mapped to the Frontend Admin web service (`${WEB_PORT:-3000}:80`). |
| `DB_CONTAINER_NAME` | string | `backend-postgres-1` | No | Custom container name for the PostgreSQL service (`${DB_CONTAINER_NAME:-backend-postgres-1}`). |
| `REDIS_CONTAINER_NAME` | string | `backend-redis-1` | No | Custom container name for the Redis service (`${REDIS_CONTAINER_NAME:-backend-redis-1}`). |
| `ADMIN_WEB_CONTAINER_NAME` | string | `admin-web-1` | No | Custom container name for the Frontend Admin web service (`${ADMIN_WEB_CONTAINER_NAME:-admin-web-1}`). |
| `KEYS_VOLUME` | string | `./data/keys` | No | Host path mounted to container `/app/data/keys` for persistent JWT key storage. |
| `LOGS_VOLUME` | string | `./logs` | No | Host path mounted to container `/app/logs` for persistent file logs. |
| `ENV_FILE` | string | `.env` | No | Environment file path passed to docker compose service definition. |

---

### 2. Database & Cache Infrastructure

| Name | Type | Default | Required | Notes |
| --- | --- | --- | --- | --- |
| `DATABASE_URL` | string | `sqlite:///./local.db` | Production | PostgreSQL connection string (`postgresql+psycopg://user:pass@host:5432/dbname`). In Docker, `localhost`/`127.0.0.1`/`db` hostnames are automatically rewritten to `DB_HOST`. In production, prefer passing via Docker Secret `database_url`. |
| `DB_HOST` | string | `backend-postgres-1` | No | Docker network hostname for the PostgreSQL service used in database URL host resolution. |
| `REDIS_HOST` | string | `redis` | No | Docker network hostname of the Redis service, used the same way for `REDIS_URL`. |
| `REDIS_URL` | string | `redis://localhost:6379/0` | Yes | Redis connection URL (`redis://redis:6379/0` in Compose). Inside a container, a `localhost`/`127.0.0.1` host is rewritten to `REDIS_HOST`, like `DATABASE_URL` (Compose fills `${REDIS_URL}` from `backend/.env`, which usually says `localhost` for host runs). Used for dynamic token storage, WebSocket tickets, and admin configuration sessions. |

---

### 3. Admin & Account Initialization

| Name | Type | Default | Required | Notes |
| --- | --- | --- | --- | --- |
| `ADMIN_USERNAME` | string | `admin` | Yes | Username of the initial administrator account seeded into the database on startup. |
| `ADMIN_PASSWORD` | string | `admin` | Yes | Password for the initial administrator. Fallback `admin` emits a security warning on startup. Prefer passing via Docker Secret `admin_password`. |
| `CORS_ORIGINS` | string | `*` | No | Comma-separated list of allowed origins (e.g., `http://localhost:3000,http://example.com`). Setting to `*` disables credentialed CORS. |

**More console accounts (T11.3).** The seed creates one admin. Other console accounts:

- **The dev account** (above admin, in practice only the maintainer) is created only on the
  server; the password is asked twice and never taken from the command line:

  ```bash
  docker compose -f compose.yaml -f compose.prod.yaml exec server \
      python -m scripts.create_account <username> --role dev
  ```

  `--reset` sets a new password for an existing account of that role and ends its sessions.
  The same script creates an admin with `--role admin`. Console passwords need at least 12
  characters.
- **Admin accounts**: a dev adds, resets and removes them in the console (Dev → Accounts).
  The seeded `ADMIN_USERNAME` can be reset there but not removed.
- Every create, reset and remove is written to `auth.audit_log` (Dev → Audit log); the script's
  rows have actor `cli`.
- Before deploying the migration `c3f5a7b9d1e2`, check that no other role exists:
  `SELECT scope, count(*) FROM auth.users GROUP BY 1` (only `client`, `admin`, `dev`).

---

### 4. Application Logging (Two-Tier Architecture)

Logging is split into a console handler (stdout / docker logs) and an optional rotating file handler.

| Name | Type | Default | Required | Notes |
| --- | --- | --- | --- | --- |
| `LOG_LEVEL` | string | `WARNING` | No | General / fallback log level for console output (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`). |
| `LOG_LEVEL_CONSOLE` | string | `WARNING` | No | Explicit log level for stdout / Docker console logs. Defaults to `WARNING` to keep container stdout clean. |
| `LOG_LEVEL_FILE` | string | `DEBUG` | No | Explicit log level for rotating file logs (`backend.log`). Defaults to `DEBUG` for full diagnostic capture. |
| `LOG_FORMAT` | string | `json` | No | `json` for structured JSON logs in container environments, or `text` for readable local development. |
| `LOG_TO_FILE` | bool | `true` | No | Enables rotating file logger. Set to `false` in environments collecting only stdout. |
| `LOG_DIR` | string | `logs` | No | Filesystem directory where rotating file logs (`backend.log`) are stored. |
| `LOG_MAX_BYTES` | int | `10485760` | No | Maximum file size in bytes before log rotation triggers (default: 10 MiB). |
| `LOG_BACKUP_COUNT`| int | `5` | No | Number of rotated log backup files to retain. |

**Reading the log in the console (T11.5).** The dev account has Dev → Logs: `backend.log` and
its rotated copies, newest first, with filters (minimum level, logger prefix, text, request id),
"Older lines" paging and a 10-second auto-refresh. The server masks JWTs, Shopee partner keys
and the values of anything named like a token, password, secret, key or sign before sending a
line. It reads the files only (no download, no stdout); with `LOG_TO_FILE=false` it is empty.

---

### 5. Application Versioning, Security & JWT Key Management

| Name | Type | Default | Required | Notes |
| --- | --- | --- | --- | --- |
| `SERVER_VERSION` | string | `[project].version` in `backend/pyproject.toml` | No | The backend version (OpenAPI `info.version`, `server_version` in `GET /meta`) is read from `pyproject.toml`. This variable overrides it **in development only**; it is ignored with a warning elsewhere. Its old name `API_VERSION` was read until 2.0.0 and is ignored since 2.1.0. |
| `JWT_VERSION` | string | — | No | **Deprecated and ignored** (logs a warning). Token identity now derives from `APP_ENV`. |
| `KEYS_DIR` | string | `data/keys` | No | Directory where RSA key pairs (`.key` and `.pub`) are stored and rotated. Mounted as a persistent host volume in Docker. |
| `KEY_CACHE_TTL_SECONDS` | int | `300` | No | In-memory cache duration for public JWKS keys before re-scanning disk (default: 5 minutes). |
| `KEY_RETENTION_SECONDS` | int | `REFRESH_TTL_SECONDS + ACCESS_TTL_SECONDS + JWT_LEEWAY_SECONDS` | No | How long a retired signing key stays published after its successor appears. It must cover the refresh-token lifetime, because refresh tokens are signed with the same keys. Lower values log idle devices out after a rotation. |
| `LOGIN_MAX_FAILURES` | int | `10` | No | Failed logins per username (case-insensitive) before `/auth/login` and `/auth/admin` return 429. Counted in Redis; if Redis is down, logins are allowed (fail open). |
| `LOGIN_LOCKOUT_SECONDS` | int | `900` | No | Failure-counting window and lockout duration. A successful login resets the counter. To unlock an operator early: `redis-cli DEL login_fail:<username>`. |
| `LOGIN_REQUEST_TTL_SECONDS` | int | `120` | No | Time an admin has to decide a login request. |
| `LOGIN_REQUEST_COLLECT_SECONDS` | int | `30` | No | Time the device has to collect an approved login. |
| `LOGIN_REQUEST_MAX_PER_DEVICE` | int | `5` | No | Login requests per device in `LOGIN_REQUEST_RATE_WINDOW_SECONDS`. |
| `LOGIN_REQUEST_RATE_WINDOW_SECONDS` | int | `600` | No | Window of the limit above. |
| `LOGIN_REQUEST_MAX_PENDING` | int | `20` | No | Pending login requests overall. Audit: log events `auth.login_request.*`. |
| `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN` | bool | `false` | No | When true, the update endpoints answer only to an approved device's update token (T8.2, V2_DEVICE_CONTROL_DELTA DC2). Turn it on only after every device in use shows "Update token: yes" (see "Closing public update access"). |
| `DEVICE_ACCESS_CLIENT_ID` | string | — | No | Cloudflare Access service-token id added to a server profile pushed to a device (T8.5, P-74). Set with the secret for the domain ("Domain access"); empty: the devices keep the token typed in their hidden settings. |
| `DEVICE_ACCESS_CLIENT_SECRET` | string | — | No | Its secret, **as a file secret only**: `.secrets/device_access_client_secret`, mounted by `compose.tunnel.yaml` (never in `.env`). Never stored per device; sent only in `GET /v2/device/config` to a device with a valid update token. |
| `TUNNEL_SUBNET`, `TUNNEL_SERVER_IP`, `TUNNEL_ADMIN_WEB_IP`, `TUNNEL_CLOUDFLARED_IP` | string | `10.254.254.0/29`, `10.254.254.2`, `10.254.254.3`, `10.254.254.6` | No | Compose only, `compose.tunnel.yaml` (stage 2): the pinned `tunnel` network and the fixed address of each member on it. The server's `FORWARDED_ALLOW_IPS` is set to cloudflared's address, so logs show the visitor's IP ("Domain access"). Every member is pinned so nothing is left to Docker's allocator: a dynamic member gets the lowest free address and once took cloudflared's ("Address already in use", v0.10.0); an `ip_range` pool failed with "no available IPv4 addresses on this network's address pools" (v0.11.0). Change all four together, only if the subnet clashes with a host network; the addresses stay inside the subnet, distinct, never `.1`. Don't set `FORWARDED_ALLOW_IPS` yourself. |
| `DEVICE_ASSIGNMENT_TTL_SECONDS` | int | `600` | No | How long a worker switch from the console waits for the scanner to collect it (V2_WORKER_SWITCH_DELTA W4). Audit: log events `device.logout`, `device.assignment.*`, `device.approved`, `device.revoked`; since T8.4b also rows in `auth.audit_log` (`device.*`, the console's Dev → Audit log). |
| `DEVICE_ENROLL_ADDRESS` | string | — | No | The server address put into the console's enrollment QR (T8.3), one a new scanner reaches first: the LAN address, e.g. `http://192.168.1.50:8000`. Unset: *Enroll a device* says so and makes no code. |
| `DEVICE_COMMAND_TTL_SECONDS` | int | `86400` | No | How long an *Update now* / *Reload settings* command waits for its device (T8.4b). |
| `ACCESS_TTL_SECONDS` | int | `900` | No | Lifetime of issued JWT access tokens in seconds (default: 15 minutes). |
| `REFRESH_TTL_SECONDS` | int | `86400` | No | Lifetime of issued refresh tokens in seconds (default: 24 hours). |
| `REFRESH_CLEANUP_INTERVAL_SECONDS` | int | `3600` | No | Interval in seconds for background task purging expired/revoked refresh tokens from PostgreSQL (default: 1 hour). |
| `JWT_ALGORITHM` | string | `RS256` | No | Signing algorithm for JWT access and refresh tokens. |
| `JWT_AUDIENCE` | string | `api.bakingholic:<APP_ENV>` | No | Required JWT `aud` claim. Per environment, so development tokens are never accepted by production. **Changing it logs every device out**, so do it only in a planned relogin window (`docs/DEPLOY_RUNBOOK.md`). |
| `JWT_ISSUER` | string | `auth.bakingholic:<APP_ENV>` | No | Required JWT `iss` claim; same rules as `JWT_AUDIENCE`. |
| `JWT_LEEWAY_SECONDS` | float | `30.0` | No | Clock-skew leeway in seconds for JWT verification (`nbf`/`exp`). |
| `WS_TICKET_TTL_SECONDS` | int | `30` | No | Validity duration in seconds for one-time WebSocket connection tickets generated via `/auth/ws-token`. |
| `WAREHOUSE_DATA_DIR` | string | `data/warehouse` | No | Where the server reads `warehouse-layout.json` and `cluster-locations.json` (T13.6). Mounted read-only from `WAREHOUSE_VOLUME` (default `./data/warehouse`). See "Warehouse layout". |
| `WAREHOUSE_MAP` | bool | `false` | No | The floor map (`features.warehouse_map` in `/meta`): the operator app draws it in the Finder tray (a device also needs its own *Peta gudang* switch on), and the console draws it in Stock & finder (step 17, no other switch). The layout is served either way, for the location labels. On in production. |
| `SHOPEE_CONFIG_UNLOCK_TTL_SECONDS` | int | `120` | No | Validity duration in seconds for temporary admin configuration unlock tokens (`cfg_token:*`). |

**Key rotation lifecycle.** Every 24 hours the rotation task works in two stages:

1. It publishes the new `.pub` in the JWKS.
2. After `KEY_CACHE_TTL_SECONDS + 30` seconds it writes the new `.key`, and the new pair starts signing.

The previous pair stays on disk and in the JWKS until `KEY_RETENTION_SECONDS` (plus the cache window) has passed, so the JWKS normally lists 2–3 keys. An hourly check removes only expired pairs. It never removes the newest complete pair, and never a pending rotation.

If the server stops mid-rotation, it completes the half-written pair and removes nothing. Deploying during a rotation is therefore safe.

---

### 6. Shopee OpenAPI & Synchronization

| Name | Type | Default | Required | Notes |
| --- | --- | --- | --- | --- |
| `PARTNER_ID` | string | - | Shopee sync | Shopee OpenAPI Partner ID (e.g. `123456`). |
| `PARTNER_KEY` | string | - | Shopee sync | Shopee OpenAPI Partner HMAC signing key. Prefer passing via Docker Secret `partner_key`. |
| `SHOP_ID` | string | - | Shopee sync | Shopee Shop ID identifier. |
| `SHOPEE_URL` | string | - | Shopee sync | Base URL of Shopee Open Platform (`https://openplatform.sandbox.test-stable.shopee.sg` or `https://partner.shopeemobile.com`). |
| `SHOPEE_CACHE_TTL_SECONDS` | int | `120` | No | Process-local cache TTL in seconds for synchronized active orders (default: 2 minutes). |
| `SHOPEE_MAX_CONCURRENCY` | int | `5` | No | Maximum concurrent HTTP requests made against Shopee OpenAPI endpoints. |
| `SHOPEE_MAX_RETRIES` | int | `3` | No | Maximum retry attempts when hitting HTTP 429 or rate-limiting responses from Shopee. |
| `SHOPEE_BACKOFF_DELAY` | float | `1.5` | No | Initial exponential backoff delay in seconds for rate-limited Shopee requests. |
| `SHOPEE_PAGE_SIZE` | int | `100` | No | Number of order SNs requested per page in `/api/v2/order/get_order_list`. |
| `SHOPEE_ORDER_CHUNK_SIZE` | int | `50` | No | Maximum number of order SNs per batch detail lookup (`/api/v2/order/get_order_detail`). |
| `SHOPEE_PACKAGE_CHUNK_SIZE` | int | `50` | No | Maximum number of packages per batch tracking lookup (`/api/v2/logistics/get_mass_tracking_number`). |
| `SHOPEE_SYNC_WINDOW_DAYS` | int | `2` | No | Time window in days backwards from `now` to pull active/recent Shopee orders (default: 2 days). |
| `SHOPEE_AUTO_SYNC_SECONDS` | int | `300` | No | Background Shopee sync interval (V2_ORDERS_DELTA Q48). The server syncs on its own every N seconds, as *Sync orders* does, and admins get the update live. `0` turns it off. It skips while a Shopee token error is unresolved (until *Reset sync state* or a token save), and does nothing extra when a sync just ran (cache). Runs in the one backend process (single worker). |
| `SHOPEE_AUTO_SYNC_PAUSE` | `HH:MM-HH:MM` | `21:00-06:00` | No | Daily rest of the background sync, in business time (start included, end excluded, may pass midnight). Empty = no pause. *Sync orders* and operators' syncs still run. An invalid value logs a warning and uses the default. |
| `BUSINESS_UTC_OFFSET` | `±HH:MM` | `+07:00` | No | Fixed offset of the business clock: History days, the sync pause, export times. No daylight saving. An invalid value logs a warning and uses the default. |
| `ORDER_DAY_CUTOFF` | `HH:MM` | `17:00` | No | Business time from which a newly processable order is worked on the next day (T19.3): the console tags such orders *After 17:00*. Read at start-up; an invalid value logs a warning and uses the default. |

---

### 7. Mock, Bypass & Offline Development Settings

| Name | Type | Default | Required | Notes |
| --- | --- | --- | --- | --- |
| `MOCK_ORDER_BYPASS` | bool (int/str) | `0` (false) | No | Set to `1`, `true`, `yes`, or `on` to bypass Shopee OpenAPI synchronization failures and serve local/seeded database orders. Default `0` raises exceptions on sync failure. |
| `STOCK_LOCATION_MODE` | string | `multi` | No | `multi`: an item may have stock in several locations. `single`: at most one location per item. Both are valid in production. See "Stock Location Mode". |
| `STOCK_STRICT` | bool | `0` | No | `1`: a pick larger than the recorded stock is rejected (409). `0`: it succeeds and the rest is logged as `pick_shortfall`. See "Strict stock". |
| `SINGLE_LOCATION_STOCK_BYPASS`, `STOCK_SINGLE_LOCATION_BYPASS` | bool | unset | No | **Deprecated aliases** of `STOCK_LOCATION_MODE` (truthy = `single`). Used only when `STOCK_LOCATION_MODE` is unset; they log a deprecation warning. |

---

## Mock Order Bypass & Offline Development

### Purpose & Behavior
During local development or UI offline testing (e.g. without valid Shopee API partner credentials or sandbox connectivity), fetching live orders from Shopee would fail and return HTTP 500 errors to clients.

The **Mock Order Bypass** allows the server to swallow Shopee API synchronization failures and fall back to serving whatever orders currently exist in the PostgreSQL database (`shopee.orders`), including test orders seeded directly via `temp/seed_mock_order.py`.

- **`MOCK_ORDER_BYPASS=0` (default)**: Strict production behavior. If the Shopee OpenAPI is unreachable or returns an error, the exception is raised immediately to the caller.
- **`MOCK_ORDER_BYPASS=1` (or `true`)**: Development mode. If the Shopee API call fails, the failure is logged as a warning (`shopee.sync.fallback`), `cache_mgr.mark_synced()` is skipped (allowing subsequent requests to retry), and existing database orders are returned and broadcast to connected WebSocket clients.

### Seeding Synthetic Development Data
Use the tracked synthetic seed (no real data; delta A-10). It needs `APP_ENV=development` and refuses to run otherwise:

```bash
cd backend
APP_ENV=development uv run python -m scripts.seed_dev                      # idempotent
APP_ENV=development uv run python -m scripts.seed_dev --reset              # remove, then re-add
APP_ENV=development uv run python -m scripts.seed_dev --stock-mode single  # one bin per item
APP_ENV=development uv run python -m scripts.seed_dev --scenario picking   # scannable orders with picks
```

It creates:

- users `dev_op1` and `dev_op2` (password `dev-password`)
- items `Z90_*`, including nested standard BOMs and marketplace BOMs `9000000xx`
- stock: in multi mode, several bins plus one item with no stock (shortfall case)
- orders `DEV0001`–`DEV0008`: unclaimed, claimed, split into two packages, done, retry-ship,
  past ship-by (late, still listed), cancelled, and one past the 30-day retention

With `--scenario picking`: orders `991231DEVPK01`–`08` (scannable in the v2 app) for `dev_op1`:
unclaimed, partly picked from two bins, picked, over-picked, with a shortfall, with an extra SKU,
cancelled with picks, done with picks.

The old untracked `temp/seed_mock_order.py` is superseded.

### Complete Removal Instructions (Code Cleanup)
If the project no longer requires the mock order bypass mechanism and you wish to permanently remove it at the codebase level (rather than just setting `MOCK_ORDER_BYPASS=0`):

1. **Modify `backend/src/services/shopee_service.py`**:
   - In `sync_shopee_orders()`, remove the `try:` / `except Exception:` block wrapper around the Shopee API fetch tasks. Call the API fetch, detail chunk queries, `queries.sync_shopee_orders_to_db(chunk_results)`, and `cache_mgr.mark_synced()` directly at the top level of the lock block.
   - Remove the `MOCK_ORDER_BYPASS = get_config_bool("MOCK_ORDER_BYPASS", False)` variable and unused `get_config_bool` import if applicable.
2. **Clean `.env.example` and `.env`**:
   - Delete the `MOCK_ORDER_BYPASS` configuration variable and its documentation section.
3. **Purge Seeded Database Mock Orders**:
   - Run the following SQL statements against PostgreSQL:
     ```sql
     DELETE FROM marketplace.recipients WHERE order_sn = '250801MOCK0001';
     DELETE FROM marketplace.packages               WHERE order_sn = '250801MOCK0001';
     DELETE FROM marketplace.order_lines          WHERE order_sn = '250801MOCK0001';
     DELETE FROM marketplace.orders                   WHERE order_sn = '250801MOCK0001';
     ```
4. **Remove the Mock Seed Script**:
   - Remove seeded rows with `python -m scripts.seed_dev --reset` (development only).

---

## Stock Location Mode

### Purpose & Behavior
`STOCK_LOCATION_MODE` selects how inventory locations work. Both modes are supported
business modes, not development bypasses (delta A-8), and the value is not restricted in production.

- **`multi` (default)**: an item may have stock in several bins. Adding or setting stock at
  location `A` does not affect stock at location `B`. Without a location, the item's only bin
  is used if it has exactly one, and the unlocated bin otherwise.
- **`single`**: an item has stock in at most **one** location:
  - **Add or set without a location (`location=None`)**: updates the item's sole existing
    location (or creates unlocated stock if no stock row exists).
  - **Add or set with a location (`location="LOC-X"`)**: first moves all existing stock of
    that item to `LOC-X` (removing the old rows), then applies the `add` or `set` there.
  - **Move / transfer (`move_to="LOC-Y"`)**: moves all stock of the item to `LOC-Y`.

The legacy variables `SINGLE_LOCATION_STOCK_BYPASS` and `STOCK_SINGLE_LOCATION_BYPASS` still
work as deprecated aliases when `STOCK_LOCATION_MODE` is unset. Replace them with
`STOCK_LOCATION_MODE=single`.

### Switching modes
- `single` → `multi`: no data change is needed.
- `multi` → `single`: merge first, in a maintenance window:
  ```bash
  docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.stock_merge_single            # report only
  docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.stock_merge_single --confirm  # apply
  ```
  Each item's stock moves to its first bin in location order (unlocated stock last). Every move
  is logged as `mode_merge`. If the merge is skipped, `single` mode still merges an item on
  its next adjustment.

### Removing empty stock rows (T13.1)
Rows with quantity 0 and no location carry no information; most came with the first import
and show in the apps as "no location". Remove them (any mode, no window needed):
```bash
docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.stock_drop_empty            # report only
docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.stock_drop_empty --confirm  # remove
```
Only rows at exactly 0 with a NULL or blank location go, each logged as `drop_empty`. Negative
rows and rows with a location are kept, and the report counts them. The item itself stays; its
first Count or Receive creates a row again.

## Inventory

### Picks, allocations and restores
- A pick (`POST /v2/orders/{order_sn}/picks`, or a task pick) deducts stock bin by bin, in location order with unlocated
  stock last. For each bin it records an **allocation** (`orders.pick_stock_allocations`).
  The schema has no per-item default bin, so location order is the whole rule.
- If there is not enough stock, the pick still succeeds (HTTP 200). The unmet quantity is
  logged as `pick_shortfall` and is never allocated. `STOCK_STRICT=1` changes this, see below.
- **v2 app:** a pick always goes into an order. Unassigning returns stock at once: the shortfall
  goes first (it was never deducted), then the newest allocation, back to its bin.
- **v1 app:** assigning part of an entry to an order moves the **deducted** quantity first (oldest
  allocation first). Any shortfall stays with the remainder. Assign and unassign never
  change stock.
- A pick for an order (`order_sn`) needs an order claimed by the caller that is not done.
  Otherwise the API returns 404, or 409 for a completed order.

> **Deleting a pick entry returns its stock.** This applies to both unassigned and order-assigned
> entries. A delete means the item was not used. The amount returned is what the pick actually
> deducted. If a pick found less stock than requested, only the stock that existed is returned.
> The stock goes back to the bin it came from; in single-location mode it goes to the item's
> current location. Every return is logged with the user who deleted the entry. Operations had
> not reached this case before this change. If an entry was deleted to correct a shipment that
> actually left the warehouse, adjust stock manually afterwards.

### Strict stock
`STOCK_STRICT=1` (server-wide, v1 and v2; restart to apply) rejects a pick larger than the SKU's
total stock over all bins: 409, nothing changes. Correct the count in Stockkeeping and scan again.
It also rejects correct picks whenever the recorded count is too low, so turn it on only once
counts are trusted: the `pick_shortfall` rows show how often it would have blocked. The v1 app
shows only "Failed to post scan entry." Shortfalls that already exist stay. `GET /meta` reports
it as `features.strict_stock`.

### Stock audit log
`warehouse.stocks_log` rows carry `sku, location, delta, before, after, reason, actor,
ref_type, ref_id`. Rows from before v0.5 have only `message`. Reasons:

| Reason | Written by |
|---|---|
| `adjust_set`, `adjust_add` | `POST /stocks/update` without `move_to`; a task count (`adjust_set`, `ref_type=task`) |
| `transfer_out`, `transfer_in` | `POST /stocks/update` with `move_to` |
| `pick`, `pick_shortfall` | an order pick (`ref_type=pick_entry`; also v1 picks before 2.0.0); a task pick (`ref_type=task`, `ref_id` = the task) |
| `pick_restore` | v2 unassign, worker deletion (before 2.0.0 also v1's `DELETE /pick-items/{id}` and `scripts.release_unassigned_picks`) (actor = the deleting user, admin included); task unassign and cancel with return (`ref_type=task`) |
| `task_cancel_keep` | a task cancelled **keeping** its picked stock deducted: one row per picked SKU, `delta = 0` (`ref_type=task`) |
| `mode_merge` | `single` mode merging bins, or `scripts.stock_merge_single` |
| `cutover_clear` | `scripts.clear_open_pick_entries` (one row; `ref_id` = entries deleted) |
| `migration_merge` | the T4.3 migration folding duplicate `(sku, location)` rows |
| `drop_empty` | `scripts.stock_drop_empty`: a row at 0 with no location removed (`delta = 0`) |

Each `(sku, location)` pair, including an unlocated one, has at most one stock row (unique
index `uq_stocks_sku_location`). A row that reaches 0 is deleted, and a restore recreates it.

### Reconciling stale packages (after the step 16 migration)
A re-arranged Shopee shipment gets a new package number; before T16.3 the old row stayed.
`python -m scripts.reconcile_packages` counts the orders with more than one package row (no
Shopee call); `--confirm` refetches them through the sync's own fetch and upsert, which marks
the stale rows `superseded_at` and refreshes those orders' status and items. Nothing is
deleted, it prints counts only and is safe to repeat. It can run while the server syncs: the
upsert waits for the server's (a PostgreSQL advisory lock), so the two never insert the same
package twice. Exit code 1 means some chunks Shopee did
not answer: run it again. Run it once after deploying the `a8c2e4f6b1d3` migration.

### Asking Shopee about one order (read-only)
`python -m scripts.shopee_order_probe [ORDER_SN ...]` calls `get_order_detail` the way the sync
does and prints Shopee's answer: the error envelope, and for each order only its number and
status (no buyer data). Without an argument it asks for a made-up SN, which shows what Shopee
answers for an unknown or mistyped order (SHOPEE_CLAIM_DELTA CQ8). It stores nothing; an expired
access token is renewed as the server would.

### Order timestamps (read-only, T19.2)
Samples of the times each marketplace gives, for *Our order created* (the time an order became
ready to ship; IMPLEMENTATION_PLAN T19.3). Both print status and times only: raw Unix seconds
and the same on the business clock (`…_at`), never buyer data. Needs no deploy beyond the
release that carries the scripts. From the server's `backend` directory:

```bash
# Shopee: one prepaid and one COD order, ideally both in READY_TO_SHIP
docker compose -f compose.yaml -f compose.prod.yaml exec -T server \
    python -m scripts.shopee_order_probe --times <PREPAID_SN> <COD_SN>
# Tokopedia / TikTok Shop: by order id (18 digits, from Seller Center), or the latest
# orders awaiting shipment
docker compose -f compose.yaml -f compose.prod.yaml exec -T server \
    python -m scripts.tiktok_order_probe <ORDER_ID> ...
docker compose -f compose.yaml -f compose.prod.yaml exec -T server \
    python -m scripts.tiktok_order_probe --awaiting 5
```

Shopee prints `create_time`, `update_time`, `pay_time`, `pickup_done_time`, `ship_by_date`,
`days_to_ship`, `cod` and `payment_method`; TikTok prints `status`, `commerce_platform`,
`is_cod`, `delivery_option_name`, `create_time`, `paid_time`, `update_time`, `rts_time`,
`rts_sla_time`, `collection_time` and `cancel_time`. A field the marketplace leaves out is not
printed. Paste the output into the maintainer thread; it holds no personal data. The TikTok
probe needs the stored authorization (`tiktok_connect --status`) but not `TIKTOK_SYNC`.

### Shopee format report (read-only)
What Shopee ids, tracking numbers and scanned labels look like, and how clean the item and BOM
data is (MARKETPLACE_DELTA Round 6). Prints counts and formats only. The database part runs in a
read-only transaction; the Shopee part never renews the token, so it can't race the server's
renewal. It needs no deploy. With the file copied to the server, from its `backend` directory:

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec -T server \
    python - --days 30 < shopee_format_report.py
```

`--no-api` skips Shopee; `--max-orders` (1000) limits how many orders it asks Shopee for.

### Cutover of legacy pick entries (one time)
Entries created before the allocation table existed cannot be restored correctly. The release
that ships it clears them once, without touching stock (`docs/DEPLOY_RUNBOOK.md` "Step 4", delta D5):
`python -m scripts.clear_open_pick_entries --confirm`.

---

## Importing warehouse data

Items, stock and BOMs come from the shop's Excel master workbook (T11.6). This
replaces the legacy `db_helper.py` (kept in `docs/archive/legacy/` for history). One service,
two doors, same checks, same report, both audited (`warehouse.import.dry_run`,
`warehouse.import`; actor `cli` for the script):

- **Console**, admin or dev account (DQ19): Warehouse → Import. Choose the `.xlsx` (at most 20 MB), the target and
  the mode, then **Upload and check**. That is a dry run: nothing is written. The report shows
  the sheets read, the counts per table, errors (which block) and warnings. **Apply** writes
  that same upload (kept on the server for an hour under `IMPORTS_DIR`, default
  `data/imports`, deleted once applied). A seed outside `APP_ENV=development` asks you to type
  the target's name first.
- **Fields edited in the console** (Labels or Stock → edit item, T22.4): the label fields an
  admin saved there (`desc_label`, item name, UoM, category, qty per pack and per carton, whole
  UoM and count) belong to the console for that item. The import keeps them and lists each value
  it would have changed as the warning `console_owned_kept` (`A01_009 desc_label: kept 'CH41
  tutup', workbook 'CH41+TUTUP'`). To let the workbook win again, hand the field back in the
  edit dialog (or `DELETE /admin/items/{sku}/console-fields/{field}`), then import.
- **Server script**, a dry run unless `--apply`:

  ```bash
  docker compose cp master.xlsx server:/app/data/imports/master.xlsx
  docker compose -f compose.yaml -f compose.prod.yaml exec server \
      python -m scripts.import_warehouse data/imports/master.xlsx items [--seed] [--apply] \
      [--confirm items] [--sheet items=MyItems] [--json]
  ```

  The legacy target names still work (`mp`, `msbarang`, `bh`, …). Exit code 1 when the report
  has errors. Delete the copied file afterwards.

Only one import runs at a time (console or script); a second one gets "Another import is
running". Every run is one transaction, so a failure leaves the database as it was.

**Targets and sheets.** Sheet names are matched without case, spaces, `_` or `-`; a workbook
with a single sheet serves any one-sheet target whatever its name.

| Target | Sheets (any of these names) | Key |
|---|---|---|
| `items` | `MsBarang`, `Items`, `Item`, `Barang` | `IDBrng` |
| `stocks` | `Stocks`, `Stock`, `LocDef` | `IDBrng` (+ `LocDef`) |
| `bom` | `BOM Header` (`bom_headers`, `BomHdr`) and `BOM Detail` (`bom_details`, `BomDtl`); details optional in update mode | `IDParent`; detail `IDParent` + `IDBB` |
| `bom_marketplace` | `Header` (`bhm`, `mph`) and `Detail` (`bdm`, `mpd`), both required | see below |
| `all` | whichever of the above the workbook has | |

Columns use the legacy names (`IDBrng`, `NmBrng`, `HargaJual`, `Stok`, `LocDef`, `QtyStdr`,
`IDBB`, `QtyBBStdr`, `NOTPrimaryChild`, `IDshopee`, `KodeVariasi`, `IDbh`, …) or the database
column names; the full list is the `*_COLUMNS` tables in `backend/src/services/import_service.py`.
Rows marked `Discontinued?` are skipped (items, BOM headers, marketplace headers). Detail rows
keep the order of their `ID` column.

**Marketplace BOM key.** A header row with a `Varian` is keyed by `IDVarian`, one without by
`IDParent` (each falls back to the other). Detail rows may point at a header by either id. Ids are
kept as text (T18.1): **format those columns as text in Excel**, which keeps only 15 digits of a
number and TikTok's ids have 19. An id Excel holds as a number of 16 or more digits, or as text
like `1.72958E+18`, has lost its real digits: the import refuses it and names the row (T18.7).
Shopee's ids (9 to 12 digits) import as numbers as before. A `MsBarangShopee` sheet is ignored
since T18.1.

**Which marketplace a listing belongs to** (T18.7): the `MarketPlace` column on the header (and,
optionally, the detail) sheet. `Shopee` or empty → Shopee; `TikTok`, `TikTok Shop` or
`Tokopedia` → TikTok Shop (one connection sells on both); anything else is an error. A TikTok
listing is keyed by its `sku_id` (the variant) the way a Shopee one is keyed by `IDVarian`. The
same id may exist for both marketplaces: they are two listings. A detail row without its own
`MarketPlace` belongs to the header it points at. Only sets and multiples need a listing BOM: a
single item sold under its own SKU in Seller Center is found by that SKU.

**Modes.**
- `update`: upsert by key. Standard BOM details are replaced for the parents the detail sheet
  names; marketplace details for the headers in the sheet. Other rows stay.
- `seed`: the tables the workbook has sheets for are replaced; the others stay. Items the sheet
  no longer has are deleted, which is refused while stock or a BOM still uses
  them (unless that table is replaced in the same run). Stock the sheet doesn't name is set to
  0 through the stock log.
- Stock goes through the same code as a count in the app: logged (`adjust_set`,
  `ref_type=import`) and following `STOCK_LOCATION_MODE` (`single`: one bin per SKU; repeated
  rows of a SKU are added up). An items import doesn't create stock rows.

**Errors that block** (fix the workbook and upload again): a sheet missing, an SKU that
isn't an item, a detail without its header, negative stock, items still in use (seed). Since
T18.7 also, each listed with its sheet row where it has one:

| Error | Fix |
|---|---|
| `id_stored_as_number` | Format the id column as text and type the id again (copying the cell keeps the lost digits) |
| `unknown_marketplace` | `MarketPlace` must be Shopee, TikTok or Tokopedia, or empty for Shopee |
| `sku_spaces` | Remove the spaces before or after the item's SKU |
| `sku_case_clash` | Two SKUs differ only in upper/lower case (in the sheet, or the sheet against stored items in update mode): keep one spelling |
| `item_without_name` | Give the item a name (`NmBrng`) |
| `bad_quantity` | BOM quantities (`QtyStdr`, `QtyBBStdr`) must be whole numbers above 0; empty in a detail means 1 |
| `item_twice` | A listing names the same item twice: one row with the total quantity |

The legacy `--force` is gone.

## Data Retention

Recipient data is used only for quick order matching by workers. Shopee's Data Protection
Policy allows keeping it for at most **90 days**; this deployment keeps it for **30 days**.

| Variable | Default | Rule |
|---|---|---|
| `RECIPIENT_RETENTION_DAYS` | `30` | Must be 1–90 under production rules (startup refuses otherwise) |
| `RECIPIENT_RETENTION_INTERVAL_SECONDS` | `86400` | How often the purge runs; it also runs once at startup |

The purge task:

- **deletes** `marketplace.recipients` rows and **clears** `marketplace.packages.note`
- covers orders completed (`done_at`) more than N days ago, and orders never completed whose
  `ship_by` is more than N days ago
- **keeps** order numbers, items, status and tracking numbers (outbound matching and history
  still work)
- logs **counts only**, never names, cities or notes

Related rules:

- **Backups:** keep database backups no longer than 90 days, ideally 30, so purged data does
  not live on in old backups. Restoring an old backup brings purged data back; the next purge
  run removes it again.
- **Logs:** recipient data must never be written to logs. Do not add request/response body
  logging for Shopee order endpoints.

## Dormant Hardening Switches

Some hardening rules are already written but commented out, so they can be enabled later
without new design work. Each spot carries a grep-able tag:

```bash
grep -rn "HARDENING(" backend/
```

| Tag | What it enforces | Where |
|---|---|---|
| `HARDENING(password-min-length)` | Minimum 8 characters for passwords set by an admin (create user, reset password). Login and the v1 client's register request are unaffected; existing passwords keep working. | `backend/src/models/api.py` (`AdminUserCreate`, `AdminPasswordReset`), test in `backend/tests/test_admin_users.py` |

To enable a switch:

1. In the code, delete the line directly above the tag comment and uncomment the line below it.
2. Uncomment the tagged test block, then run the test suite.
3. Update `KNOWN_LIMITATIONS.md` (remove or amend the entry) and release as a normal backend update.

## Shopee Token Storage & Initial Seeding

Shopee OpenAPI authentication uses dynamic OAuth access and refresh tokens:

1. **In-Memory Dynamic Storage (Redis)**:
   - Live tokens are stored in Redis under `shopee:access_token` and `shopee:refresh_token`.
   - The backend automatically refreshes the `access_token` using the `refresh_token` when expired.
   - The dev account views and updates tokens live at runtime in the console (Dev → Marketplaces, behind a password unlock; `/admin/shopee-config`) without restarting the service. Admins only see the server IP (Settings).
   - **First tokens, or after the refresh token expired** (T11.4): in Dev → Marketplaces, unlock,
     then "Authorize on Shopee". The shop owner logs in and approves; Shopee comes back to that
     page with a one-time code already filled in (or paste the whole address it sent you to,
     which brings the shop ID with it); press Connect. The tokens themselves are under
     *Tokens by hand* in the same card. From the server shell instead:
     `python -m scripts.shopee_get_token <code> [--shop-id N]` (prints only "saved"; if the sync
     had stopped after a token error, restart the server afterwards or save once from the
     console). This replaces the old `shopee_get_token.py` helper
     (`docs/archive/legacy/`), which printed the tokens.
   - Because tokens are dynamic, they are **omitted** from `.env.example`.

   **When the server IP changes.** Shopee only accepts calls from IPs declared in the Shopee
   Open Platform (App → IP whitelist), and the server has no static IP. When Shopee refuses the
   current IP, every console page shows a warning banner with the IP Shopee named and since
   when; Settings → Shopee shows it too, without the unlock. Add that IP to the whitelist; the
   banner goes away on the next call Shopee accepts (the background sync runs every few
   minutes, or sync from Orders). `GET /admin/shopee-config/ip` gives the same over the API.

2. **Cold Start & Initial Token Seeding**:
   - On a fresh deployment where Redis is empty, the token manager checks for optional configuration fallback values:
     - `SHOPEE_ACCESS_TOKEN` or `ACCESS_TOKEN`
     - `SHOPEE_REFRESH_TOKEN` or `REFRESH_TOKEN`
   - If provided via `.env` / `--env-file` or Docker secrets, these values are automatically seeded into Redis on first access.
   - Subsequent token refreshes and manual updates in the Admin UI will update Redis directly.

| Seed Variable | Fallback Alias | Storage Target | Description |
| --- | --- | --- | --- |
| `SHOPEE_ACCESS_TOKEN` | `ACCESS_TOKEN` | Redis `shopee:access_token` | Optional initial access token seed value for cold startup |
| `SHOPEE_REFRESH_TOKEN` | `REFRESH_TOKEN` | Redis `shopee:refresh_token` | Optional initial refresh token seed value for cold startup |


## TikTok Shop connection (Tokopedia and TikTok Shop)

One TikTok Shop Partner API app reads both Tokopedia and TikTok Shop orders (step 18 of the
plan). Settings, all from the app page in Partner
Center: `TIKTOK_APP_KEY`, `TIKTOK_SERVICE_ID` in `.env`; the app secret in
`.secrets/tiktok_app_secret` (production) or `TIKTOK_APP_SECRET` (development).
`TIKTOK_API_URL` and `TIKTOK_AUTH_URL` stay empty unless TikTok moves its hosts.

**Connecting, or renewing before the authorization ends** (every ~90 days; the server warns
from 14 days before):

In the console (dev account): **Dev → Marketplaces → TikTok Shop / Tokopedia**. Unlock with
your password, press *Authorize on TikTok*, approve in Seller Center. If the app's **Redirect
URL** in Partner Center is the console page (`https://<console host>/dev/marketplaces`; it was
`…/console/dev/marketplaces` before 2.0.0, which redirects there for one release),
TikTok sends you back there with the code filled in (unlock again if the window ended); otherwise
paste the whole address TikTok sent you to. Press Connect. The page shows the shop and the days
left, never a token, and it is audited like the script (`tiktok.connect`). A Development Shop:
paste the address from its console and tick *Development Shop*.

From the server shell instead:

```bash
docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.tiktok_connect
```

1. Open the printed link in a browser signed in to the shop's Seller Center and approve.
2. TikTok sends the browser to the app's redirect address. Copy that whole address from the
   address bar and paste it when the script asks; it isn't shown while you type. The code in
   it works once and only for 30 minutes.
3. The script prints the shop and how many days the authorization lasts. It never prints a
   token. If several shops are authorized, run it again with `--shop-id`.

`--status` shows the stored shop and the days left. A Development Shop (testing) is authorized
from the link its own console generates: run with `--dev-shop`, which skips our link and its
`state` check.

The server refreshes the 7-day access token by itself. A failed refresh is retried every 10
minutes and changes nothing while the current token works; the log shows
`tiktok.token.refresh_failed`. Only the seller authorizing again extends the ~90 days, which is
why the script has to be run again before then. The server may call TikTok for five things only
(tokens, shops, order search, order detail); anything else is refused before it leaves the
server, whatever the app's permissions in Partner Center allow. To cut the connection off
completely, cancel the app's access in Seller Center.

**The order sync.** `TIKTOK_SYNC` in `.env` decides what the server does with the connection,
read at each run (a restart applies a change):

| Value | What happens |
|---|---|
| `off` (default) | Nothing: TikTok isn't called. Orders already stored stay. |
| `shadow` | Every 5 minutes the server reads the orders and logs what it would store (`tiktok.sync.done`: counts per status, marketplace and problem), but stores nothing. Use it to compare with Seller Center before going live. |
| `on` | Orders are stored and change by themselves: they appear for claiming, close when shipped, and the Sync button reads TikTok too. |

`TIKTOK_AUTO_SYNC_SECONDS` (300) sets the interval; the sync rests in `SHOPEE_AUTO_SYNC_PAUSE`
like Shopee's. Unpaid and on-hold orders are left out until they can be shipped. An order the
server can't handle (an unfamiliar status, a bundle, no deadline, a number Shopee already
uses) is never dropped silently: it is logged as `marketplace.order_issue` and kept in
`marketplace.order_issues` until it is understood, and shown above the console's Orders page
(*Orders need attention*, with order lines that match no item, from every marketplace). Devs
also see red warnings there: TikTok not connected, its authorization ending within 14 days, its
sync failing, or no Tokopedia order for 2 whole days while the sync works. Such
an order can't be claimed meanwhile. A failed run is logged as `tiktok.sync.failed` and the
next one starts from the same point, so nothing is missed.

---

## Deployment & Running

### Using Docker Compose

The server image (`backend/Dockerfile`) installs its Python dependencies with uv straight from
`pyproject.toml` and `uv.lock` (`uv sync --locked --no-dev`, into `/opt/venv`); the build fails
if `uv.lock` is out of date, so run `uv lock` after changing `pyproject.toml`. The test image
(`Dockerfile.test`, `compose.test.yaml`) does the same with the dev group.

```bash
cd backend
# 1. Provide non-sensitive configuration in .env or pass --env-file:
cp .env.example .env

# 2. Provide secrets in backend/.secrets/ (postgres_password, app_password)
# 3. Start services with Docker Compose:
docker compose --env-file .env up --build -d

# 4. View container logs (filtered to WARNING+ by default):
docker compose logs -f server
```

The server container applies Alembic migrations on startup before serving the API on `${PORT:-8000}`.
Keys and logs are persisted to host directories via configurable volume binds (`KEYS_VOLUME` and `LOGS_VOLUME`).

### Production Deployment

Production uses the base file plus the production override:

```bash
cd backend
cp .env.production.example .env        # non-sensitive settings only
# create the files listed at the top of compose.prod.yaml in backend/.secrets/ (chmod 600)
docker compose -f compose.yaml -f compose.prod.yaml up -d --build
```

The override:

- sets `APP_ENV=production`, so startup refuses unsafe configuration (see Environment Profiles)
- forces `CORS_ORIGINS` empty
- publishes **no** ports for PostgreSQL or Redis
- starts Redis with `requirepass` taken from `.secrets/redis_password`, with an authenticated healthcheck
- reads `DATABASE_URL`, `ADMIN_PASSWORD`, `PARTNER_KEY` and `REDIS_URL` from `.secrets/` files instead of the environment
- uses `restart: unless-stopped` for every service

It needs Docker Compose v2.24.4 or later.

To reach the database for maintenance, use `docker compose exec db psql -U postgres bakingholic`
instead of publishing the port. For releases, see `docs/RELEASE.md` (checklist); for the maintenance window itself, `docs/DEPLOY_RUNBOOK.md`.
After changing `.secrets/admin_password` for an **existing** admin account, run
`docker compose -f compose.yaml -f compose.prod.yaml exec server python -m scripts.set_admin_password`
(the startup seed only creates a missing admin).

### Running with Docker CLI (Standalone)

When running the container standalone, pass configs via `--env-file` and mount secrets to `/run/secrets/`:

```bash
docker run -d \
  --name order-checker-api \
  -p 8000:8000 \
  --env-file .env \
  -v $(pwd)/data/keys:/app/data/keys \
  -v $(pwd)/logs:/app/logs \
  -v $(pwd)/.secrets/app_password:/run/secrets/app_password:ro \
  -v $(pwd)/.secrets/partner_key:/run/secrets/partner_key:ro \
  order-checker-backend:latest
```

### Using a Separate PostgreSQL Container

To use a PostgreSQL container that is not managed by `compose.yaml`, put it and the backend on
the same **user-defined** Docker network. Docker resolves container names only on user-defined
networks, not on the default `bridge`. If the backend is not on that network, startup fails with
`failed to resolve host '<name>'`. The names `my-postgres` and `my-pg-net` below are placeholders.

```bash
docker network create my-pg-net

docker run -d \
  --name my-postgres \
  --network my-pg-net \
  -e POSTGRES_PASSWORD_FILE=/run/secrets/postgres_password \
  -e POSTGRES_DB=bakingholic \
  -v $(pwd)/.secrets/postgres_password:/run/secrets/postgres_password:ro \
  -v $(pwd)/.secrets/app_password:/run/secrets/app_password:ro \
  -v $(pwd)/init-scripts:/docker-entrypoint-initdb.d:ro \
  -v my-pg-data:/var/lib/postgresql \
  postgres:18.4-alpine
```

On its first start (empty volume) `init-scripts/init.sql` creates the `bh_backend` role with the
`app_password` secret and grants it `CONNECT` and `CREATE` on the database; without the secret
the container stops with an error. It creates no schemas: `alembic upgrade head` (the backend's
start) does. The script never runs again on an existing volume.

Put the container name in the URL host, for example
`postgresql+psycopg://bh_backend:<app_password>@my-postgres:5432/bakingholic`, and attach the
backend to the same network:

```bash
docker run -d \
  --name order-checker-api \
  --network my-pg-net \
  -p 8000:8000 \
  --env-file .env \
  -v $(pwd)/.secrets/database_url:/run/secrets/database_url:ro \
  order-checker-backend:latest
```

With Compose, declare the network as external and list it under the `server` service. Forgetting
the service-level `networks:` entry is the usual cause of the resolve error:

```yaml
services:
  server:
    networks: [default, my-pg-net]

networks:
  my-pg-net:
    external: true
```

If the URL uses one of the rewritten hosts instead (`localhost`, `127.0.0.1`, `db`, `postgres-1`,
`postgres_container`), set `DB_HOST=my-postgres` so that the rewrite in `backend/src/config.py`
points at the container.

---

## Sister services (routers)

Step 24 (`UNIFIED_LOGIN_SPEC.md`, `UNIFIED_LOGIN_DELTA.md`): routers' console logs in through
order-checker with a one-time code, and routers checks such sessions every minute. Routers'
backend calls order-checker's **internal app** with a service key. No order-checker token ever
reaches routers.

### The internal container and the shared network

`oc-internal` (`compose.sister.yaml`) runs the internal app (`src/internal_app.py`, port 8001)
from the server's image: only the redeem and introspect endpoints and `/healthz`, no background
task, no signing keys, no admin password. It is on two networks: this project's default (to
reach PostgreSQL and Redis) and `sister-internal` (shared with routers' backend). It publishes
no port and is not on the tunnel. The main `server` is **not** on `sister-internal`, so routers
reaches nothing else of order-checker. Routers' base URL is `http://oc-internal:8001`.

```bash
# Once per server, before the first deploy with the override (both projects declare it
# external: neither creates nor removes it)
docker network create --internal sister-internal

# Deploy (production, tunnel, sister services)
docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml \
    -f compose.sister.yaml up -d --build
```

- `--internal`: the network has no route out; the containers keep their other networks.
- `ROUTERS_CONSOLE_URL` in `.env` (`https://…` of routers' console) turns on "Open routers" in
  the console; unset, the console doesn't offer it.
- Health: `docker compose ps` shows `oc-internal` healthy (its healthcheck calls `/healthz`).
  Its logs go to stdout only (`docker compose logs oc-internal`).
- Without the override nothing changes: no `oc-internal`, routers' handoff answers 503 and
  routers uses its own login.

### Service keys

A key is `ocs_<id>.<secret>`. Only its hash is stored (`auth.service_keys`), so a lost key can't
be shown again: revoke it and create a new one.

```bash
# Create routers' key (printed once; copy it straight into routers' secret file)
docker compose -f compose.yaml -f compose.prod.yaml exec server \
    python -m scripts.create_service_key --name routers \
    --scope auth.handoff.redeem --scope auth.introspect

# List keys (no secrets): id, name, audience, scopes, created, last used, live/revoked
docker compose -f compose.yaml -f compose.prod.yaml exec server \
    python -m scripts.create_service_key --list

# Revoke one at once
docker compose -f compose.yaml -f compose.prod.yaml exec server \
    python -m scripts.create_service_key --revoke <id>
```

- **Where it goes:** routers' `backend/.secrets/` (its runbook names the file), mode 600. Never in
  an `.env`, a chat or a ticket. The terminal output is the only copy.
- **Audience:** defaults to `ROUTERS_AUDIENCE` (`routers.bakingholic:<APP_ENV>`). A key only
  redeems handoff codes made for its audience.
- **Rotation (manual, UNIFIED_LOGIN_SPEC L5):** create a second key with the same `--name`, put it
  in routers and restart routers, check `--list` shows the new key used, then revoke the old one.
  Both work in between.
- **Audit:** creating and revoking write `service_key.create` / `service_key.revoke` (actor
  `cli`) to the audit log (Dev → Audit).
- **Refusals:** a wrong, revoked or under-scoped key answers 401 `invalid_service_key`. Ten
  failures within a minute from one address lock it out for five minutes (429). With Redis down,
  every service-key request answers 503 and routers uses its own login.

## Domain access (Cloudflare Tunnel)

Checked **2026-12-06**. Live since stage 2 (2026-12-06): both scanners use the domain, with the LAN as
fallback. The design and its decisions are in
[archive/V2_SERVER_ADDRESS.md](archive/V2_SERVER_ADDRESS.md) (option C, V2_DELTA D4, Q6a–Q6e).

### How it is set up

| Path | Address | Protected by |
|---|---|---|
| Device API | `https://api.<domain>` → `http://server:8000` | Cloudflare Access, **Service Auth** policy with the service token `order-checker-devices` (non-expiring) |
| Admin | `https://ops.<domain>` → `http://admin-web:80` | Cloudflare Access, e-mail one-time PIN for the allow-listed addresses, 24 h session |
| LAN (v1, fallback) | `http://192.168.1.50:8000` (admin `:3000`) | the warehouse network; `192.168.1.50` is outside the DHCP range |

- **Device profile** (both scanners): primary `https://api.<domain>`, fallback
  `http://192.168.1.50:8000`, plus the service token. How the app switches: SYSTEM_REFERENCE
  §12.4. v1 can't send the token, so it stays on the LAN until it retires.
- **The tunnel** is remotely managed: its routes are set in the Cloudflare dashboard (Zero Trust
  → Networks → Tunnels → `order-checker` → Public hostnames, also called *Published application
  routes*). No host port is published for it; it only connects out.
- **Deploy** with the tunnel override on top of production:

  ```bash
  docker compose -f compose.yaml -f compose.prod.yaml -f compose.tunnel.yaml up -d
  ```

- **Files** in `backend/.secrets/` (never committed):
  - `cloudflared_token`: the tunnel token, one line. The `cloudflared` image runs as UID 65532
    and Compose mounts file secrets with their host owner and mode, so:
    `sudo chown 65532:65532 .secrets/cloudflared_token && sudo chmod 400 .secrets/cloudflared_token`.
  - `device_access_client_secret`: the service token's Client Secret, mounted into the server
    and pushed to devices in their profile (SYSTEM_REFERENCE §10A "Device config"). Same owner
    and mode as the other server secrets. Its Client ID is `DEVICE_ACCESS_CLIENT_ID` in `.env`.
    Never put the secret in `.env`.
- **Client IPs:** the override pins a `tunnel` network (`TUNNEL_SUBNET`, default
  `10.254.254.0/29`) with a fixed address for each member (`server` `.2`, `admin-web` `.3`,
  `cloudflared` `.6`, `TUNNEL_*_IP`), puts `cloudflared` on it alone and sets the server's `FORWARDED_ALLOW_IPS` to that address. Uvicorn then
  takes the visitor's IP from Cloudflare's `X-Forwarded-For`, and the request log, login and
  device records show it. Trust only that address, never the subnet or `*`: LAN requests to the
  published ports can arrive from a Docker gateway address. Requests through `admin-web`
  (nginx) log nginx's address. Change the four variables together, only if the subnet clashes
  with a host network (`ip route`). Moving a member's address needs `docker compose ... down`
  first: a running container may still hold it.
- **Cloudflare limits:**
  - ~100 s to the first response byte, else **524**. The only long call is a requested Shopee
    sync (`GET /orders?refresh=true`, 4–5 s on average when measured); watch
    `duration_ms` in the request log.
  - WebSocket idle timeout ~100 s. Uvicorn pings every 20 s, and the app reconnects without a
    limit after an edge restart.

### Checks

```bash
curl -i https://api.<domain>/meta                                          # 403 from Access
curl -i https://api.<domain>/meta \
  -H "CF-Access-Client-Id: <id>" -H "CF-Access-Client-Secret: <secret>"   # 200, JSON
```

`https://ops.<domain>` in a private window asks for the e-mail PIN first. On a scanner, the
**LAN** chip in the top bar means it is on the fallback.

### Rollback and outages

- **Tunnel or internet down:** nothing to do. The scanners move to the LAN address on their
  own (chip **LAN**) and back once the domain answers again.
- **Back to LAN only:** stop `cloudflared` (or deploy without `compose.tunnel.yaml`), and push
  a LAN-only profile in the console (Devices → *Device settings…*) if it should stay that way.
  No relogin: tokens don't depend on the address.

### Service token rotation

The token is in every device's profile, so rotate after a lost device or a suspected leak:

1. Zero Trust → Access → Service credentials → create a second service token and add it to the
   *Devices* policy (keep the old one in it for now).
2. Put the new Client ID in `.env` and the new secret in `.secrets/device_access_client_secret`,
   then restart the server. The device config version changes, so each device fetches the new
   profile and applies it once the new token reaches the server.
3. When every device in the console shows the new config, remove the old token from the policy
   and delete it.

**Lost device:** revoke it in the console (Devices), then rotate the token. A QR carrying the
token is shown on screen only: never print or keep it.

Optional, as a second layer: a Cloudflare rate-limiting rule on `api.<domain>/auth/*`.

### Setting it up again (new server or new zone)

1. The domain is an active Cloudflare zone; open **Zero Trust** (the free plan is enough).
2. **Access first**, so neither hostname is ever public:
   - Settings → Authentication → Login methods → add **One-time PIN**.
   - Access → Applications → Self-hosted *Order Checker admin*: `ops.<domain>`, all paths, 24 h
     session; policy *Admins*: **Allow**, Include **Emails**.
   - Access → Service credentials → service token `order-checker-devices`, **Non-expiring**
     (otherwise the longest offered, plus an expiry alert). The secret is shown once.
   - Access → Applications → Self-hosted *Order Checker device API*: `api.<domain>`, all paths;
     policy *Devices*: **Service Auth** (not *Allow*, which redirects to a login page), Include
     **Service Token**.
3. Networks → Tunnels → create a *Cloudflared* tunnel `order-checker`; put its token in
   `.secrets/cloudflared_token`. Don't install a connector on the host: the container is it.
4. Add the two public hostnames (table above), deploy with the override, and wait for
   **Healthy** in the dashboard.
5. Fill `DEVICE_ACCESS_CLIENT_ID` and `.secrets/device_access_client_secret`, restart, run the
   checks, then set the profile of a spare device first (Wi-Fi off: pick, outbound scan, stock
   change, live updates; Wi-Fi on with the uplink unplugged: the **LAN** chip), then the
   others.

## Console Web Hosting & Deployment

The admin web image (`frontend/admin`: `Dockerfile` and `nginx.conf.template`) serves the Vue
console (`frontend/admin-web`) at `/` with nginx on Alpine, and proxies the API to the backend
on the same origin. (Until 2.0.0 it also served the Flutter admin at `/` and the console at
`/console/`; T21.2.)

The image has no runtime configuration file. Its environment:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `WEB_PORT` | `80` (container) / `3000` (host, compose) | nginx listening port. |
| `BACKEND_HOST`, `BACKEND_PORT` | `server`, `8000` | Where nginx proxies the API and `/ws`. Looked up again at request time (10 s cache), so a recreated `server` is found without restarting the console's container (since the image after v2.1.0). |
| `NGINX_ENTRYPOINT_LOCAL_RESOLVERS` | `1` | Set in the image: the official nginx entrypoint reads the container's DNS server from `/etc/resolv.conf` into `NGINX_LOCAL_RESOLVERS` for the template's `resolver`. Leave it set. |

nginx proxies only the root paths the console calls (`/auth`, `/admin`, `/outbound`, `/items`,
`/shopee`, `/meta`, `/v2`, `/ws`; IMPLEMENTATION_PLAN P-299). A console page path must never start
with one of them (`backend/tests/test_nginx_proxy.py`).

### Deploying the console with Docker Compose

```bash
cd backend
docker compose --env-file .env up -d --build admin-web
```

By default, the console is on `http://localhost:${WEB_PORT:-3000}`. The Dockerfile builds it in
a Node stage from the named build context `admin-web`, which `compose.yaml` passes as
`additional_contexts` (Docker Compose 2.17 or newer).

### Vue console at `/`

nginx serves `/assets/*` (content-hashed by Vite) as `immutable` for a year, and every other
path with `no-cache` (falling back to `index.html`), so a redeploy shows up on the next page load
without a hard reload.

**The old address `/console/...`** (2.0.0, for one release; P-300): `/console` and
`/console/<page>?<query>` answer 301 to `/<page>?<query>`, so bookmarks and a marketplace's
registered Redirect URL keep working. `/flutter_service_worker.js` answers a service worker that
unregisters itself and reloads its tabs, in case the Flutter admin left one in a browser. Both
go in a later release.

### Rebuilding the console after a code change

The console is compiled **inside the image**. A running container never picks up new code by
itself, so every console change needs a new image. In production:

```bash
cd backend
docker compose -f compose.yaml -f compose.prod.yaml build admin-web    # add --no-cache to rule out stale layers
docker compose -f compose.yaml -f compose.prod.yaml up -d admin-web    # recreates the container from the new image
docker compose -f compose.yaml -f compose.prod.yaml images admin-web   # the image's CREATED time must be just now
```

`up -d` without `--build` (or a prior `build`) reuses the existing image, which is the usual
reason a redeploy still shows the old console.

### Standalone Docker Deployment

```bash
cd frontend/admin
docker build --build-context admin-web=../admin-web -t order-checker-admin-web .

docker run -d \
  --name admin-web \
  -p 3000:80 \
  --add-host=host.docker.internal:host-gateway \
  -e BACKEND_HOST=host.docker.internal \
  order-checker-admin-web
```

For standalone Docker, `BACKEND_HOST` must resolve inside the web container. The example maps the Docker host to `host.docker.internal`; alternatively, place both containers on the same Docker network and use the backend service name.

---

## Warehouse layout

The Finder tray's map and the readable location labels (*Area Lift Lt. 2 · 2G*) come from two
files the server reads from `WAREHOUSE_VOLUME` (default `./data/warehouse`, mounted read-only at
`/app/data/warehouse`; T13.6). Their source is `tools/warehouse-layout/` (its README says how
to edit and regenerate them).

1. Copy both files, and the printable A4 map (`denah-gudang-a4.pdf`, for the Labels page), into
   the volume on the host:
   ```bash
   cp tools/warehouse-layout/{warehouse-layout.json,cluster-locations.json,denah-gudang-a4.pdf} <deploy>/data/warehouse/
   ```
2. Nothing to restart: the server notices changed files on the next request. Check with
   `GET /v2/layout` (any login): 200 with an `ETag`. A 503 `layout_invalid` means a rule is
   broken; the log line `warehouse layout refused:` names each problem, and nothing is served
   until it is fixed. 404 `layout_missing`: a file is not there.
3. The map shows in the app and in the console's Stock & finder only with
   `WAREHOUSE_MAP=true` (restart to change it). Labels show without it.

Trial events (`POST /v2/events`) are INFO log lines whose message starts with `client_event`,
followed by one JSON object (`name`, `user`, `sid`, `props`); nothing is stored in the
database. The console log level defaults to WARNING, so read them from the file log
(`LOG_DIR`, `backend.log`; the dev account's console Logs page shows it too):
```bash
docker compose -f compose.yaml -f compose.prod.yaml exec server grep client_event logs/backend.log
```

## Label printers

Item, carton and location labels (IMPLEMENTATION_PLAN step 22, LABEL_PRINTING_DELTA) print as
ZPL on two USB Zebra ZD230s through **CUPS on the server's host**; the backend container sends
jobs with `lp` (Debian's `cups-client` in the image). No CUPS runs in the container. The A4
warehouse map prints as a PDF on the Epson L120 through the same CUPS (LABEL_PRINTING_DELTA D36);
labels never go to it.

### `LABEL_PRINT` (documented mode switch)

| Value | What happens |
|---|---|
| `off` (default) | Preview and PDF / ZPL download only; *Print* answers 409 `printing_off`. |
| `dry_run` | Each job is written to `LABEL_DRY_RUN_DIR` (default `data/labels` inside the container) instead of a printer. For testing without paper. |
| `cups` | ZPL goes to the stock's raw queue, the map to `epson`, on `LABEL_CUPS_SERVER` (default `host.docker.internal:631`, the host as Compose's `extra_hosts` names it). CUPS answers the job id. |

Code: `services/label_print.py` (its docstring is the in-code block). An unknown value counts as
`off` and logs `labels.print.mode_invalid`. Restart the server to change it. To remove the
feature's printing entirely, set `off`; nothing else depends on it.

Every job logs one `labels.print` line (actor, label type, layout, stock, queue, SKUs or
locations, label count, job id); a refused job logs `labels.print.failed`. Nothing is stored in
the database.

### Setting up the host (once)

Fedora, as in LABEL_PRINTING_FINDINGS §3 (`cups cups-filters` installed, `cupsd` running). The
queue names are fixed in `backend/src/domain/labels/stocks.json`: `labels_small` (item roll, ribbon:
thermal transfer) and `labels_big` (100 x 150 mm, direct thermal).

1. Plug in both printers and find their device URIs. The two are the same model, so the URI must
   carry the **serial number**, or the queues can swap after a replug or reboot:
   ```bash
   sudo lpinfo -v | grep -i zebra
   # usb://Zebra%20Technologies/ZTC%20ZD230-203dpi%20ZPL?serial=D4J2xxxxxxxx
   ```
   Tell them apart by unplugging one, or by the serial on the printer's back label.
2. Create the two **raw** queues (raw is deprecated upstream but works on CUPS 2.x, LP10):
   ```bash
   sudo lpadmin -p labels_small -E -v 'usb://…?serial=<small printer>' -m raw -o printer-is-shared=true
   sudo lpadmin -p labels_big   -E -v 'usb://…?serial=<big printer>'   -m raw -o printer-is-shared=true
   ```
   "Shared" is needed because the container counts as a remote client, and so the LAN's
   computers can print to them too.
   Then the Epson, a **driver** queue named `epson` (skip it if the proof of concept's queue is
   still there: `lpstat -p epson`):
   ```bash
   sudo dnf install gutenprint-cups
   sudo lpinfo -v | grep -i epson          # usb://EPSON/L120%20Series?serial=…
   sudo lpinfo -m | grep -i 'l120'         # the driver: the line with escp2-l120
   sudo lpadmin -p epson -E -v '<the usb:// URI>' -m '<the driver name>' \
     -o PageSize=A4 -o printer-is-shared=true
   ```
3. **The printers stay shared on the LAN** (the maintainer, 2026-12-21: other devices print to
   them, as in the proof of concept's shared `zebra` and `epson` queues). Let the host, its
   containers and the LAN reach them; nothing from outside. In `/etc/cups/cupsd.conf`:
   ```
   Port 631
   ServerAlias host.docker.internal
   <Location /printers/labels_small>
     Order deny,allow
     Deny from all
     Allow from 127.0.0.1
     Allow from @LOCAL
     Allow from 172.16.0.0/12
   </Location>
   <Location /printers/labels_big>
     Order deny,allow
     Deny from all
     Allow from 127.0.0.1
     Allow from @LOCAL
     Allow from 172.16.0.0/12
   </Location>
   <Location /printers/epson>
     Order deny,allow
     Deny from all
     Allow from 127.0.0.1
     Allow from @LOCAL
     Allow from 172.16.0.0/12
   </Location>
   ```
   `@LOCAL` is every subnet of the server's own network interfaces (the LAN).
   `172.16.0.0/12` covers Docker's default networks; check the server's with
   `docker network inspect backend_default --format '{{(index .IPAM.Config 0).Subnet}}'`.
   `ServerAlias` lets CUPS accept the name the container uses. Then `sudo systemctl restart cups`.
   Anyone on the LAN can send raw ZPL to the two queues; that is accepted.
4. firewalld: containers reach the host through the `docker` zone; nothing to open for them.
   For the LAN, open IPP (and mDNS, so the queues are found) in the LAN's zone, as the proof of
   concept did (LABEL_PRINTING_FINDINGS §3):
   ```bash
   sudo firewall-cmd --permanent --add-service=ipp --add-service=mdns
   sudo firewall-cmd --reload
   ```
5. Per printer, once per roll: load the ribbon on the small one, calibrate the gap sensor and
   print a test line:
   ```bash
   printf '~JC' | lp -d labels_small -o raw
   printf '^XA^FO40,40^A0N,40,40^FDlabels_small^FS^XZ' | lp -d labels_small -o raw
   printf '~JC' | lp -d labels_big -o raw
   printf '^XA^FO40,40^A0N,60,60^FDlabels_big^FS^XZ' | lp -d labels_big -o raw
   ```
   Each test line must come out of the printer the queue is named after. The jobs set the media
   type themselves (`^MTT` small, `^MTD` big).
   The Epson: `lp -d epson -o media=A4 -o print-scaling=none data/warehouse/denah-gudang-a4.pdf`
   prints both map pages, nothing cut off at the edges.
6. From the container: `docker compose -f compose.yaml -f compose.prod.yaml exec server lpstat -h
   host.docker.internal:631 -p` lists the three queues as idle. Then set `LABEL_PRINT=cups` and
   restart the server.

If CUPS ever drops raw queues, ZPL can go to the printer device directly (LP10); that needs a
code change.

## Enrolling a device

A new scanner or phone joins with a one-time code from the console (T8.3; needs
`DEVICE_ENROLL_ADDRESS`, Configuration above):

1. Console: *Devices* → *Enroll a device*. It shows a QR and the code in large type.
2. On the device: install the app, open the hidden settings (hold the version label 5 s, PIN),
   section *Daftar dengan QR*. A **scanner** reads the QR into the field (the wedge types it and
   Enter). A **phone** taps the camera button in the field and points it at the QR: only the
   console's QR is taken (`oc-enroll:1:…`), anything else keeps the camera open with *Ini bukan
   kode pendaftaran* (T23.5). Typing the code works on both.
3. The device is enrolled and approved; a worker logs in as usual.

A phone scans with its camera once its scan input is *Camera*: set it in the console's device
settings, or on the phone in the hidden settings, *Scanner* → *Input: Kamera* (step 23, P-324).
The camera needs app 3.2.0 or later.

## Publishing a client release

The v2 operator app updates itself from the backend (V2_DELTA Q5, IMPLEMENTATION_PLAN T6.5).
APKs and `latest.json` live in `RELEASES_VOLUME` (default `./data/releases`, mounted read-only
at `/app/data/releases`; the app reads `CLIENT_RELEASES_DIR=data/releases/client`).

1. Build and sign the release APK (`frontend/client-android`, RELEASE.md "Operator app
   releases"), then check it: `apksigner verify --print-certs app-release.apk`.
2. Dry run on the host, from `backend/`:

   ```bash
   uv run python -m scripts.publish_client_release app-release.apk \
     --version-code 3 --version-name 2.0.2 --dir data/releases/client
   ```

3. Repeat with `--confirm`. The APK is copied to `orderchecker-<versionCode>.apk`, verified
   by SHA-256, and `latest.json` is replaced atomically **last**. No restart needed: the
   backend re-reads the file when it changes.

Rules: the versionCode must be higher than the published one (a rollback is a new, higher
versionCode built from older code). `--min-supported N` forces every older app to update: its
gated `/v2` calls answer 426 and `/v2/ws` closes with 4426. Omitted, the previous minimum is
kept. Old APK files stay; delete them by hand once no device runs them.

Endpoints (ungated, no user login): `GET /v2/client/latest`, `GET /v2/client/apk/{versionCode}`.

### Closing public update access (T8.2)

Approved devices collect an **update token** at their next login or login-screen poll (app with
T8.2 or newer). The console's Devices page shows "Update token: yes / no" per device.

1. Wait until **every device in use** shows "Update token: yes". A device that says "no" is
   still `pending` (approve it) or runs an app older than T8.2 (let it update first).
2. Set `CLIENT_UPDATES_REQUIRE_DEVICE_TOKEN=true` in the backend `.env` and restart the backend.
3. Check: Settings → "Check for updates" on one device still answers.

Rollback: set it back to `false` (or remove it) and restart. A device that lost its token (app
data cleared) asks for a new one at its next login; a reinstalled app is a new device and must
be approved first. Never close access in the same release window as another app rollout.

---

## Backups & Persistence

Back up all three durable assets together:

1. PostgreSQL data (`db-data`) for relational business state.
2. Redis data (`redis-data`) for live Shopee credentials.
3. Key storage directory (`KEYS_VOLUME`, default `./data/keys`) for active JWT signing and verification keys.
4. Client releases (`RELEASES_VOLUME`, default `./data/releases`): can be republished from the
   signed APKs, but keep `latest.json` so `min_supported_version_code` survives.

Test restoration regularly. Restoring the database without key files forces all users to log in again. Restoring without Redis requires re-entering Shopee tokens via the Admin UI or seed variables.

---

## Troubleshooting

| Symptom | Check |
| --- | --- |
| API fails before Uvicorn | `docker compose logs server`; validate database URL and Alembic status |
| WebSocket cannot connect | Redis health, `/auth/ws-token`, `WS_TICKET_TTL_SECONDS` expiry, WS/WSS URL |
| Tokens suddenly invalid | Persistent `KEYS_VOLUME` (`data/keys`), clock synchronization, JWKS reachability |
| Shopee sync repeats/fails | Partner/shop credentials, admin token screen, cache reset endpoint, upstream request IDs |
| Browser CORS rejection | Exact scheme/host/port in `CORS_ORIGINS` |
| Detailed logs missing in stdout | Stdout defaults to `WARNING`. Detailed `DEBUG` logs are recorded in `logs/backend.log` or set `LOG_LEVEL_CONSOLE=DEBUG` |
| `PermissionError: ... '/app/logs/backend.log'` at startup | The container runs as `appuser` (UID 10001) and writes to the bind-mounted `LOGS_VOLUME` (`./logs`). If that host folder didn't exist, rootful Docker created it owned by `root`, mode 755. Fix: `sudo chown 10001:10001 backend/logs`, or for a throwaway run set `LOG_TO_FILE=false`. Create the folder before the first `up` on a new host. |
