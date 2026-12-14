# syntax=docker/dockerfile:1
# Web image (Next.js standalone output). Build from the repository root:
#   docker build -f apps/web/Dockerfile -t examverse-web .
FROM node:24-alpine AS build
RUN corepack enable
WORKDIR /repo
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
COPY apps/web/package.json apps/web/
COPY packages/ui/package.json packages/ui/
COPY packages/api-client/package.json packages/api-client/
RUN pnpm install --frozen-lockfile --filter "@examverse/web..."
COPY packages ./packages
COPY apps/web ./apps/web
# Rewrites are fixed at build time; inside Compose the API is reachable as http://api:8000.
ARG EXAMVERSE_API_ORIGIN=http://api:8000
ENV EXAMVERSE_API_ORIGIN=$EXAMVERSE_API_ORIGIN NEXT_OUTPUT=standalone NEXT_TELEMETRY_DISABLED=1
RUN pnpm --filter @examverse/web build

FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build --chown=root:root /repo/apps/web/.next/standalone ./
COPY --from=build --chown=root:root /repo/apps/web/.next/static ./apps/web/.next/static
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
