# Web viewer image (D113): the production build of web/ (React Three Fiber replay viewer + the recorded demo
# episodes in web/public/data), served as static files by nginx. No backend: the viewer only reads files.
#
#   docker build -f docker/viewer.Dockerfile -t wildfire-viewer .
#   docker run --rm -p 8080:8080 wildfire-viewer                 # then open http://localhost:8080
#
# Stage "build" runs the same `npm ci` + `npm run build` as CI (tsc --noEmit, then vite build). Stage "runtime" is
# nginx's unprivileged image (runs as uid 101, listens on 8080), with only the built files.

FROM node:22-bookworm-slim AS build
WORKDIR /web
# Lock files first: `npm ci` (the slow layer) is reused until they change.
COPY web/package.json web/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime
COPY docker/viewer-nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
