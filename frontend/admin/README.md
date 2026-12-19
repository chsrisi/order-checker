# Admin web image

The image that serves the Vue console (`frontend/admin-web`) at `/` and proxies the API to the
backend (`nginx.conf.template`). Built by `backend/compose.yaml` (service `admin-web`) with the
console's source as the named build context `admin-web`:

```bash
docker build --build-context admin-web=../admin-web -t order-checker-admin-web .
```

The Flutter admin app that used to live here was retired in backend 2.0.0
(IMPLEMENTATION_PLAN T21.2). Hosting, caching and the `/console/` redirects: `docs/OPERATIONS.md`
"Vue console".
