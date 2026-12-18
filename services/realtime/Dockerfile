FROM node:24-alpine AS build

RUN corepack enable && corepack prepare pnpm@10.30.0 --activate

WORKDIR /repo

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/web/package.json apps/web/package.json
COPY services/realtime/package.json services/realtime/package.json
RUN pnpm install --frozen-lockfile

COPY services/realtime services/realtime
RUN pnpm --filter realtime build

FROM node:24-alpine AS runner

ENV NODE_ENV=production
WORKDIR /app

RUN addgroup --system --gid 10001 nodejs && adduser --system --uid 10001 --ingroup nodejs realtime

COPY --from=build --chown=10001:10001 /repo/services/realtime/dist/server.mjs ./server.mjs

USER 10001
EXPOSE 1234

CMD ["node", "server.mjs"]
