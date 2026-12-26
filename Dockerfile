# Backend image, used by the api, worker and ai services
FROM python:3.13-slim AS api
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --default-timeout=120 --retries 10 -r requirements.txt
COPY *.py ./

# Build the React app
FROM node:24-alpine AS build
WORKDIR /web
COPY frontend/package*.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --fetch-timeout=600000 --fetch-retries=5 --no-audit --no-fund
COPY frontend/ .
RUN npm run build

# Serve it with nginx
FROM nginx:alpine AS web
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
