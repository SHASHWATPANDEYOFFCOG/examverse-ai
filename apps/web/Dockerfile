FROM node:24-slim AS deps
WORKDIR /app
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

FROM deps AS build
COPY . .
ARG EXAMVERSE_API_URL=http://api:8000
ENV EXAMVERSE_API_URL=$EXAMVERSE_API_URL NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
RUN corepack enable
COPY --from=build /app ./
USER node
EXPOSE 3000
CMD ["pnpm", "start", "-p", "3000"]
