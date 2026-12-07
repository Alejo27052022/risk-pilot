FROM node:22-alpine
RUN corepack enable
WORKDIR /web
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web .
EXPOSE 3000
CMD ["./node_modules/.bin/next", "dev", "-H", "0.0.0.0"]
