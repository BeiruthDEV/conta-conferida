FROM node:26.15-alpine AS construcao
WORKDIR /app
RUN npm install -g pnpm@11.20.0
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm run build

FROM caddy:2.11.9-alpine
# A imagem dá ao binário permissão para portas baixas, e o contêiner roda sem nenhuma.
RUN cp /usr/bin/caddy /tmp/caddy && mv /tmp/caddy /usr/bin/caddy \
 && adduser -D -u 10001 app && chown -R app /data /config
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=construcao /app/dist /srv
USER app
EXPOSE 8080
