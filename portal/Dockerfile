# Portal dev server (Vite). The source is bind-mounted by docker compose; dependencies
# live in the image (a volume keeps the host's node_modules out).
FROM node:22.16.0-alpine AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
EXPOSE 5173
CMD ["npm", "run", "dev"]

# The portal built by Vite and served as static files by nginx, with /api (and the
# Telegram webhook, /tick and /health) proxied to the backend: what
# backend/compose.prod.yml runs. nginx.conf.template is filled in with BACKEND_URL when
# the container starts.
FROM node:22.16.0-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS static
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
ENV BACKEND_URL=http://backend:8000
EXPOSE 8080
