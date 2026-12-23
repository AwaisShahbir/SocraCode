# Builds the website and serves it with Caddy, which also takes care of HTTPS.
FROM node:24-slim AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ENV VITE_API_BASE_URL=/api VITE_MONACO_PATH=/monaco/vs
RUN npm run build && mkdir -p dist/monaco && cp -r node_modules/monaco-editor/min/vs dist/monaco/vs && node compress.mjs dist

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /web/dist /srv
