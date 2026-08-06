# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------- builder --
FROM node:22-alpine AS builder

WORKDIR /app

# Copy manifests first so `npm ci` is cached independently of source changes.
COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund

COPY . .

# Relative base URL: nginx proxies /api to the backend inside the compose network.
ENV VITE_API_BASE_URL=/api/v1
RUN npm run build

# ---------------------------------------------------------------- runtime --
FROM nginx:1.27-alpine AS runtime

RUN apk add --no-cache curl \
    && rm -rf /usr/share/nginx/html/*

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

# nginx:alpine ships an unprivileged `nginx` user; give it the runtime paths it
# needs so the server does not run as root.
RUN touch /var/run/nginx.pid \
    && chown -R nginx:nginx /var/run/nginx.pid /var/cache/nginx /usr/share/nginx/html

USER nginx
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=4s --start-period=10s --retries=3 \
    CMD curl --fail --silent http://127.0.0.1:8080/healthz || exit 1

CMD ["nginx", "-g", "daemon off;"]
