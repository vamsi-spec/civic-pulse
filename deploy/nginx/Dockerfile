# Stage 1: build the React app (it talks to /api on the same address)
#   APP_MODE=production (default): production build, no demo tools, no demo data files
#   APP_MODE=demo: live demo build (role switcher, demo badges) for the separate demo environment
FROM node:20-alpine AS build
ARG APP_MODE=production
WORKDIR /app
COPY civicpulse-frontend/package.json civicpulse-frontend/package-lock.json ./
RUN npm ci
COPY civicpulse-frontend/ ./
ENV VITE_DATA_MODE=live \
    VITE_API_URL=/
RUN if [ "$APP_MODE" = "production" ]; then npm run build:prod; else npx vite build --mode live; fi

# Stage 2: Nginx serves the build and passes /api and /admin to Gunicorn
# Master starts as root to bind ports 80/443 and run entrypoint templates; workers drop to nginx
FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY deploy/nginx/http.conf.template deploy/nginx/https.conf.template /etc/nginx/civicpulse/
COPY deploy/nginx/15-choose-config.sh /docker-entrypoint.d/
COPY deploy/nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
RUN chmod +x /docker-entrypoint.d/15-choose-config.sh && rm -f /etc/nginx/conf.d/default.conf
EXPOSE 80 443
