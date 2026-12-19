# Order Checker

Internal order-fulfillment and warehouse tooling for Bakingholic. The repository
contains a FastAPI backend, the Kotlin operator app for the Android scanners and the Vue admin
console. (The v1 Flutter apps were removed in backend 2.0.0.)

## What it does

- Imports active Shopee orders and resolves marketplace items through recursive BOMs.
- Supports order claiming, pick lists, outbound label scanning, and batch closing.
- Tracks stock by SKU and location, including adjustments and transfers.
- Pushes orders, scans, picks, users, and stock changes over WebSockets.
- Uses RS256 access/refresh tokens, rotating signing keys, PostgreSQL, and Redis.

## Repository

```text
backend/          FastAPI API, SQLAlchemy models, Alembic migrations, Docker stack
frontend/client-android/  Kotlin + Compose operator app v2 (Android 11+), contract v2, OTA updates
frontend/admin/   the admin web image: nginx serving the console and proxying the API
frontend/admin-web/  Vue admin console, served at / by that image
docs/             Architecture, API, operations, testing, and review guides
```

## Quick start

Requirements: Docker with Compose; Node 24 for the console; JDK 17+ and the Android SDK for the
operator app.

1. Create `backend/.secrets/postgres_password` and
   `backend/.secrets/app_password`. Use the app password in `DATABASE_URL`.
2. Configure the backend using `.env` (or `--env-file`):

   ```bash
   cd backend
   cp .env.example .env
   # Edit .env with your environment settings
   ```

   For sensitive credentials (passwords, keys), Docker Secrets and secret files in `backend/.secrets/` are used.

   Keep `APP_ENV=development` (set in `.env.example`) for local work. If `APP_ENV` is unset,
   **production rules** apply, and startup refuses default passwords, `CORS_ORIGINS=*`,
   unauthenticated Redis and similar settings. Production uses
   `docker compose -f compose.yaml -f compose.prod.yaml`; see `docs/OPERATIONS.md`.

3. Start the stack:

   ```bash
   cd backend
   docker compose up --build -d
   ```


   The API runs at `http://localhost:8000`; interactive OpenAPI docs are at
   `http://localhost:8000/docs` (development only, or with `EXPOSE_API_DOCS=1`). Alembic
   migrations run on container startup.

4. The console is at `http://localhost:${WEB_PORT:-3000}` (the `admin-web` service). For
   development with hot reload:

   ```bash
   cd frontend/admin-web && npm ci && npm run dev      # http://localhost:5173, API proxied to :8000
   ```

Shopee credentials are entered in the console (Dev → Marketplaces). Generated backend key files
are ignored by Git; keep `backend/.secrets/` private as well.

## Development checks

```bash
docker compose -f backend/compose.yaml config --quiet
cd backend && docker compose -f compose.yaml -f compose.test.yaml run --build --rm tests
cd backend && uv run python -m pytest
cd frontend/client-android && ./gradlew lint testDebugUnitTest assembleDebug
cd frontend/admin-web && npm ci && npm run check:api && npm run typecheck && npm test && npm run build
```

Start with the [documentation index](docs/PROJECT.md), or jump to the
[system reference](docs/SYSTEM_REFERENCE.md), [architecture](docs/ARCHITECTURE.md),
[API](docs/API.md), [operations](docs/OPERATIONS.md) and [testing](docs/TESTING.md).
Past reviews and decision logs (including the v2 specs, closed 2026-12-05) are in
[docs/archive](docs/archive/README.md). What is still open: [TODO.md](TODO.md).
