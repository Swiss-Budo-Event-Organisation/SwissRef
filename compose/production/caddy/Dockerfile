# Caddy serving the built frontend. Published as swissref-frontend.
# Build context: ./frontend. The Caddyfile isn't part of the image:
# docker-compose.production.yml mounts the Caddyfile next to this file.
# Same major Node version as CI.
FROM node:26-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Empty: the API is on the same domain, so requests go to /api/...
# docker-compose.production.yml sets it to https://API_DOMAIN when the API
# has a domain of its own.
ARG VITE_API_URL=""
ENV VITE_API_URL=$VITE_API_URL
# The version of the release, shown in the footer and in the service worker.
ARG SWISSREF_VERSION=""
ENV SWISSREF_VERSION=$SWISSREF_VERSION
RUN npm run build


FROM caddy:2-alpine

COPY --from=build /app/dist /srv
