# Opt-in candidate only. The currently configured frontend.Dockerfile stays unchanged.
FROM node:24-alpine AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/tsconfig*.json frontend/vite.config.* ./
COPY frontend/src ./src
COPY frontend/demo-candidate ./demo-candidate
RUN npx tsc --noEmit -p demo-candidate/tsconfig.json && npx vite build --config demo-candidate/vite.production.config.ts

FROM nginx:1.28-alpine
RUN apk add --no-cache openssl
COPY --from=build /app/dist-demo-production /usr/share/nginx/html
COPY infra/railway/frontend.conf.template /etc/nginx/railway.conf.template
COPY infra/railway/frontend-start.sh /usr/local/bin/railway-frontend
RUN chmod 755 /usr/local/bin/railway-frontend
ENTRYPOINT ["/usr/local/bin/railway-frontend"]
