# Project website image (D113): the Express server of site/ (JSON API + the built React page) with the viewer copy
# at /simulator/ (D97). Same build as `npm run build` in site/ (typecheck, vite build, viewer build + word check,
# server compile); the Cloudflare Worker deployment (deploy-site.yml) is unchanged and independent of this image.
#
#   docker build -f docker/site.Dockerfile -t wildfire-site .
#   docker run --rm -p 8080:8080 wildfire-site                   # then open http://localhost:8080
#
# The build context is the repo root because the site build also builds ../web and ../fleet-ui (LOOKOUT demo, D253).

FROM node:26-bookworm-slim AS build
WORKDIR /repo
# Lock files first for both packages: the `npm ci` layers are reused until they change.
COPY web/package.json web/package-lock.json web/
COPY fleet-ui/package.json fleet-ui/package-lock.json fleet-ui/
COPY site/package.json site/package-lock.json site/
RUN --mount=type=cache,target=/root/.npm \
    npm ci --prefix web --no-audit --no-fund && npm ci --prefix fleet-ui --no-audit --no-fund && npm ci --prefix site --no-audit --no-fund
COPY web/ web/
COPY fleet-ui/ fleet-ui/
COPY site/ site/
RUN npm run build --prefix site

FROM node:26-bookworm-slim AS runtime
ENV NODE_ENV=production \
    PORT=8080
WORKDIR /app
# Production dependencies only (express + react); the compiled server and page come from the build stage.
COPY site/package.json site/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --omit=dev --no-audit --no-fund
COPY --from=build /repo/site/build ./build
# uid 1000 = the image's "node" user, written as a number so Kubernetes can check runAsNonRoot.
USER 1000
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD node -e "fetch('http://127.0.0.1:'+process.env.PORT+'/api/health').then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"
CMD ["node", "build/server/index.js"]
