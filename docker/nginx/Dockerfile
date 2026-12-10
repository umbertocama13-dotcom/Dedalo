# Reverse proxy with HTTPS, serving the built frontend and forwarding /api/ to the backend.
# Build context: the repository root.

# 1. Build the React app. VITE_API_URL=/api: the browser calls the API on the same
#    address as the page, through this proxy (no CORS, one certificate).
FROM node:24-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN VITE_API_URL=/api npm run build

# 2. nginx with the built files and the configuration.
FROM nginx:1.28-alpine
COPY docker/nginx/dedalo.conf /etc/nginx/conf.d/default.conf
COPY --from=frontend /frontend/dist /usr/share/nginx/html
EXPOSE 80 443
