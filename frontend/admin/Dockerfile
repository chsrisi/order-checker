# syntax=docker/dockerfile:1

# The admin web image: the Vue console (frontend/admin-web) at the root, behind nginx, which also
# proxies the API (IMPLEMENTATION_PLAN T21.2; the Flutter admin it used to serve at / is gone).

# Stage 1: build the console. Its source comes from the named build context "admin-web" (compose:
# additional_contexts; plain docker: --build-context admin-web=../admin-web). The API types are
# committed, so the backend is not needed here.
FROM node:24-alpine AS console
WORKDIR /console
COPY --from=admin-web package.json package-lock.json ./
RUN npm ci
COPY --from=admin-web . .
RUN npm run build

# Stage 2: serve with nginx
FROM nginx:alpine AS runner

RUN rm -rf /usr/share/nginx/html/*
COPY --from=console /console/dist /usr/share/nginx/html

# Processed by the official image's envsubst step at start
COPY nginx.conf.template /etc/nginx/templates/default.conf.template

# Default web hosting port and proxy destinations. NGINX_ENTRYPOINT_LOCAL_RESOLVERS makes the
# entrypoint set NGINX_LOCAL_RESOLVERS from /etc/resolv.conf for the template's resolver, so
# nginx finds `server` again after it is recreated.
ENV WEB_PORT=80 \
    BACKEND_HOST=server \
    BACKEND_PORT=8000 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1

EXPOSE 80

# nosemgrep: dockerfile.security.missing-user.missing-user -- TODO(ci-hardening): nginx master runs as root to bind port 80, workers drop to the nginx user; an unprivileged image is a separate change (TODO.md backlog)
CMD ["nginx", "-g", "daemon off;"]
