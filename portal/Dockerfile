# Portal dev server (Vite). The source is bind-mounted by docker compose; dependencies
# live in the image (a volume keeps the host's node_modules out).
FROM node:22.16.0-alpine AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
EXPOSE 5173
CMD ["npm", "run", "dev"]
