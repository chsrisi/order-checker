# Order Checker

Internal order-fulfillment and warehouse tooling for Bakingholic. The repository
contains a FastAPI backend, the Kotlin operator app for the Android scanners, the Vue admin
console, and the v1 Flutter apps that retire with v3.

## What it does

- Imports active Shopee orders and resolves marketplace items through recursive BOMs.
- Supports order claiming, pick lists, outbound label scanning, and batch closing.
- Tracks stock by SKU and location, including adjustments and transfers.
- Pushes orders, scans, picks, users, and stock changes over WebSockets.
- Uses RS256 access/refresh tokens, rotating signing keys, PostgreSQL, and Redis.

## Repository

```text
backend/          FastAPI API, SQLAlchemy models, Alembic migrations, Docker stack
frontend/client/  Flutter operator app v1 (Android only), contract v1, frozen; retires with v3
frontend/client-android/  Kotlin + Compose operator app v2 (Android 11+), contract v2, OTA updates
frontend/admin/   Flutter administration app (web, served by nginx); retires with v1
frontend/admin-web/  Vue admin console, served at /console/ by the same nginx (the main admin)
docs/             Architecture, API, operations, testing, and review guides
```

## Quick start

Requirements: Docker with Compose, Flutter 3.x/Dart 3.9+ for the UIs.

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

4. Add this untracked `.env` to each Flutter app:

   ```dotenv
   BASE_URL=http://localhost:8000
   WS_URL=ws://localhost:8000
   ```

5. Run either UI:

   ```bash
   cd frontend/admin && flutter pub get && flutter run -d chrome      # admin (web)
   cd frontend/client && flutter pub get && flutter run                # operator, on an Android device or emulator
   ```

Shopee access and refresh tokens can be entered from the admin app's protected
configuration screen. Flutter `.env` files and generated backend key files are
ignored by Git; keep `backend/.secrets/` private as well.

## Development checks

```bash
docker compose -f backend/compose.yaml config --quiet
cd backend && docker compose -f compose.yaml -f compose.test.yaml run --build --rm tests
cd backend && uv run python -m pytest
cd frontend/client && flutter analyze && flutter test
cd frontend/admin && flutter analyze && flutter test
cd frontend/client-android && ./gradlew lint testDebugUnitTest assembleDebug
cd frontend/admin-web && npm ci && npm run check:api && npm run typecheck && npm test && npm run build
```

Start with the [documentation index](docs/PROJECT.md), or jump to the
[system reference](docs/SYSTEM_REFERENCE.md), [architecture](docs/ARCHITECTURE.md),
[API](docs/API.md), [operations](docs/OPERATIONS.md) and [testing](docs/TESTING.md).
Past reviews and decision logs (including the v2 specs, closed 2026-12-05) are in
[docs/archive](docs/archive/README.md). What is still open: [TODO.md](TODO.md).
